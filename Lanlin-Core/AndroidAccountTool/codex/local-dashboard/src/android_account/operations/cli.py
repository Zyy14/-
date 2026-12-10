from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from feishu import FeishuApiError

from ..metadata import DEFAULT_OUTPUT_PATH, refresh_metadata
from .core import AndroidAccountOperations, TableNotFoundError, redact_record


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Android 账号表只读操作工具")
    parser.add_argument(
        "--metadata", type=Path, default=DEFAULT_OUTPUT_PATH, help="本地元数据快照"
    )
    parser.add_argument(
        "--refresh-metadata", action="store_true", help="执行操作前刷新元数据快照"
    )
    parser.add_argument(
        "--include-sensitive",
        action="store_true",
        help="输出密码、邮箱、IP 等敏感字段；默认全部脱敏",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    subparsers.add_parser("tables", help="列出元数据中的子表")

    records = subparsers.add_parser("records", help="读取指定子表的记录")
    records.add_argument("--table", required=True, help="子表名称或 table_id")
    records.add_argument("--limit", type=int, default=20, help="最多读取多少条记录")
    records.add_argument("--where", help="按字段筛选，格式为 字段名=字段值")

    record = subparsers.add_parser("record", help="读取一条记录")
    record.add_argument("--table", required=True, help="子表名称或 table_id")
    record.add_argument("--record-id", required=True, help="飞书 record_id")
    return parser


def _parse_where(value: str | None) -> tuple[str, str] | None:
    if value is None:
        return None
    field_name, separator, expected = value.partition("=")
    if not separator or not field_name.strip():
        raise ValueError("where 必须使用 字段名=字段值 格式")
    return field_name.strip(), expected.strip()


def _json_output(value: Any, include_sensitive: bool) -> None:
    if not include_sensitive:
        if isinstance(value, list):
            value = [redact_record(item) for item in value]
        elif isinstance(value, dict) and "fields" in value:
            value = redact_record(value)
    print(json.dumps(value, ensure_ascii=False, indent=2))


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.refresh_metadata:
            refresh_metadata(output_path=args.metadata)
        operations = AndroidAccountOperations.from_metadata(args.metadata)
        if args.command == "tables":
            _json_output(
                [
                    {
                        "table_id": table.get("table_id"),
                        "name": table.get("name"),
                        "field_count": len(table.get("fields", [])),
                        "view_count": len(table.get("views", [])),
                    }
                    for table in operations.list_tables()
                ],
                include_sensitive=True,
            )
        elif args.command == "records":
            records = operations.list_records(
                args.table, limit=args.limit, where=_parse_where(args.where)
            )
            _json_output(records, args.include_sensitive)
        else:
            record = operations.get_record(args.table, args.record_id)
            if record is None:
                print("未找到记录", file=sys.stderr)
                return 1
            _json_output(record, args.include_sensitive)
        return 0
    except (FeishuApiError, OSError, ValueError, TableNotFoundError) as exc:
        print(f"Android 账号表操作失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
