from __future__ import annotations

from collections import Counter, OrderedDict
from typing import Any, Dict, List, Optional

from .config import module_config
from .values import (
    canonical_token,
    display_text,
    is_eligible_material,
    month_sort_key,
    normalize_option,
    tokens_for_field,
)

FIELD_LABELS = {
    "审核状态2": "审核状态",
    "审核状态": "审核状态",
    "审核状态-映射": "审核状态（映射）",
    "提交id验证的时间": "提交验证时间",
    "开发者注册备注--新": "开发者备注",
    "前期准备-自动判定": "前期准备",
    "关联开发者账号": "关联开发者账号",
    "审核状态（核验）": "审核状态（核验）",
}

GROUP_RULES = [
    (
        "账号与身份",
        [
            "账号",
            "邮箱",
            "2fa",
            "安全等级",
            "手机",
            "辅助邮箱",
            "信用卡",
            "邓白氏",
            "用户信息",
            "操作人员",
            "开发者",
            "Google",
            "Gmail",
        ],
    ),
    (
        "企业资料",
        ["公司", "官网", "域名", "地址", "国家", "信息"],
    ),
    (
        "审核与进度",
        [
            "审核",
            "进度",
            "状态",
            "提审",
            "注册",
            "验证",
            "部署",
            "满足",
            "准备",
            "月份",
            "批次",
            "料子",
        ],
    ),
    (
        "研发物料",
        [
            "应用",
            "包",
            "研发",
            "原料",
            "协议",
            "文档",
            "仓库",
            "代码",
            "密钥",
            "Logo",
            "截图",
            "SHA",
            "隐私",
            "儿童",
            "五图",
        ],
    ),
    ("备注与结果", ["备注", "简介", "说明", "结果", "实验"]),
]

STATUS_PRIORITY = [
    "已提审",
    "过审",
    "被拒",
    "下架",
    "完成商店配置",
    "待配置",
    "暂不提审",
    "账号停用",
]

PROGRESS_PRIORITY = [
    "未开始",
    "账号验证中",
    "完成企业验证",
    "完成官网验证",
    "完成手机号验证",
    "完成开发者验证",
    "完成注册",
    "身份验证失败",
    "注册失败",
    "暂不注册",
]


def field_group(name: str, field_type: str) -> str:
    for group, keywords in GROUP_RULES:
        if any(keyword in name for keyword in keywords):
            return group
    if field_type in {"attachment", "link", "user"}:
        return "关联与附件"
    return "其他信息"


def _option_set(field: Dict[str, Any]) -> List[str]:
    return [str(option) for option in field.get("options", []) if str(option).strip()]


def _sorted_options(
    module: str,
    field: Dict[str, Any],
    counts: Counter,
) -> List[Dict[str, Any]]:
    name = field["name"]
    labels: Dict[str, str] = {}
    values: List[str] = []

    if name in {"审核状态2", "审核状态"}:
        for raw in list(counts.keys()) + _option_set(field):
            normalized = normalize_option(raw)
            if normalized and normalized not in values:
                values.append(normalized)
            labels[normalized] = normalized
        priority = STATUS_PRIORITY
        values.sort(key=lambda value: (priority.index(value) if value in priority else 99, value))
    elif name == "当前进度":
        for raw in _option_set(field) + list(counts.keys()):
            if raw and raw not in values:
                values.append(raw)
        values.sort(
            key=lambda value: (
                PROGRESS_PRIORITY.index(value) if value in PROGRESS_PRIORITY else 99,
                value,
            )
        )
    elif name in {"审核月份", "提审月份", "料子月份"}:
        values = sorted(counts.keys(), key=month_sort_key)
    else:
        for raw in _option_set(field):
            if raw and raw not in values:
                values.append(raw)
        for raw in counts:
            if raw and raw not in values:
                values.append(raw)
        values.sort(key=lambda value: (-counts.get(value, 0), value.casefold()))

    result = []
    for value in values:
        count = counts.get(value, 0)
        if name in {"审核状态2", "审核状态"}:
            count = sum(
                value_count
                for raw, value_count in counts.items()
                if normalize_option(raw) == value
            )
        result.append({"value": value, "label": labels.get(value, value), "count": count})
    return result


