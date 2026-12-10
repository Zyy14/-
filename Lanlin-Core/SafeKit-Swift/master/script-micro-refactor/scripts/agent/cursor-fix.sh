#!/usr/bin/env bash
set -euo pipefail

# script-micro-refactor transform 之后：根据 xcodebuild 失败修 -p iOS 工程（Core 源文件）。
# 不修改 packages/KoAst；不手改 KoR* 生成物（KoR-only 错误应走 koast-fix.sh）。
#
# 用法:
#   ./cursor-fix.sh --log build.log --seed 42 --project-root /path/to/ios
#   python3 run.py cursor-fix --log build.log -p /path/to/ios

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=_agent-common.sh
source "$SCRIPT_DIR/_agent-common.sh"

SEED=""
ROUND=""
LOG_FILE=""
PROJECT_ROOT_ARG=""
DRY_RUN=0
QUIET_SUMMARY=0
AGENT_MODEL="${KO_AST_CURSOR_MODEL:-auto}"

usage() {
  cat <<'EOF'
usage: cursor-fix.sh [options]

transform 后 xcodebuild 失败时，修 -p iOS 工程（Runner/src/Core 等源文件）。

options:
  --log FILE         xcodebuild 日志（必填，除非 stdin）
  --seed N           transform seed（写入 prompt）
  --project-root P   -p 工程根（含 Runner/）；默认同 KO_AST_PROJECT_ROOT
  --round N          修复轮次
  --no-summary       不打印 diff 摘要
  --dry-run          只打印 prompt
  -h, --help

与 koast-fix.sh 区别：
  cursor-fix → 修 -p iOS Core（标准化、闭包 self、KoAst 友好形态等）
  koast-fix  → 修 packages/KoAst（KoR* sync / 工具链根因）
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --log) LOG_FILE="${2:?}"; shift 2 ;;
    --seed) SEED="${2:?}"; shift 2 ;;
    --project-root) PROJECT_ROOT_ARG="${2:?}"; shift 2 ;;
    --round) ROUND="${2:?}"; shift 2 ;;
    --no-summary) QUIET_SUMMARY=1; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

micro_paths_init "${PROJECT_ROOT_ARG:-}"

PROMPT_DIR="$VAR_DIR/cursor-fix"
mkdir -p "$PROMPT_DIR"

read_log_text() {
  if [[ -n "$LOG_FILE" ]]; then
    [[ -f "$LOG_FILE" ]] || { echo "log not found: $LOG_FILE" >&2; exit 1; }
    cat "$LOG_FILE"
  else
    cat
  fi
}

errors_only_in_kor() {
  local raw="$1"
  local err kor
  err="$(grep -E 'error:' "$raw" 2>/dev/null | grep -c 'Runner/src/Core/' || true)"
  kor="$(grep -E 'error:.*KoR' "$raw" 2>/dev/null | wc -l | tr -d ' ')"
  [[ "$err" -gt 0 && "$kor" -eq "$err" ]]
}

build_prompt() {
  local prompt_file="$1"
  local raw_log="$2"
  local stamp seed_note errors
  stamp="$(date '+%Y-%m-%d %H:%M:%S')"
  seed_note=""
  [[ -n "$SEED" ]] && seed_note="（seed=${SEED}）"
  errors="$(agent_collect_errors "$raw_log")"

  {
    echo "（${stamp}）"
    cat <<BODY
iOS 工程编译修复（transform 后 xcodebuild 失败）

## 背景
- 已对 "$RUNNER_CORE" 跑完 script-micro-refactor transform${seed_note}。
- xcodebuild（Runner.xcworkspace / Runner）编译失败。
- 请修 **-p 工程源文件**，使下一轮 transform 产物可编译。

## 约束（硬性）
1. **只改** "$PROJECT_ROOT" 下 Runner/src/Core、Runner/AppDelegate（及报错涉及的 Core 源文件）。
2. **禁止**改 packages/KoAst / script-micro-refactor 工具链。
3. **禁止**手改 KoR*.swift 生成物；若错误 **仅** 在 KoR* 且为 missing argument / 实参 sync，应停止并改用 koast-fix.sh 修工具链。
4. 优先 KoAst 友好形态：无字符串插值、无元组返回、闭包内 `self.`、SDK 锚点等（见 ai-refactor skill）。
5. 逻辑等价，只修编译 error。
6. 不要 git commit；不要在本任务内跑 xcodebuild（外层 run.py 会重试）。

## 失败日志
${errors}
BODY
  } >"$prompt_file"
}

print_ios_summary() {
  [[ "$QUIET_SUMMARY" -eq 1 ]] && return 0
  echo ""
  echo "── cursor-fix 改动摘要（-p）──"
  local paths=("$RUNNER_SRC")
  local i n
  n=${#APP_ENTRY_FILES[@]}
  if ((n > 0)); then
    for ((i = 0; i < n; i++)); do
      paths+=("${APP_ENTRY_FILES[i]}")
    done
  elif [[ -n "${APP_DELEGATE:-}" ]]; then
    paths+=("$APP_DELEGATE")
  fi
  if git -C "$REPO_ROOT" diff --quiet -- "${paths[@]}" 2>/dev/null \
    && [[ -z "$(git -C "$REPO_ROOT" status --porcelain -- "${paths[@]}" 2>/dev/null)" ]]; then
    echo "  (Runner 无改动)"
    return 1
  fi
  git -C "$REPO_ROOT" diff --stat -- "${paths[@]}" | sed 's/^/    /'
  return 0
}

main() {
  local raw_log prompt_file agent_log agent_status
  raw_log="$(mktemp)"
  prompt_file="$PROMPT_DIR/last-prompt.txt"
  agent_log="$PROMPT_DIR/last-agent.log"

  read_log_text >"$raw_log"

  if errors_only_in_kor "$raw_log"; then
    echo "error: 错误仅在 KoR* — 请用 koast-fix.sh 修 KoAst 工具链，不要用 cursor-fix 改 ios" >&2
    rm -f "$raw_log"
    exit 4
  fi

  build_prompt "$prompt_file" "$raw_log"
  echo "cursor-fix prompt: $prompt_file"
  echo "  workspace: $REPO_ROOT"
  echo "  project:   $PROJECT_ROOT"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    echo "--- dry-run prompt ---"
    cat "$prompt_file"
    rm -f "$raw_log"
    exit 0
  fi

  agent_ensure_logged_in
  rm -f "$raw_log"

  echo ""
  echo "=== Cursor Agent: cursor-fix ios (round=${ROUND:-?} seed=${SEED:-?}) ==="
  agent_run "$REPO_ROOT" "$prompt_file" "$agent_log" "$AGENT_MODEL"
  agent_status=$?

  if [[ "$agent_status" -ne 0 ]]; then
    echo "agent exit=$agent_status (log: $agent_log)" >&2
    exit "$agent_status"
  fi

  if ! print_ios_summary; then
    echo "error: cursor-fix 完成但 Runner 无改动" >&2
    exit 2
  fi

  echo ""
  echo "=== cursor-fix done ==="
}

main "$@"
