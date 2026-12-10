#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# 单 seed：恢复 Runner → 跑 split/params/regroup → xcodebuild 验证（不提交）

SEED="${1:?usage: $0 SEED}"

restore_runner() {
  micro_restore_runner
}

run_pipeline() {
  python3 "$MICRO_ROOT/scripts/transform-all.py" --seed "$SEED"
}

build_runner() {
  local arch_args=()
  if [[ "${SEED_VALIDATE_ARM64_ONLY:-1}" != "0" ]]; then
    arch_args=( ARCHS=arm64 ONLY_ACTIVE_ARCH=YES )
  fi
  local dd_args=()
  local derived="${SEED_VALIDATE_DERIVED_DATA:-$VAR_DIR/DerivedData-campaign}"
  if [[ "${SEED_VALIDATE_USE_DERIVED_DATA:-1}" != "0" ]]; then
    mkdir -p "$derived"
    dd_args=( -derivedDataPath "$derived" )
  fi
  xcodebuild \
    -workspace "$RUNNER_WORKSPACE" \
    -scheme Runner \
    -destination 'generic/platform=iOS Simulator' \
    -quiet \
    CODE_SIGNING_ALLOWED=NO \
    COMPILER_INDEX_STORE_ENABLE=NO \
    SWIFT_EMIT_LOC_STRINGS=NO \
    "${dd_args[@]}" \
    "${arch_args[@]}" \
    build 2>&1
}

t_restore=0
if [[ "${SEED_VALIDATE_SKIP_RESTORE:-0}" != "1" ]]; then
  echo "=== seed=$SEED restore ==="
  t0=$(date +%s)
  restore_runner
  t_restore=$(($(date +%s) - t0))
fi

echo "=== seed=$SEED pipeline ==="
t0=$(date +%s)
if ! run_pipeline; then
  echo "FAIL pipeline seed=$SEED"
  exit 2
fi
t_pipeline=$(($(date +%s) - t0))

echo "=== seed=$SEED build ==="
t0=$(date +%s)
if ! build_runner; then
  echo "FAIL build seed=$SEED"
  exit 3
fi
t_build=$(($(date +%s) - t0))

echo "OK seed=$SEED (restore=${t_restore:-0}s pipeline=${t_pipeline}s build=${t_build}s)"
if [[ "${SEED_VALIDATE_SKIP_FINAL_RESTORE:-1}" == "0" ]]; then
  restore_runner
fi
exit 0
