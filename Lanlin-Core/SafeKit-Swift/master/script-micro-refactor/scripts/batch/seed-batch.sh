#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO_ROOT="$(cd "$SCRIPT_DIR/../.." && pwd)"
# shellcheck source=../../lib/paths.sh
source "$MICRO_ROOT/lib/paths.sh"
# shellcheck source=../../lib/ko-ast-lib.sh
source "$MICRO_ROOT/lib/ko-ast-lib.sh"
micro_paths_init

# 多 seed：恢复 → pipeline → xcodebuild → 统计；失败保留工作区便于排查

VALIDATE="$MICRO_ROOT/scripts/validate/seed-validate.sh"
BATCH_STARTED=$(date +%s)

if [ "$#" -gt 0 ]; then
  SEEDS=("$@")
else
  SEEDS=(
    42 7 100 1337 2024 31415 99999 0
    random-A3F21B9C 2026-06-03-12-00
    1 17 255 512 8080 12345 54321
    dead-beef-cafe 20260101 seed-batch-20
  )
fi

ok=0
fail_pipe=0
fail_build=0
declare -a failed

echo "=== KoAst batch: ${#SEEDS[@]} seeds ==="
for SEED in "${SEEDS[@]}"; do
  t0=$(date +%s)
  echo ""
  echo "######## seed=$SEED ########"
  set +e
  bash "$VALIDATE" "$SEED"
  code=$?
  set -e
  dt=$(( $(date +%s) - t0 ))
  if [ "$code" -eq 0 ]; then
    ok=$((ok + 1))
    echo ">>> seed=$SEED OK (${dt}s)"
  else
    failed+=("$SEED:$code")
    if [ "$code" -eq 2 ]; then
      fail_pipe=$((fail_pipe + 1))
      echo ">>> seed=$SEED FAIL pipeline (${dt}s)"
    else
      fail_build=$((fail_build + 1))
      echo ">>> seed=$SEED FAIL build (${dt}s) — 工作区未恢复，便于排查"
    fi
  fi
done

total=$(( $(date +%s) - BATCH_STARTED ))
echo ""
echo "=== 汇总 ==="
echo "总数: ${#SEEDS[@]}  成功: $ok  pipeline失败: $fail_pipe  build失败: $fail_build  总耗时: ${total}s"
if [ "${#failed[@]}" -gt 0 ]; then
  echo "失败: ${failed[*]}"
  exit 1
fi
exit 0
