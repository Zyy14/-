from __future__ import annotations

import argparse
import json
import sys

from .client import FeishuApiError, FeishuClient


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="飞书表格只读连接检查")
    targets = parser.add_mutually_exclusive_group()
    targets.add_argument("--bitable-app-token", help="多维表格 app_token")
    targets.add_argument("--spreadsheet-token", help="电子表格 spreadsheet_token")
    parser.add_argument("--table-id", help="多维表格 table_id；指定后预览记录")
    parser.add_argument("--range", dest="cell_range", help="电子表格范围，例如 Sheet1!A1:Z10")
    parser.add_argument("--limit", type=int, default=5, help="最多预览多少条记录")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.limit < 1:
        print("错误：limit 必须大于 0", file=sys.stderr)
        return 2
    try:
        client = FeishuClient()
        if not args.bitable_app_token and not args.spreadsheet_token:
            client.check_auth()
            print("飞书应用鉴权成功")
            return 0
        if args.bitable_app_token:
            if args.table_id:
                records = []
                for record in client.get_bitable_records(
                    args.bitable_app_token, args.table_id
                ):
                    records.append(record)
                    if len(records) >= args.limit:
                        break
                print(json.dumps(records, ensure_ascii=False, indent=2))
            else:
                print(
                    json.dumps(
                        client.list_bitable_tables(args.bitable_app_token),
                        ensure_ascii=False,
                        indent=2,
                    )
                )
        else:
            if args.cell_range:
                result = client.get_sheet_values(
                    args.spreadsheet_token, [args.cell_range]
                )
            else:
                result = client.list_sheets(args.spreadsheet_token)
            print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (FeishuApiError, ValueError) as exc:
        print(f"飞书检查失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
