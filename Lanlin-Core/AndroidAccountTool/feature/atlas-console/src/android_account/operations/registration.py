from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Iterable

from ..validation import is_empty, readable_primary_value


SOURCE_TABLE_NAME = "谷歌开发者账号池子"
EMAIL_PROGRESS_TABLE_NAME = "邮箱进度表"
TARGET_TABLE_NAME = "注册进度"
SOURCE_STATUS_FIELD = "账号状态"
SOURCE_EMAIL_FIELD = "开发者邮箱"
EMAIL_PROGRESS_LINK_FIELD = "映射谷歌账号"
EMAIL_PROGRESS_STATUS_FIELD = "整体状态"
TARGET_LINK_FIELD = "关联"
TARGET_PREPARATION_FIELD = "前期准备"
PENDING_STATUS = "待处理"
ABNORMAL_STATUS = "异常"
NOT_READY_OPTION = "未准备好"


@dataclass(frozen=True)
class RegistrationCandidate:
    """One source record that can be added to 注册进度."""

    source_record_id: str
    account_series: str
    email_progress_statuses: tuple[str, ...]
    fields: dict[str, Any]


@dataclass(frozen=True)
class RegistrationPlan:
    candidates: tuple[RegistrationCandidate, ...]
    duplicate_count: int
    missing_email_count: int
    missing_email_progress_count: int
    invalid_email_progress_count: int


def _tokens(value: Any) -> set[str]:
    if isinstance(value, list):
        result: set[str] = set()
        for item in value:
            result.update(_tokens(item))
        return result
    if isinstance(value, dict):
        result: set[str] = set()
        for key in ("id", "record_id", "name", "text", "value", "option"):
            if key in value:
                result.update(_tokens(value[key]))
        return result
    if value is None:
        return set()
    return {str(value).strip().casefold()}


def _option_aliases(field: dict[str, Any], option_name: str) -> set[str]:
    aliases = {option_name.strip().casefold()}
    for option in (field.get("property") or {}).get("options", []):
        if str(option.get("name", "")).strip().casefold() == option_name.casefold():
            aliases.add(str(option.get("id", "")).strip().casefold())
    return {item for item in aliases if item}


def _option_value(field: dict[str, Any], option_name: str) -> str:
    for option in (field.get("property") or {}).get("options", []):
        if str(option.get("name", "")).strip().casefold() == option_name.casefold():
            return str(option.get("name", "")).strip()
    raise ValueError(f"字段 {field.get('field_name', '')} 缺少单选项：{option_name}")


def _option_display_values(field: dict[str, Any], value: Any) -> set[str]:
    tokens = _tokens(value)
    names = {
        str(option.get("name", "")).strip()
        for option in (field.get("property") or {}).get("options", [])
        if str(option.get("name", "")).strip().casefold() in tokens
        or str(option.get("id", "")).strip().casefold() in tokens
    }
    return {name for name in names if name} or {readable_primary_value(value)}


def _linked_record_ids(value: Any) -> set[str]:
    if isinstance(value, list):
        result: set[str] = set()
        for item in value:
            result.update(_linked_record_ids(item))
        return result
    if isinstance(value, dict):
        result: set[str] = set()
        for key in ("record_id", "record_ids", "id"):
            if key in value:
                result.update(_linked_record_ids(value[key]))
        return result
    if value is None:
        return set()
    return {str(value).strip()}


def _require_field(table: dict[str, Any], field_name: str) -> dict[str, Any]:
    field = next(
        (item for item in table.get("fields", []) if item.get("field_name") == field_name),
        None,
    )
    if field is None:
        raise ValueError(f"{table.get('name', '目标表')} 中不存在字段：{field_name}")
    return field


def _existing_link_ids(
    target_records: Iterable[dict[str, Any]], link_field_name: str
) -> set[str]:
    linked: set[str] = set()
    for record in target_records:
        linked.update(
            _linked_record_ids(record.get("fields", {}).get(link_field_name))
        )
    return linked


