from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from feishu import FeishuApiError

from ..metadata import DEFAULT_OUTPUT_PATH, refresh_metadata
from .core import AndroidAccountOperations, TableNotFoundError
from .registration import (
    EMAIL_PROGRESS_TABLE_NAME,
    SOURCE_TABLE_NAME,
    TARGET_TABLE_NAME,
    build_registration_plan,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "将待处理、已有开发者邮箱且邮箱进度非异常的账号加入注册进度"
        )
    )
    parser.add_argument("--metadata", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument(
        "--refresh-metadata", action="store_true", help="执行前刷新本地元数据快照"
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="实际创建远端记录；不指定时只预览计划",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.refresh_metadata:
            refresh_metadata(output_path=args.metadata)
        operations = AndroidAccountOperations.from_metadata(args.metadata)
        source_table = operations.resolve_table(SOURCE_TABLE_NAME)
        email_progress_table = operations.resolve_table(EMAIL_PROGRESS_TABLE_NAME)
        target_table = operations.resolve_table(TARGET_TABLE_NAME)
        plan = build_registration_plan(
            source_table,
            email_progress_table,
            target_table,
            operations.list_records(SOURCE_TABLE_NAME),
            operations.list_records(EMAIL_PROGRESS_TABLE_NAME),
            operations.list_records(TARGET_TABLE_NAME),
        )
        created_count = 0
        if args.apply and plan.candidates:
            created = operations.create_records(
                TARGET_TABLE_NAME, [candidate.fields for candidate in plan.candidates]
            )
            created_count = len(created)
        result = {
            "source_table": SOURCE_TABLE_NAME,
            "email_progress_table": EMAIL_PROGRESS_TABLE_NAME,
            "target_table": TARGET_TABLE_NAME,
            "candidate_count": len(plan.candidates),
            "duplicate_count": plan.duplicate_count,
            "missing_email_count": plan.missing_email_count,
            "missing_email_progress_count": plan.missing_email_progress_count,
            "invalid_email_progress_count": plan.invalid_email_progress_count,
            "created_count": created_count,
            "applied": args.apply,
            "candidates": [
                {
                    "谷歌账号系列": candidate.account_series,
                    "邮箱整体状态": list(candidate.email_progress_statuses),
                    "source_record_id": candidate.source_record_id,
                    "新增到注册进度": {
                        "关联": candidate.source_record_id,
                        "前期准备": "未准备好",
                    },
                }
                for candidate in plan.candidates
            ],
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (FeishuApiError, OSError, ValueError, TableNotFoundError) as exc:
        print(f"注册进度新增失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
