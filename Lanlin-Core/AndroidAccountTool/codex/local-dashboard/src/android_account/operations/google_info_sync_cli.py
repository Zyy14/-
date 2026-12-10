from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from feishu import FeishuApiError

from ..metadata import DEFAULT_OUTPUT_PATH, refresh_metadata
from .core import AndroidAccountOperations, TableNotFoundError
from .google_info_sync import (
    ACCOUNT_INFO_FIELD_MAPPING,
    ACCOUNT_INFO_LINK_FIELD,
    ACCOUNT_INFO_PRIMARY_FIELD,
    ACCOUNT_INFO_TABLE_NAME,
    EMAIL_PROGRESS_LINK_FIELD,
    EMAIL_PROGRESS_PASSWORD_FIELD,
    EMAIL_PROGRESS_TABLE_NAME,
    GMAIL_POOL_LINK_FIELD,
    GMAIL_POOL_PASSWORD_FIELD,
    GMAIL_POOL_TABLE_NAME,
    build_google_info_sync_plan,
)


SENSITIVE_PLACEHOLDER = "[将回填]"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description=(
            "从邮箱进度表回填谷歌账号信息表的截图/2FA/备用码/辅助邮箱，"
            "以及回填 Gmail 池子的新密码"
        )
    )
    parser.add_argument(
        "--metadata", type=Path, default=DEFAULT_OUTPUT_PATH, help="本地元数据快照"
    )
    parser.add_argument(
        "--refresh-metadata", action="store_true", help="执行前刷新元数据快照"
    )
    parser.add_argument(
        "--include-sensitive",
        action="store_true",
        help="预览中显示将写入的真实字段值；默认只显示占位符，不显示明文",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="实际写入谷歌账号信息表和 Gmail 池子；不指定时只预览计划",
    )
    return parser


def _email_progress_field_names() -> list[str]:
    fields = [EMAIL_PROGRESS_LINK_FIELD, EMAIL_PROGRESS_PASSWORD_FIELD] + [
        source_field for source_field, _ in ACCOUNT_INFO_FIELD_MAPPING
    ]
    return list(dict.fromkeys(fields))


def _account_info_field_names() -> list[str]:
    fields = [ACCOUNT_INFO_LINK_FIELD, ACCOUNT_INFO_PRIMARY_FIELD] + [
        target_field for _, target_field in ACCOUNT_INFO_FIELD_MAPPING
    ]
    return list(dict.fromkeys(fields))


def _redact(value: Any, include_sensitive: bool) -> Any:
    return value if include_sensitive else SENSITIVE_PLACEHOLDER


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.refresh_metadata:
            refresh_metadata(output_path=args.metadata)
        operations = AndroidAccountOperations.from_metadata(args.metadata)
        account_info_table = operations.resolve_table(ACCOUNT_INFO_TABLE_NAME)
        plan = build_google_info_sync_plan(
            account_info_table,
            operations.list_records(
                EMAIL_PROGRESS_TABLE_NAME,
                field_names=_email_progress_field_names(),
            ),
            operations.list_records(
                ACCOUNT_INFO_TABLE_NAME,
                field_names=_account_info_field_names(),
            ),
            operations.list_records(
                GMAIL_POOL_TABLE_NAME,
                field_names=[GMAIL_POOL_LINK_FIELD, GMAIL_POOL_PASSWORD_FIELD],
            ),
        )

        account_info_updated_count = 0
        password_updated_count = 0
        if args.apply:
            if plan.account_info_updates:
                updated = operations.update_records(
                    ACCOUNT_INFO_TABLE_NAME,
                    [item.record for item in plan.account_info_updates],
                )
                account_info_updated_count = len(updated)
            if plan.password_updates:
                updated = operations.update_records(
                    GMAIL_POOL_TABLE_NAME,
                    [item.record for item in plan.password_updates],
                )
                password_updated_count = len(updated)

        result = {
            "email_progress_table": EMAIL_PROGRESS_TABLE_NAME,
            "account_info_table": ACCOUNT_INFO_TABLE_NAME,
            "gmail_pool_table": GMAIL_POOL_TABLE_NAME,
            "account_info_update_count": len(plan.account_info_updates),
            "password_update_count": len(plan.password_updates),
            "missing_pool_link_count": plan.missing_pool_link_count,
            "missing_account_info_count": plan.missing_account_info_count,
            "duplicate_account_info_count": plan.duplicate_account_info_count,
            "already_filled_field_count": plan.already_filled_field_count,
            "missing_gmail_count": plan.missing_gmail_count,
            "duplicate_gmail_count": plan.duplicate_gmail_count,
            "password_already_filled_count": plan.password_already_filled_count,
            "account_info_updated_count": account_info_updated_count,
            "password_updated_count": password_updated_count,
            "applied": args.apply,
            "account_info_updates": [
                {
                    "谷歌账号系列": item.account_series,
                    "account_info_record_id": item.account_info_record_id,
                    "email_progress_record_id": item.email_progress_record_id,
                    "fields": {
                        field_name: _redact(value, args.include_sensitive)
                        for field_name, value in item.changed_fields.items()
                    },
                }
                for item in plan.account_info_updates
            ],
            "password_updates": [
                {
                    "谷歌账号系列": item.account_series,
                    "gmail_record_id": item.gmail_record_id,
                    "email_progress_record_id": item.email_progress_record_id,
                    "新密码": _redact(item.new_password, args.include_sensitive),
                }
                for item in plan.password_updates
            ],
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (FeishuApiError, OSError, ValueError, TableNotFoundError) as exc:
        print(f"谷歌账号信息回填失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
