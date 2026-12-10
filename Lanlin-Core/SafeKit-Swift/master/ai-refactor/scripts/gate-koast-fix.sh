#!/usr/bin/env bash
set -euo pipefail

# ai-refactor 重组门禁专用：KoR* / 工具链根因 → 修 -m packages/KoAst。
# 脚本在 ai-refactor；改动与 swift test 在 --micro-root 下执行。
# 不依赖 KO_AST_PROJECT_ROOT 等环境变量，路径全部由参数传入。
#
# 用法:
#   ai-refactor/scripts/gate-koast-fix.sh \
#     --project-root /path/to/ios \
#     --micro-root /path/to/script-micro-refactor \
#     --log /path/to/xcodebuild.log \
#     --seed 2026-06-22-16-17 \
#     --transform regroup --round 1

PROJECT_ROOT=""
MICRO_ROOT=""
LOG_FILE=""
SEED=""
ROUND=""
TRANSFORM="regroup"
SKILL_DIR=""
DRY_RUN=0
RUN_TESTS=0
AGENT_MODEL="${KO_AST_CURSOR_MODEL:-auto}"

usage() {
  cat <<'EOF'
usage: gate-koast-fix.sh [options]

ai-refactor 门禁失败时修 KoAst 工具链（仅 packages/KoAst）。

options:
  --project-root PATH  -p iOS 工程根（含 Runner/），必填
  --micro-root PATH    -m script-micro-refactor 根，必填
  --log FILE           xcodebuild 日志，必填
  --seed TEXT          transform seed，必填
  --transform NAME     regroup | params | call-chain | void-merge | return-wrap | control-flow
  --round N            修复轮次
  --skill-dir PATH     ai-refactor/skill（micro-refactor-fix.md）
  --no-tests           不修后跑 swift test
  --dry-run            只打印 prompt
  -h, --help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project-root) PROJECT_ROOT="$(cd "${2:?}" && pwd)"; shift 2 ;;
    --micro-root) MICRO_ROOT="$(cd "${2:?}" && pwd)"; shift 2 ;;
    --log) LOG_FILE="${2:?}"; shift 2 ;;
    --seed) SEED="${2:?}"; shift 2 ;;
    --transform) TRANSFORM="${2:?}"; shift 2 ;;
    --round) ROUND="${2:?}"; shift 2 ;;
    --skill-dir) SKILL_DIR="$(cd "${2:?}" && pwd)"; shift 2 ;;
    --no-tests) RUN_TESTS=0; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

missing=0
for flag in project-root micro-root log seed; do
  case "$flag" in
    project-root) [[ -n "$PROJECT_ROOT" ]] || missing=1 ;;
    micro-root) [[ -n "$MICRO_ROOT" ]] || missing=1 ;;
    log) [[ -n "$LOG_FILE" ]] || missing=1 ;;
    seed) [[ -n "$SEED" ]] || missing=1 ;;
  esac
done
if [[ "${missing:-0}" -eq 1 ]]; then
  echo "error: 需要 --project-root --micro-root --log --seed" >&2
  usage
  exit 2
fi
[[ -f "$LOG_FILE" ]] || { echo "log not found: $LOG_FILE" >&2; exit 1; }

KO_AST="$MICRO_ROOT/packages/KoAst"
RUNNER_CORE="$PROJECT_ROOT/Runner/src/Core"
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AI_REFACTOR_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
PROMPT_DIR="$AI_REFACTOR_ROOT/logs/gate-koast-fix"
mkdir -p "$PROMPT_DIR"

require_agent() {
  command -v agent >/dev/null 2>&1 || {
    echo "error: 未找到 agent CLI，请先安装并 agent login" >&2
    exit 127
  }
}

ensure_agent_logged_in() {
  require_agent
  if agent whoami >/dev/null 2>&1; then
    echo "Cursor Agent: 已登录"
    return 0
  fi
  echo "请先 agent login" >&2
  exit 1
}

collect_errors() {
  local raw="$1"
  {
    echo "=== compiler errors (max 40) ==="
    grep -E 'error:|fatal error:' "$raw" 2>/dev/null | sort -u | head -40 || true
  }
}

transform_test_filter() {
  case "$TRANSFORM" in
    call-chain) echo 'CallChain' ;;
    void-merge) echo 'VoidMerge' ;;
    return-wrap) echo 'ReturnWrap' ;;
    control-flow) echo 'ControlFlow' ;;
    params) echo 'WrapCallSyncTests|RegroupRoutingCallArgumentSyncTests' ;;
    regroup) echo 'RegroupProtocolHolderTests|RegroupRoutingCallArgumentSyncTests|RegroupMethodExtractorTests' ;;
    *) echo 'KoAstTests' ;;
  esac
}

