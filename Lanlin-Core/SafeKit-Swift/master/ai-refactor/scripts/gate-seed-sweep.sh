#!/usr/bin/env bash
# 对同一 KoAst 工具链，在 -p 工程上逐 seed 跑重组门禁并汇总（失败不中断）。
set -euo pipefail

PROJECT_ROOT=""
MICRO_ROOT=""
SEEDS=""
NO_FIX=1
SKIP_BUILD=1
RESULTS=""
RUN_PY=""

usage() {
  cat <<'EOF'
usage: gate-seed-sweep.sh --project-root PATH --micro-root PATH --seeds CSV

逐 seed 调用 run.py --regroup-gate-only，记录通过/失败，全部跑完后打印汇总。

options:
  --project-root PATH   iOS 工程根（含 Runner/）
  --micro-root PATH     script-micro-refactor 根
  --seeds CSV           逗号分隔 seed 列表
  --with-fix            失败时走 gate-koast-fix（默认 --gate-no-fix 纯验证）
  --results FILE        结果 TSV（默认 logs/<project>/regroup-gate/sweep-results.tsv）
  -h, --help
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --project-root) PROJECT_ROOT="$(cd "${2:?}" && pwd)"; shift 2 ;;
    --micro-root) MICRO_ROOT="$(cd "${2:?}" && pwd)"; shift 2 ;;
    --seeds) SEEDS="${2:?}"; shift 2 ;;
    --with-fix) NO_FIX=0; shift ;;
    --results) RESULTS="${2:?}"; shift 2 ;;
    -h|--help) usage; exit 0 ;;
    *) echo "unknown: $1" >&2; usage; exit 2 ;;
  esac
done

[[ -n "$PROJECT_ROOT" && -n "$MICRO_ROOT" && -n "$SEEDS" ]] || {
  echo "need --project-root --micro-root --seeds" >&2
  usage
  exit 2
}

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
AI_REFACTOR="$(cd "$SCRIPT_DIR/.." && pwd)"
RUN_PY="$AI_REFACTOR/run.py"

IFS=',' read -r -a SEED_ARR <<<"$SEEDS"
project_key="$(basename "$(dirname "$PROJECT_ROOT")")-$(basename "$PROJECT_ROOT")"
if [[ -z "$RESULTS" ]]; then
  RESULTS="$AI_REFACTOR/logs/${project_key}/regroup-gate/sweep-results.tsv"
fi
mkdir -p "$(dirname "$RESULTS")"
sweep_log="$(dirname "$RESULTS")/sweep-$(date +%Y%m%d-%H%M%S).log"

echo "gate-seed-sweep"
echo "  project:  $PROJECT_ROOT"
echo "  micro:    $MICRO_ROOT"
echo "  seeds:    ${#SEED_ARR[@]}"
echo "  no-fix:   $NO_FIX"
echo "  results:  $RESULTS"
echo "  log:      $sweep_log"

{
  echo -e "seed\texit\tstatus\ttimestamp"
} >"$RESULTS"

pass=0
fail=0
for i in "${!SEED_ARR[@]}"; do
  seed="${SEED_ARR[$i]}"
  n=$((i + 1))
  echo ""
  echo "########################################"
  echo "# [$n/${#SEED_ARR[@]}] seed=$seed"
  echo "########################################"

  extra=()
  if [[ "$NO_FIX" -eq 1 ]]; then
    extra+=(--gate-no-fix)
  fi

  set +e
  PYTHONUNBUFFERED=1 python3 "$RUN_PY" \
    -p "$PROJECT_ROOT" \
    -m "$MICRO_ROOT" \
    --regroup-gate-only \
    --skip-build \
    --gate-seeds "$seed" \
    "${extra[@]}"
  rc=$?
  set -e

  ts="$(date -u +%Y-%m-%dT%H:%M:%SZ)"
  if [[ "$rc" -eq 0 ]]; then
    status=PASS
    pass=$((pass + 1))
  else
    status=FAIL
    fail=$((fail + 1))
  fi
  echo -e "${seed}\t${rc}\t${status}\t${ts}" >>"$RESULTS"
  echo ">>> seed=$seed → $status (exit=$rc)"
done

echo ""
echo "==> sweep 完成: PASS=$pass FAIL=$fail / ${#SEED_ARR[@]}"
echo "    结果: $RESULTS"
if [[ "$fail" -gt 0 ]]; then
  echo "    失败 seed:"
  awk -F'\t' '$3=="FAIL"{print "      " $1}' "$RESULTS"
  exit 1
fi
exit 0
