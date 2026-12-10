#!/usr/bin/env bash
# 生成互不相交的 KoAst seed 列表（UTC 分钟递增）。
# 用法: generate-seeds.sh COUNT OUTPUT_FILE [ANCHOR_YYYY-MM-DD-HH-MM]
set -euo pipefail

COUNT="${1:?count}"
OUT="${2:?output file}"
ANCHOR="${3:-}"

python3 - "$COUNT" "$OUT" "$ANCHOR" <<'PY'
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

count = int(sys.argv[1])
out = Path(sys.argv[2])
anchor = sys.argv[3].strip()

if anchor:
    y, m, d, h, mi = map(int, anchor.split("-"))
    start = datetime(y, m, d, h, mi, tzinfo=timezone.utc)
else:
    now = datetime.now(timezone.utc).replace(second=0, microsecond=0)
    epoch_min = int(now.timestamp()) // 60
    offset = (epoch_min % 8000) + 120
    start = now + timedelta(minutes=offset)
    # 同一次 campaign 连跑三次时：读 KOAST_SEED_CHAIN_FILE 末行 +1 分钟作锚点
    chain = os.environ.get("KOAST_SEED_CHAIN_FILE", "").strip()
    if chain and not anchor:
        p = Path(chain)
        if p.is_file():
            seeds = [
                ln.strip()
                for ln in p.read_text(encoding="utf-8").splitlines()
                if ln.strip() and not ln.startswith("#")
            ]
            if seeds:
                y, m, d, h, mi = map(int, seeds[-1].split("-"))
                start = datetime(y, m, d, h, mi, tzinfo=timezone.utc) + timedelta(minutes=1)

lines = []
for i in range(count):
    t = start + timedelta(minutes=i)
    lines.append(t.strftime("%Y-%m-%d-%H-%M"))

out.parent.mkdir(parents=True, exist_ok=True)
header = (
    f"# auto-generated {count} seeds @ {start.strftime('%Y-%m-%d-%H-%M')} UTC\n"
)
out.write_text(header + "\n".join(lines) + "\n", encoding="utf-8")
print(out)
print(lines[0])
print(lines[-1])
PY
