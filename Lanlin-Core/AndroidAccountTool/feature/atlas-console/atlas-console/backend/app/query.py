from __future__ import annotations

import math
from collections import Counter
from datetime import datetime
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .config import module_config
from .schemas import FilterCondition, QueryRequest
from .values import (
    canonical_token,
    canonical_tokens,
    display_text,
    has_app_name,
    has_developer_link,
    is_eligible_material,
    is_present,
    material_status_keys,
    natural_sort_key,
    normalize_option,
    normalized_blob,
    tokens_for_field,
)

VALID_OPERATORS = {
    "is_any",
    "is_none",
    "contains",
    "not_contains",
    "is_empty",
    "is_not_empty",
    "before",
    "after",
}


class QueryValidationError(ValueError):
    pass


def _normalize_selected(values: Sequence[str], field_name: str) -> List[str]:
    if field_name in {"审核状态2", "审核状态"}:
        return [normalize_option(value) for value in values]
    return [canonical_token(value) for value in values if canonical_token(value)]


def _condition_tokens(record: Dict[str, Any], field_name: str) -> List[str]:
    tokens = canonical_tokens(record, field_name)
    if field_name in {"审核状态2", "审核状态"}:
        return [normalize_option(token) for token in tokens]
    return tokens


def _matches_condition(
    record: Dict[str, Any],
    condition: FilterCondition,
    field_meta: Optional[Dict[str, Any]] = None,
) -> bool:
    field_name = condition.field
    operator = condition.operator or "is_any"
    if operator not in VALID_OPERATORS:
        raise QueryValidationError(f"不支持的筛选运算符：{operator}")

    tokens = _condition_tokens(record, field_name)
    selected = _normalize_selected(condition.values, field_name)
    text = display_text(record.get(field_name)).casefold()
    field_type = (field_meta or {}).get("type")

    if field_type in {"link", "attachment"}:
        present = is_present(record.get(field_name))
        positive_labels = {"已关联", "有附件"}
        negative_labels = {"未关联", "无附件"}

        def matches_presence(value: str) -> bool:
            if value in positive_labels:
                return present
            if value in negative_labels:
                return not present
            return False

        if operator == "is_any":
            return any(matches_presence(value) for value in selected)
        if operator == "is_none":
            return not any(matches_presence(value) for value in selected)

    if operator == "is_empty":
        return not bool(tokens) or not any(token.strip() for token in tokens)
    if operator == "is_not_empty":
        return bool(tokens) and any(token.strip() for token in tokens)
    if not selected:
        return True

    if operator == "is_any":
        selected_set = {token.casefold() for token in selected}
        return any(token.casefold() in selected_set for token in tokens)
    if operator == "is_none":
        selected_set = {token.casefold() for token in selected}
        return not any(token.casefold() in selected_set for token in tokens)
    if operator == "contains":
        return any(value.casefold() in text for value in selected)
    if operator == "not_contains":
        return all(value.casefold() not in text for value in selected)
    if operator in {"before", "after"}:
        value_text = display_text(record.get(field_name))[:10]
        if not value_text:
            return False
        try:
            value_date = datetime.strptime(value_text[:10], "%Y-%m-%d")
            target = datetime.strptime(selected[0][:10], "%Y-%m-%d")
        except (ValueError, IndexError):
            return False
        return value_date < target if operator == "before" else value_date > target
    return True


def _matches_field_filter(
    record: Dict[str, Any],
    field_filter,
    field_meta: Optional[Dict[str, Any]],
) -> bool:
    values = [str(value) for value in field_filter.values if str(value).strip()]
    if not values:
        return True
    empty_selected = "__empty__" in values
    normal_values = [value for value in values if value != "__empty__"]
    field_type = (field_meta or {}).get("type")
    tokens = _condition_tokens(record, field_filter.field)
    if empty_selected and not tokens:
        return True
    if not normal_values:
        return False
    if field_type in {"link", "attachment"}:
        return _matches_condition(
            record,
            FilterCondition(
                field=field_filter.field,
                operator="is_any",
                values=normal_values,
            ),
            field_meta,
        )
    selected = {canonical_token(value).casefold() for value in normal_values}
    return any(token.casefold() in selected for token in tokens)


