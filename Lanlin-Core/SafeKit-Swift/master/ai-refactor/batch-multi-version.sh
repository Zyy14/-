#!/usr/bin/env bash
# 从 base 分支批量切出版本分支并跑完整 ai-refactor 流水线。
#
# 必传参数（环境变量，无仓库/分支默认路径）:
#   GIT_ROOT         目标 git 仓库根目录（必传）
#   BASE_BRANCH      base 分支，所有新分支从此开出（必传）
#   BRANCH_TEMPLATE  新分支命名模板（printf，%s=n；必传）
#                    自动转为 run.py --peer-branch-template，无需再改 config.json
#
# 可选参数:
#   IOS_DIR          iOS 工程目录（默认 $GIT_ROOT/ios）
#   START_N          起始版本号 n（默认 1）
#   COUNT            重构数量/版本个数（默认 10）
#
# 用法:
#   GIT_ROOT=/path/to/repo \
#   BASE_BRANCH=B_Stage/2.0_ai_base \
#   BRANCH_TEMPLATE='B_Stage/ai_2.0_%s' \
#   START_N=1 COUNT=10 ./batch-multi-version.sh
#
#   FORCE=1 START_N=3 GIT_ROOT=… BASE_BRANCH=… BRANCH_TEMPLATE=… ./batch-multi-version.sh
#   DRY_RUN=1 GIT_ROOT=… BASE_BRANCH=… BRANCH_TEMPLATE=… ./batch-multi-version.sh
#   API_KEYS="k1,k2,k3" GIT_ROOT=… BASE_BRANCH=… BRANCH_TEMPLATE=… ./batch-multi-version.sh
#   API_KEYS_FILE=keys.txt GIT_ROOT=… BASE_BRANCH=… BRANCH_TEMPLATE=… ./batch-multi-version.sh
# 启动（重要）:
#   ❌ 不要用 Cursor/IDE Shell 的 `nohup … &`：会话结束会收割进程组，batch/run.py 死掉而
#      agent 变孤儿（PPID=1），表现为「日志还在涨但 Core 零改动 / 无 commit」。
#   ✅ macOS 推荐独立 Terminal:
#      GIT_ROOT=… BASE_BRANCH=… BRANCH_TEMPLATE='…/%s' … ./scripts/open-batch-in-terminal.sh
#   ✅ 或已在独立终端里直接: ./batch-multi-version.sh …
#
# 多 API key（可选）：传 API_KEYS / API_KEYS_FILE 后，按当前 key 设 CURSOR_API_KEY 跑；
#   某版本因额度用尽/失效失败（日志命中 KEY_EXHAUST_PATTERN）则切下一把 key 重试同一版本；
#   全部用尽则该版本终止。不传则沿用 agent login 登录态（与原行为一致）。
#
# 断点续跑：已成功版本写 `{STATE_DIR}/done_r{N}`（STATE_DIR 随 BRANCH_TEMPLATE 隔离，避免不同批次互相 skip）。
# 失败默认不中止：CONTINUE_ON_FAIL=1（默认）时写 fail_r{N}/summary 后继续下一版；整批结束后 AUTO_GATE_FIX=1（默认）自动跑 fix-failed-gates。
# 阶段 4 / 脚本硬门禁失败：IMMEDIATE_GATE_FIX=1（默认）对本版立刻跑 fix-failed-gates，**不**整版重跑 run.py。
# 单版流程：重构 → 审查 → xcodebuild/compile fix（提交②）→ 阶段 4；门禁挂了走定向修，修过才标 done_r*。
# 全量 batch 审查默认 REVIEW_MAX_ROUNDS=6（上限；0 违规 1 轮即过，有违规至多 6 轮 agent）。
#
# 结果保留：每版必须在分支上留下 run.py 的 git commit（禁止 --no-commit）。
#   成功标准：存在 feat(ios): ai-refactor ko_ batch rewrite + fix(ios): ai-refactor compile fixes（提交②）。
#   各版本分支按 BRANCH_TEMPLATE 独立保留，互不覆盖；续跑已完成的版本不会 checkout -B 重置。
#
set -uo pipefail

TOOL_DIR=$(cd "$(dirname "$0")" && pwd)

# 仓库 / 分支：必须显式传入，禁止写死路径
: "${GIT_ROOT:?必须设置 GIT_ROOT=目标 git 仓库根目录}"
: "${BASE_BRANCH:?必须设置 BASE_BRANCH=base 分支名}"
: "${BRANCH_TEMPLATE:?必须设置 BRANCH_TEMPLATE=新分支命名模板（printf，含 %s）}"
[[ -d "$GIT_ROOT/.git" || -f "$GIT_ROOT/.git" ]] \
  || { echo "ERROR: GIT_ROOT 不是 git 仓库: $GIT_ROOT" >&2; exit 1; }
IOS_DIR=${IOS_DIR:-$GIT_ROOT/ios}
[[ -d "$IOS_DIR" ]] || { echo "ERROR: IOS_DIR 不存在: $IOS_DIR" >&2; exit 1; }

