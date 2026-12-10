#!/usr/bin/env bash
# 等待上一 campaign 结束后跑下一批 seed（避免同一 ios 工程并发 transform）。
set -uo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
WAIT_PID="${1:?usage: $0 WAIT_PID [seed-file] [log] [failures]}"
SEED_FILE="${2:-$MICRO_ROOT/var/seeds-next100.txt}"
LOG="${3:-$MICRO_ROOT/var/campaign-next100.log}"
FAILURES="${4:-$MICRO_ROOT/var/campaign-next100-failures.txt}"
CONTINUOUS="$MICRO_ROOT/scripts/batch/seed-campaign-continuous.sh"

echo "=== queued campaign: wait pid=$WAIT_PID then run $SEED_FILE ==="
while kill -0 "$WAIT_PID" 2>/dev/null; do
  sleep 30
done
echo "=== predecessor finished, starting next batch $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="
exec env KO_AST_PROJECT_ROOT="${KO_AST_PROJECT_ROOT:-/Users/apple/Work/CodeBase-Web-Eva-Swift-2/ios}" \
  KO_AST_FORCE_BUILD="${KO_AST_FORCE_BUILD:-1}" \
  CAMPAIGN_STOP_ON_FAIL=0 \
  bash "$CONTINUOUS" "$SEED_FILE" "$LOG" "$FAILURES"
