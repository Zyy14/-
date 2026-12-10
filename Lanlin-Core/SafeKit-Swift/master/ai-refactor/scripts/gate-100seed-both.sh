#!/usr/bin/env bash
# 1.0 + 1.1 各 100 seed 门禁扫跑（顺序执行，后台友好）
set +euo pipefail
SCRIPT_DIR="$(cd "$(dirname "$0")" && pwd)"
MICRO="$(cd "$SCRIPT_DIR/../../script-micro-refactor" && pwd)"
MASTER_LOG="/Users/apple/Work/SafeKit-Swift/ai-refactor/logs/gate-100seed-master.log"
mkdir -p "$(dirname "$MASTER_LOG")"
exec > >(tee -a "$MASTER_LOG") 2>&1

echo "========== gate 100-seed master $(date -u +%Y-%m-%dT%H:%M:%SZ) =========="

"$SCRIPT_DIR/gate-100seed-record.sh" \
  --project-root /Users/apple/Work/CodeBase-Web-Eva-Swift-3/ios \
  --micro-root "$MICRO" \
  --version "1.0" \
  --seed-start 1 \
  --seed-count 100

echo ""
echo "========== 1.0 done, starting 1.1 =========="

"$SCRIPT_DIR/gate-100seed-record.sh" \
  --project-root /Users/apple/Work/CodeBase-Web-Eva-Swift-2/ios \
  --micro-root "$MICRO" \
  --version "1.1" \
  --seed-start 1 \
  --seed-count 100

echo ""
echo "========== ALL DONE $(date -u +%Y-%m-%dT%H:%M:%SZ) =========="
echo "1.0 summary:"
cat /Users/apple/Work/SafeKit-Swift/ai-refactor/logs/gate-100seed-1.0/summary.txt 2>/dev/null || true
echo ""
echo "1.1 summary:"
cat /Users/apple/Work/SafeKit-Swift/ai-refactor/logs/gate-100seed-1.1/summary.txt 2>/dev/null || true