# 转成 run.py（python str.format）用的模板：%s → {r}
PEER_BRANCH_TEMPLATE="$(printf '%s' "$BRANCH_TEMPLATE" | sed 's/%s/{r}/g')"
# 较早 peer 用另一套分支名（如 batch1: 1.{n}-ai，batch2: 2.{n}-ai）
PEER_LEGACY_BRANCH_TEMPLATE=${PEER_LEGACY_BRANCH_TEMPLATE:-}
PEER_LEGACY_MAX_R=${PEER_LEGACY_MAX_R:-}
# 起始版本号 n；START_N 优先，兼容旧 START_R
START_N=${START_N:-${START_R:-1}}
# 重构数量（生成多少个版本）；COUNT 优先，兼容旧 VERSIONS
COUNT=${COUNT:-${VERSIONS:-10}}
START_R=$START_N
VERSIONS=$COUNT
CONTINUE_ON_FAIL=${CONTINUE_ON_FAIL:-1}
# batch 结束后对 fail_r* 版本自动跑 fix-failed-gates（设 AUTO_GATE_FIX=0 关闭）
AUTO_GATE_FIX=${AUTO_GATE_FIX:-1}
# 单版 run.py 因脚本硬门禁失败且已有提交②时，立刻定向修（设 IMMEDIATE_GATE_FIX=0 仅 mark_fail 留给批末 AUTO_GATE_FIX）
IMMEDIATE_GATE_FIX=${IMMEDIATE_GATE_FIX:-1}
GATE_FIX_REVIEW_ROUNDS=${GATE_FIX_REVIEW_ROUNDS:-}
GATE_FIX_PARALLEL=${GATE_FIX_PARALLEL:-}
FORCE=${FORCE:-0}
DRY_RUN=${DRY_RUN:-0}
# 只重构指定单个文件（调试用，传给 run.py --only-file）；空=按 config 全量
ONLY_FILE=${ONLY_FILE:-}
# 单文件 batch 默认跳过阶段 4 final review（设 SKIP_FINAL_REVIEW=0 可开启）
SKIP_FINAL_REVIEW=${SKIP_FINAL_REVIEW:-}
# 逐方法重构：1A 文件级结构 → 1B-select 选型 → 1B-apply 逐方法（METHOD_BY_METHOD=1）
# config horizontal_diversity.method_by_method_files 所列文件在全量 batch 时也会自动逐方法
METHOD_BY_METHOD=${METHOD_BY_METHOD:-0}
# 逐方法 batch 默认加速（有 peer 时每方法多一次 select agent，耗时会略增）
if [[ "$METHOD_BY_METHOD" == "1" ]]; then
  METHOD_FIX_ROUNDS=${METHOD_FIX_ROUNDS:-1}
  REVIEW_MAX_ROUNDS=${REVIEW_MAX_ROUNDS:-1}
  # 1B 已逐方法脚本核验 → 默认跳过 review agent（提交前仍有脚本硬门禁）
  SKIP_REVIEW_GATE=${SKIP_REVIEW_GATE:-1}
  # 单文件验证 batch 默认跳过 1A 结构 agent（省 ~10–15min/版）
  if [[ -n "$ONLY_FILE" ]]; then
    SKIP_STRUCTURE_A=${SKIP_STRUCTURE_A:-1}
  else
    SKIP_STRUCTURE_A=${SKIP_STRUCTURE_A:-0}
  fi
else
  METHOD_FIX_ROUNDS=${METHOD_FIX_ROUNDS:-2}
  # 全量 batch 默认最多 6 轮 review agent（无违规不派 agent；有违规才循环至通过或达上限）
  REVIEW_MAX_ROUNDS=${REVIEW_MAX_ROUNDS:-6}
  SKIP_REVIEW_GATE=${SKIP_REVIEW_GATE:-0}
  SKIP_STRUCTURE_A=${SKIP_STRUCTURE_A:-0}
fi
# agent 日志无增长判定卡住（默认 180s，与 run.py 一致；可覆盖 AGENT_IDLE_TIMEOUT）
AGENT_IDLE_TIMEOUT=${AGENT_IDLE_TIMEOUT:-180}
# agent 超时/卡住后额外重试次数（默认 7 → 共 8 次尝试；耗尽跳过该项）
AGENT_TIMEOUT_RETRIES=${AGENT_TIMEOUT_RETRIES:-7}
# 多个 Cursor API key（可选）；须在 PARALLEL 判断前初始化（set -u）
API_KEYS=${API_KEYS:-}
API_KEYS_FILE=${API_KEYS_FILE:-}
# 整文件 batch 并行度（默认 4；METHOD_BY_METHOD=1 时 run.py 仍逐文件串行）
# 可用 PARALLEL=N 覆盖。API key（CURSOR_API_KEY/API_KEYS）走环境变量，可并行；
# 仅 OAuth login + keychain 争用时才需要 PARALLEL=1。
if [[ "$METHOD_BY_METHOD" == "1" ]]; then
  PARALLEL=${PARALLEL:-1}
else
  PARALLEL=${PARALLEL:-4}
fi
# 横向 peer 最低 r：低于此值的已交付版不参与快照/比对（需显式设置 PEER_MIN_R / --peer-min-r）
PEER_MIN_R=${PEER_MIN_R:-}
SKIP_LOGIN=${SKIP_LOGIN:-0}
AGENT_MODEL=${AGENT_MODEL:-auto}
VARIATION_SEED_BASE=${VARIATION_SEED_BASE:-10007}
# 成功后 push 到 origin（PUSH=1 时）；本地 commit 始终保留 regardless
PUSH=${PUSH:-0}

# 多个 Cursor API key（可选）：逗号/空格/换行分隔；某把额度用尽自动切下一把。
#   API_KEYS="key_aaa,key_bbb,key_ccc" …
#   API_KEYS_FILE=keys.txt …
# 不传则沿用 agent login 登录态（与原行为一致）。
# 判定「key 额度用尽/失效」的日志正则（命中则切下一把重试）；可覆盖。
# 注意：勿用裸 `quota`/`401`/`429`/`usage limit`——会误伤 skill 的 `ternary_quota`、行号 `L401`、
# 以及 run.py 启动横幅「usage limit / 鉴权失败时自动切换」，导致门禁失败也被当成 key 用尽并整版重跑。
KEY_EXHAUST_PATTERN=${KEY_EXHAUST_PATTERN:-'rate[- ]limit|hit your usage limit|You.?ve hit your usage limit|out of (credits|usage)|insufficient (credit|balance|quota)|too many requests|payment required|free trial|exceeded your|insufficient_quota|invalid api key|api key.*(expired|invalid)|Authentication required|Password not found for account|cursor-access-token|HTTP[/ ]?(401|402|429)\b|status[= ](401|402|429)\b'}

