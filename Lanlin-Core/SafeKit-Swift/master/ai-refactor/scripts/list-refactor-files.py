#!/usr/bin/env python3
"""列出 core_dir 下参与 ai-refactor 的 *.swift（与 run.py 发现逻辑一致）。"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

TOOL = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(TOOL))

from run import DEFAULT_CONFIG, repo_layout  # noqa: E402


def main() -> int:
    p = argparse.ArgumentParser(description="列出参与重构的 Core 文件")
    p.add_argument(
        "--git-root",
        type=Path,
        default=Path(os.environ.get("GIT_ROOT", ".")),
    )
    p.add_argument(
        "--ios-dir",
        type=Path,
        default=None,
        help="默认 {git-root}/ios",
    )
    p.add_argument(
        "--config",
        type=Path,
        default=DEFAULT_CONFIG,
    )
    args = p.parse_args()
    ios = args.ios_dir or (args.git_root / "ios")
    layout = repo_layout(ios, args.config)
    for name in layout.cfg.refactor_files:
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
