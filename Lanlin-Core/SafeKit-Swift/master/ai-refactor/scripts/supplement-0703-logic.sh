#!/usr/bin/env bash
# 0703 batch 补跑 KoBusinessLogic.swift + KoWebSetupLogic.swift（原 10 文件 batch 未含此二文件）。
#
# 用法（需 CURSOR_API_KEY / API_KEYS / agent login）:
#   ./scripts/supplement-0703-logic.sh
#   START_R=6 END_R=6 ./scripts/supplement-0703-logic.sh          # 单版快速验证
#   START_R=1 END_R=10 ./scripts/supplement-0703-logic.sh         # 全量补跑
#   DRY_RUN=1 START_R=6 ./scripts/supplement-0703-logic.sh
#
set -uo pipefail

TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
GIT_ROOT=${GIT_ROOT:-/Users/apple/Work/CodeBase-Web-Pro-Swift}
IOS_DIR=${IOS_DIR:-$GIT_ROOT/ios}
BASE_BRANCH=${BASE_BRANCH:-A_Stage/1.0_ai_base}
BRANCH_TEMPLATE=${BRANCH_TEMPLATE:-'A_Stage/ai_0703_%s'}
PEER_BRANCH_TEMPLATE="$(printf '%s' "$BRANCH_TEMPLATE" | sed 's/%s/{r}/g')"
STATE_DIR=${STATE_DIR:-$TOOL_DIR/logs/multi-version/A_Stage_ai_0703_{r}}
LOG_DIR="$STATE_DIR/supplement-logic"
START_R=${START_R:-1}
END_R=${END_R:-${START_R}}
DRY_RUN=${DRY_RUN:-0}
AGENT_MODEL=${AGENT_MODEL:-auto}
REVIEW_MAX_ROUNDS=${REVIEW_MAX_ROUNDS:-6}
PARALLEL=${PARALLEL:-1}
SKIP_FINAL_REVIEW=${SKIP_FINAL_REVIEW:-0}
SUPPLEMENT_GATE_RECHECK=${SUPPLEMENT_GATE_RECHECK:-1}
AUTO_GATE_FIX=${AUTO_GATE_FIX:-1}
GATE_FIX_REVIEW_ROUNDS=${GATE_FIX_REVIEW_ROUNDS:-$REVIEW_MAX_ROUNDS}
PEER_MIN_R=${PEER_MIN_R:-1}
SUPPLEMENT_MIN_COMBOS=${SUPPLEMENT_MIN_COMBOS:-5}
API_KEYS=${API_KEYS:-}
API_KEYS_FILE=${API_KEYS_FILE:-$STATE_DIR/.api_keys}
KEY_START_INDEX=${KEY_START_INDEX:-1}
ONLY_SUPPLEMENT_FILES=${ONLY_SUPPLEMENT_FILES:-}

SUPPLEMENT_FILES=(KoBusinessLogic.swift KoWebSetupLogic.swift)
if [[ -n "$ONLY_SUPPLEMENT_FILES" ]]; then
  IFS=',' read -r -a SUPPLEMENT_FILES <<<"$(printf '%s' "$ONLY_SUPPLEMENT_FILES" | tr ' ' ',')"
fi

log() { echo "[$(date '+%H:%M:%S')] $*"; }
die() { log "ERROR: $*"; exit 1; }

mkdir -p "$LOG_DIR"

branch_for_r() { printf "$BRANCH_TEMPLATE" "$1"; }

_load_api_keys() {
  API_KEY_LIST=()
  if [[ -f "$API_KEYS_FILE" ]]; then
    while IFS= read -r line || [[ -n "$line" ]]; do
      line="${line%%#*}"
      line="$(printf '%s' "$line" | tr -d '[:space:]')"
      [[ -n "$line" ]] && API_KEY_LIST+=("$line")
    done <"$API_KEYS_FILE"
  fi
  if [[ -n "$API_KEYS" ]]; then
    local _flat _arr k
    _flat="$(printf '%s' "$API_KEYS" | tr ',\n\t' '   ')"
    read -r -a _arr <<<"$_flat"
    for k in "${_arr[@]}"; do [[ -n "$k" ]] && API_KEY_LIST+=("$k"); done
  fi
}

