#!/usr/bin/env bash
# 依次对 KoWebLogic + KoWebSetup 各跑 RUNS 次并生成对比文件。
set -euo pipefail

TOOL_DIR=$(cd "$(dirname "$0")/.." && pwd)
RUNS=${RUNS:-10}
JOBS=${JOBS:-1}
AGENT_MODEL=${AGENT_MODEL:-auto}

for FILE in KoWebLogic.swift KoWebSetup.swift; do
  echo ""
  echo "########################################"
  echo "# $FILE × $RUNS"
  echo "########################################"
  FILE="$FILE" RUNS="$RUNS" JOBS="$JOBS" AGENT_MODEL="$AGENT_MODEL" \
    START=1 FORCE="${FORCE:-0}" \
    "$TOOL_DIR/scripts/batch-diversity-test.sh"
  STEM="${FILE%.swift}"
  ORIG="/tmp/refactor-test/${STEM}_original.swift"
  TARGET="/Users/apple/Work/CodeBase-Web-Eva-Swift/ios/Runner/src/Core/$FILE"
  cp "$ORIG" "$TARGET"
done

echo ""
echo "==> 全部完成"
echo "KoWebLogic: /tmp/refactor-test/KoWebLogic_methods_compare.swift"
echo "KoWebSetup: /tmp/refactor-test/KoWebSetup_methods_compare.swift"
