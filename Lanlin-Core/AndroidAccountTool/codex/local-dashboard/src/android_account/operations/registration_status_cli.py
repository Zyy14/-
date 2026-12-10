from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from feishu import FeishuApiError

from ..metadata import DEFAULT_OUTPUT_PATH, refresh_metadata
from .core import AndroidAccountOperations, TableNotFoundError
from .registration import (
    SOURCE_STATUS_FIELD,
    SOURCE_TABLE_NAME,
    TARGET_LINK_FIELD,
    TARGET_TABLE_NAME,
)
from .registration_status import (
    REGISTRATION_PROGRESS_FIELD,
    SOURCE_PRIMARY_FIELD,
    build_registration_status_sync_plan,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="根据注册进度，预览或更新仍为待处理的开发者账号状态"
    )
    parser.add_argument(
        "--metadata",
        type=Path,
        default=DEFAULT_OUTPUT_PATH,
        help="本地元数据快照",
    )
    parser.add_argument(
        "--refresh-metadata",
        action="store_true",
        help="执行前刷新元数据快照",
    )
    parser.add_argument(
        "--apply",
        action="store_true",
        help="实际更新飞书账号状态；不指定时只预览计划",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        if args.refresh_metadata:
            refresh_metadata(output_path=args.metadata)
        operations = AndroidAccountOperations.from_metadata(args.metadata)
        source_table = operations.resolve_table(SOURCE_TABLE_NAME)
        registration_table = operations.resolve_table(TARGET_TABLE_NAME)
        plan = build_registration_status_sync_plan(
            source_table,
            registration_table,
            operations.list_records(
                SOURCE_TABLE_NAME,
                field_names=[SOURCE_PRIMARY_FIELD, SOURCE_STATUS_FIELD],
            ),
            operations.list_records(
                TARGET_TABLE_NAME,
                field_names=[TARGET_LINK_FIELD, REGISTRATION_PROGRESS_FIELD],
            ),
        )
        updated_count = 0
        if args.apply and plan.updates:
            updated = operations.update_records(
                SOURCE_TABLE_NAME, [item.record for item in plan.updates]
            )
            updated_count = len(updated)
        result = {
            "source_table": SOURCE_TABLE_NAME,
            "registration_table": TARGET_TABLE_NAME,
            "candidate_count": len(plan.updates),
            "unstarted_count": plan.unstarted_count,
            "non_pending_count": plan.non_pending_count,
            "missing_link_count": plan.missing_link_count,
            "missing_source_count": plan.missing_source_count,
            "duplicate_registration_count": plan.duplicate_registration_count,
            "unknown_progress_count": plan.unknown_progress_count,
            "updated_count": updated_count,
            "applied": args.apply,
            "updates": [
                {
                    "谷歌账号系列": item.account_series,
                    "注册进度": item.registration_progress,
                    "账号状态": {
                        "from": item.current_account_status,
                        "to": item.target_account_status,
                    },
                    "source_record_id": item.source_record_id,
                    "registration_record_id": item.registration_record_id,
                }
                for item in plan.updates
            ],
        }
        print(json.dumps(result, ensure_ascii=False, indent=2))
        return 0
    except (FeishuApiError, OSError, ValueError, TableNotFoundError) as exc:
        print(f"注册进度状态同步失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