ensure_auth() {
  if ((${#API_KEY_LIST[@]} > 0)); then
    local start=$((KEY_START_INDEX - 1)) i key
    (( start < 0 )) && start=0
    export API_KEYS_FILE
    SKIP_LOGIN=1
    for ((i = start; i < ${#API_KEY_LIST[@]}; i++)); do
      key="${API_KEY_LIST[$i]}"
      export CURSOR_API_KEY="$key"
      if agent models >/dev/null 2>&1; then
        KEY_START_INDEX=$((i + 1))
        export KEY_START_INDEX
        log "鉴权: API key #${KEY_START_INDEX}/${#API_KEY_LIST[@]}（尾号 ...${CURSOR_API_KEY: -4}）"
        return 0
      fi
      log "  key #$((i + 1)) 鉴权失败，尝试下一把…"
    done
    die "从 key #${KEY_START_INDEX} 起均无可用鉴权"
  fi
  if agent models >/dev/null 2>&1; then
    log "鉴权: agent login OK"
    return 0
  fi
  die "无鉴权：设置 API_KEYS / CURSOR_API_KEY 或 agent login"
}

version_has_refactor() {
  local r=$1 br
  br=$(branch_for_r "$r")
  git -C "$GIT_ROOT" log "$br" --grep='feat(ios): ai-refactor ko_ batch rewrite' -1 --format=%H 2>/dev/null | grep -q .
}

file_differs_on_branch() {
  local r=$1 f=$2 br base
  br=$(branch_for_r "$r")
  base=$(git -C "$GIT_ROOT" rev-parse "$BASE_BRANCH")
  ! git -C "$GIT_ROOT" diff --quiet "$base" "$br" -- "ios/Runner/src/Core/$f" 2>/dev/null
}

logic_file_supplement_done() {
  local r=$1 f=$2 br combos
  br=$(branch_for_r "$r")
  combos=$(git -C "$GIT_ROOT" show "$br:ios/Runner/src/Core/$f" 2>/dev/null | grep -c '// combo:' || true)
  combos=${combos:-0}
  (( combos >= SUPPLEMENT_MIN_COMBOS ))
}

run_one() {
  local r=$1 br log_file rc
  br=$(branch_for_r "$r")
  log_file="$LOG_DIR/r${r}_${br//\//_}.log"

  if ! version_has_refactor "$r"; then
    log "skip r=$r：分支无提交①，须先跑完整 batch"
    return 1
  fi

  local need=0 f
  for f in "${SUPPLEMENT_FILES[@]}"; do
    if logic_file_supplement_done "$r" "$f"; then
      log "  r=$r $f 已有 ≥${SUPPLEMENT_MIN_COMBOS} 条 combo，跳过"
    else
      need=1
    fi
  done
  if (( need == 0 )); then
    log "skip r=$r：两文件均已重构"
    return 0
  fi

  log "git checkout $br …"
  git -C "$GIT_ROOT" checkout "$br" || die "checkout $br 失败"
  log "✓ 已切到 $br @ $(git -C "$GIT_ROOT" rev-parse --short HEAD 2>/dev/null || echo '?')"
  log "========== r=$r $br 补跑 ${SUPPLEMENT_FILES[*]} =========="

  local -a py_args=(
    python3 "$TOOL_DIR/run.py"
    -p "$IOS_DIR"
    --variation-seed "$((r * 10007 + RANDOM))"
    --agent-model "$AGENT_MODEL"
    --batch-r "$r"
    --peer-branch-template "$PEER_BRANCH_TEMPLATE"
    --peer-min-r "$PEER_MIN_R"
    --review-max-rounds "$REVIEW_MAX_ROUNDS"
    --parallel "$PARALLEL"
    --failure-log "$LOG_DIR/r${r}_pipeline_failures.tsv"
  )
  for f in "${SUPPLEMENT_FILES[@]}"; do
    py_args+=(--only-file "$f")
  done
  [[ "$SKIP_LOGIN" == "1" ]] && py_args+=(--skip-login)
  [[ -f "$API_KEYS_FILE" ]] && py_args+=(--keys-file "$API_KEYS_FILE")
  py_args+=(--key-start-index "$KEY_START_INDEX")
  [[ "$DRY_RUN" == "1" ]] && py_args+=(--dry-run)
  if [[ "$SKIP_FINAL_REVIEW" == "1" ]]; then
    py_args+=(--skip-final-review)
    log "  跳过阶段 4 整体复审（SKIP_FINAL_REVIEW=1）"
  fi

  set +e
  "${py_args[@]}" 2>&1 | tee "$log_file"
  rc=${PIPESTATUS[0]}
  set -e
  if (( rc == 0 )); then
    log "✓ r=$r 补跑完成 → $log_file"
  else
    log "✗ r=$r exit=$rc → $log_file"
  fi
  return "$rc"
}

_load_api_keys
ensure_auth

log "0703 Logic 补跑 | r=${START_R}..${END_R} | base=$BASE_BRANCH"
log "  文件: ${SUPPLEMENT_FILES[*]}"
log "  日志: $LOG_DIR"

ok=0 fail=0
for r in $(seq "$START_R" "$END_R"); do
  if run_one "$r"; then ((ok++)) || true; else ((fail++)) || true; fi
done

git -C "$GIT_ROOT" checkout "$BASE_BRANCH" 2>/dev/null || true
log "结束: 成功=$ok 失败=$fail"

if [[ "$DRY_RUN" != "1" && "$SUPPLEMENT_GATE_RECHECK" == "1" ]]; then
  only_csv=$(IFS=,; echo "${SUPPLEMENT_FILES[*]}")
  log "========== Logic 两文件门控复检 r=${START_R}..${END_R} =========="
  set +e
  python3 "$TOOL_DIR/scripts/recheck-failed-gates.py" \
    --git-root "$GIT_ROOT" \
    --ios-dir "$IOS_DIR" \
    --base-branch "$BASE_BRANCH" \
    --peer-template "$PEER_BRANCH_TEMPLATE" \
    --state-dir "$STATE_DIR" \
    --start "$START_R" \
    --end "$END_R" \
    --only-files "$only_csv" \
    2>&1 | tee -a "$LOG_DIR/gate_recheck.log"
  recheck_rc=${PIPESTATUS[0]}
  set -e
  if [[ "$recheck_rc" -ne 0 && "$AUTO_GATE_FIX" == "1" ]]; then
    fail_rs=()
    for r in $(seq "$START_R" "$END_R"); do
      [[ -f "$STATE_DIR/fail_r${r}" ]] && fail_rs+=("$r")
    done
    if ((${#fail_rs[@]} > 0)); then
      only_r=$(IFS=,; echo "${fail_rs[*]}")
      log "========== Logic 门控修复（${#fail_rs[@]} 版: ${only_r}）=========="
      fix_args=(
        python3 "$TOOL_DIR/scripts/fix-failed-gates.py"
        --git-root "$GIT_ROOT"
        --ios-dir "$IOS_DIR"
        --base-branch "$BASE_BRANCH"
        --peer-template "$PEER_BRANCH_TEMPLATE"
        --state-dir "$STATE_DIR"
        --only "$only_r"
        --only-files "$only_csv"
        --review-rounds "$GATE_FIX_REVIEW_ROUNDS"
        --parallel "$PARALLEL"
      )
      [[ -f "$API_KEYS_FILE" ]] && fix_args+=(--keys-file "$API_KEYS_FILE")
      set +e
      "${fix_args[@]}" 2>&1 | tee -a "$LOG_DIR/gate_fix.log"
      fix_rc=${PIPESTATUS[0]}
      set -e
      log "门控修复 exit=$fix_rc（见 $LOG_DIR/gate_fix.log）"
    fi
  fi
fi

[[ "$fail" -gt 0 ]] && exit 1
exit 0