build_prompt() {
  local out="$1"
  local errors skill_note
  errors="$(collect_errors "$LOG_FILE")"
  skill_note=""
  if [[ -n "$SKILL_DIR" && -f "$SKILL_DIR/micro-refactor-fix.md" ]]; then
    skill_note="必读: $SKILL_DIR/micro-refactor-fix.md"
  fi

  cat >"$out" <<PROMPT
ai-refactor 重组门禁 — 修 KoAst 工具链（${TRANSFORM}，seed=${SEED}，round=${ROUND:-?}）

## 背景
- transform-all 已对 **${RUNNER_CORE}** 跑完（seed=${SEED}）。
- xcodebuild 失败；错误若在 KoR*（missing argument / 实参 sync），根因在 KoAst。

## 路径（勿混淆）
- **只改** KoAst: ${KO_AST}
- **禁止改** iOS 工程: ${PROJECT_ROOT}（含 Runner/src、KoR*.swift）
- agent workspace: ${MICRO_ROOT}

${skill_note}

## 约束（硬性）
1. **只修改** ${KO_AST} 下的 Swift 源码与 Tests。
2. **禁止**修改 ${PROJECT_ROOT} 及任何其他路径。
3. **禁止**在 ${MICRO_ROOT} 或其上级目录创建 \`Runner/\`、复制 KoR*.swift、运行 \`transform\` / \`xcodebuild\`（验证由外层 run.py 负责）。
4. **禁止**在 workspace 根目录新增除 packages/KoAst 以外的文件/目录。
5. 用 **单元测试** 复现日志中的错误形态（内联 Swift 片段，勿引用真实 KoR 文件路径）。
6. **不要**在本任务内运行 \`swift test\`、\`transform\`、\`xcodebuild\`（外层 run.py 会用同一 seed 自动重试验证）。
7. 不要 git commit。

## 失败日志
${errors}
PROMPT
}

reject_workspace_pollution() {
  local git_root runner_path outside ko_ast_rel f

  git_root="$(git -C "$MICRO_ROOT" rev-parse --show-toplevel 2>/dev/null || echo "$MICRO_ROOT")"
  ko_ast_rel="$(git -C "$KO_AST" rev-parse --show-prefix 2>/dev/null | sed 's|/$||')"
  if [[ -z "$ko_ast_rel" ]]; then
    ko_ast_rel="packages/KoAst"
  fi

  for runner_path in \
    "$MICRO_ROOT/Runner" \
    "$(dirname "$MICRO_ROOT")/Runner" \
    "$git_root/Runner"
  do
    if [[ -d "$runner_path" ]]; then
      rm -rf "$runner_path"
      echo "warn: agent 曾创建 Runner/，已删除: ${runner_path}" >&2
    fi
  done

  outside=""
  while IFS= read -r f; do
    [[ -z "$f" ]] && continue
    case "$f" in
      "${ko_ast_rel}"/*|"${ko_ast_rel}") continue ;;
      *) outside+="${f}"$'\n' ;;
    esac
  done < <(git -C "$MICRO_ROOT" status --porcelain -- . 2>/dev/null | awk '{print $2}')

  if [[ -n "${outside//$'\n'/}" ]]; then
    echo "error: agent 改动了 packages/KoAst 以外路径（-m 根下）：" >&2
    printf '%s' "$outside" >&2
    return 1
  fi
  return 0
}

koast_has_changes() {
  [[ -n "$(git -C "$MICRO_ROOT" status --porcelain -- packages/KoAst 2>/dev/null)" ]]
}

koast_change_summary() {
  git -C "$MICRO_ROOT" status --porcelain -- packages/KoAst 2>/dev/null \
    | awk '{print $2}' | sed 's|^packages/KoAst/||' | sort -u
}

# agent 可能长时间无 stdout；后台轮询 KoAst git 状态与日志大小，避免“假死”
watch_koast_progress() {
  local agent_log="$1" pipe_pid="$2"
  local interval="${GATE_KOAST_HEARTBEAT_SEC:-20}"
  local start_ts last_sig="" elapsed changes n_files log_bytes

  start_ts="$(date +%s)"
  echo "  [+0s] agent 已启动 (model=${AGENT_MODEL})，每 ${interval}s 汇报 KoAst 改动"
  echo "  agent 日志: ${agent_log}"

  while kill -0 "$pipe_pid" 2>/dev/null; do
    sleep "$interval"
    elapsed=$(( $(date +%s) - start_ts ))
    changes="$(git -C "$MICRO_ROOT" status --porcelain -- packages/KoAst 2>/dev/null || true)"
    n_files="$(printf '%s\n' "$changes" | sed '/^$/d' | wc -l | tr -d ' ')"
    log_bytes=0
    [[ -f "$agent_log" ]] && log_bytes="$(wc -c <"$agent_log" | tr -d ' ')"

    if [[ -z "$changes" ]]; then
      echo "  [+${elapsed}s] agent 运行中 · KoAst 尚无改动 · 日志 ${log_bytes}B"
    else
      echo "  [+${elapsed}s] agent 运行中 · KoAst 已改 ${n_files} 个文件 · 日志 ${log_bytes}B"
      if [[ "$changes" != "$last_sig" ]]; then
        koast_change_summary | sed 's/^/      · /'
      fi
    fi

    if [[ "$log_bytes" -gt 0 ]]; then
      local tail_line
      tail_line="$(tail -1 "$agent_log" 2>/dev/null | tr -d '\r' | head -c 120)"
      if [[ -n "$tail_line" ]]; then
        echo "      agent> ${tail_line}"
      fi
    fi
    last_sig="$changes"
  done
}

run_agent_with_progress() {
  local agent_log="$1" prompt_text="$2"
  local pipe_pid watch_pid agent_status

  set -o pipefail
  if command -v stdbuf >/dev/null 2>&1; then
    stdbuf -oL -eL agent --print --trust --force \
      --workspace "$MICRO_ROOT" \
      --model "$AGENT_MODEL" \
      "$prompt_text" 2>&1 | tee "$agent_log" &
  else
    agent --print --trust --force \
      --workspace "$MICRO_ROOT" \
      --model "$AGENT_MODEL" \
      "$prompt_text" 2>&1 | tee "$agent_log" &
  fi
  pipe_pid=$!

  watch_koast_progress "$agent_log" "$pipe_pid" &
  watch_pid=$!

  wait "$pipe_pid"
  agent_status=$?
  kill "$watch_pid" 2>/dev/null || true
  wait "$watch_pid" 2>/dev/null || true
  return "$agent_status"
}

main() {
  local prompt_file="$PROMPT_DIR/last-prompt-${SEED}-r${ROUND:-0}.txt"
  local agent_log="$PROMPT_DIR/last-agent-${SEED}-r${ROUND:-0}.log"

  build_prompt "$prompt_file"
  echo "gate-koast-fix prompt: $prompt_file"
  echo "  micro-root:   $MICRO_ROOT"
  echo "  project-root: $PROJECT_ROOT"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    cat "$prompt_file"
    exit 0
  fi

  ensure_agent_logged_in

  local prompt_text
  prompt_text="$(<"$prompt_file")"
  echo ""
  echo "=== gate-koast-fix agent (${TRANSFORM} seed=${SEED}) ==="
  echo "  （验证由 run.py 同 seed 重跑 transform+xcodebuild，此处不跑 swift test）"

  set +e
  run_agent_with_progress "$agent_log" "$prompt_text"
  local agent_status=$?
  set -e

  echo ""
  if koast_has_changes; then
    echo "=== agent 结束 · KoAst 改动 ==="
    git -C "$MICRO_ROOT" diff --stat -- packages/KoAst | sed 's/^/    /'
  else
    echo "=== agent 结束 · KoAst 无改动 ==="
  fi
  local log_bytes=0
  [[ -f "$agent_log" ]] && log_bytes="$(wc -c <"$agent_log" | tr -d ' ')"
  echo "  agent 日志: ${agent_log} (${log_bytes}B)"

  if [[ "$agent_status" -ne 0 ]]; then
    echo "agent exit=$agent_status (log: $agent_log)" >&2
    exit "$agent_status"
  fi

  if ! reject_workspace_pollution; then
    exit 5
  fi

  if ! koast_has_changes; then
    echo "error: agent 完成但 ${KO_AST} 无改动" >&2
    exit 2
  fi

  if [[ "$RUN_TESTS" -eq 1 ]]; then
    local filter
    filter="$(transform_test_filter)"
    echo ""
    echo "=== swift test (filter: ${filter}) ==="
    (cd "$KO_AST" && swift test --filter "$filter")
    echo "=== swift test OK ==="
  fi

  echo "=== gate-koast-fix done ==="
}

main "$@"
