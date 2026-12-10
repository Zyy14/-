from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from feishu import FeishuApiError

from ..metadata import DEFAULT_OUTPUT_PATH, refresh_metadata
from .core import AndroidAccountOperations, TableNotFoundError
from .ip_duplicates import (
    AVAILABLE_STATUS,
    IP_TABLE_NAME,
    UNKNOWN_NEW_STATUS,
    build_duplicate_report,
    find_ip_duplicates,
    load_new_ips,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "检查当前输入 IP 与飞书住宅IP管理池的重复；每次实时读取飞书记录，"
            "并输出重复 IP 与未重复 IP"
        )
    )
    parser.add_argument("--metadata", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--refresh-metadata", action="store_true")
    parser.add_argument(
        "--ip", action="append", default=[], help="新增 IP；可重复指定多次"
    )
    parser.add_argument(
        "--file",
        action="append",
        default=[],
        type=Path,
        help="新增 IP 文件：每行一个 IP，也支持 CSV/TSV 的第二列填写可用状态",
    )
    parser.add_argument(
        "--new-status",
        default=UNKNOWN_NEW_STATUS,
        help=f"新增 IP 的默认状态，例如：{AVAILABLE_STATUS}；文件第二列优先",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.refresh_metadata:
            refresh_metadata(output_path=args.metadata)
        operations = AndroidAccountOperations.from_metadata(args.metadata)
        new_ips = load_new_ips(args.ip, args.file, default_status=args.new_status)
        duplicates = find_ip_duplicates(
            operations.resolve_table(IP_TABLE_NAME),
            operations.list_records(IP_TABLE_NAME),
            new_ips,
        )
        report = build_duplicate_report(new_ips, duplicates)
        print(
            json.dumps(
                {
                    "new_ip_count": len(new_ips),
                    "duplicate_count": len(duplicates),
                    **report,
                    "duplicates": duplicates,
                },
                ensure_ascii=False,
                indent=2,
            )
        )
        return 0
    except (FeishuApiError, OSError, ValueError, TableNotFoundError) as exc:
        print(f"IP 重复检查失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