declare -a API_KEY_LIST=()
_load_api_keys() {
  local line k
  if [[ -n "$API_KEYS_FILE" ]]; then
    [[ -f "$API_KEYS_FILE" ]] || die "API_KEYS_FILE 不存在: $API_KEYS_FILE"
    while IFS= read -r line || [[ -n "$line" ]]; do
      line="${line%%#*}"
      line="$(printf '%s' "$line" | tr -d '[:space:]')"
      [[ -n "$line" ]] && API_KEY_LIST+=("$line")
    done <"$API_KEYS_FILE"
  fi
  if [[ -n "$API_KEYS" ]]; then
    local _arr _flat
    # 逗号/换行/制表统一成空格再切，避免 here-string 在首个换行处截断
    _flat="$(printf '%s' "$API_KEYS" | tr ',\n\t' '   ')"
    read -r -a _arr <<<"$_flat"
    for k in "${_arr[@]}"; do
      [[ -n "$k" ]] && API_KEY_LIST+=("$k")
    done
  fi
}

KEY_IDX=0
KEY_COUNT=0
# 全部 key 用尽后置 1：主循环停止后续版本，避免空分支连建
KEYS_EXHAUSTED=0

current_key() {
  if (( KEY_COUNT <= 0 || KEY_IDX < 0 || KEY_IDX >= KEY_COUNT )); then
    printf ''
    return 1
  fi
  printf '%s' "${API_KEY_LIST[$KEY_IDX]}"
}

# 切到下一把 key；成功返回 0，已无更多 key 返回 1
rotate_key() {
  (( KEY_IDX++ )) || true
  if (( KEY_IDX < KEY_COUNT )); then
    return 0
  fi
  KEYS_EXHAUSTED=1
  return 1
}

key_tail() {
  local k=$1
  printf '%s' "...${k: -4}"
}

# 当前这次运行日志是否命中「额度用尽/key 失效」
attempt_key_exhausted() {
  local f=$1
  # 排除 run.py 启动说明行（历史横幅含 “usage limit / 鉴权失败时自动切换”）
  grep -viE 'API key 池|自动切换' "$f" 2>/dev/null \
    | grep -qiE "$KEY_EXHAUST_PATTERN"
}

COMMIT_MSG_REFACTOR='feat(ios): ai-refactor ko_ batch rewrite'
COMMIT_MSG_COMPILE_FIX='fix(ios): ai-refactor compile fixes'

_batch_state_slug() {
  printf '%s' "$BRANCH_TEMPLATE" | sed 's/%s/{r}/g' | tr '/:% ' '____'
}
STATE_DIR=${STATE_DIR:-$TOOL_DIR/logs/multi-version/$(_batch_state_slug)}
LOG_DIR="$STATE_DIR/run-logs"
SUMMARY="$STATE_DIR/summary.tsv"

mkdir -p "$STATE_DIR" "$LOG_DIR"

END_R=$((START_R + VERSIONS - 1))

branch_for_r() {
  # shellcheck disable=SC2059
  local n=$1
  [[ -n "$n" ]] || return 1
  [[ -n "$BRANCH_TEMPLATE" ]] || return 1
  printf "$BRANCH_TEMPLATE" "$n"
}

log() {
  echo "[$(date '+%Y-%m-%d %H:%M:%S')] $*"
}

die() {
  log "ERROR: $*"
  exit 1
}

git_repo_clean_ios() {
  local dirty
  dirty=$(git -C "$GIT_ROOT" status --porcelain -- \
    ios/Runner/src ios/Runner/AppDelegate.swift ios/Runner.xcodeproj/project.pbxproj 2>/dev/null || true)
  [[ -z "$dirty" ]]
}

version_marked_done() {
  local r=$1
  [[ -f "$STATE_DIR/done_r${r}" ]]
}

version_refactor_sha() {
  local r=$1
  local branch
  branch=$(branch_for_r "$r")
  # 只看相对 base 的新提交，避免祖先里历史 compile/refactor 消息误匹配
  git -C "$GIT_ROOT" log "${BASE_BRANCH}..${branch}" --grep="$COMMIT_MSG_REFACTOR" -1 --format=%H 2>/dev/null || true
}

version_compile_fix_sha() {
  local r=$1
  local branch
  branch=$(branch_for_r "$r")
  git -C "$GIT_ROOT" log "${BASE_BRANCH}..${branch}" --grep="$COMMIT_MSG_COMPILE_FIX" -1 --format=%H 2>/dev/null || true
}

version_has_refactor_commit() {
  local r=$1
  local branch sha
  branch=$(branch_for_r "$r")
  git -C "$GIT_ROOT" rev-parse --verify "$branch" >/dev/null 2>&1 || return 1
  sha=$(version_refactor_sha "$r")
  [[ -n "$sha" ]]
}

version_core_differs_from_base() {
  local r=$1
  local branch base_sha
  branch=$(branch_for_r "$r")
  base_sha=$(git -C "$GIT_ROOT" rev-parse "$BASE_BRANCH")
  ! git -C "$GIT_ROOT" diff --quiet "$base_sha" "$branch" -- ios/Runner/src 2>/dev/null
}

version_is_complete() {
  local r=$1
  local fix_sha
  [[ "$FORCE" == "1" ]] && return 1
  version_has_refactor_commit "$r" || return 1
  fix_sha=$(version_compile_fix_sha "$r")
  [[ -n "$fix_sha" ]] || return 1
  version_core_differs_from_base "$r" || return 1
  return 0
}

version_needs_continue() {
  local r=$1
  local fix_sha
  [[ "$FORCE" == "1" ]] && return 1
  version_has_refactor_commit "$r" || return 1
  fix_sha=$(version_compile_fix_sha "$r")
  [[ -n "$fix_sha" ]] && return 1
  return 0
}

version_is_done() {
  local r=$1
  [[ "$FORCE" == "1" ]] && return 1
  version_marked_done "$r" && return 0
  # 有 fail_r* 且仍是脚本硬门禁失败 → 未完成（须定向修，不能当 done skip）
  if [[ -f "$STATE_DIR/fail_r${r}" ]] && pipeline_has_script_gate_fail "$r"; then
    return 1
  fi
  version_is_complete "$r"
}

