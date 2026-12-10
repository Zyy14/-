from __future__ import annotations

from collections import Counter
from typing import Any


def _value(record: dict[str, Any], *names: str) -> Any:
    fields = record.get("fields", record)
    for name in names:
        if name in fields and fields[name] not in (None, "", []):
            return fields[name]
    return None


def normalize_email_status(value: Any) -> str:
    text = str(value or "").strip()
    if any(x in text for x in ("风控", "不可用", "失败")):
        return "不可用"
    if "第一天" in text and "通过" in text:
        return "检查中"
    if "第二天" in text and "通过" in text:
        return "可用"
    if any(x in text for x in ("完成", "通过", "可用", "正常")):
        return "可用"
    if any(x in text for x in ("检查", "进行")):
        return "检查中"
    return "未建检查记录" if not text else "异常"


def summarize(payload: dict[str, Any]) -> dict[str, Any]:
    tables = payload.get("tables", [])
    counts: Counter[str] = Counter()
    quality: list[dict[str, str]] = []
    for table in tables:
        name = str(table.get("name", table.get("table_name", "未命名表")))
        records = table.get("records", [])
        counts["records"] += len(records)
        lname = name.lower()
        if "gmail" in name.lower() or "邮箱" in name:
            for record in records:
                counts[f"email:{normalize_email_status(_value(record, '验收状态（系统）', '整体状态', '是否可用'))}"] += 1
        if "ip" in lname or "住宅" in name:
            for record in records:
                raw = _value(record, "邮箱占用状态（系统）", "是否可用")
                state = str(raw or "未设置")
                counts[f"ip:{state}"] += 1
        primary_values = [_value(record, "账号", "邮箱", "IP", "名称") for record in records]
        duplicates = [value for value, amount in Counter(str(v) for v in primary_values if v).items() if amount > 1]
        if duplicates:
            quality.append({"table": name, "issue": "主字段重复", "count": str(sum(primary_values.count(v) for v in duplicates))})
    return {"table_count": len(tables), "record_count": counts["records"], "counts": dict(counts), "quality": quality}


def migration_preview(payload: dict[str, Any]) -> dict[str, Any]:
    from .projection import build_projection

    summary = summarize(payload)
    data = build_projection(payload)
    unmatched = sum(item["state"] == "未建检查记录" for item in data["emails"])
    historical = sum(item["state"].startswith("历史") for item in data["emails"])
    manual = sum(item["state"] in ("异常", "待确认") for item in data["emails"])
    over_limit = sum(item["state"] == "超限异常" for item in data["ips"])
    return {"status": "preview", "table_count": summary["table_count"], "record_count": summary["record_count"],
            "matched": len(data["emails"]) - unmatched, "unmatched": unmatched, "historical": historical,
            "manual_review": manual, "ip_over_limit": over_limit, "anomalies": summary["quality"]}
