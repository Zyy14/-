from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable

from ..validation import is_empty, readable_primary_value
from .registration import (
    PENDING_STATUS,
    SOURCE_STATUS_FIELD,
    SOURCE_TABLE_NAME,
    TARGET_LINK_FIELD,
    TARGET_TABLE_NAME,
    _linked_record_ids,
    _option_aliases,
    _option_display_values,
    _option_value,
    _require_field,
    _tokens,
)


REGISTRATION_PROGRESS_FIELD = "当前进度"
SOURCE_PRIMARY_FIELD = "谷歌账号系列"
NOT_STARTED_PROGRESS = "未开始"
IN_PROGRESS_STATUS = "申请开发者中"
COMPLETED_STATUS = "已注册开发者"
FAILED_STATUS = "申述阶段"

PROGRESS_STATUS_MAPPING = {
    "完成开发者验证": IN_PROGRESS_STATUS,
    "完成官网验证": IN_PROGRESS_STATUS,
    "完成手机号验证": IN_PROGRESS_STATUS,
    "账号验证中": IN_PROGRESS_STATUS,
    "已完成": COMPLETED_STATUS,
    "注册失败": FAILED_STATUS,
}


@dataclass(frozen=True)
class RegistrationStatusUpdate:
    source_record_id: str
    registration_record_id: str
    account_series: str
    registration_progress: str
    current_account_status: str
    target_account_status: str

    @property
    def record(self) -> dict[str, Any]:
        return {
            "record_id": self.source_record_id,
            "fields": {SOURCE_STATUS_FIELD: self.target_account_status},
        }


@dataclass(frozen=True)
class RegistrationStatusSyncPlan:
    updates: tuple[RegistrationStatusUpdate, ...]
    unstarted_count: int
    non_pending_count: int
    missing_link_count: int
    missing_source_count: int
    duplicate_registration_count: int
    unknown_progress_count: int


def _single_display_value(field: dict[str, Any], value: Any) -> str:
    if is_empty(value):
        return ""
    display_values = _option_display_values(field, value)
    return next(iter(display_values)) if len(display_values) == 1 else ""


def build_registration_status_sync_plan(
    source_table: dict[str, Any],
    registration_table: dict[str, Any],
    source_records: Iterable[dict[str, Any]],
    registration_records: Iterable[dict[str, Any]],
) -> RegistrationStatusSyncPlan:
    """Plan status updates without changing remote records."""
    source_status_field = _require_field(source_table, SOURCE_STATUS_FIELD)
    _require_field(registration_table, TARGET_LINK_FIELD)
    progress_field = _require_field(
        registration_table, REGISTRATION_PROGRESS_FIELD
    )

    pending_aliases = _option_aliases(source_status_field, PENDING_STATUS)
    not_started_aliases = _option_aliases(progress_field, NOT_STARTED_PROGRESS)
    target_status_values = {
        status: _option_value(source_status_field, status)
        for status in set(PROGRESS_STATUS_MAPPING.values())
    }
    primary_field = next(
        (field for field in source_table.get("fields", []) if field.get("is_primary")),
        None,
    )
    if primary_field is None:
        table_name = source_table.get("name", SOURCE_TABLE_NAME)
        raise ValueError(f"{table_name} 缺少主字段")
    primary_field_name = str(primary_field["field_name"])

    sources: dict[str, dict[str, Any]] = {}
    for source in source_records:
        record_id = str(source.get("record_id", "")).strip()
        if not record_id:
            raise ValueError("来源记录缺少 record_id，无法同步状态")
        sources[record_id] = source

    registrations_by_source: dict[str, list[dict[str, Any]]] = defaultdict(list)
    missing_link_count = 0
    for registration in registration_records:
        linked_ids = _linked_record_ids(
            registration.get("fields", {}).get(TARGET_LINK_FIELD)
        )
        if len(linked_ids) != 1:
            missing_link_count += 1
            continue
        registrations_by_source[next(iter(linked_ids))].append(registration)

    updates: list[RegistrationStatusUpdate] = []
    unstarted_count = 0
    non_pending_count = 0
    missing_source_count = 0
    duplicate_registration_count = 0
    unknown_progress_count = 0
    for source_id, registrations in registrations_by_source.items():
        if len(registrations) != 1:
            duplicate_registration_count += len(registrations)
            continue
        source = sources.get(source_id)
        if source is None:
            missing_source_count += 1
            continue
        registration = registrations[0]
        registration_fields = registration.get("fields", {})
        progress_value = registration_fields.get(REGISTRATION_PROGRESS_FIELD)
        progress_tokens = _tokens(progress_value)
        if not progress_tokens or not_started_aliases.intersection(progress_tokens):
            unstarted_count += 1
            continue
        progress = _single_display_value(progress_field, progress_value)
        target_status_name = PROGRESS_STATUS_MAPPING.get(progress)
        if target_status_name is None:
            unknown_progress_count += 1
            continue

        source_fields = source.get("fields", {})
        current_status_value = source_fields.get(SOURCE_STATUS_FIELD)
        if not pending_aliases.intersection(_tokens(current_status_value)):
            non_pending_count += 1
            continue
        current_status = _single_display_value(
            source_status_field, current_status_value
        ) or readable_primary_value(current_status_value)
        updates.append(
            RegistrationStatusUpdate(
                source_record_id=source_id,
                registration_record_id=str(registration.get("record_id", "")).strip(),
                account_series=readable_primary_value(
                    source_fields.get(primary_field_name)
                ),
                registration_progress=progress,
                current_account_status=current_status,
                target_account_status=target_status_values[target_status_name],
            )
        )

    return RegistrationStatusSyncPlan(
        updates=tuple(updates),
        unstarted_count=unstarted_count,
        non_pending_count=non_pending_count,
        missing_link_count=missing_link_count,
        missing_source_count=missing_source_count,
        duplicate_registration_count=duplicate_registration_count,
        unknown_progress_count=unknown_progress_count,
    )
