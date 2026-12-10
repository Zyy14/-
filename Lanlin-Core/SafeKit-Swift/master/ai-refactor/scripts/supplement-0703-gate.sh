#!/usr/bin/env bash
# 0703 Logic 两文件门控复检 + 可选 fix（不重构，仅 scan / agent 修违规 / xcodebuild）
#
#   ./scripts/supplement-0703-gate.sh
#   START_R=1 END_R=10 ./scripts/supplement-0703-gate.sh
#   AUTO_GATE_FIX=0 ./scripts/supplement-0703-gate.sh   # 只复检不 fix
#
set -uo pipefail

TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
GIT_ROOT=${GIT_ROOT:-/Users/apple/Work/CodeBase-Web-Pro-Swift}
IOS_DIR=${IOS_DIR:-$GIT_ROOT/ios}
BASE_BRANCH=${BASE_BRANCH:-A_Stage/1.0_ai_base}
PEER_BRANCH_TEMPLATE=${PEER_BRANCH_TEMPLATE:-A_Stage/ai_0703_{r}}
STATE_DIR=${STATE_DIR:-$TOOL_DIR/logs/multi-version/A_Stage_ai_0703_{r}}
LOG_DIR="$STATE_DIR/supplement-logic"
START_R=${START_R:-1}
END_R=${END_R:-10}
AUTO_GATE_FIX=${AUTO_GATE_FIX:-1}
GATE_FIX_REVIEW_ROUNDS=${GATE_FIX_REVIEW_ROUNDS:-6}
PARALLEL=${PARALLEL:-1}
API_KEYS_FILE=${API_KEYS_FILE:-$STATE_DIR/.api_keys}
ONLY_FILES="KoBusinessLogic.swift,KoWebSetupLogic.swift"

log() { echo "[$(date '+%H:%M:%S')] $*"; }
mkdir -p "$LOG_DIR"

log "Logic 门控复检 r=${START_R}..${END_R} files=${ONLY_FILES}"
set +e
python3 "$TOOL_DIR/scripts/recheck-failed-gates.py" \
  --git-root "$GIT_ROOT" \
  --ios-dir "$IOS_DIR" \
  --base-branch "$BASE_BRANCH" \
  --peer-template "$PEER_BRANCH_TEMPLATE" \
  --state-dir "$STATE_DIR" \
  --start "$START_R" \
  --end "$END_R" \
  --only-files "$ONLY_FILES" \
  2>&1 | tee "$LOG_DIR/gate_recheck.log"
rc=${PIPESTATUS[0]}
set -e

if [[ "$rc" -ne 0 && "$AUTO_GATE_FIX" == "1" ]]; then
  fail_rs=()
  for r in $(seq "$START_R" "$END_R"); do
    [[ -f "$STATE_DIR/fail_r${r}" ]] && fail_rs+=("$r")
  done
  if ((${#fail_rs[@]} > 0)); then
    only_r=$(IFS=,; echo "${fail_rs[*]}")
    log "门控修复 ${#fail_rs[@]} 版: ${only_r}"
  fix_args=(
      python3 "$TOOL_DIR/scripts/fix-failed-gates.py"
      --git-root "$GIT_ROOT"
      --ios-dir "$IOS_DIR"
      --base-branch "$BASE_BRANCH"
      --peer-template "$PEER_BRANCH_TEMPLATE"
      --state-dir "$STATE_DIR"
      --only "$only_r"
      --only-files "$ONLY_FILES"
      --review-rounds "$GATE_FIX_REVIEW_ROUNDS"
      --parallel "$PARALLEL"
    )
    [[ -f "$API_KEYS_FILE" ]] && fix_args+=(--keys-file "$API_KEYS_FILE")
    set +e
    "${fix_args[@]}" 2>&1 | tee -a "$LOG_DIR/gate_fix.log"
    rc=${PIPESTATUS[0]}
    set -e
  fi
fi

git -C "$GIT_ROOT" checkout "$BASE_BRANCH" 2>/dev/null || true
exit "$rc"
