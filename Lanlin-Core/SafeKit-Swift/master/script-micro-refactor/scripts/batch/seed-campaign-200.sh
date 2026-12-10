#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

SEED_FILE="${1:-$MICRO_ROOT/var/seeds-200-2026-06-23.txt}"
LOG="${2:-$MICRO_ROOT/var/campaign-200.log}"
VALIDATE="$MICRO_ROOT/scripts/validate/seed-validate.sh"
RESUME_FROM="${CAMPAIGN_RESUME_FROM:-}"

if [[ -z "${KO_AST_PROJECT_ROOT:-}" ]]; then
  echo "error: set KO_AST_PROJECT_ROOT to the target ios directory (contains Runner/)" >&2
  exit 1
fi
export SEED_VALIDATE_SKIP_FINAL_RESTORE="${SEED_VALIDATE_SKIP_FINAL_RESTORE:-1}"
export SEED_VALIDATE_USE_DERIVED_DATA="${SEED_VALIDATE_USE_DERIVED_DATA:-1}"
export SEED_VALIDATE_DERIVED_DATA="${SEED_VALIDATE_DERIVED_DATA:-$MICRO_ROOT/var/DerivedData-campaign}"

echo "=== warming ko-ast (once) ==="
export KO_AST_FORCE_BUILD=1
ko_ast_ensure_release "$KO_AST"
export KO_AST_FORCE_BUILD=0
echo "=== ko-ast ready; project=$KO_AST_PROJECT_ROOT derived=$SEED_VALIDATE_DERIVED_DATA ==="

if [[ "${CAMPAIGN_APPEND_LOG:-0}" != "1" ]]; then
  : >"$LOG"
else
  echo "" >>"$LOG"
  echo "=== campaign resumed $(date -u +%Y-%m-%dT%H:%M:%SZ) ===" >>"$LOG"
fi
ok=0
fail=0
skipping=0
while IFS= read -r SEED || [[ -n "${SEED:-}" ]]; do
  [[ -z "$SEED" ]] && continue
  if [[ -n "$RESUME_FROM" ]]; then
    if [[ "$skipping" -eq 0 && "$SEED" != "$RESUME_FROM" ]]; then
      echo "skip seed=$SEED (resume from $RESUME_FROM)" | tee -a "$LOG"
      continue
    fi
    skipping=1
  fi
  echo "======== seed=$SEED ========" | tee -a "$LOG"
  t0=$(date +%s)
  set +e
  bash "$VALIDATE" "$SEED" >>"$LOG" 2>&1
  code=$?
  set -e
  dt=$(( $(date +%s) - t0 ))
  if [[ "$code" -eq 0 ]]; then
    ok=$((ok + 1))
    echo ">>> OK seed=$SEED (${dt}s) ok=$ok fail=$fail" | tee -a "$LOG"
  else
    fail=$((fail + 1))
    echo ">>> FAIL seed=$SEED code=$code (${dt}s) ok=$ok fail=$fail" | tee -a "$LOG"
    echo "STOP_ON_FAIL=1 — fix script-micro-refactor, commit, rerun from this seed" | tee -a "$LOG"
    exit "$code"
  fi
done <"$SEED_FILE"

echo "=== DONE ok=$ok fail=$fail ===" | tee -a "$LOG"
