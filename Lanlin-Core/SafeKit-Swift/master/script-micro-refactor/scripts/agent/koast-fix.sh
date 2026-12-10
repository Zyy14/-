#!/usr/bin/env bash
set -euo pipefail

# transform / batch 验证失败后：用 Cursor Agent 修 packages/KoAst 工具链根因。
#
# 用法:
#   koast-fix.sh --log build.log --seed 42 [--round 1] [--project-root /path/to/ios]

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=_agent-common.sh
source "$SCRIPT_DIR/_agent-common.sh"
micro_paths_init "${KO_AST_PROJECT_ROOT:-}"

LOG_FILE=""
SEED=""
ROUND=""
PROJECT_ROOT_ARG=""
PROFILE=""
DRY_RUN=0
RUN_TESTS=1
AGENT_MODEL="${KO_AST_CURSOR_MODEL:-auto}"

usage() {
  cat <<'EOF'
usage: koast-fix.sh [options]

验证失败且根因在 KoAst 时，用 Cursor Agent 修 packages/KoAst。

options:
  --log FILE           验证日志（xcodebuild / pipeline 错误），必填
  --seed N             seed 或 batch 标签（写入 prompt）
  --project-root P     iOS 工程根（-p）
  --profile NAME       batch profile（default → 注入 batch 修复规范）
  --round N            修复轮次
  --no-tests           agent 完成后不跑 swift test
  --dry-run            只打印 prompt
  -h, --help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --log) LOG_FILE="${2:?}"; shift 2 ;;
    --seed) SEED="${2:?}"; shift 2 ;;
    --project-root) PROJECT_ROOT_ARG="${2:?}"; shift 2 ;;
    --profile) PROFILE="${2:?}"; shift 2 ;;
    --round) ROUND="${2:?}"; shift 2 ;;
    --no-tests) RUN_TESTS=0; shift ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

[[ -n "$LOG_FILE" ]] || { echo "error: --log 必填" >&2; exit 2; }
[[ -f "$LOG_FILE" ]] || { echo "error: log not found: $LOG_FILE" >&2; exit 1; }
[[ -n "$SEED" ]] || { echo "error: --seed 必填" >&2; exit 2; }

if [[ -n "$PROJECT_ROOT_ARG" ]]; then
  micro_paths_init "$PROJECT_ROOT_ARG"
fi

TOOLCHAIN_GIT_ROOT="$(git -C "$MICRO_ROOT" rev-parse --show-toplevel 2>/dev/null || echo "$MICRO_ROOT")"
PROMPT_DIR="$VAR_DIR/koast-fix"
mkdir -p "$PROMPT_DIR"

prompt_file="$PROMPT_DIR/seed-${SEED}-r${ROUND:-0}-prompt.txt"
agent_log="$PROMPT_DIR/seed-${SEED}-r${ROUND:-0}-agent.log"

resolve_fix_policy_file() {
  local p="${1:-}"
  case "$p" in
    default|swift13|1.3|13|v13)
      printf '%s\n' "$MICRO_ROOT/batch/fix-policy-batch.md"
      ;;
    *)
      printf '%s\n' ""
      ;;
  esac
}

