#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# 分步验证 KoAst（同一 seed，每次 restore 后只跑一步）。
# 当前调试顺序建议：params-wrap-only → params-rename → params-augment → params-shuffle
# split / regroup 与 params 分开，不要混跑。

KEEP=0
POSITIONAL=()
for arg in "$@"; do
  case "$arg" in
    --keep) KEEP=1 ;;
    *) POSITIONAL+=("$arg") ;;
  esac
done

STEP="${POSITIONAL[0]:?usage: $0 STEP [SEED] [--keep]
  STEP: baseline | split | params-wrap-only | params-rename | params-augment | params-shuffle | params | regroup-restructure | func-wrapper | all
  SEED: 默认 0
  --keep: 验证通过后保留 transform 产物，不 restore 源码}"

SEED="${POSITIONAL[1]:-0}"

restore_runner() {
  micro_restore_runner
}

build_runner() {
  local log
  log="$(mktemp)"
  if xcodebuild \
    -workspace "$RUNNER_WORKSPACE" \
    -scheme Runner \
    -destination 'generic/platform=iOS Simulator' \
    -quiet \
    CODE_SIGNING_ALLOWED=NO \
    build >"$log" 2>&1; then
    rm -f "$log"
    echo "BUILD OK"
    return 0
  fi
  local n
  n="$(grep -c 'error:' "$log" 2>/dev/null || echo 0)"
  echo "BUILD FAIL (${n} errors)"
  grep 'error:' "$log" | head -10
  rm -f "$log"
  return 1
}

run_transform() {
  local name="$1"
  shift
  echo "=== transform: $name seed=$SEED ==="
  ko_ast_run "$KO_AST" "$@"
}

restore_runner
echo "=== step=$STEP seed=$SEED restore ==="

case "$STEP" in
  baseline)
    build_runner
    ;;
  split)
    run_transform split transform split --seed "$SEED"
    build_runner
    ;;
  params-wrap-only)
    run_transform params-wrap-only transform params --seed "$SEED" --phase wrap
    build_runner
    ;;
  params-wrap)
    echo "=== params-wrap 已弃用 split 前置；等同 params-wrap-only ===" >&2
    run_transform params-wrap-only transform params --seed "$SEED" --phase wrap
    build_runner
    ;;
  params-rename)
    run_transform params-rename transform params --seed "$SEED" --phase rename
    build_runner
    ;;
  params-augment)
    run_transform params-augment transform params --seed "$SEED" --phase augment
    build_runner
    ;;
  params-shuffle)
    run_transform params-shuffle transform params --seed "$SEED" --phase shuffle
    build_runner
    ;;
  params)
    run_transform params-full transform params --seed "$SEED" --phase wrap
    run_transform params-full transform params --seed "$SEED" --phase rename
    run_transform params-full transform params --seed "$SEED" --phase augment
    run_transform params-full transform params --seed "$SEED" --phase shuffle
    build_runner
    ;;
  regroup-restructure|regroup)
    run_transform regroup-restructure transform regroup --seed "$SEED" --phase restructure
    build_runner
    ;;
  func-wrapper|funcWrapper|regroup-new|regroup-wrap)
    run_transform regroup-restructure transform regroup --seed "$SEED" --phase restructure
    run_transform func-wrapper transform func-wrapper --seed "$SEED"
    build_runner
    ;;
  all)
    run_transform all python3 "$MICRO_ROOT/scripts/transform-all.py" --seed "$SEED"
    build_runner
    ;;
  *)
    echo "unknown STEP: $STEP" >&2
    exit 1
    ;;
esac

if [[ "$KEEP" -eq 1 ]]; then
  echo "=== kept transform output (--keep); reset: git restore "$PROJECT_ROOT"/Runner/src "$PROJECT_ROOT"/Runner/AppDelegate.swift "$PROJECT_ROOT"/Runner.xcodeproj/project.pbxproj ==="
else
  restore_runner
fi