def _passes_fixed_filters(
    module: str, record: Dict[str, Any], request: QueryRequest
) -> bool:
    config = module_config(module)

    if module == "registration":
        if request.months:
            months = {canonical_token(value) for value in request.months}
            record_months = set(canonical_tokens(record, "审核月份"))
            if not months.intersection(record_months) and not (
                "__empty__" in months and not record_months
            ):
                return False
        if request.progress:
            progress = {canonical_token(value) for value in request.progress}
            if not progress.intersection(set(canonical_tokens(record, "当前进度"))):
                return False
        return True

    month_field = config.get("month_field")
    if month_field and request.months:
        months = {canonical_token(value) for value in request.months}
        record_months = set(canonical_tokens(record, month_field))
        if not months.intersection(record_months) and not (
            "__empty__" in months and not record_months
        ):
            return False

    if config.get("status_field"):
        if request.statuses:
            statuses = {normalize_option(value) for value in request.statuses}
            if not statuses.intersection(set(material_status_keys(record))):
                return False
    return True


def _sort_records(
    module: str,
    records: List[Dict[str, Any]],
    sort_field: Optional[str],
    sort_direction: str,
) -> List[Dict[str, Any]]:
    config = module_config(module)
    field_name = sort_field or config["default_sort"]
    direction = sort_direction if sort_direction in {"asc", "desc"} else "asc"

    present: List[Tuple[Any, Dict[str, Any]]] = []
    missing: List[Dict[str, Any]] = []
    for record in records:
        raw = record.get(field_name)
        if not is_present(raw):
            missing.append(record)
            continue
        if isinstance(raw, (list, dict)):
            raw = display_text(raw)
        key = natural_sort_key(raw)
        present.append((key, record))

    present.sort(key=lambda item: item[0], reverse=(direction == "desc"))
    return [record for _, record in present] + missing


def _first_status(record: Dict[str, Any], field_name: str) -> str:
    tokens = canonical_tokens(record, field_name)
    return tokens[0] if tokens else ""


def is_available_registration(record: Dict[str, Any]) -> bool:
    config = module_config("registration")
    rule = config["available"]
    progress = _first_status(record, "当前进度")
    if progress not in rule["progress_statuses"]:
        return False
    if progress in config["success_statuses"] or progress in config["failure_statuses"]:
        return False

    prep = _first_status(record, rule["prep_field"])
    return prep == rule["prep_value"]


def matches_registration_category(
    record: Dict[str, Any], category: Optional[str]
) -> bool:
    if not category:
        return True
    config = module_config("registration")
    progress = _first_status(record, "当前进度")
    if category == "success":
        return progress in config["success_statuses"]
    if category == "failure":
        return progress in config["failure_statuses"]
    if category == "available":
        return is_available_registration(record)
    raise QueryValidationError(f"不支持的注册分类：{category}")


