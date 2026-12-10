#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# 一键：regroup(restructure) seed=88 → xcodebuild → 失败则 Cursor Agent 修 KoAst → 重试
#
#   ./ios/scripts/ko-ast-regroup-auto-fix.sh
#   ./ios/scripts/ko-ast-regroup-auto-fix.sh --seed 88 --max-rounds 3
#
# 首次需 Web 登录: agent login

SEED=88
MAX_ROUNDS=5
NO_FIX=0
export KO_AST_CURSOR_MODEL="${KO_AST_CURSOR_MODEL:-auto}"

usage() {
  cat <<'EOF'
usage: ko-ast-regroup-auto-fix.sh [options]

  restore → regroup --phase restructure → xcodebuild
  → 失败则 agent 修 packages/KoAst（打印精简 diff）→ 重试

options:
  --seed N         regroup seed（默认 88）
  --max-rounds N   最多修复轮次（默认 5）
  --no-fix         仅 regroup + build，不调用 agent
  -h, --help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --seed) SEED="${2:?}"; shift 2 ;;
    --max-rounds) MAX_ROUNDS="${2:?}"; shift 2 ;;
    --no-fix) NO_FIX=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown: $1" >&2; usage; exit 2 ;;
  esac
done

LOG_DIR="$SCRIPT_DIR/.ko-ast-regroup-auto-fix"
mkdir -p "$LOG_DIR"

restore_runner() {
  micro_restore_runner
}

print_build_errors() {
  local log="$1"
  local n
  n="$(grep -c 'error:' "$log" 2>/dev/null || echo 0)"
  echo "build errors ($n):"
  grep 'error:' "$log" 2>/dev/null | sort -u | head -8 | sed 's/^/  /' || true
  [[ "$n" -gt 8 ]] && echo "  ... (+$((n - 8)) more, see log)"
}

run_regroup() {
  echo ""
  echo "▶ regroup restructure seed=$SEED"
  ko_ast_run "$KO_AST" transform regroup --phase restructure --seed "$SEED"
}

build_runner() {
  local log="$1"
  echo ""
  echo "▶ xcodebuild"
  if xcodebuild \
    -workspace "$RUNNER_WORKSPACE" \
    -scheme Runner \
    -destination 'platform=iOS Simulator,name=iPhone 16' \
    CODE_SIGNING_ALLOWED=NO \
    build >"$log" 2>&1; then
    echo "  BUILD OK"
    return 0
  fi
  print_build_errors "$log"
  echo "  log: $log"
  return 1
}

print_koast_fix_summary() {
  echo ""
  echo "── agent fix (KoAst) ──"
  if git -C "$REPO_ROOT" diff --quiet -- "$KO_AST" 2>/dev/null; then
    echo "  (无文件改动)"
    return 0
  fi
  local files
  files="$(git -C "$REPO_ROOT" diff --name-only -- "$KO_AST" | wc -l | tr -d ' ')"
  echo "  ${files} file(s):"
  git -C "$REPO_ROOT" diff --name-only -- "$KO_AST" | sed 's|^packages/KoAst/|    |'
  git -C "$REPO_ROOT" diff --stat -- "$KO_AST" | tail -1 | sed 's/^/  /'
}

invoke_fix() {
  local log="$1" round="$2"
  # 外层循环用 xcodebuild 验证；fix 阶段跳过 swift test 以缩短每轮时间
  "$FIX_SH" --no-summary --no-tests --log "$log" --seed "$SEED" --round "$round"
  print_koast_fix_summary
}

echo "ko-ast-regroup-auto-fix  seed=$SEED  max_rounds=$MAX_ROUNDS"
if [[ "$NO_FIX" -eq 0 ]] && command -v agent >/dev/null 2>&1 && ! agent whoami >/dev/null 2>&1; then
  echo "提示: 未登录 Cursor，fix 时会 agent login（Web）"
fi

round=1
while [[ "$round" -le "$MAX_ROUNDS" ]]; do
  echo ""
  echo "════════════════════════════════════════"
  echo " round $round/$MAX_ROUNDS"
  echo "════════════════════════════════════════"

  restore_runner
  run_regroup

  log="$LOG_DIR/build-seed${SEED}-r${round}.log"
  if build_runner "$log"; then
    cp "$log" "$LOG_DIR/latest.log"
    echo ""
    echo "✓ done  seed=$SEED  rounds=$round"
    exit 0
  fi
  cp "$log" "$LOG_DIR/latest.log"

  if [[ "$NO_FIX" -eq 1 ]]; then
    echo "✗ build failed (--no-fix)"
    exit 1
  fi
  if [[ "$round" -ge "$MAX_ROUNDS" ]]; then
    echo "✗ build failed after $MAX_ROUNDS rounds"
    exit 1
  fi

  echo ""
  echo "▶ cursor agent fix"
  invoke_fix "$log" "$round"
  round=$((round + 1))
done

exit 1
