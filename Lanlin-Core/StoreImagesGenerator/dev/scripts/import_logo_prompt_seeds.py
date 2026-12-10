#!/usr/bin/env python3
"""Import legacy Logo Prompt JSON files into the local v2 Seed catalog."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import config
from core.logo_prompt_v2.seeds import PromptSeedCatalog, import_seed_records
from core.logo_prompt_v2.store import PromptDataStore


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--source", action="append", required=True, type=Path)
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument(
        "--theme", default="",
        help="源文件里的记录若没有 themes，用这个主题名补上（如历史文件按文件名分主题、条目内没有 theme 字段）。",
    )
    args = parser.parse_args()
    records = import_seed_records(args.source)
    if args.theme:
        for record in records:
            if not record.get("themes"):
                record["themes"] = [args.theme]
    print(f"发现 {len(records)} 条 Seed")
    if not args.dry_run:
        catalog = PromptSeedCatalog(PromptDataStore(config.LOGO_PROMPT_DATA_DIR))
        for record in records:
            catalog.create(record)
        print(f"已写入 {config.LOGO_PROMPT_DATA_DIR}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
