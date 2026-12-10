#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# func-wrapper 串行验证：每个 seed 前 restore → regroup restructure → func-wrapper → build

START="${1:-1}"
END="${2:-10}"

echo "=== func-wrapper validate seeds ${START}..${END} (restore → restructure → func-wrapper each) ==="

for SEED in $(seq "$START" "$END"); do
  echo ""
  echo ">>> seed=$SEED"
  if ! bash "$MICRO_ROOT/scripts/validate/step-validate.sh" func-wrapper "$SEED"; then
    echo ""
    echo "STOP: func-wrapper seed=$SEED failed — fix and rerun: $0 $SEED $END"
    exit 1
  fi
done

echo ""
echo "=== func-wrapper validate OK seeds ${START}..${END} ==="
