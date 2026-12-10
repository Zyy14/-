#!/usr/bin/env bash
# 汇总 batch stage 全部 issue，调用 koast-fix.sh 修 KoAst。
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
FIX_SH="$MICRO_ROOT/scripts/agent/koast-fix.sh"

BATCH_DIR=""
IOS_ROOT=""
STAGE=""
ROUND="1"
PROFILE=""
DRY_RUN=0

usage() {
  cat <<'EOF'
usage: koast_fix_batch.sh --batch-dir DIR --project IOS --stage N [--profile default] [--round R]

从 batch/project/default/issues/*.txt 汇总错误，启动 koast-fix（注入 batch 修复规范）。
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --batch-dir) BATCH_DIR="${2:?}"; shift 2 ;;
    --project) IOS_ROOT="${2:?}"; shift 2 ;;
    --stage) STAGE="${2:?}"; shift 2 ;;
    --profile) PROFILE="${2:?}"; shift 2 ;;
    --round) ROUND="${2:?}"; shift 2 ;;
    --dry-run) DRY_RUN=1; shift ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown: $1" >&2; exit 2 ;;
  esac
done

[[ -n "$BATCH_DIR" && -d "$BATCH_DIR" ]] || { echo "missing --batch-dir" >&2; exit 2; }
[[ -n "$IOS_ROOT" ]] || { echo "missing --project" >&2; exit 2; }
[[ -n "$STAGE" ]] || { echo "missing --stage" >&2; exit 2; }
[[ -x "$FIX_SH" || -f "$FIX_SH" ]] || { echo "missing $FIX_SH" >&2; exit 2; }

ISSUES="$BATCH_DIR/issues"
LOG_OUT="$MICRO_ROOT/var/batch-fix/stage-${STAGE}-r${ROUND}.log"
mkdir -p "$(dirname "$LOG_OUT")"

{
  echo "=== batch stage=$STAGE fix round=$ROUND ==="
  echo "batch_dir=$BATCH_DIR"
  echo ""
  shopt -s nullglob
  for f in "$ISSUES"/*.txt; do
    echo "######## $(basename "$f" .txt) ########"
    cat "$f"
    echo ""
    wlog=""
    if grep -q '^worker_log=' "$f"; then
      wlog="$(grep '^worker_log=' "$f" | head -1 | cut -d= -f2-)"
    fi
    if [[ -n "$wlog" && -f "$wlog" ]]; then
      echo "=== worker log tail: $wlog ==="
      tail -80 "$wlog" || true
      echo ""
    fi
  done
} >"$LOG_OUT"

SEED_TAG="batch-stage${STAGE}-r${ROUND}"
echo "▶ koast-fix batch log: $LOG_OUT"
echo "  seed tag: $SEED_TAG"

args=(--log "$LOG_OUT" --seed "$SEED_TAG" --round "$ROUND" --project-root "$IOS_ROOT" --no-tests)
[[ -n "$PROFILE" ]] && args+=(--profile "$PROFILE")
[[ "$DRY_RUN" -eq 1 ]] && args+=(--dry-run)
bash "$FIX_SH" "${args[@]}"
