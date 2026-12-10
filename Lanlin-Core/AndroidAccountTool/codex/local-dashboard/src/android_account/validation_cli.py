from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from feishu import FeishuApiError, FeishuBotError

from .metadata import DEFAULT_OUTPUT_PATH
from .validation import (
    DEFAULT_REPORT_PATH,
    DEFAULT_RULES_PATH,
    send_validation_notification,
    validate_remote_data,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="校验 Android 账号生产表数据")
    parser.add_argument("--metadata", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--rules", type=Path, default=DEFAULT_RULES_PATH)
    parser.add_argument("--output", type=Path, default=DEFAULT_REPORT_PATH)
    parser.add_argument(
        "--no-refresh-metadata",
        action="store_true",
        help="使用现有本地元数据，不在校验前刷新飞书表结构",
    )
    parser.add_argument(
        "--bot-channel",
        help="校验成功后发送摘要到指定的本地机器人渠道",
    )
    parser.add_argument(
        "--no-notify",
        action="store_true",
        help="即使规则配置了通知渠道，也不发送机器人消息",
    )
    parser.add_argument(
        "--strict",
        action="store_true",
        help="存在 error 级问题时以非零状态退出",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        rules_config = json.loads(args.rules.read_text(encoding="utf-8"))
        report = validate_remote_data(
            metadata_path=args.metadata,
            rules_path=args.rules,
            report_path=args.output,
            refresh_schema=not args.no_refresh_metadata,
        )
        configured_channel = rules_config.get("notification", {}).get("channel", "")
        bot_channel = args.bot_channel or configured_channel
        if bot_channel and not args.no_notify:
            send_validation_notification(report, bot_channel)
    except (FeishuApiError, FeishuBotError, OSError, ValueError, KeyError) as exc:
        print(f"数据校验失败：{exc}", file=sys.stderr)
        return 1

    summary = report["summary"]
    print(
        f"已校验 {summary['table_count']} 张子表、{summary['record_count']} 条记录；"
        f"发现 {summary['error_check_count']} 项错误、"
        f"{summary['warning_check_count']} 项警告。报告：{args.output}"
    )
    if bot_channel and not args.no_notify:
        print(f"已发送校验摘要到飞书机器人渠道：{bot_channel}")
    if args.strict and summary["error_check_count"]:
        return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
