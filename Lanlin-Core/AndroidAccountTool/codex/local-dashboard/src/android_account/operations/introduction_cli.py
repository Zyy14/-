from __future__ import annotations

import argparse
import json
import sys
import time
from collections import Counter
from pathlib import Path
from typing import Any

from feishu import FeishuApiError

from ..metadata import DEFAULT_OUTPUT_PATH, refresh_metadata
from ..validation import is_empty
from .core import AndroidAccountOperations, TableNotFoundError
from .introduction_generation import (
    DEFAULT_CONFIG_PATH,
    IntroductionGenerationError,
    OpenAIIntroductionClient,
    generate_distinct_introduction,
    load_generation_config,
)
from .introductions import (
    ACCOUNT_INFO_TABLE_NAME,
    DEFAULT_CACHE_PATH,
    INTRODUCTION_FIELD,
    IntroductionSelection,
    MATERIAL_ACCOUNT_LINK_FIELD,
    MATERIAL_TABLE_NAME,
    MATERIAL_USER_FIELD,
    REGISTRATION_ACCOUNT_LINK_FIELD,
    REGISTRATION_TABLE_NAME,
    append_cache_entry,
    assess_similarity,
    cache_history,
    cached_content,
    content_hash,
    existing_introductions,
    assess_opening_similarity,
    load_introduction_cache,
    save_introduction_cache,
    select_introduction_targets,
    validate_generated_content,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="为注册进度中尚未填写介绍的账号生成差异化开发者自我介绍"
    )
    parser.add_argument("--metadata", type=Path, default=DEFAULT_OUTPUT_PATH)
    parser.add_argument("--config", type=Path, default=DEFAULT_CONFIG_PATH)
    parser.add_argument("--cache", type=Path, default=DEFAULT_CACHE_PATH)
    parser.add_argument("--refresh-metadata", action="store_true")
    parser.add_argument(
        "--series",
        nargs="+",
        metavar="SERIES",
        help="只处理指定的账号系列（可指定多个，如 --series GG-110 GG-111）",
    )
    parser.add_argument(
        "--limit", type=int, default=10, help="本次最多处理多少个账号（默认：10）"
    )
    parser.add_argument(
        "--list-only", action="store_true", help="只列出待生成账号，不调用模型"
    )
    parser.add_argument(
        "--regenerate", action="store_true", help="忽略同账号的已通过缓存并重新生成"
    )
    parser.add_argument(
        "--apply", action="store_true", help="将通过检查的文案写入飞书"
    )
    return parser


def _list_result(selection: Any, limit: int) -> dict[str, Any]:
    reason_counts = Counter(item.reason for item in selection.skipped)
    targets = selection.targets[:limit]
    return {
        "eligible_count": len(selection.targets),
        "selected_count": len(targets),
        "skipped_count": len(selection.skipped),
        "skipped_reasons": dict(sorted(reason_counts.items())),
        "targets": [
            {
                "account_series": target.account_series,
                "developer_name": target.developer_name,
                "language": target.language,
            }
            for target in targets
        ],
    }


