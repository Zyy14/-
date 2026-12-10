from __future__ import annotations

import csv
from collections import Counter
from dataclasses import dataclass
from html import escape
from pathlib import Path
from typing import Any, Iterable

from .field_policy import sanitize_snapshot
from .index import SnapshotIndex, normalize_text
from .projection import build_projection


CATEGORIES = (
    "可自动映射",
    "无法匹配",
    "重复关联",
    "IP超限",
    "状态冲突",
)
_PRIORITY = {category: index for index, category in enumerate(CATEGORIES)}
_DUPLICATE_CODES = {
    "card_multiple_accounts",
    "account_multiple_phone_cards",
    "account_multiple_progress_rows",
    "account_multiple_materials",
}
_LOCATOR_FIELDS = {
    "谷歌开发者账号池子": ("谷歌账号系列",),
    "Gmail池子": ("邮箱",),
    "邮箱检查表": ("编号", "邮箱账号", "提前登录邮箱", "邮箱"),
    "住宅IP管理池": ("ip", "住宅IP信息"),
    "新安卓料子池": ("公司名称", "邓白氏编码"),
    "信用卡": ("发卡地区", "发卡渠道"),
    "手机卡管理": ("盒子编号",),
}


@dataclass(frozen=True)
class MigrationItem:
    table: str
    record_id: str
    locator: str
    category: str
    current_value: str
    target_value: str
    recommended_action: str
    reason: str


@dataclass(frozen=True)
class MigrationPreview:
    counts: dict[str, int]
    items: tuple[MigrationItem, ...]


def _locator(index: SnapshotIndex, table: str, record_id: str) -> str:
    record = index.record(table, record_id)
    if record is not None:
        for field in _LOCATOR_FIELDS.get(table, ()):
            value = normalize_text(index.field(table, record, field))
            if value:
                return value
    return record_id


def _issue_category(issue: dict[str, str]) -> str:
    code = issue.get("code", "")
    message = issue.get("message", "")
    if code in _DUPLICATE_CODES or "关联了多个" in message or "关联了多条" in message or "关联了多张" in message:
        return "重复关联"
    if code.startswith("ambiguous_") or "无法可靠" in message or "缺少可比较" in message:
        return "无法匹配"
    if code == "lifecycle_migration_candidate" or code == "fallback_account_match":
        return "可自动映射"
    return "状态冲突"


def build_migration_preview(
    payload: dict[str, Any],
    *,
    projection: dict[str, Any] | None = None,
) -> MigrationPreview:
    clean = sanitize_snapshot(payload)
    index = SnapshotIndex(clean)
    projected = projection if projection is not None else build_projection(clean)
    selected: dict[tuple[str, str], MigrationItem] = {}

    def add(item: MigrationItem) -> None:
        key = (item.table, item.record_id)
        current = selected.get(key)
        if current is None or _PRIORITY[item.category] > _PRIORITY[current.category]:
            selected[key] = item

    for row in projected["emails"]:
        state = str(row["state"])
        category = "状态冲突" if state in ("异常", "待确认") else "可自动映射"
        action = "人工确认" if category == "状态冲突" else "按建议映射"
        add(
            MigrationItem(
                table="Gmail池子",
                record_id=str(row["record_id"]),
                locator=str(row["email"] or row["record_id"]),
                category=category,
                current_value=state,
                target_value=state,
                recommended_action=action,
                reason=(
                    "旧状态缺少足够证据，不能自动确认"
                    if category == "状态冲突"
                    else "按两天检查证据或兼容状态生成目标验收状态"
                ),
            )
        )

    for row in projected["ips"]:
        state = str(row["state"])
        if state == "超限异常":
            category, action = "IP超限", "人工确认"
            reason = "同一 IP 关联的邮箱检查记录超过两条"
        elif state == "待确认":
            category, action = "状态冲突", "人工确认"
            reason = "IP 基础状态、尝试顺序或关联关系无法可靠回算"
        else:
            category, action = "可自动映射", "按建议映射"
            reason = "按基础可用性、邮箱尝试和账号绑定关系计算"
        add(
            MigrationItem(
                table="住宅IP管理池",
                record_id=str(row["record_id"]),
                locator=str(row["ip"] or row["record_id"]),
                category=category,
                current_value=str(row["base_state"]),
                target_value=state,
                recommended_action=action,
                reason=reason,
            )
        )

    for row in projected["accounts"]:
        raw = str(row["raw_lifecycle"])
        target = str(row["lifecycle"])
        if raw == target:
            continue
        category = "状态冲突" if raw == "注册官网阶段" else "可自动映射"
        add(
            MigrationItem(
                table="谷歌开发者账号池子",
                record_id=str(row["record_id"]),
                locator=str(row["account"] or row["record_id"]),
                category=category,
                current_value=raw,
                target_value=target,
                recommended_action=(
                    "人工确认" if category == "状态冲突" else "按建议映射"
                ),
                reason=(
                    "注册官网阶段有实际记录时需要确认已完成的准备事项"
                    if category == "状态冲突"
                    else "旧准备阶段统一映射为准备状态"
                ),
            )
        )

    for issue in projected["quality"]:
        table = str(issue["table"])
        record_id = str(issue["record_id"])
        category = _issue_category(issue)
        add(
            MigrationItem(
                table=table,
                record_id=record_id,
                locator=_locator(index, table, record_id),
                category=category,
                current_value="现有关系/状态",
                target_value="待确认" if category != "可自动映射" else "补充直接关联",
                recommended_action=(
                    "按建议映射" if category == "可自动映射" else "人工确认"
                ),
                reason=str(issue["message"]),
            )
        )

    items = tuple(
        sorted(
            selected.values(),
            key=lambda item: (
                -_PRIORITY[item.category],
                item.table,
                item.record_id,
            ),
        )
    )
    counts = Counter(item.category for item in items)
    return MigrationPreview(
        counts={category: counts.get(category, 0) for category in CATEGORIES},
        items=items,
    )


