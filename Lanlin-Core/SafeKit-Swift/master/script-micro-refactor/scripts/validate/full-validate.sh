#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# 整体验证：split → params → regroup(restructure) → func-wrapper，每步后 xcodebuild；失败即停。
# usage: ko-ast-full-validate.sh [START_SEED] [END_SEED] [--keep]

START="${1:-0}"
END="${2:-10}"
KEEP=0
if [[ "${3:-}" == "--keep" ]] || [[ "${1:-}" == "--keep" ]]; then
  KEEP=1
fi
if [[ "$START" == "--keep" ]]; then START=0; fi
if [[ "$END" == "--keep" ]]; then END=10; fi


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
  grep 'error:' "$log" | head -15
  echo "log: $log"
  return 1
}

run_transform() {
  local name="$1"
  shift
  echo ""
  echo "=== transform: $name seed=$SEED ==="
  ko_ast_run "$KO_AST" "$@"
}

run_pipeline() {
  local SEED="$1"
  echo ""
  echo "########################################"
  echo "# full pipeline seed=$SEED"
  echo "########################################"
  restore_runner

  run_transform split transform split --seed "$SEED"
  build_runner || return 1

  run_transform params transform params --seed "$SEED" --phase wrap
  run_transform params transform params --seed "$SEED" --phase rename
  run_transform params transform params --seed "$SEED" --phase augment
  run_transform params transform params --seed "$SEED" --phase shuffle
  build_runner || return 1

  run_transform regroup-restructure transform regroup --seed "$SEED" --phase restructure
  build_runner || return 1

  run_transform func-wrapper transform func-wrapper --seed "$SEED"
  build_runner || return 1

  echo "=== full pipeline OK seed=$SEED ==="
  return 0
}

echo "=== full validate seeds ${START}..${END} (split→params→regroup→func-wrapper) ==="

for SEED in $(seq "$START" "$END"); do
  if ! run_pipeline "$SEED"; then
    echo ""
    echo "STOP: seed=$SEED failed — fix and rerun: $0 $SEED $END"
    exit 1
  fi
  if [[ "$KEEP" -eq 0 ]]; then
    restore_runner
  fi
done

echo ""
echo "=== full validate OK seeds ${START}..${END} ==="