mark_done() {
  local r=$1
  local branch ref_sha fix_sha
  branch=$(branch_for_r "$r")
  ref_sha=$(version_refactor_sha "$r")
  fix_sha=$(version_compile_fix_sha "$r")
  {
    date '+%Y-%m-%d %H:%M:%S'
    echo "branch=$branch"
    echo "refactor_commit=$ref_sha"
    [[ -n "$fix_sha" ]] && echo "compile_fix_commit=$fix_sha"
    git -C "$GIT_ROOT" log -1 --oneline "$branch"
  } >"$STATE_DIR/done_r${r}"
  echo -e "${r}\t${branch}\tOK\t$(head -1 "$STATE_DIR/done_r${r}")\tref=${ref_sha:0:8}" >>"$SUMMARY"
  log "  保留结果: ${branch} @ ${ref_sha:0:8} (Core 相对 base 有变更: $(version_core_differs_from_base "$r" && echo yes || echo no))"
}

mark_fail() {
  local r=$1
  local reason=$2
  local branch
  branch=$(branch_for_r "$r")
  date '+%Y-%m-%d %H:%M:%S' >"$STATE_DIR/fail_r${r}"
  local fl="$LOG_DIR/r${r}_pipeline_failures.tsv"
  if [[ -f "$fl" ]]; then
    cp "$fl" "$STATE_DIR/fail_r${r}.failures.tsv"
    echo "${reason}; 明细: ${fl}" >"$STATE_DIR/fail_r${r}.reason"
  else
    echo "$reason" >"$STATE_DIR/fail_r${r}.reason"
  fi
  echo -e "${r}\t${branch}\tFAIL\t$(cat "$STATE_DIR/fail_r${r}")\t$(cat "$STATE_DIR/fail_r${r}.reason")" >>"$SUMMARY"
}

ensure_base_exists() {
  git -C "$GIT_ROOT" rev-parse --verify "$BASE_BRANCH" >/dev/null 2>&1 \
    || die "base 分支不存在: $BASE_BRANCH"
}

# batch 开始前统一鉴权：有 API_KEYS 则导出 CURSOR_API_KEY；否则 OAuth login 一次。
# agent status 常显示已登录但子进程 agent 仍 Authentication required，故用 agent models 实测。
ensure_batch_agent_auth() {
  if (( KEY_COUNT > 0 )); then
    export CURSOR_API_KEY="$(current_key)"
    if ! agent models >/dev/null 2>&1; then
      die "API key #1 无效（agent models 失败），请检查 API_KEYS"
    fi
    log "  agent 鉴权: API key #1/${KEY_COUNT}（尾号 $(key_tail "$CURSOR_API_KEY")）"
    return 0
  fi
  if agent models >/dev/null 2>&1; then
    log "  agent 鉴权: OAuth 可用（agent models OK）"
    return 0
  fi
  log "  agent 未鉴权，batch 启动时 login 一次…"
  agent login || die "agent login 失败；无人值守批量建议设置 API_KEYS 或 CURSOR_API_KEY"
  agent models >/dev/null 2>&1 \
    || die "login 后 agent models 仍失败；请改用 API_KEYS=... 传入 CURSOR_API_KEY"
  log "  agent 鉴权: login 成功"
}

# 清理本工程残留的 run.py / 孤儿 agent（PPID=1 或父进程已死）。
kill_stale_run_py() {
  local pids
  pids=$(pgrep -f "run\.py -p ${IOS_DIR}" 2>/dev/null || true)
  if [[ -n "$pids" ]]; then
    log "发现残留 run.py，终止: $pids"
    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
    sleep 2
    pids=$(pgrep -f "run\.py -p ${IOS_DIR}" 2>/dev/null || true)
    # shellcheck disable=SC2086
    [[ -n "$pids" ]] && kill -9 $pids 2>/dev/null || true
  fi
  cleanup_orphan_agents
}

