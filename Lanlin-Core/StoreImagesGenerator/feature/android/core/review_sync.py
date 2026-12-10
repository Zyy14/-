"""飞书「上包任务」过审状态 → 本地项目 selection.review 同步（纯逻辑 + 薄 IO）。

与 core/feishu_import 平级：读飞书多维表的「过审状态 / 下架状态」列，按包名
（本地 meta.package_name）匹配到本地项目，把过审文案映射成稳定的 status 枚举，
经 project_store.set_review 写回命中项目的 selection.review。

映射表做成可维护 dict：飞书那侧新增一种过审文案，只需在 _STATUS_MAP 加一行，
不改任何判定逻辑。未覆盖的新文案统一落 pending 并打 WARNING 提示补录。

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


# ── status 枚举与映射表 ───────────────────────────────────────────────────────

# 稳定的本地 status 枚举
STATUS_PENDING = "pending"
STATUS_REVIEWING = "reviewing"
STATUS_APPROVED = "approved"
STATUS_CLOSED = "closed"
STATUS_DELISTED = "delisted"

# 过审状态原值 → status。新增文案只需在此加一行。
_STATUS_MAP: dict[str, str] = {
    # approved：口径收紧，仅这两个文案算真正过审
    "彻底OK": STATUS_APPROVED,
    "B面代码过审": STATUS_APPROVED,
    # closed：已终结、不再重用
    "已结束": STATUS_CLOSED,
    "放弃治疗": STATUS_CLOSED,
    "停止提审": STATUS_CLOSED,
    "不重用": STATUS_CLOSED,
    # reviewing：审核流程进行中的各类中间态
    "待提审": STATUS_REVIEWING,
    "已提审": STATUS_REVIEWING,
    "待重用": STATUS_REVIEWING,
    "已重用": STATUS_REVIEWING,
    "已囤积": STATUS_REVIEWING,
    "待对抗": STATUS_REVIEWING,
    "已对抗": STATUS_REVIEWING,
    "延迟审核": STATUS_REVIEWING,
    "已迭图": STATUS_REVIEWING,
    "A面已过审": STATUS_REVIEWING,
    "回滚A面成功": STATUS_REVIEWING,
}

# 下架状态原值：命中即最高优先级，覆盖过审状态
_DELISTED_VALUE = "已下架"


def map_status(review_raw: str, delisted_raw: str) -> tuple[str, str]:
    """把飞书的（过审状态原值, 下架状态原值）映射成 (status, raw)。

    raw = 过审状态原值（strip 后），用于溯源展示。判定优先级：
      (1) 下架状态 == "已下架" → ("delisted", 过审原值)；
      (2) 否则查 _STATUS_MAP（过审原值精确匹配）命中即返回；
      (3) 未覆盖的非空新文案 → ("pending", 过审原值) 且 WARNING；
      (4) 过审原值为空且未下架 → ("pending", "")（不刷 WARNING）。
    """
    review_raw = (review_raw or "").strip()
    delisted_raw = (delisted_raw or "").strip()

    if delisted_raw == _DELISTED_VALUE:
        return STATUS_DELISTED, review_raw

    mapped = _STATUS_MAP.get(review_raw)
    if mapped is not None:
        return mapped, review_raw

    if review_raw:
        logger.warning("出现未知过审文案 %s", review_raw)
        return STATUS_PENDING, review_raw

    return STATUS_PENDING, ""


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


def _field_status() -> str:
    return os.getenv("FEISHU_REVIEW_FIELD_STATUS") or "过审状态"


def _field_delisted() -> str:
    return os.getenv("FEISHU_REVIEW_FIELD_DELISTED") or "下架状态"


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


# ── 拉飞书过审映射 ───────────────────────────────────────────────────────────

def fetch_review_map() -> dict[str, dict]:
    """读飞书上包任务表全部行，返回 {归一化包名: {"status", "raw"}}。

    每行取包名 / 过审状态 / 下架状态三列（兼容多行文本 / 单选 / 纯字符串），
    map_status 判定后以归一化包名为键。飞书字段缺失时容错跳过该行。
    同名包名多行时后者覆盖（表内应唯一；若有重复以后出现的为准）。
    """
    records = client.list_records(_review_app_token(), _review_table_id())
    fld_pkg = _field_package()
    fld_status = _field_status()
    fld_delisted = _field_delisted()

    out: dict[str, dict] = {}
    for rec in records:
        fields = rec.get("fields") if isinstance(rec, dict) else None
        if not isinstance(fields, dict):
            continue
        pkg = _cell_text(fields.get(fld_pkg)).strip()
        if not pkg:
            continue
        status, raw = map_status(
            _cell_text(fields.get(fld_status)),
            _cell_text(fields.get(fld_delisted)),
        )
        out[_norm_pkg(pkg)] = {"status": status, "raw": raw}
    return out


# ── 全量同步 ─────────────────────────────────────────────────────────────────

def sync_all() -> dict:
    """遍历本地所有项目，按包名匹配飞书过审状态并写回 selection.review。

    对每个有非空 meta.package_name 的项目，用归一化包名查 fetch_review_map()；
    命中且该项目 load_selection 非空时，组装 review 写回。返回统计：
      matched      包名命中飞书行的本地项目数
      updated      真正写回 review 的条数（有 selection）
      skipped      命中但无 selection 或项目无包名
      unknown_raw  判定落 pending 的未知文案去重列表
    """
    review_map = fetch_review_map()
    matched = 0
    updated = 0
    skipped = 0
    unknown: list[str] = []

    known_raws = set(_STATUS_MAP)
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
        if not pid or project_store.load_selection(pid) is None:
            skipped += 1
            continue
        raw = entry.get("raw") or ""
        if entry.get("status") == STATUS_PENDING and raw and raw not in known_raws:
            if raw not in unknown:
                unknown.append(raw)
        review = {
            "status": entry["status"],
            "raw": raw,
            "synced_at": datetime.now().isoformat(timespec="seconds"),
            "source": "feishu",
        }
        if project_store.set_review(pid, review) is not None:
            updated += 1
        else:
            skipped += 1

    return {
        "updated": updated,
        "matched": matched,
        "skipped": skipped,
        "unknown_raw": unknown,
    }