def _safe_csv_cell(value: Any) -> str:
    text = str(value if value is not None else "")
    if text.lstrip().startswith(("=", "+", "-", "@")):
        return "'" + text
    return text


def _rows(preview: MigrationPreview) -> Iterable[dict[str, str]]:
    for item in preview.items:
        yield {
            "table": item.table,
            "record_id": item.record_id,
            "locator": item.locator,
            "category": item.category,
            "current_value": item.current_value,
            "target_value": item.target_value,
            "recommended_action": item.recommended_action,
            "confirmed_action": "",
            "reason": item.reason,
        }


def write_confirmation_csv(
    preview: MigrationPreview, destination: Path
) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    fieldnames = (
        "table",
        "record_id",
        "locator",
        "category",
        "current_value",
        "target_value",
        "recommended_action",
        "confirmed_action",
        "reason",
    )
    with destination.open("w", encoding="utf-8-sig", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in _rows(preview):
            writer.writerow({key: _safe_csv_cell(value) for key, value in row.items()})
    return destination


def write_preview_html(preview: MigrationPreview, destination: Path) -> Path:
    destination.parent.mkdir(parents=True, exist_ok=True)
    count_html = "".join(
        f"<li><strong>{escape(category)}</strong> {amount}</li>"
        for category, amount in preview.counts.items()
    )
    item_html = "".join(
        "<tr>"
        + "".join(
            f"<td>{escape(value)}</td>"
            for value in (
                item.table,
                item.record_id,
                item.locator,
                item.category,
                item.current_value,
                item.target_value,
                item.recommended_action,
                item.reason,
            )
        )
        + "</tr>"
        for item in preview.items
    )
    document = f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8"><title>迁移预览</title>
<style>body{{font:14px system-ui;margin:24px;color:#1d2939}}table{{border-collapse:collapse;width:100%}}th,td{{border:1px solid #ccd6db;padding:8px;text-align:left}}ul{{display:flex;gap:24px;list-style:none;padding:0}}</style>
</head><body><h1>Android 账号迁移预览</h1><p>只读产物，不会修改飞书。</p>
<ul>{count_html}</ul><table><thead><tr><th>表</th><th>记录 ID</th><th>定位值</th><th>分类</th><th>当前值</th><th>目标值</th><th>建议动作</th><th>原因</th></tr></thead><tbody>{item_html}</tbody></table></body></html>"""
    destination.write_text(document, encoding="utf-8")
    return destination