# agent 用 start_new_session，父进程被杀后常变成 PPID=1 继续空转。
cleanup_orphan_agents() {
  local pid ppid full
  local -a orphans=()
  while read -r pid ppid; do
    [[ -z "${pid:-}" ]] && continue
    full=$(ps -p "$pid" -o command= 2>/dev/null || true)
    [[ "$full" == *agent* ]] || continue
    if [[ "$full" != *"$GIT_ROOT"* && "$full" != *"$IOS_DIR"* && "$full" != *"$TOOL_DIR"* ]]; then
      continue
    fi
    if [[ "$ppid" == "1" ]] || ! kill -0 "$ppid" 2>/dev/null; then
      orphans+=("$pid")
    fi
  done < <(
    pgrep -f 'agent ' 2>/dev/null | while read -r pid; do
      ps -p "$pid" -o pid=,ppid= 2>/dev/null
    done || true
  )

  if ((${#orphans[@]} == 0)); then
    return 0
  fi
  log "⚠ 发现孤儿 agent（父进程已死），终止: ${orphans[*]}"
  kill "${orphans[@]}" 2>/dev/null || true
  sleep 1
  kill -9 "${orphans[@]}" 2>/dev/null || true
}

# batch.pid 仍在但进程已死 → 陈旧锁；顺带扫孤儿。
reclaim_stale_lock_if_needed() {
  local lock_dir="$STATE_DIR/.lock"
  local old_pid
  [[ -d "$lock_dir" ]] || return 0
  old_pid=$(cat "$STATE_DIR/batch.pid" 2>/dev/null || echo "")
  if [[ -n "$old_pid" ]] && kill -0 "$old_pid" 2>/dev/null; then
    return 0
  fi
  log "⚠ 发现陈旧 lock（batch.pid=${old_pid:-?} 已死），清理后继续"
  cleanup_orphan_agents
  local pids
  pids=$(pgrep -f "run\.py -p ${IOS_DIR}" 2>/dev/null || true)
  if [[ -n "$pids" ]]; then
    log "发现残留 run.py，终止: $pids"
    # shellcheck disable=SC2086
    kill $pids 2>/dev/null || true
    sleep 1
    # shellcheck disable=SC2086
    kill -9 $pids 2>/dev/null || true
  fi
  rm -rf "$lock_dir"
  rm -f "$STATE_DIR/batch.pid"
}

pipeline_has_script_gate_fail() {
  local r=$1
  local fl="$LOG_DIR/r${r}_pipeline_failures.tsv"
  [[ -f "$fl" ]] || return 1
  grep -qE 'script_gate_fail|4-final-review|1\.1-review|pre_commit_gate_fail' "$fl"
}

# 对本版立刻跑 fix-failed-gates（不重开整版 run.py）。
run_immediate_gate_fix() {
  local r=$1
  local fix_rc
  log "========== 本版门禁定向修复 r=${r} (IMMEDIATE_GATE_FIX) =========="
  local -a fix_args=(
    python3 "$TOOL_DIR/scripts/fix-failed-gates.py"
    --git-root "$GIT_ROOT"
    --ios-dir "$IOS_DIR"
    --base-branch "$BASE_BRANCH"
    --peer-template "$PEER_BRANCH_TEMPLATE"
    --state-dir "$STATE_DIR"
    --only "$r"
    --review-rounds "${GATE_FIX_REVIEW_ROUNDS:-$REVIEW_MAX_ROUNDS}"
    --parallel "${GATE_FIX_PARALLEL:-$PARALLEL}"
  )
  if (( KEY_COUNT > 0 )); then
    export CURSOR_API_KEY="$(current_key)"
  fi
  set +e
  "${fix_args[@]}" 2>&1 | tee -a "$LOG_DIR/r${r}_gate_fix.log" "$LOG_DIR/gate_fix_batch.log"
  fix_rc=${PIPESTATUS[0]}
  set -e
  return "$fix_rc"
}

prepare_branch() {
  local r=$1
  local ver_branch
  ver_branch="$(branch_for_r "$r")" || die "分支名生成失败: r=${r} BRANCH_TEMPLATE=${BRANCH_TEMPLATE}"
  [[ -n "$ver_branch" ]] || die "分支名为空: r=${r} BRANCH_TEMPLATE=${BRANCH_TEMPLATE}"

  # 已有 refactor commit 且非 FORCE：只 checkout，绝不 checkout -B 覆盖结果
  if [[ "$FORCE" != "1" ]] && version_has_refactor_commit "$r"; then
    log "分支 ${ver_branch} 已有 refactor commit，保留现状 (仅 checkout)"
    git -C "$GIT_ROOT" checkout "$ver_branch" \
      || die "无法 checkout 已有分支 ${ver_branch}"
    log "  ok 当前分支: ${ver_branch} (未重置)"
    return 0
  fi

  log "准备分支 ${ver_branch} <- ${BASE_BRANCH}"
  git -C "$GIT_ROOT" checkout "$BASE_BRANCH" \
    || die "无法 checkout ${BASE_BRANCH}, 请先提交或 stash 本地改动"

  git -C "$GIT_ROOT" checkout -B "$ver_branch" "$BASE_BRANCH" \
    || die "无法创建分支 ${ver_branch}"

  if ! git_repo_clean_ios; then
    log "警告: checkout 后 iOS 工作区仍不干净，尝试 restore"
    git -C "$GIT_ROOT" restore --source=HEAD --staged --worktree \
      ios/Runner/src ios/Runner/AppDelegate.swift ios/Runner.xcodeproj/project.pbxproj \
      || die "git restore 失败"
    find "$GIT_ROOT/ios/Runner/src" -name 'KoR*.swift' -delete 2>/dev/null || true
  fi
  log "  ok 当前分支: ${ver_branch} (自 base 干净起点)"
}

push_version_branch() {
  local r=$1
  local branch
  branch=$(branch_for_r "$r")
  [[ "$PUSH" != "1" ]] && return 0
  [[ "$DRY_RUN" == "1" ]] && return 0
  log "push $branch → origin"
  git -C "$GIT_ROOT" push -u origin "$branch" \
    || log "⚠ push 失败（本地 commit 仍保留在 $branch）"
}

verify_refactor_preserved() {
  local r=$1
  local branch
  branch=$(branch_for_r "$r")

  if ! version_has_refactor_commit "$r"; then
    log "✗ 未找到提交① ($COMMIT_MSG_REFACTOR)，重构结果未落盘到 git"
    return 1
  fi
  if ! version_core_differs_from_base "$r"; then
    log "✗ 分支 $branch 的 ios/Runner/src 与 base 无差异（可能仅有 metadata）"
    return 1
  fi
  local dirty
  dirty=$(git -C "$GIT_ROOT" status --porcelain -- ios/Runner/src 2>/dev/null || true)
  if [[ -n "$dirty" ]]; then
    log "⚠ 分支 $branch 仍有未提交改动，结果不完整"
    return 1
  fi
  return 0
}

run_one_version() {
  local r=$1
  local branch log_file rc
  branch="$(branch_for_r "$r")" || die "分支名生成失败: r=${r}"
  [[ -n "$branch" ]] || die "分支名为空: r=${r}"
  log_file="$LOG_DIR/r${r}_${branch//\//_}.log"

  if version_is_done "$r"; then
    log "skip r=${r} ${branch} (已完成，删除 logs/multi-version/done_r${r} 或 FORCE=1 重做)"
    return 0
  fi

  # 已有提交①+②且仅门禁失败：只定向修，禁止再跑整版重构
  if [[ "$DRY_RUN" != "1" ]] \
    && [[ -f "$STATE_DIR/fail_r${r}" ]] \
    && version_has_refactor_commit "$r" \
    && [[ -n "$(version_compile_fix_sha "$r")" ]] \
    && pipeline_has_script_gate_fail "$r"; then
    log "========== r=$r 续跑：仅门禁定向修复（保留已有重构/编译提交）=========="
    kill_stale_run_py
    git -C "$GIT_ROOT" checkout "$branch" 2>/dev/null || true
    if [[ "${IMMEDIATE_GATE_FIX:-1}" == "1" ]] && run_immediate_gate_fix "$r"; then
      if version_is_complete "$r" && verify_refactor_preserved "$r"; then
        mark_done "$r"
        push_version_branch "$r"
        rm -f "$STATE_DIR/fail_r${r}" "$STATE_DIR/fail_r${r}.reason" "$STATE_DIR/fail_r${r}.failures.tsv"
        log "✓ r=$r $branch 门禁定向修复后完成"
        return 0
      fi
    fi
    log "FAIL r=${r} ${branch} 门禁定向修复未通过"
    return 1
  fi

  # key 已尽：不建分支、不跑流水线（防止 CONTINUE_ON_FAIL 连建空壳）
  if (( KEY_COUNT > 0 )) && { (( KEYS_EXHAUSTED == 1 )) || ! current_key >/dev/null; }; then
    KEYS_EXHAUSTED=1
    mark_fail "$r" "API key 已全部用尽，未创建/重置分支"
    log "FAIL r=${r} ${branch} 跳过：API key 已尽（KEYS_EXHAUSTED=1）"
    return 1
  fi

  kill_stale_run_py
  prepare_branch "$r"

  log "========== 开始 r=$r  branch=$branch  log=$log_file =========="
  {
    echo "=== r=$r branch=$branch started $(date '+%Y-%m-%dT%H:%M:%S%z') ==="
    echo "base=$BASE_BRANCH tool=$TOOL_DIR"
  } >>"$log_file"

  # key 轮换重试；缺提交②时最多再补跑 1 次 xcodebuild（跳过门禁）
  local attempt_log compile_attempt=0 rc=1
  while :; do
    ((compile_attempt++)) || true
    if (( compile_attempt > 1 )); then
      if ! version_needs_continue "$r"; then
        break
      fi
      RESUME_SKIP_GATES_R=$r
      kill_stale_run_py
      git -C "$GIT_ROOT" checkout "$branch" 2>/dev/null || true
      log "  补跑 xcodebuild（第 ${compile_attempt} 次，跳过门禁）"
    fi
    while :; do
    local -a py_args=(
      python3 "$TOOL_DIR/run.py"
      -p "$IOS_DIR"
      --variation-seed "$((r * VARIATION_SEED_BASE + RANDOM))"
      --agent-model "$AGENT_MODEL"
      --batch-r "$r"
      --peer-branch-template "$PEER_BRANCH_TEMPLATE"
    )
    [[ -n "$ONLY_FILE" ]] && py_args+=(--only-file "$ONLY_FILE")
    # 单文件 batch：跳过阶段 4 整体复审（prompt 仍列全量文件，易触发 agent 长时间无输出）
    if [[ -n "$ONLY_FILE" && "${SKIP_FINAL_REVIEW:-1}" != "0" ]]; then
      py_args+=(--skip-final-review)
    fi
    if [[ -n "$AGENT_IDLE_TIMEOUT" ]]; then
      py_args+=(--agent-idle-timeout "$AGENT_IDLE_TIMEOUT")
    fi
    if [[ -n "$AGENT_TIMEOUT_RETRIES" ]]; then
      py_args+=(--agent-timeout-retries "$AGENT_TIMEOUT_RETRIES")
    fi
    py_args+=(--failure-log "$LOG_DIR/r${r}_pipeline_failures.tsv")
    py_args+=(--parallel "$PARALLEL")
    if [[ "$METHOD_BY_METHOD" == "1" ]]; then
      py_args+=(--method-by-method --method-fix-rounds "$METHOD_FIX_ROUNDS")
      [[ "$SKIP_STRUCTURE_A" == "1" ]] && py_args+=(--skip-structure-a)
      if (( METHOD_FIX_ROUNDS > 0 )); then
        py_args+=(--method-scan)
      fi
    fi
    [[ "$SKIP_REVIEW_GATE" == "1" ]] && py_args+=(--skip-review-gate)
    [[ "$SKIP_REVIEW_GATE" != "1" ]] && py_args+=(--review-max-rounds "$REVIEW_MAX_ROUNDS")
    if [[ -n "$PEER_MIN_R" ]]; then
      py_args+=(--peer-min-r "$PEER_MIN_R")
    fi
    if [[ -n "$PEER_LEGACY_BRANCH_TEMPLATE" && -n "$PEER_LEGACY_MAX_R" ]]; then
      py_args+=(--peer-legacy-branch-template "$PEER_LEGACY_BRANCH_TEMPLATE")
      py_args+=(--peer-legacy-max-r "$PEER_LEGACY_MAX_R")
    fi
    # 禁止 --no-commit：未 commit 的重构会在 xcodebuild 前被 git restore 清掉
    [[ "$SKIP_LOGIN" == "1" ]] && py_args+=(--skip-login)
    [[ "$DRY_RUN" == "1" ]] && py_args+=(--dry-run)
    if version_needs_continue "$r"; then
      py_args+=(--continue-refactor)
      if [[ "${RESUME_SKIP_GATES_R:-}" == "$r" ]]; then
        py_args+=(--skip-review-gate --skip-koast-gate)
        log "  续跑: 分支已有提交①+门禁改动，跳过门禁从 xcodebuild/提交② 继续"
      else
        log "  续跑: 分支已有提交①，跳过阶段 1 从门禁/编译继续"
      fi
    fi

    if (( KEY_COUNT > 0 )); then
      export CURSOR_API_KEY="$(current_key)"
      log "  使用 API key #$((KEY_IDX + 1))/${KEY_COUNT} (尾号 $(key_tail "$CURSOR_API_KEY"))"
    else
      unset CURSOR_API_KEY 2>/dev/null || true
    fi

    attempt_log=$(mktemp "${TMPDIR:-/tmp}/batch_r${r}_$$.XXXXXX.log")
    set +e
    "${py_args[@]}" 2>&1 | tee -a "$log_file" "$attempt_log"
    rc=${PIPESTATUS[0]}
    set -e

    if (( rc != 0 && KEY_COUNT > 0 )) && attempt_key_exhausted "$attempt_log"; then
      # 脚本硬门禁失败 ≠ key 用尽；勿轮换整版重跑
      if grep -qE 'script_gate_fail|整体复审 未通过|脚本硬门禁未通过|pre_commit_gate' "$attempt_log" 2>/dev/null; then
        log "  （本次失败含脚本硬门禁，不按 API key 用尽轮换）"
        rm -f "$attempt_log"
        break
      fi
      rm -f "$attempt_log"
      if rotate_key; then
        log "  WARN key #${KEY_IDX} 额度用尽/失效, 切到 #$((KEY_IDX + 1))/${KEY_COUNT} (尾号 $(key_tail "$(current_key)")) 重试 r=${r}"
        continue
      fi
      KEYS_EXHAUSTED=1
      log "  ✗ 所有 $KEY_COUNT 把 API key 均已用尽/失效，停止后续版本（避免空分支）"
      rc=1
      break
    fi
    rm -f "$attempt_log"
    break
    done

    if (( rc == 0 )); then
      break
    fi
    if (( compile_attempt < 2 )) && version_needs_continue "$r"; then
      continue
    fi
    break
  done

  git -C "$GIT_ROOT" checkout "$branch" 2>/dev/null || true

  # 脚本硬门禁失败且已有提交①+②：定向修，禁止整版重跑 / 误标 done
  if [[ "$rc" -ne 0 ]] && [[ "$DRY_RUN" != "1" ]] \
    && version_has_refactor_commit "$r" \
    && [[ -n "$(version_compile_fix_sha "$r")" ]] \
    && pipeline_has_script_gate_fail "$r"; then
    mark_fail "$r" "script_gate_fail（已有提交②，待定向修）"
    if [[ "${IMMEDIATE_GATE_FIX:-1}" == "1" ]]; then
      if run_immediate_gate_fix "$r"; then
        if version_is_complete "$r" && verify_refactor_preserved "$r"; then
          mark_done "$r"
          push_version_branch "$r"
          rm -f "$STATE_DIR/fail_r${r}" "$STATE_DIR/fail_r${r}.reason" "$STATE_DIR/fail_r${r}.failures.tsv"
          log "✓ r=$r $branch 门禁定向修复后完成"
          return 0
        fi
        log "⚠ r=$r 门禁修复 exit=0 但结果校验未过"
      else
        log "⚠ r=$r 门禁定向修复未通过（留 fail_r${r}，批末 AUTO_GATE_FIX 可再试）"
      fi
      return 1
    fi
    log "IMMEDIATE_GATE_FIX=0，已 mark_fail，留给批末 AUTO_GATE_FIX"
    return 1
  fi

  if [[ "$rc" -ne 0 ]] && [[ "$DRY_RUN" != "1" ]]; then
    if version_is_complete "$r" && verify_refactor_preserved "$r"; then
      # 非门禁类异常但提交②已在：仍标完成（与旧行为兼容）；门禁类已在上面分流
      mark_done "$r"
      push_version_branch "$r"
      rm -f "$STATE_DIR/fail_r${r}" "$STATE_DIR/fail_r${r}.reason" "$STATE_DIR/fail_r${r}.failures.tsv"
      log "✓ r=$r $branch 流水线非 0 但提交②已完成，标为完成"
      return 0
    fi
  fi

  if [[ "$rc" -eq 0 ]] && [[ "$DRY_RUN" != "1" ]]; then
    if verify_refactor_preserved "$r"; then
      mark_done "$r"
      push_version_branch "$r"
      rm -f "$STATE_DIR/fail_r${r}" "$STATE_DIR/fail_r${r}.reason" "$STATE_DIR/fail_r${r}.failures.tsv"
      log "✓ r=$r $branch 完成，重构已 commit 保留"
      return 0
    fi
    mark_fail "$r" "exit=0但无有效refactor commit或Core无变更"
    log "FAIL r=${r} ${branch} 流水线 exit=0 但结果未保留 (见 ${log_file})"
    return 1
  fi

  if [[ "$rc" -eq 0 ]] && [[ "$DRY_RUN" == "1" ]]; then
    log "✓ r=$r dry-run 完成（无 commit）"
    return 0
  fi

  mark_fail "$r" "exit_code=$rc"
  log "FAIL r=${r} ${branch} 失败 exit=${rc} (见 ${log_file})"
  return 1
}

acquire_lock() {
  local lock_dir="$STATE_DIR/.lock"
  reclaim_stale_lock_if_needed
  if ! mkdir "$lock_dir" 2>/dev/null; then
    local old_pid
    old_pid=$(cat "$STATE_DIR/batch.pid" 2>/dev/null || echo "?")
    die "已有 batch-multi-version 在运行（pid=$old_pid）。确认无进程后: rm -rf $lock_dir"
  fi
  echo $$ >"$STATE_DIR/batch.pid"
  trap 'rm -rf "$STATE_DIR/.lock"' EXIT INT TERM
  cleanup_orphan_agents
}

main() {
  acquire_lock
  ensure_base_exists

  _load_api_keys
  KEY_COUNT=${#API_KEY_LIST[@]}
  if (( KEY_COUNT > 0 )); then
    SKIP_LOGIN=1   # 用 key 鉴权，run.py 跳过 OAuth login
  fi

  log "批量多版本 ai-refactor"
  log "  工程:     $GIT_ROOT"
  log "  iOS:      $IOS_DIR"
  log "  base:     $BASE_BRANCH"
  log "  版本:     n=${START_R}..${END_R}（共 $VERSIONS 个）→ $(branch_for_r "$START_R") … $(branch_for_r "$END_R")"
  log "  状态目录: $STATE_DIR"
  log "  续跑:     CONTINUE_ON_FAIL=$CONTINUE_ON_FAIL  AUTO_GATE_FIX=${AUTO_GATE_FIX:-1}  IMMEDIATE_GATE_FIX=${IMMEDIATE_GATE_FIX:-1}  FORCE=$FORCE  DRY_RUN=$DRY_RUN  PUSH=$PUSH"
  log "  启动提示: 若在 Cursor Shell 后台挂起易变孤儿；macOS 请用 ./scripts/open-batch-in-terminal.sh"
  if (( KEY_COUNT > 0 )); then
    log "  API key:  $KEY_COUNT 把（用尽自动切换；当前 #1 尾号 $(key_tail "$(current_key)")）"
  else
    log "  API key:  未提供，沿用 agent login（batch 启动时 agent models 实测）"
  fi
  log "  结果保留: 每版 commit 到独立分支（禁止 --no-commit）；详见 done_r*/summary.tsv"
  if [[ -n "$ONLY_FILE" ]]; then
    log "  单文件:   ONLY_FILE=$ONLY_FILE  skip-final-review=$([[ "${SKIP_FINAL_REVIEW:-1}" != "0" ]] && echo 1 || echo 0)  agent-idle=${AGENT_IDLE_TIMEOUT}s  agent-retries=${AGENT_TIMEOUT_RETRIES}  parallel=${PARALLEL:-（config默认）}  method-by-method=$METHOD_BY_METHOD  skip-1A=$SKIP_STRUCTURE_A  skip-review=$SKIP_REVIEW_GATE  method-fix=$METHOD_FIX_ROUNDS  method-scan=$([[ "$METHOD_BY_METHOD" == "1" && "$METHOD_FIX_ROUNDS" -gt 0 ]] && echo 1 || echo 0)  peer-min-r=${PEER_MIN_R:-（未设）}"
  else
    log "  全量:     parallel=$PARALLEL  agent-idle=${AGENT_IDLE_TIMEOUT}s  agent-retries=${AGENT_TIMEOUT_RETRIES}  review-rounds=$REVIEW_MAX_ROUNDS"
  fi

  ensure_batch_agent_auth

  [[ ! -f "$SUMMARY" ]] && echo -e "r\tbranch\tstatus\ttime\tnote" >"$SUMMARY"

  local failed=0
  local ok=0
  local skipped=0

  for r in $(seq "$START_R" "$END_R"); do
    if (( KEYS_EXHAUSTED == 1 )); then
      log "API key 已全部用尽，中止后续版本（已处理到 r=$((r - 1))）"
      break
    fi
    if version_is_done "$r"; then
      ((skipped++)) || true
      log "skip r=$r $(branch_for_r "$r")"
      continue
    fi
    if run_one_version "$r"; then
      ((ok++)) || true
    else
      ((failed++)) || true
      if (( KEYS_EXHAUSTED == 1 )); then
        log "API key 已尽，不再继续下一版本"
        break
      fi
      if [[ "$CONTINUE_ON_FAIL" != "1" ]]; then
        log "CONTINUE_ON_FAIL=0，中止"
        break
      fi
      log "继续下一版本…"
    fi
  done

  git -C "$GIT_ROOT" checkout "$BASE_BRANCH" 2>/dev/null || true

  if [[ "${AUTO_GATE_FIX:-1}" == "1" && "$DRY_RUN" != "1" && "$failed" -gt 0 ]]; then
    local fail_rs=() r only_csv fix_rc
    for r in $(seq "$START_R" "$END_R"); do
      [[ -f "$STATE_DIR/fail_r${r}" ]] && fail_rs+=("$r")
    done
    if ((${#fail_rs[@]} > 0)); then
      only_csv=$(IFS=,; echo "${fail_rs[*]}")
      log "========== 门禁定向修复（${#fail_rs[@]} 个失败版本: ${only_csv}）=========="
      local -a fix_args=(
        python3 "$TOOL_DIR/scripts/fix-failed-gates.py"
        --git-root "$GIT_ROOT"
        --ios-dir "$IOS_DIR"
        --base-branch "$BASE_BRANCH"
        --peer-template "$PEER_BRANCH_TEMPLATE"
        --state-dir "$STATE_DIR"
        --only "$only_csv"
        --review-rounds "${GATE_FIX_REVIEW_ROUNDS:-$REVIEW_MAX_ROUNDS}"
        --parallel "${GATE_FIX_PARALLEL:-$PARALLEL}"
      )
      if (( KEY_COUNT > 0 )); then
        export CURSOR_API_KEY="$(current_key)"
      fi
      set +e
      "${fix_args[@]}" 2>&1 | tee -a "$LOG_DIR/gate_fix_batch.log"
      fix_rc=${PIPESTATUS[0]}
      set -e
      if [[ "$fix_rc" -eq 0 ]]; then
        ok=$((ok + ${#fail_rs[@]}))
        failed=0
        log "  门禁修复后全部通过"
      else
        local still=0
        for r in "${fail_rs[@]}"; do
          [[ -f "$STATE_DIR/fail_r${r}" ]] && ((still++)) || true
        done
        failed=$still
        ok=$((ok + ${#fail_rs[@]} - still))
        log "  门禁修复后仍有 $still 个失败（见 $LOG_DIR/gate_fix_batch.log；可手动 fix-failed-gates.py --only …）"
      fi
    fi
  fi

  log "========== 批量结束 =========="
  log "  成功: $ok  跳过: $skipped  失败: $failed"
  log "  汇总: $SUMMARY"
  log "  说明: done_r* = 提交①+提交②（+gate fix）；阶段 4 按**各文件** // forbidden: 硬检；门禁 0 违规可用 recheck/fix-failed-gates 确认"
  [[ "$failed" -gt 0 ]] && exit 1
  exit 0
}

main "$@"
