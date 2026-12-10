#!/usr/bin/env bash
# 等待 r2 Logic 补跑结束后，自动开启 r3–r10 批量补跑。
set -uo pipefail

TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
LOG_DIR="$TOOL_DIR/logs/multi-version/A_Stage_ai_0703_{r}/supplement-logic"
WAIT_PID=${1:?用法: continue-0703-after-r2.sh <r2_supplement_pid>}
END_R=${END_R:-10}

log() { echo "[$(date '+%H:%M:%S')] $*"; }

log "等待 r2 补跑 PID=$WAIT_PID …"
while kill -0 "$WAIT_PID" 2>/dev/null; do
  sleep 30
done

wait "$WAIT_PID" 2>/dev/null || true
rc=$?
log "r2 补跑进程结束 exit=$rc"

if (( rc != 0 )); then
  log "ERROR: r2 未成功，不启动 r3..${END_R}（请查 $LOG_DIR/nohup_r2_logic.log）"
  exit "$rc"
fi

log "========== 启动 r3..${END_R} Logic 批量补跑 =========="
cd "$TOOL_DIR"
export START_R=3
export END_R
export PEER_MIN_R=${PEER_MIN_R:-1}
export SKIP_FINAL_REVIEW=${SKIP_FINAL_REVIEW:-0}
unset ONLY_SUPPLEMENT_FILES

exec ./scripts/supplement-0703-logic.sh 2>&1 | tee -a "$LOG_DIR/nohup_r3-r${END_R}.log"
