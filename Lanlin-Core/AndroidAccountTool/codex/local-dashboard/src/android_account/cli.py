from __future__ import annotations

import argparse
import sys
from pathlib import Path

from feishu import FeishuApiError

from .metadata import DEFAULT_OUTPUT_PATH, DEFAULT_SOURCE_URL, refresh_metadata


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="刷新 Android 账号生产表元数据")
    parser.add_argument(
        "--source",
        default=DEFAULT_SOURCE_URL,
        help="飞书 Wiki 链接或 Wiki token",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help=f"本地元数据路径（默认：{DEFAULT_OUTPUT_PATH}）",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        metadata = refresh_metadata(source=args.source, output_path=args.output)
    except (FeishuApiError, OSError, ValueError) as exc:
        print(f"元数据刷新失败：{exc}", file=sys.stderr)
        return 1

    stats = metadata["statistics"]
    print(
        f"已保存 {stats['table_count']} 张子表、{stats['field_count']} 个字段、"
        f"{stats['view_count']} 个视图到 {args.output}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
