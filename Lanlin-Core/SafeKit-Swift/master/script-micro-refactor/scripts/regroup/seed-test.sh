#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# regroup(restructure) 单 seed 测试：restore → regroup → xcodebuild → 失败则 cursor fix → 重试
#
# 典型用法（KoAst 修复已 stash，验证工具链能否单独扛住 seed）:
#   git stash push -m 'regroup fixes' -- packages/KoAst
#   ./ios/scripts/ko-ast-regroup-seed-test.sh --seed 88
#   git stash pop
#
# 仅手动触发一次 cursor 修复（已有 build.log）:
#   ./ios/scripts/ko-ast-regroup-seed-test.sh --fix-only --log /tmp/xcb.log --seed 88
#
# 之后会接到 ko-ast-transform-all.py；本脚本先独立调试 regroup + xcbuild + agent fix 闭环。
#
# 认证: Cursor Web 登录（无需 API Key）。首次请先: agent login

SEED="${KO_AST_REGROUP_SEED:-88}"
MAX_ROUNDS="${KO_AST_MAX_FIX_ROUNDS:-5}"
KEEP=0
NO_FIX=0
FIX_ONLY=0
FIX_LOG=""

usage() {
  cat <<'EOF'
usage: ko-ast-regroup-seed-test.sh [options]

options:
  --seed N           regroup seed（默认 88 或 KO_AST_REGROUP_SEED）
  --max-rounds N     最多 fix 循环次数（默认 5）
  --keep             成功后不 restore Core
  --no-fix           build 失败时不调用 cursor fix
  --fix-only         跳过 regroup/build，只跑一次 koast-fix.sh
  --log FILE         配合 --fix-only，指定 xcodebuild 日志
  -h, --help

流程（默认）:
  1. restore Runner/src + AppDelegate + pbxproj，删 KoR*.swift
  2. ko-ast transform regroup --phase restructure --seed N（release 二进制）
  3. xcodebuild
  4. 若失败 → koast-fix.sh → 回到 1，直到成功或达到 max-rounds
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --seed) SEED="${2:?}"; shift 2 ;;
    --max-rounds) MAX_ROUNDS="${2:?}"; shift 2 ;;
    --keep) KEEP=1; shift ;;
    --no-fix) NO_FIX=1; shift ;;
    --fix-only) FIX_ONLY=1; shift ;;
    --log) FIX_LOG="${2:?}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown option: $1" >&2; usage; exit 2 ;;
  esac
done

BUILD_LOG_DIR="$VAR_DIR/regroup-seed-test"
mkdir -p "$BUILD_LOG_DIR"

FIX_SH="$MICRO_ROOT/scripts/agent/koast-fix.sh"

restore_runner() {
  micro_restore_runner
}

run_regroup() {
  echo ""
  echo "=== regroup restructure seed=$SEED ==="
  KO_AST_FORCE_BUILD=1 ko_ast_run "$KO_AST" transform regroup --phase restructure --seed "$SEED"
}

build_runner() {
  local log="$1"
  echo ""
  echo "=== xcodebuild Runner ==="
  if xcodebuild \
    -workspace "$RUNNER_WORKSPACE" \
    -scheme Runner \
    -destination 'platform=iOS Simulator,name=iPhone 16' \
    CODE_SIGNING_ALLOWED=NO \
    build >"$log" 2>&1; then
    echo "BUILD OK"
    return 0
  fi
  local n
  n="$(grep -c 'error:' "$log" 2>/dev/null || echo 0)"
  echo "BUILD FAIL (${n} errors)"
  grep 'error:' "$log" | sort -u | head -20
  echo "full log: $log"
  return 1
}

invoke_koast_fix() {
  local log="$1"
  local round="$2"
  local args=(--log "$log" --seed "$SEED" --round "$round" --project-root "$PROJECT_ROOT")
  "$FIX_SH" "${args[@]}"
}

if [[ "$FIX_ONLY" -eq 1 ]]; then
  log="${FIX_LOG:-$BUILD_LOG_DIR/latest-build.log}"
  [[ -f "$log" ]] || { echo "log not found: $log (run build first or pass --log)" >&2; exit 1; }
  invoke_koast_fix "$log" 1
  exit 0
fi

echo "=== regroup seed test seed=$SEED max_rounds=$MAX_ROUNDS ==="
echo "  repo: $REPO_ROOT"
echo "  fix:  $FIX_SH"

if [[ "$NO_FIX" -eq 0 && "$FIX_ONLY" -eq 0 ]]; then
  if command -v agent >/dev/null 2>&1 && ! agent whoami >/dev/null 2>&1; then
    echo ""
    echo "提示: Cursor Agent 未登录（Web）。fix 阶段会自动 agent login，或现在执行: agent login"
  fi
fi

round=1
while [[ "$round" -le "$MAX_ROUNDS" ]]; do
  echo ""
  echo "########################################"
  echo "# round $round/$MAX_ROUNDS"
  echo "########################################"

  restore_runner
  run_regroup

  log="$BUILD_LOG_DIR/build-seed${SEED}-round${round}.log"
  if build_runner "$log"; then
    cp "$log" "$BUILD_LOG_DIR/latest-build.log"
    if [[ "$KEEP" -eq 0 ]]; then
      echo ""
      echo "BUILD OK — Core 保留当前 regroup 产物（未 restore）"
    else
      echo ""
      echo "BUILD OK — --keep：保留 regroup 产物"
    fi
    echo "=== regroup seed=$SEED OK after $round round(s) ==="
    exit 0
  fi

  cp "$log" "$BUILD_LOG_DIR/latest-build.log"

  if [[ "$NO_FIX" -eq 1 ]]; then
    echo ""
    echo "STOP: build failed (--no-fix). log=$log"
    exit 1
  fi

  if [[ "$round" -ge "$MAX_ROUNDS" ]]; then
    echo ""
    echo "STOP: build failed after $MAX_ROUNDS fix round(s). log=$log"
    exit 1
  fi

  echo ""
  echo "=== invoking koast-fix (round $round) ==="
  invoke_koast_fix "$log" "$round"

  round=$((round + 1))
done

exit 1
