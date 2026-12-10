"""飞书「上包任务」过审状态 → 本地项目 selection.review 同步（纯逻辑 + 薄 IO）。

与 core/feishu_import 平级：读飞书多维表的「商店图是否过审 / 商店图是否被打回 /
对抗场景」列，按包名（本地 meta.package_name）匹配到本地项目，写成稳定的
status 枚举，
经 project_store.set_review 写回命中项目的 selection.review。

「商店图是否过审」只有「是 / 否」；空值落 pending，不进过审率分母。
「商店图是否被打回」为「是」时记 returned。未覆盖的新文案落 pending 并 WARNING。

飞书读复用 feishu_import.client.list_records（分页 / 认证 / FEISHU_APP_ID·
FEISHU_APP_SECRET 全复用），本地读写复用 project_store。见设计文档「飞书过审同步」节。

依赖：plan 109 的 meta.package_name（匹配键）、plan 110 的 set_review（写回入口）。
"""
from __future__ import annotations

import logging
import os
from datetime import datetime

from core.feishu_import import client
from core import project_store

logger = logging.getLogger(__name__)


# ── status 枚举 ───────────────────────────────────────────────────────────────

STATUS_PENDING = "pending"     # 商店图是否过审 为空，或遇到未识别文案
STATUS_APPROVED = "approved"   # 商店图是否过审 == 是
STATUS_REJECTED = "rejected"   # 商店图是否过审 == 否

_PASS_YES = "是"
_PASS_NO = "否"
_RETURNED_YES = "是"


def map_store_image(passed_raw: str, returned_raw: str) -> tuple[str, str, bool]:
    """把（商店图是否过审, 商店图是否被打回）映射成 (status, raw, returned)。

    raw 是过审列原文（strip 后）。returned 仅在打回列等于「是」时为 True，
    与过审列独立，不改变 status。
    """
    passed = (passed_raw or "").strip()
    returned = (returned_raw or "").strip() == _RETURNED_YES
    if passed == _PASS_YES:
        return STATUS_APPROVED, passed, returned
    if passed == _PASS_NO:
        return STATUS_REJECTED, passed, returned
    if passed:
        logger.warning("出现未知商店图过审文案 %s", passed)
        return STATUS_PENDING, passed, returned
    return STATUS_PENDING, "", returned


# ── env 读取（字段名可覆盖，缺省有回落）───────────────────────────────────────

def _review_app_token() -> str:
    """过审表「上包任务」的 bitable app_token；必须显式配置，不回落导入表。

    过审表与导入表通常不在同一个多维表 base，若回落到 FEISHU_BITABLE_APP_TOKEN，
    会拿导入表 base 的 app_token 去拼过审表的 table_id，飞书按此组合定位不到对象，
    报 91402 NOTEXIST。故这里不静默回落：缺配置时直接抛清晰的配置错误，而不是
    留到 list_records 里抛一个看不出「回落错了 base」的 NOTEXIST。
    """
    token = (os.getenv("FEISHU_REVIEW_APP_TOKEN") or "").strip()
    if not token:
        raise client.FeishuError(
            "未配置 FEISHU_REVIEW_APP_TOKEN：过审表「上包任务」与导入表不在同一 base，"
            "其 app_token 必须单独配置，不能回落 FEISHU_BITABLE_APP_TOKEN。"
        )
    return token


def _review_table_id() -> str:
    return os.getenv("FEISHU_REVIEW_TABLE_ID") or "tblfGrv42F3HkWsb"


def _field_package() -> str:
    return os.getenv("FEISHU_REVIEW_FIELD_PACKAGE") or "包名"


def _field_passed() -> str:
    return os.getenv("FEISHU_REVIEW_FIELD_PASSED") or "商店图是否过审"


def _field_returned() -> str:
    return os.getenv("FEISHU_REVIEW_FIELD_RETURNED") or "商店图是否被打回"


def _field_scene() -> str:
    return os.getenv("FEISHU_REVIEW_FIELD_SCENE") or "对抗场景"