def _read_remote_records(
    operations: AndroidAccountOperations,
    table_name: str,
    field_names: list[str],
) -> list[dict[str, Any]]:
    last_error: Exception | None = None
    for attempt in range(4):
        try:
            return operations.list_records(table_name, field_names=field_names)
        except (FeishuApiError, TimeoutError, OSError) as exc:
            last_error = exc
            transient = "1254607" in str(exc) or "timed out" in str(exc).casefold()
            if not transient or attempt == 3:
                raise
            time.sleep(2**attempt)
    raise RuntimeError(f"读取 {table_name} 失败：{last_error}")


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.limit < 1:
        print("开发者介绍生成失败：limit 必须大于 0", file=sys.stderr)
        return 2
    try:
        if args.refresh_metadata:
            refresh_metadata(output_path=args.metadata)
        operations = AndroidAccountOperations.from_metadata(args.metadata)
        registration_records = _read_remote_records(
            operations, REGISTRATION_TABLE_NAME, [REGISTRATION_ACCOUNT_LINK_FIELD]
        )
        account_records = _read_remote_records(
            operations,
            ACCOUNT_INFO_TABLE_NAME,
            ["谷歌账号系列", "关联账号", INTRODUCTION_FIELD],
        )
        material_records = _read_remote_records(
            operations,
            MATERIAL_TABLE_NAME,
            [MATERIAL_ACCOUNT_LINK_FIELD, MATERIAL_USER_FIELD],
        )
        selection = select_introduction_targets(
            registration_records, account_records, material_records
        )
        if args.series:
            series_set = set(args.series)
            filtered_targets = tuple(
                t for t in selection.targets if t.account_series in series_set
            )
            selection = IntroductionSelection(filtered_targets, selection.skipped)
        if args.list_only:
            print(
                json.dumps(
                    _list_result(selection, args.limit), ensure_ascii=False, indent=2
                )
            )
            return 0

        config = load_generation_config(args.config)
        cache = load_introduction_cache(args.cache)
        history = existing_introductions(account_records) + cache_history(cache)
        results: list[dict[str, Any]] = []
        write_candidates: list[dict[str, Any]] = []
        batch_history: list[str] = []
        client: OpenAIIntroductionClient | None = None
        for target in selection.targets[: args.limit]:
            entry = (
                None
                if args.regenerate
                else cached_content(cache, target, config["prompt_version"])
            )
            if entry:
                content = str(entry["content"])
                other_history = list(history)
                matching_indices = [
                    index
                    for index, item in enumerate(other_history)
                    if content_hash(item) == content_hash(content)
                ]
                if matching_indices:
                    other_history.pop(matching_indices[-1])
                refreshed = assess_similarity(content, other_history)
                opening_refreshed = assess_opening_similarity(content, batch_history)
                quality_errors = validate_generated_content(
                    content, target.developer_name, target.language
                )
                if (
                    refreshed.accepted
                    and opening_refreshed.accepted
                    and not quality_errors
                ):
                    assessment = refreshed
                    source = "cache"
                    attempt = 0
                    profile = {}
                else:
                    entry = None
            if not entry:
                if client is None:
                    client = OpenAIIntroductionClient(model=config["model"])
                try:
                    generated = generate_distinct_introduction(
                        target,
                        history,
                        config,
                        client,
                        opening_history=batch_history,
                    )
                except IntroductionGenerationError as exc:
                    results.append(
                        {
                            "account_series": target.account_series,
                            "developer_name": target.developer_name,
                            "language": target.language,
                            "status": "failed",
                            "reason": str(exc),
                        }
                    )
                    continue
                content = generated.content
                assessment = generated.assessment
                attempt = generated.attempt
                profile = generated.profile
                source = "generated"
                append_cache_entry(
                    cache,
                    target,
                    config["prompt_version"],
                    content,
                    assessment,
                    model=client.model,
                )
                save_introduction_cache(cache, args.cache)
                history.append(content)
            write_candidates.append(
                {
                    "record_id": target.account_record_id,
                    "fields": {INTRODUCTION_FIELD: content},
                }
            )
            batch_history.append(content)
            results.append(
                {
                    "account_series": target.account_series,
                    "developer_name": target.developer_name,
                    "language": target.language,
                    "status": "ready",
                    "source": source,
                    "attempt": attempt,
                    "similarity_score": assessment.score,
                    "similarity_dimensions": assessment.dimensions,
                    "diversity_profile": profile,
                    "content": content,
                }
            )

        updated_count = 0
        concurrency_skipped = 0
        if args.apply and write_candidates:
            account_table = operations.resolve_table(ACCOUNT_INFO_TABLE_NAME)
            current_records = operations._get_client().batch_get_bitable_records(
                operations.app_token,
                str(account_table["table_id"]),
                [item["record_id"] for item in write_candidates],
            )
            current_by_id = {
                str(record.get("record_id")): record for record in current_records
            }
            safe_updates = []
            for item in write_candidates:
                current = current_by_id.get(item["record_id"], {})
                if not is_empty(
                    current.get("fields", {}).get(INTRODUCTION_FIELD)
                ):
                    concurrency_skipped += 1
                    continue
                safe_updates.append(item)
            updated_count = len(
                operations.update_records(ACCOUNT_INFO_TABLE_NAME, safe_updates)
            )

        summary = _list_result(selection, args.limit)
        summary.update(
            {
                "prompt_version": config["prompt_version"],
                "model": (
                    client.model
                    if client is not None
                    else config["model"]
                ),
                "ready_count": sum(item["status"] == "ready" for item in results),
                "failed_count": sum(item["status"] == "failed" for item in results),
                "updated_count": updated_count,
                "concurrency_skipped_count": concurrency_skipped,
                "applied": args.apply,
                "results": results,
            }
        )
        summary.pop("targets", None)
        print(json.dumps(summary, ensure_ascii=False, indent=2))
        return 0
    except (
        FeishuApiError,
        IntroductionGenerationError,
        OSError,
        ValueError,
        KeyError,
        TableNotFoundError,
    ) as exc:
        print(f"开发者介绍生成失败：{exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