build_prompt() {
  local errors policy_file policy_body skill_note
  errors="$(agent_collect_errors "$LOG_FILE")"
  policy_file="$(resolve_fix_policy_file "$PROFILE")"
  policy_body=""
  if [[ -n "$policy_file" && -f "$policy_file" ]]; then
    policy_body="$(<"$policy_file")"
  fi
  skill_note=""
  local skill_path="${KO_AST_SKILL_DIR:-$(dirname "$MICRO_ROOT")/ai-refactor/skill}/micro-refactor-fix.md"
  if [[ -f "$skill_path" ]]; then
    skill_note="延伸阅读: $skill_path"
  fi

  cat >"$prompt_file" <<PROMPT
KoAst 工具链修复（seed/tag=${SEED}，round=${ROUND:-1}${PROFILE:+, profile=${PROFILE}}）

## 背景
- batch / transform 验证失败；根因通常在 packages/KoAst（sync-calls / params / regroup 等）。
- 修完后外层会重建 ko-ast 并重跑同一批 seed。

## 路径
- **只改** KoAst: ${KO_AST}
- **禁止改** iOS 工程: ${PROJECT_ROOT}（含 Runner/src、KoR*.swift）
- agent workspace: ${TOOLCHAIN_GIT_ROOT}
${skill_note:+${skill_note}}

## 通用约束
1. **只修改** ${KO_AST} 下 Swift 源码与 Tests。
2. **禁止**修改 ${PROJECT_ROOT} 及 KoR*.swift。
3. **禁止**在本任务内跑 batch / xcodebuild / transform-all。
4. 修完后在 ${KO_AST} 跑 **swift test 全量**，确保通过。
5. **不要** git commit。
PROMPT

  if [[ -n "$policy_body" ]]; then
    cat >>"$prompt_file" <<PROMPT

## 版本修复规范（硬性，必读）
${policy_body}
PROMPT
  else
    cat >>"$prompt_file" <<'PROMPT'

## 约束
1. **最小改动**：只修根因，不顺手重构。
2. 修复后确认未误伤相邻 pass；除非不得已，禁止硬编码业务类型/方法名/seed 分支。
PROMPT
  fi

  cat >>"$prompt_file" <<PROMPT

## 失败日志
${errors}
PROMPT
}

koast_has_changes() {
  [[ -n "$(git -C "$TOOLCHAIN_GIT_ROOT" status --porcelain -- "$KO_AST" 2>/dev/null)" ]]
}

reject_workspace_pollution() {
  local outside="" line f rel
  while IFS= read -r line; do
    [[ -z "$line" ]] && continue
    f="$(awk '{print $2}' <<<"$line")"
    rel="$f"
    case "$rel" in
      packages/KoAst/*|script-micro-refactor/packages/KoAst/*) continue ;;
      *) outside+="${rel}"$'\n' ;;
    esac
  done < <(git -C "$TOOLCHAIN_GIT_ROOT" status --porcelain 2>/dev/null)

  if [[ -n "${outside//$'\n'/}" ]]; then
    echo "error: agent 改动了 KoAst 以外路径：" >&2
    printf '%s' "$outside" >&2
    return 1
  fi
  return 0
}

main() {
  build_prompt
  echo "koast-fix prompt: $prompt_file"
  echo "  toolchain git: $TOOLCHAIN_GIT_ROOT"
  echo "  ios project:   $PROJECT_ROOT"

  if [[ "$DRY_RUN" -eq 1 ]]; then
    cat "$prompt_file"
    exit 0
  fi

  agent_ensure_logged_in
  echo ""
  echo "=== Cursor Agent: koast-fix seed=${SEED} round=${ROUND:-1} ==="
  agent_run "$TOOLCHAIN_GIT_ROOT" "$prompt_file" "$agent_log" "$AGENT_MODEL"
  local agent_status=$?

  echo ""
  if koast_has_changes; then
    echo "=== KoAst 改动 ==="
    git -C "$TOOLCHAIN_GIT_ROOT" diff --stat -- "$KO_AST" 2>/dev/null | sed 's/^/  /' || true
  else
    echo "=== KoAst 无改动 ==="
  fi
  echo "  agent 日志: $agent_log"

  if [[ "$agent_status" -ne 0 ]]; then
    echo "error: agent exit=$agent_status" >&2
    exit "$agent_status"
  fi

  if ! reject_workspace_pollution; then
    exit 5
  fi

  if ! koast_has_changes; then
    echo "error: agent 完成但 KoAst 无改动" >&2
    exit 2
  fi

  if [[ "$RUN_TESTS" -eq 1 ]]; then
    echo ""
    echo "=== swift test (KoAst) ==="
    (cd "$KO_AST" && swift test 2>&1 | tail -30)
    echo "=== swift test done ==="
  fi

  echo "=== koast-fix done ==="
}

main "$@"