def _cell_list(value) -> list[str]:
    """多选 / 文本单元格收成去空白后的字符串列表。"""
    if value is None:
        return []
    if isinstance(value, str):
        text = value.strip()
        return [text] if text else []
    if isinstance(value, dict):
        text = (value.get("text") or value.get("name") or "").strip()
        return [text] if text else []
    if isinstance(value, list):
        out: list[str] = []
        for item in value:
            out.extend(_cell_list(item))
        return out
    text = str(value).strip()
    return [text] if text else []


def _cell_text(value) -> str:
    """把飞书单元格值（多行文本 list / 单选 dict / 纯字符串）兼容取纯文本。"""
    if value is None:
        return ""
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        return value.get("text") or value.get("name") or ""
    if isinstance(value, list):
        parts = [_cell_text(v) for v in value]
        return "".join(p for p in parts if p)
    return str(value)


def _norm_pkg(pkg: str) -> str:
    """归一化包名作匹配键：strip + lower。"""
    return (pkg or "").strip().lower()


# 整表约五千行、上百列（含截图附件）。只拉三列、放大页，并放宽读超时。
_LIST_PAGE_SIZE = 500
_LIST_TIMEOUT = 60
_LIST_RETRIES = 2


# ── 拉飞书过审映射 ───────────────────────────────────────────────────────────

def fetch_review_map() -> dict[str, dict]:
    """读飞书上包任务表全部行，返回 {归一化包名: {"status", "raw"}}。

    每行取包名 / 商店图是否过审 / 商店图是否被打回 / 对抗场景。
    飞书字段缺失时容错跳过该行。同名包名多行时后者覆盖。
    """
    fld_pkg = _field_package()
    fld_passed = _field_passed()
    fld_returned = _field_returned()
    fld_scene = _field_scene()
    records = client.list_records(
        _review_app_token(),
        _review_table_id(),
        page_size=_LIST_PAGE_SIZE,
        field_names=[fld_pkg, fld_passed, fld_returned, fld_scene],
        timeout=_LIST_TIMEOUT,
        retries=_LIST_RETRIES,
    )

    out: dict[str, dict] = {}
    for rec in records:
        fields = rec.get("fields") if isinstance(rec, dict) else None
        if not isinstance(fields, dict):
            continue
        pkg = _cell_text(fields.get(fld_pkg)).strip()
        if not pkg:
            continue
        status, raw, returned = map_store_image(
            _cell_text(fields.get(fld_passed)),
            _cell_text(fields.get(fld_returned)),
        )
        out[_norm_pkg(pkg)] = {
            "status": status,
            "raw": raw,
            "returned": returned,
            "scenes": _cell_list(fields.get(fld_scene)),
        }
    return out


# ── 全量同步 ─────────────────────────────────────────────────────────────────

def sync_all() -> dict:
    """遍历本地所有项目，按包名匹配飞书过审状态并写回 selection.review。

    对每个有非空 meta.package_name 的项目，用归一化包名查 fetch_review_map()。
    已选套的并入 selection.review；未选套的只写 {"review": ...}，供统计单独成行。
    返回统计：
      matched      包名命中飞书行的本地项目数
      updated      真正写回 review 的条数
      skipped      项目无包名，或写回失败
      unknown_raw  判定落 pending 的未知文案去重列表
    """
    review_map = fetch_review_map()
    matched = 0
    updated = 0
    skipped = 0
    unknown: list[str] = []

    for proj in project_store._list_projects():
        pkg = (proj.get("package_name") or "").strip()
        if not pkg:
            skipped += 1
            continue
        entry = review_map.get(_norm_pkg(pkg))
        if entry is None:
            continue
        matched += 1
        pid = proj.get("id")
        if not pid:
            skipped += 1
            continue
        raw = entry.get("raw") or ""
        if entry.get("status") == STATUS_PENDING and raw and raw not in unknown:
            unknown.append(raw)
        review = {
            "status": entry["status"],
            "raw": raw,
            "returned": bool(entry.get("returned")),
            "scenes": list(entry.get("scenes") or []),
            "synced_at": datetime.now().isoformat(timespec="seconds"),
            "source": "feishu",
        }
        if project_store.ensure_review(pid, review) is not None:
            updated += 1
        else:
            skipped += 1

    return {
        "updated": updated,
        "matched": matched,
        "skipped": skipped,
        "unknown_raw": unknown,
    }