def _field_filter_type(
    field: Dict[str, Any],
    options: List[Dict[str, Any]],
    counts: Counter,
) -> str:
    field_type = field.get("type", "text")
    if field_type == "datetime":
        return "date"
    if field_type in {"link", "attachment"}:
        return "select"
    if field_type in {"select", "user", "checkbox"}:
        return "select"
    if field.get("options"):
        return "select"
    if 0 < len([key for key in counts if key]) <= 28:
        longest = max((len(key) for key in counts), default=0)
        if longest <= 48:
            return "select"
    return "text"


def build_metadata(
    module: str,
    stored_meta: Dict[str, Any],
    records: List[Dict[str, Any]],
) -> Dict[str, Any]:
    config = module_config(module)
    raw_fields = stored_meta.get("fields", [])
    field_stats: Dict[str, List[Dict[str, Any]]] = {}
    prepared_fields: List[Dict[str, Any]] = []
    scoped_records = (
        [record for record in records if is_eligible_material(record)]
        if module == "materials"
        else records
    )

    for field in raw_fields:
        name = field["name"]
        counts: Counter = Counter()
        for record in scoped_records:
            for token in tokens_for_field(record, name):
                token = canonical_token(token)
                if not token:
                    continue
                if name in {"审核状态2", "审核状态"}:
                    token = normalize_option(token)
                counts[token] += 1

        if field.get("type") in {"link", "attachment"}:
            present = sum(1 for record in scoped_records if record.get(name))
            counts = Counter(
                {
                    ("已关联" if field["type"] == "link" else "有附件"): present,
                    ("未关联" if field["type"] == "link" else "无附件"): len(scoped_records) - present,
                }
            )
            options = [
                {"value": key, "label": key, "count": value}
                for key, value in counts.items()
            ]
        else:
            options = _sorted_options(module, field, counts)

        if name in {"审核月份", "提审月份"}:
            missing_count = sum(
                1
                for record in scoped_records
                if not tokens_for_field(record, name)
            )
            if missing_count:
                options.append(
                    {
                        "value": "__empty__",
                        "label": "未填写",
                        "count": missing_count,
                    }
                )

        filter_type = _field_filter_type(field, options, counts)
        filter_options = options if filter_type == "select" else []
        field_stats[name] = filter_options
        prepared_fields.append(
            {
                "id": field.get("id"),
                "name": name,
                "label": FIELD_LABELS.get(name, name),
                "type": field.get("type", "text"),
                "group": field_group(name, field.get("type", "text")),
                "filter_type": filter_type,
                "filter_options": filter_options,
                "searchable": name in config["search_fields"],
                "description": field.get("description"),
            }
        )

    fields_by_name = {field["name"]: field for field in prepared_fields}
    fixed_filters = []
    for definition in config["fixed_filters"]:
        field = fields_by_name.get(definition["field"])
        fixed_filters.append(
            {
                **definition,
                "type": field.get("filter_type", "select") if field else "select",
                "options": field.get("filter_options", []) if field else [],
            }
        )

    eligible_records = (
        [record for record in records if is_eligible_material(record)]
        if module == "materials"
        else records
    )

    status_filters = []
    if config.get("status_field"):
        status_field = fields_by_name.get(config["status_field"], {})
        counts_by_value = {
            option["value"]: option["count"]
            for option in status_field.get("filter_options", [])
        }
        status_filters = [
            {
                "value": status,
                "label": status,
                "count": counts_by_value.get(status, 0),
            }
            for status in config.get("status_order", [])
        ]

    return {
        "module": module,
        "title": config["title"],
        "subtitle": config["subtitle"],
        "description": config["description"],
        "view_name": config["view_name"],
        "source_url": config["source_url"],
        "table_id": config["table_id"],
        "view_id": config["view_id"],
        "last_synced_at": stored_meta.get("synced_at"),
        "source_rev": stored_meta.get("source_rev"),
        "record_count": len(records),
        "eligible_record_count": len(eligible_records),
        "default_columns": config["default_columns"],
        "default_sort": config["default_sort"],
        "fixed_filters": fixed_filters,
        "status_filters": status_filters,
        "fields": prepared_fields,
        "field_groups": list(
            OrderedDict.fromkeys(field["group"] for field in prepared_fields)
        ),
    }