def build_registration_stats(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    progress_counts: Counter = Counter()
    for record in records:
        values = canonical_tokens(record, "当前进度")
        if values:
            progress_counts[canonical_token(values[0])] += 1
    completed = progress_counts.get("完成注册", 0)
    config = module_config("registration")
    failure_statuses = list(config.get("failure_statuses", []))
    failure_status_counts = {
        status: progress_counts.get(status, 0) for status in failure_statuses
    }
    needs_attention = sum(failure_status_counts.values())
    success_statuses = list(config.get("success_statuses", []))
    success_status_counts = {
        status: progress_counts.get(status, 0) for status in success_statuses
    }
    success = sum(success_status_counts.values())
    available_records = [
        record for record in records if is_available_registration(record)
    ]
    available = len(available_records)
    available_no_website = sum(
        1 for record in available_records if not is_present(record.get("官网"))
    )
    paused = progress_counts.get("暂不注册", 0)
    total = len(records)
    registered_total = max(
        total - progress_counts.get("未开始", 0) - paused,
        0,
    )
    return {
        "total": total,
        "registered_total": registered_total,
        "success": success,
        "success_statuses": success_statuses,
        "success_status_counts": success_status_counts,
        # "完成注册" is deliberately excluded from success per business rule.
        "completed": completed,
        "in_progress": max(
            total
            - success
            - completed
            - needs_attention
            - paused
            - progress_counts.get("未开始", 0),
            0,
        ),
        "not_started": progress_counts.get("未开始", 0),
        "failure_status_counts": failure_status_counts,
        "needs_attention": needs_attention,
        "available": available,
        "available_no_website": available_no_website,
        "available_with_website": available - available_no_website,
        "paused": paused,
        "progress_counts": dict(progress_counts),
    }


def build_material_stats(records: List[Dict[str, Any]]) -> Dict[str, Any]:
    linked = [record for record in records if has_developer_link(record)]
    eligible = [record for record in records if is_eligible_material(record)]
    status_counts: Counter = Counter()
    for record in eligible:
        for status in material_status_keys(record):
            status_counts[status] += 1

    missing_app = [
        record
        for record in linked
        if not has_app_name(record)
    ]
    rejected_missing_app = sum(
        1 for record in missing_app if "被拒" in material_status_keys(record)
    )
    return {
        "total_records": len(records),
        "linked_total": len(linked),
        "eligible_total": len(eligible),
        "missing_app_total": len(missing_app),
        "rejected_missing_app": rejected_missing_app,
        "submitted": status_counts.get("已提审", 0),
        "approved": status_counts.get("过审", 0),
        "delisted": status_counts.get("下架", 0),
        "rejected": status_counts.get("被拒", 0),
        "status_counts": dict(status_counts),
    }


def query_records(
    module: str,
    all_records: List[Dict[str, Any]],
    request: QueryRequest,
    meta: Dict[str, Any],
) -> Dict[str, Any]:
    config = module_config(module)
    field_names = {field["name"] for field in meta.get("fields", [])}
    field_meta_by_name = {
        field["name"]: field for field in meta.get("fields", [])
    }

    for condition in request.filters:
        if condition.field not in field_names:
            raise QueryValidationError(f"未知筛选字段：{condition.field}")
        if condition.operator not in VALID_OPERATORS:
            raise QueryValidationError(f"不支持的筛选运算符：{condition.operator}")

    for field_filter in request.field_filters:
        if field_filter.field not in field_names:
            raise QueryValidationError(f"未知筛选字段：{field_filter.field}")

    batch_accounts = list(
        dict.fromkeys(
            str(account).strip() for account in request.batch_accounts if str(account).strip()
        )
    )
    batch_requested_set = {account.casefold() for account in batch_accounts}
    batch_found: set = set()
    batch_missing: List[str] = []

    base_records = (
        [record for record in all_records if is_eligible_material(record)]
        if module == "materials"
        else list(all_records)
    )

    base_filtered: List[Dict[str, Any]] = []
    search_text = (request.q or "").strip().casefold()
    if batch_accounts:
        for record in base_records:
            account_tokens = canonical_tokens(record, "账号")
            matched = [
                token for token in account_tokens if token.casefold() in batch_requested_set
            ]
            if not matched:
                continue
            for token in matched:
                batch_found.add(token.casefold())
            base_filtered.append(record)
        batch_missing = [
            account for account in batch_accounts
            if account.casefold() not in batch_found
        ]
    else:
        for record in base_records:
            if not _passes_fixed_filters(module, record, request):
                continue
            if search_text:
                blob = normalized_blob(record, config["search_fields"])
                if search_text not in blob:
                    continue
            if request.filters:
                outcomes = [
                    _matches_condition(
                        record,
                        condition,
                        field_meta_by_name.get(condition.field),
                    )
                    for condition in request.filters
                ]
                matches = all(outcomes) if request.logic == "and" else any(outcomes)
                if not matches:
                    continue
            if request.field_filters:
                outcomes = [
                    _matches_field_filter(
                        record,
                        field_filter,
                        field_meta_by_name.get(field_filter.field),
                    )
                    for field_filter in request.field_filters
                ]
                if not all(outcomes):
                    continue
            base_filtered.append(record)

    if module == "registration":
        stats = build_registration_stats(base_filtered)
    else:
        stats = build_material_stats(all_records)

    filtered = base_filtered
    if not batch_accounts and module == "registration" and request.registration_category:
        filtered = [
            record
            for record in base_filtered
            if matches_registration_category(record, request.registration_category)
        ]

    filtered = _sort_records(
        module,
        filtered,
        request.sort_field or config["default_sort"],
        request.sort_direction,
    )

    page_size = max(5, min(int(request.page_size or 20), 100))
    total = len(filtered)
    total_pages = max(1, math.ceil(total / page_size))
    page = max(1, min(int(request.page or 1), total_pages))
    start = (page - 1) * page_size
    page_records = filtered[start : start + page_size]

    items = [
        {"record_id": record.get("record_id"), "values": record}
        for record in page_records
    ]

    return {
        "module": module,
        "items": items,
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": total_pages,
        "stats": stats,
        "batch": {
            "active": bool(batch_accounts),
            "requested": len(batch_accounts),
            "matched_accounts": len(batch_found),
            "matched_records": len(base_filtered),
            "missing_accounts": batch_missing,
        },
        "last_synced_at": meta.get("last_synced_at"),
        "source_rev": meta.get("source_rev"),
    }
