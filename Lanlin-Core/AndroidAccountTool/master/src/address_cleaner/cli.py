from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from dotenv import load_dotenv

from .address import LEVEL_ORDER
from .cache import GeocodeCache
from .cleaner import AddressCleaner
from .google import GoogleGeocoder
from .tabular import read_rows, write_rows


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="使用 Google Maps 批量清洗中国地址")
    parser.add_argument("input", help="输入文件（.xlsx、.csv 或 .tsv）")
    parser.add_argument("output", help="输出文件（.xlsx、.csv 或 .tsv）")
    parser.add_argument("--address-column", default="地址", help="地址列名，默认：地址")
    parser.add_argument("--sheet-name", help="Excel 工作表名，默认使用当前活动表")
    parser.add_argument(
        "--cache-file",
        default="local_data/cache/address_cache.sqlite3",
        help="SQLite 缓存路径",
    )
    parser.add_argument("--api-key-env", default="GOOGLE_MAPS_API_KEY", help="API Key 环境变量名")
    parser.add_argument("--language", default="zh-CN", help="Google 响应语言")
    parser.add_argument("--region", default="cn", help="Google 区域偏好")
    parser.add_argument("--qps", type=float, default=5.0, help="每秒最大请求数，默认：5")
    parser.add_argument("--timeout", type=float, default=15.0, help="单次请求超时秒数")
    parser.add_argument("--max-retries", type=int, default=3, help="临时错误重试次数")
    parser.add_argument("--save-every", type=int, default=20, help="每处理 N 行保存一次")
    parser.add_argument("--min-level", choices=LEVEL_ORDER, default="district", help="最低降级层级")
    return parser


def main(argv: list[str] | None = None) -> int:
    load_dotenv(override=False)
    args = build_parser().parse_args(argv)
    api_key = os.environ.get(args.api_key_env, "").strip()
    if not api_key:
        print(f"错误：环境变量 {args.api_key_env} 未设置", file=sys.stderr)
        return 2
    if args.save_every < 1 or args.qps < 0 or args.max_retries < 0:
        print("错误：save-every 必须大于 0，qps 和 max-retries 不能小于 0", file=sys.stderr)
        return 2

    try:
        rows = read_rows(args.input, args.sheet_name)
    except (OSError, ValueError) as exc:
        print(f"读取失败：{exc}", file=sys.stderr)
        return 2
    if rows and args.address_column not in rows[0]:
        print(f"错误：找不到地址列“{args.address_column}”", file=sys.stderr)
        return 2

    geocoder = GoogleGeocoder(
        api_key,
        language=args.language,
        region=args.region,
        qps=args.qps,
        timeout=args.timeout,
        max_retries=args.max_retries,
    )
    processed: list[dict[str, object]] = []
    interrupted = False
    with GeocodeCache(args.cache_file) as cache:
        cleaner = AddressCleaner(
            geocoder,
            cache,
            min_level=args.min_level,
        )
        try:
            for number, row in enumerate(rows, start=1):
                result = cleaner.clean(row.get(args.address_column))
                processed.append({**row, **result.output_columns()})
                print(
                    f"[{number}/{len(rows)}] {result.original_address} -> "
                    f"{result.recognized_address or '未识别'} ({result.google_status})",
                    flush=True,
                )
                if number % args.save_every == 0:
                    write_rows(args.output, processed)
        except KeyboardInterrupt:
            interrupted = True
            print("\n收到中断信号，正在保存已完成结果……", file=sys.stderr)

    try:
        write_rows(args.output, processed)
    except (OSError, ValueError) as exc:
        print(f"写入失败：{exc}", file=sys.stderr)
        return 2
    print(f"已写入 {len(processed)} 行：{Path(args.output)}")
    return 130 if interrupted else 0


if __name__ == "__main__":
    raise SystemExit(main())