def build_field_options(
    module: str,
    stored_meta: Dict[str, Any],
    records: List[Dict[str, Any]],
    field_name: str,
    q: str = "",
    limit: int = 1000,
) -> Dict[str, Any]:
    """Return searchable values for the field-filter workbench.

    Unlike the compact metadata options, this endpoint is allowed to return
    high-cardinality fields such as 账号 or 应用名称.
    """
    config = module_config(module)
    field = next(
        (item for item in stored_meta.get("fields", []) if item.get("name") == field_name),
        None,
    )
    if field is None:
        raise KeyError(field_name)

    scoped_records = (
        [record for record in records if is_eligible_material(record)]
        if module == "materials"
        else records
    )
    field_type = field.get("type", "text")
    counts: Counter = Counter()
    raw_labels: Dict[str, str] = {}
    missing_count = 0

    if field_type in {"link", "attachment"}:
        present = sum(1 for record in scoped_records if record.get(field_name))
        positive = "已关联" if field_type == "link" else "有附件"
        negative = "未关联" if field_type == "link" else "无附件"
        counts[positive] = present
        counts[negative] = len(scoped_records) - present
    else:
        for record in scoped_records:
            tokens = tokens_for_field(record, field_name)
            if not tokens:
                missing_count += 1
                continue
            for token in tokens:
                token = canonical_token(token)
                if not token:
                    continue
                if field_name in {"审核状态2", "审核状态"}:
                    token = normalize_option(token)
                raw_labels.setdefault(token, token)
                counts[token] += 1

    # Keep human-friendly source option order where available.
    schema_options: List[str] = []
    for option in field.get("options", []) or []:
        value = normalize_option(option) if field_name in {"审核状态2", "审核状态"} else str(option)
        if value and value not in schema_options:
            schema_options.append(value)
    if field_name == "当前进度":
        schema_options = [
            "未开始", "账号验证中", "完成企业验证", "完成官网验证",
            "完成手机号验证", "完成开发者验证", "完成注册",
            "身份验证失败", "注册失败", "暂不注册",
        ]
    priority = {value: index for index, value in enumerate(schema_options)}
    if field_name in {"审核月份", "提审月份", "料子月份"}:
        ordered = sorted(counts, key=month_sort_key)
    else:
        ordered = sorted(
            counts,
            key=lambda value: (priority.get(value, 999), -counts[value], value.casefold()),
        )

    keyword = q.strip().casefold()
    items: List[Dict[str, Any]] = []
    for value in ordered:
        if keyword and keyword not in value.casefold():
            continue
        label = raw_labels.get(value, value)
        if field_type == "datetime" and "T" in value:
            label = value[:16].replace("T", " ")
        if field_type in {"date", "datetime"} or len(label) <= 160:
            items.append({"value": value, "label": label, "count": counts[value]})
    if missing_count:
        missing_option = {
            "value": "__empty__",
            "label": "未填写",
            "count": missing_count,
        }
        if not keyword or keyword in "未填写":
            items.append(missing_option)

    total = len(items)
    limited = items[: max(1, min(limit, 1000))]
    return {
        "module": module,
        "field": field_name,
        "field_type": field_type,
        "items": limited,
        "total": total,
        "has_more": total > len(limited),
    }
