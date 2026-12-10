"""飞书导入去重台账（结构化记录：读 / 写 / 按项目反删）。

台账文件 core/feishu_import/_state/imported_records.json 记「已导入过的飞书行」。
运行期数据、不入 git。导入流水线（scripts/feishu_import）在导入成功时登记一条，
删除项目时（app.py）按项目 meta 记的飞书键反查并删掉对应记录，让飞书表里那一
行日后可被重新导入。

── 记录结构（新格式，对象数组）──
    [{"record_id": "表token:行号", "doc_token": "...", "package_name": "...",
      "name": "..."}, ...]
  其中 record_id 仅作追溯（行号会随表增删漂移，不当去重键）；真正的去重 / 反删
  主键是「稳定键」dedup_key：按 doc_token → package_name → name 取第一个非空值。
  文档 token 每行必有且不随行移动 / 内容微调而变，最稳；老早期行常只有英文名，
  故回退到包名 / 名字，保证每条记录都有一个可比对的键。

── 兼容旧格式 ──
  历史台账是「纯字符串数组」（每项就是 record_id="表token:行号"）。load_records
  同时认这两种格式：旧字符串项读成 {record_id, 其余字段空}，其 dedup_key 回落
  record_id 本身。迁移脚本（scripts/migrate_feishu_ledger）负责把旧格式补全成
  新格式；未迁移的机器也能照常读、不炸。

设计取舍：
  - 本模块只管台账本身，不依赖 requests / slogan 等导入链路重依赖，故 app.py
    删项目时可直接 import，不必拖进整条 scripts/feishu_import。
  - 所有写操作对 IO 失败静默（warning 不外抛）：台账损坏最多让某行重导一次，
    绝不能阻塞「删项目」「导入」这类主流程。
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path

logger = logging.getLogger("feishu_import.ledger")

# 台账路径：core/feishu_import/_state/imported_records.json。
# __file__ = core/feishu_import/ledger.py → parent = core/feishu_import。
IMPORTED_LEDGER = Path(__file__).resolve().parent / "_state" / "imported_records.json"

# 进程内写锁：mark_imported / remove_for_project 都是「读全量→改→写回」，并发跑
# （feishu_import 并发导入多行、或导入与删项目同时发生）会相互覆盖丢记录。用一把
# 模块级锁把这两个读-改-写整体串行化。imported_keys / load_records 是纯读，不加锁。
_LEDGER_LOCK = threading.Lock()

# 去重 / 反删稳定键的字段回退顺序（取第一个非空值）。
_KEY_FIELDS = ("doc_token", "package_name", "name")


def dedup_key(rec: dict) -> str:
    """从一条记录 / 项目飞书信息算出稳定去重键：doc_token→包名→名字，皆空回落 record_id。

    名字统一小写（英文名匹配大小写不敏感）；doc_token / 包名保持原样（大小写敏感）。
    全空返回空串（无可比对键，视为不可去重 / 不可反删）。
    """
    if not isinstance(rec, dict):
        return ""
    for f in _KEY_FIELDS:
        v = rec.get(f)
        if v and str(v).strip():
            v = str(v).strip()
            return v.lower() if f == "name" else v
    rid = rec.get("record_id")
    return str(rid).strip() if rid and str(rid).strip() else ""


def _normalize(item) -> dict | None:
    """把台账里的一项归一成新格式 dict。

    - dict：按已知字段取值（缺省空串），保留 record_id。
    - str（旧格式）：视为 record_id，其余字段空。
    - 其它：丢弃返回 None。
    """
    if isinstance(item, str):
        return {"record_id": item, "doc_token": "", "package_name": "", "name": ""}
    if isinstance(item, dict):
        return {
            "record_id": str(item.get("record_id") or ""),
            "doc_token": str(item.get("doc_token") or ""),
            "package_name": str(item.get("package_name") or ""),
            "name": str(item.get("name") or ""),
        }
    return None


def load_records() -> list[dict]:
    """读台账为归一后的记录列表。缺失 / 损坏 / 非法结构回落空列表。

    同时兼容旧字符串数组与新对象数组；非法项跳过。
    """
    try:
        if not IMPORTED_LEDGER.exists():
            return []
        data = json.loads(IMPORTED_LEDGER.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    if not isinstance(data, list):
        return []
    out: list[dict] = []
    for item in data:
        rec = _normalize(item)
        if rec is not None:
            out.append(rec)
    return out


def imported_keys() -> set[str]:
    """已导入记录的稳定键集合，供导入期「这行是否已导入过」去重判定。"""
    return {k for k in (dedup_key(r) for r in load_records()) if k}


def _write(records: list[dict]) -> None:
    """把记录列表按 record_id 排序写回台账。目录不存在则建。IO 失败静默不抛。"""
    try:
        IMPORTED_LEDGER.parent.mkdir(parents=True, exist_ok=True)
        ordered = sorted(records, key=lambda r: r.get("record_id", ""))
        IMPORTED_LEDGER.write_text(
            json.dumps(ordered, ensure_ascii=False, indent=2), encoding="utf-8"
        )
    except OSError as e:  # noqa: BLE001 — 台账写失败不阻塞主流程。
        logger.warning(f"写导入台账失败（忽略）: {e}")


def mark_imported(entry: dict) -> None:
    """登记一条导入记录（按稳定键去重）。

    entry 至少应带 record_id，通常还有 doc_token / package_name / name。若其稳定键
    已在台账中则不重复登记；否则并入并写回。无有效键（全空）的 entry 忽略。
    """
    rec = _normalize(entry)
    if rec is None:
        return
    key = dedup_key(rec)
    if not key:
        return
    with _LEDGER_LOCK:
        records = load_records()
        if any(dedup_key(r) == key for r in records):
            return
        records.append(rec)
        _write(records)


def remove_for_project(feishu: dict) -> int:
    """删项目时按其飞书信息反删台账记录，返回删除条数。

    匹配规则（对应 C 逻辑）：
      1. 用项目的稳定键 dedup_key(feishu) 找出台账里所有同键记录（重名时可能多条）。
      2. 若命中多条、且项目带 record_id，则在这批里用 record_id 精确收窄到那一条，
         避免误删另一个同英文名产品的记录。
      3. 键为空 / 无命中：不动台账，返回 0。
    """
    if not isinstance(feishu, dict):
        return 0
    key = dedup_key(feishu)
    if not key:
        return 0
    rid = str(feishu.get("record_id") or "").strip()
    with _LEDGER_LOCK:
        records = load_records()
        matched = [r for r in records if dedup_key(r) == key]
        if not matched:
            return 0
        if len(matched) > 1 and rid:
            narrowed = [r for r in matched if r.get("record_id") == rid]
            if narrowed:
                matched = narrowed
        to_drop = {id(r) for r in matched}
        kept = [r for r in records if id(r) not in to_drop]
        _write(kept)
        return len(records) - len(kept)
