#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# control-flow：多 seed restore → transform → xcodebuild；打印每 seed applied 统计

SEED_MIN="${1:-1}"
SEED_MAX="${2:-30}"

restore_core() {
  micro_restore_core_only
}

build_runner() {
  local log seed="$1"
  log="$(mktemp)"
  if xcodebuild \
    -workspace "$RUNNER_WORKSPACE" \
    -scheme Runner \
    -destination 'generic/platform=iOS Simulator' \
    -quiet \
    CODE_SIGNING_ALLOWED=NO \
    build >"$log" 2>&1; then
    rm -f "$log"
    return 0
  fi
  echo "BUILD FAIL seed=$seed"
  grep 'error:' "$log" | head -20
  rm -f "$log"
  return 1
}

run_cf() {
  local seed="$1"
  local log applied eligible target
  log="$(mktemp)"
  if ! ko_ast_run "$KO_AST" transform control-flow --seed "$seed" "$CORE" >"$log" 2>&1; then
    echo "TRANSFORM FAIL seed=$seed" >&2
    tail -30 "$log" >&2
    rm -f "$log"
    return 1
  fi
  applied="$(grep '^applied_sites=' "$log" | cut -d= -f2)"
  eligible="$(grep '^eligible_sites=' "$log" | cut -d= -f2)"
  target="$(grep '^target_sites=' "$log" | sed 's/target_sites=//')"
  echo "transform seed=$seed eligible=$eligible target=$target applied=$applied" >&2
  rm -f "$log"
  printf '%s' "$applied"
}

declare -a RESULTS=()
RESULTS_FILE="${RESULTS_FILE:-/tmp/cf-seeds-results.txt}"
: >"$RESULTS_FILE"

for seed in $(seq "$SEED_MIN" "$SEED_MAX"); do
  echo ""
  echo "########## seed=$seed ##########"
  restore_core
  applied="$(run_cf "$seed")" || exit 2
  if ! build_runner "$seed"; then
    echo "STOPPED_AT_SEED=$seed"
    exit 1
  fi
  RESULTS+=("$seed:$applied")
  echo "$seed $applied" >>"$RESULTS_FILE"
done

restore_core

echo ""
echo "========== per-seed applied_sites (seeds $SEED_MIN-$SEED_MAX) =========="
for row in "${RESULTS[@]}"; do
  echo "$row"
done