def _eligible_email_progress(
    email_progress_table: dict[str, Any],
    email_progress_records: Iterable[dict[str, Any]],
) -> tuple[set[str], dict[str, set[str]]]:
    _require_field(email_progress_table, EMAIL_PROGRESS_LINK_FIELD)
    status_field = _require_field(email_progress_table, EMAIL_PROGRESS_STATUS_FIELD)
    abnormal_values = _option_aliases(status_field, ABNORMAL_STATUS)
    linked_ids: set[str] = set()
    eligible_statuses: dict[str, set[str]] = {}
    for record in email_progress_records:
        fields = record.get("fields", {})
        source_ids = _linked_record_ids(fields.get(EMAIL_PROGRESS_LINK_FIELD))
        linked_ids.update(source_ids)
        status = fields.get(EMAIL_PROGRESS_STATUS_FIELD)
        status_tokens = _tokens(status)
        if not status_tokens or abnormal_values.intersection(status_tokens):
            continue
        display_statuses = _option_display_values(status_field, status)
        for source_id in source_ids:
            eligible_statuses.setdefault(source_id, set()).update(display_statuses)
    return linked_ids, eligible_statuses


def build_registration_plan(
    source_table: dict[str, Any],
    email_progress_table: dict[str, Any],
    target_table: dict[str, Any],
    source_records: Iterable[dict[str, Any]],
    email_progress_records: Iterable[dict[str, Any]],
    target_records: Iterable[dict[str, Any]],
) -> RegistrationPlan:
    """Build an idempotent create plan without making any remote changes."""
    status_field = _require_field(source_table, SOURCE_STATUS_FIELD)
    _require_field(source_table, SOURCE_EMAIL_FIELD)
    _require_field(target_table, TARGET_LINK_FIELD)
    preparation_field = _require_field(target_table, TARGET_PREPARATION_FIELD)

    pending_values = _option_aliases(status_field, PENDING_STATUS)
    preparation_option = _option_value(preparation_field, NOT_READY_OPTION)
    primary_field = next(
        (field for field in source_table.get("fields", []) if field.get("is_primary")),
        None,
    )
    if primary_field is None:
        raise ValueError(f"{source_table.get('name', SOURCE_TABLE_NAME)} 缺少主字段")
    primary_field_name = str(primary_field["field_name"])

    existing_ids = _existing_link_ids(target_records, TARGET_LINK_FIELD)
    email_progress_ids, eligible_progress = _eligible_email_progress(
        email_progress_table, email_progress_records
    )
    candidates: list[RegistrationCandidate] = []
    duplicate_count = 0
    missing_email_count = 0
    missing_email_progress_count = 0
    invalid_email_progress_count = 0
    for record in source_records:
        record_id = str(record.get("record_id", "")).strip()
        if not record_id:
            raise ValueError("来源记录缺少 record_id，无法建立关联")
        fields = record.get("fields", {})
        if not pending_values.intersection(_tokens(fields.get(SOURCE_STATUS_FIELD))):
            continue
        if is_empty(fields.get(SOURCE_EMAIL_FIELD)):
            missing_email_count += 1
            continue
        if record_id not in email_progress_ids:
            missing_email_progress_count += 1
            continue
        if record_id not in eligible_progress:
            invalid_email_progress_count += 1
            continue
        if record_id in existing_ids:
            duplicate_count += 1
            continue
        candidates.append(
            RegistrationCandidate(
                source_record_id=record_id,
                account_series=readable_primary_value(fields.get(primary_field_name)),
                email_progress_statuses=tuple(sorted(eligible_progress[record_id])),
                fields={
                    TARGET_LINK_FIELD: [record_id],
                    TARGET_PREPARATION_FIELD: preparation_option,
                },
            )
        )
        existing_ids.add(record_id)
    return RegistrationPlan(
        tuple(candidates),
        duplicate_count,
        missing_email_count,
        missing_email_progress_count,
        invalid_email_progress_count,
    )
