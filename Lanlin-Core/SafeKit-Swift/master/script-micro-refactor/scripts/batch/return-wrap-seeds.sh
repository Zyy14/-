#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# return-wrap：对多个 seed 逐个 restore Core+AppDelegate → return-wrap → xcodebuild

SEED_MIN="${1:-0}"
SEED_MAX="${2:-49}"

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
    return 0
  fi
  echo "--- build errors (first 20) ---"
  grep 'error:' "$log" | head -20
  rm -f "$log"
  return 1
}

failed=()
passed=()

for seed in $(seq "$SEED_MIN" "$SEED_MAX"); do
  echo ""
  echo "########## seed=$seed ##########"
  restore_runner
  echo "=== return-wrap seed=$seed ==="
  if ! ko_ast_run "$KO_AST" transform return-wrap --seed "$seed"; then
    echo "FAIL transform seed=$seed"
    failed+=("$seed:transform")
    continue
  fi
  echo "=== build seed=$seed ==="
  if build_runner; then
    echo "OK seed=$seed"
    passed+=("$seed")
  else
    echo "FAIL build seed=$seed"
    failed+=("$seed:build")
  fi
done

restore_runner

echo ""
echo "========== summary =========="
echo "passed (${#passed[@]}): ${passed[*]:-none}"
echo "failed (${#failed[@]}): ${failed[*]:-none}"

if ((${#failed[@]} > 0)); then
  exit 1
fi
exit 0
