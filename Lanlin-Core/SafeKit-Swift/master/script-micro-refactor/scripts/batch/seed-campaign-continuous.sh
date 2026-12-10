#!/usr/bin/env bash
# 连续跑 seed 列表：失败不中断，汇总写入 log / failures 文件。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

SEED_FILE="${1:-$MICRO_ROOT/var/seeds-500.txt}"
LOG="${2:-$MICRO_ROOT/var/campaign-500.log}"
FAILURES="${3:-$MICRO_ROOT/var/campaign-500-failures.txt}"
VALIDATE="$MICRO_ROOT/scripts/validate/seed-validate.sh"
STOP_ON_FAIL="${CAMPAIGN_STOP_ON_FAIL:-0}"

export KO_AST_PROJECT_ROOT="${KO_AST_PROJECT_ROOT:-/Users/apple/Work/CodeBase-Web-Eva-Swift-2/ios}"
export KO_AST_FORCE_BUILD="${KO_AST_FORCE_BUILD:-1}"
export SEED_VALIDATE_SKIP_FINAL_RESTORE="${SEED_VALIDATE_SKIP_FINAL_RESTORE:-1}"

if [[ ! -f "$SEED_FILE" ]]; then
  echo "missing seed file: $SEED_FILE" >&2
  exit 1
fi

total=$(grep -cve '^[[:space:]]*$' "$SEED_FILE" || true)
: >"$LOG"
: >"$FAILURES"
echo "=== campaign start $(date -u +%Y-%m-%dT%H:%M:%SZ) seeds=$total project=$KO_AST_PROJECT_ROOT ===" | tee -a "$LOG"

ok=0
fail_pipe=0
fail_build=0
n=0
while IFS= read -r SEED || [[ -n "${SEED:-}" ]]; do
  [[ -z "$SEED" ]] && continue
  n=$((n + 1))
  echo "" | tee -a "$LOG"
  echo "######## [$n/$total] seed=$SEED ########" | tee -a "$LOG"
  t0=$(date +%s)
  set +e
  bash "$VALIDATE" "$SEED" >>"$LOG" 2>&1
  code=$?
  set -e
  dt=$(( $(date +%s) - t0 ))
  if [[ "$code" -eq 0 ]]; then
    ok=$((ok + 1))
    echo ">>> OK seed=$SEED (${dt}s) progress ok=$ok fail=$((fail_pipe + fail_build))" | tee -a "$LOG"
  else
    echo "$SEED:$code" >>"$FAILURES"
    if [[ "$code" -eq 2 ]]; then
      fail_pipe=$((fail_pipe + 1))
      echo ">>> FAIL pipeline seed=$SEED (${dt}s)" | tee -a "$LOG"
    else
      fail_build=$((fail_build + 1))
      echo ">>> FAIL build seed=$SEED (${dt}s)" | tee -a "$LOG"
    fi
    if [[ "$STOP_ON_FAIL" == "1" ]]; then
      echo "STOP_ON_FAIL=1 at seed=$SEED" | tee -a "$LOG"
      exit "$code"
    fi
  fi
done <"$SEED_FILE"

echo "" | tee -a "$LOG"
echo "=== DONE $(date -u +%Y-%m-%dT%H:%M:%SZ) total=$total ok=$ok pipeline_fail=$fail_pipe build_fail=$fail_build ===" | tee -a "$LOG"
echo "failures: $FAILURES" | tee -a "$LOG"
if [[ "$fail_pipe" -gt 0 || "$fail_build" -gt 0 ]]; then
  exit 1
fi
exit 0
