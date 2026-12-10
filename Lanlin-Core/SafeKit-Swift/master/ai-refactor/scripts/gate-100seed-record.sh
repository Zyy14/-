#!/usr/bin/env bash
# 1.0 / 1.1 工程各跑 N 个 seed 重组门禁（transform-all + xcodebuild），失败继续，记录问题。
set +euo pipefail

PROJECT_ROOT=""
MICRO_ROOT=""
VERSION_LABEL=""
SEED_START=1
SEED_COUNT=100
OUT_DIR=""

usage() {
  cat <<'EOF'
usage: gate-100seed-record.sh --project-root PATH --version LABEL [options]

options:
  --micro-root PATH     script-micro-refactor 根（默认 SafeKit 内）
  --seed-start N        起始 seed（默认 1）
  --seed-count N        数量（默认 100）
  --out-dir DIR         结果目录
EOF
}

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AI_REFACTOR="$(cd "$SCRIPT_DIR/.." && pwd)"
MICRO_DEFAULT="$(cd "$AI_REFACTOR/../script-micro-refactor" 2>/dev/null && pwd || true)"

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project-root) PROJECT_ROOT="$(cd "${2:?}" && pwd)"; shift 2 ;;
    --micro-root) MICRO_ROOT="$(cd "${2:?}" && pwd)"; shift 2 ;;
    --version) VERSION_LABEL="${2:?}"; shift 2 ;;
    --seed-start) SEED_START="${2:?}"; shift 2 ;;
    --seed-count) SEED_COUNT="${2:?}"; shift 2 ;;
    --out-dir) OUT_DIR="${2:?}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown: $1" >&2; usage; exit 2 ;;
  esac
done

[[ -n "$PROJECT_ROOT" && -n "$VERSION_LABEL" ]] || {
  echo "need --project-root and --version" >&2
  usage
  exit 2
}

MICRO_ROOT="${MICRO_ROOT:-$MICRO_DEFAULT}"
REPO_ROOT="$(cd "$PROJECT_ROOT/.." && pwd)"
RUN_PY="$AI_REFACTOR/run.py"

if [[ -z "$OUT_DIR" ]]; then
  OUT_DIR="$AI_REFACTOR/logs/gate-100seed-${VERSION_LABEL}"
fi
mkdir -p "$OUT_DIR"

TSV="$OUT_DIR/results.tsv"
FAIL_LOG="$OUT_DIR/failures-detail.log"
SUMMARY="$OUT_DIR/summary.txt"
LIVE_LOG="$OUT_DIR/sweep-live.log"

printf 'seed\texit\tstatus\thint\terrors\n' >"$TSV"
: >"$FAIL_LOG"

export KO_AST_PROJECT_ROOT="$PROJECT_ROOT"

pass=0
fail=0
pipe_fail=0
other_fail=0

exec > >(tee -a "$LIVE_LOG") 2>&1

echo "gate-100seed-record version=$VERSION_LABEL"
echo "  project:    $PROJECT_ROOT"
echo "  repo:       $REPO_ROOT"
echo "  micro:      $MICRO_ROOT"
echo "  seeds:      $SEED_START..$((SEED_START + SEED_COUNT - 1)) (count=$SEED_COUNT)"
echo "  out:        $OUT_DIR"
echo "  started:    $(date -u +%Y-%m-%dT%H:%M:%SZ)"

for ((i = 0; i < SEED_COUNT; i++)); do
  SEED=$((SEED_START + i))
  n=$((i + 1))
  echo ""
  echo "===== [$n/$SEED_COUNT] v${VERSION_LABEL} seed=$SEED $(date +%H:%M:%S) ====="

  # 跑 transform 前 restore iOS 工程（与 run.py gate 内 restore 双保险）
  git -C "$REPO_ROOT" restore --source=HEAD --staged --worktree \
    ios/Runner/src ios/Runner/AppDelegate.swift ios/Runner.xcodeproj/project.pbxproj 2>/dev/null
  find "$PROJECT_ROOT/Runner/src/Core" -name 'KoR*.swift' -delete 2>/dev/null

  LOG="$OUT_DIR/seed-${SEED}.log"
  PYTHONUNBUFFERED=1 python3 "$RUN_PY" \
    -p "$PROJECT_ROOT" \
    -m "$MICRO_ROOT" \
    --regroup-gate-only \
    --gate-seeds "$SEED" \
    --gate-no-fix \
    --no-commit \
    >"$LOG" 2>&1
  RC=$?

  if grep -q "=== OK seed=${SEED} " "$LOG" 2>/dev/null; then
    ST=PASS
    HINT=ok
    pass=$((pass + 1))
    echo ">>> seed=$SEED PASS"
  elif grep -qE 'FAIL pipeline|transform.*失败|STOP:.*pipeline' "$LOG" 2>/dev/null; then
    ST=PIPE_FAIL
    HINT=pipeline
    pipe_fail=$((pipe_fail + 1))
    fail=$((fail + 1))
    echo ">>> seed=$SEED PIPE_FAIL"
    grep -E 'FAIL|STOP:|error:|Traceback' "$LOG" | head -5
  elif grep -q 'STOP: build failed' "$LOG" 2>/dev/null; then
    ST=BUILD_FAIL
    HINT=build
    fail=$((fail + 1))
    ERR="$(grep 'error:' "$LOG" | head -3 | tr '\n' ' | ')"
    echo ">>> seed=$SEED BUILD_FAIL"
    grep 'error:' "$LOG" | head -3
    {
      echo "--- seed=$SEED ($ST) ---"
      grep 'error:' "$LOG" | head -5
      echo ""
    } >>"$FAIL_LOG"
  else
    ST=OTHER
    HINT="exit${RC}"
    other_fail=$((other_fail + 1))
    fail=$((fail + 1))
    echo ">>> seed=$SEED OTHER rc=$RC"
    tail -5 "$LOG"
    {
      echo "--- seed=$SEED ($ST rc=$RC) ---"
      tail -10 "$LOG"
      echo ""
    } >>"$FAIL_LOG"
  fi

  # TSV: escape tabs in errors
  ERR_COL="$(grep 'error:' "$LOG" 2>/dev/null | head -2 | tr '\n' '; ' | tr '\t' ' ')"
  printf '%s\t%s\t%s\t%s\t%s\n' "$SEED" "$RC" "$ST" "$HINT" "$ERR_COL" >>"$TSV"
done

rate=$((pass * 100 / SEED_COUNT))
{
  echo "version=$VERSION_LABEL"
  echo "project=$PROJECT_ROOT"
  echo "seeds=$SEED_START..$((SEED_START + SEED_COUNT - 1))"
  echo "PASS=$pass"
  echo "FAIL=$fail (build=$((fail - pipe_fail - other_fail)) pipeline=$pipe_fail other=$other_fail)"
  echo "TOTAL=$SEED_COUNT"
  echo "pass_rate=${rate}%"
  echo "finished=$(date -u +%Y-%m-%dT%H:%M:%SZ)"
} | tee "$SUMMARY"

echo ""
echo "结果: $TSV"
echo "失败详情: $FAIL_LOG"
echo "汇总: $SUMMARY"
