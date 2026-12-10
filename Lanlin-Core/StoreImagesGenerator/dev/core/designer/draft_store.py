"""草稿管理：UUID 命名的 JSON 文件存储，乐观锁版本控制。"""
from __future__ import annotations

import json
import logging
import os
import shutil
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config

logger = logging.getLogger(__name__)

_DRAFTS_ROOT = config.BASE_DIR / "designer_drafts"


def drafts_dir() -> Path:
    """返回草稿根目录，不存在则创建。"""
    _DRAFTS_ROOT.mkdir(parents=True, exist_ok=True)
    return _DRAFTS_ROOT


def assets_dir(draft_id: str) -> Path:
    """返回草稿资产目录，不存在则创建。"""
    safe_id = Path(draft_id).name
    d = drafts_dir() / "assets" / safe_id
    d.mkdir(parents=True, exist_ok=True)
    return d


def _draft_path(draft_id: str) -> Path:
    safe_id = Path(draft_id).name
    return drafts_dir() / f"{safe_id}.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _write_json(path: Path, data: dict) -> None:
    """先写临时文件再替换。原地截断时，热重载杀掉进程会把草稿留成 0 字节。"""
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    tmp = path.with_name(f".{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        tmp.write_text(payload, encoding="utf-8")
        os.replace(tmp, path)
    finally:
        if tmp.exists():
            tmp.unlink()


def create_draft(name: str) -> dict:
    """创建新草稿，返回初始 JSON。"""
    draft_id = str(uuid.uuid4())
    now = _now_iso()
    data = {
        "id": draft_id,
        "name": name or "未命名草稿",
        "version": 1,
        "created_at": now,
        "updated_at": now,
        "updated_by": "",
        "status": "created",
        "split_points": [],
        "analysis_config": "default",
        "pages": [],
        "published_as": None,
        "product_doc": "",
        "product_doc_url": "",
    }
    _write_json(_draft_path(draft_id), data)
    logger.info(f"创建草稿 {draft_id}（{name}）")
    return data


def load_draft(draft_id: str) -> dict:
    """读取草稿，不存在抛 FileNotFoundError。"""
    p = _draft_path(draft_id)
    if not p.exists():
        raise FileNotFoundError(f"草稿不存在：{draft_id}")
    return json.loads(p.read_text("utf-8"))


def save_draft(draft_id: str, data: dict, client_version: int) -> dict:
    """乐观锁保存草稿。

    版本不匹配时返回 conflict 错误而非覆盖。
    """
    current = load_draft(draft_id)

    if current["version"] != client_version:
        return {
            "error": "conflict",
            "message": (
                f"已被 {current.get('updated_by', '其他用户')} "
                f"在 {current.get('updated_at', '未知时间')} 修改过"
            ),
            "current_version": current["version"],
        }

    data["version"] = current["version"] + 1
    data["updated_at"] = _now_iso()
    data["id"] = draft_id

    _write_json(_draft_path(draft_id), data)
    logger.info(f"保存草稿 {draft_id} v{data['version']}")
    return {"ok": True, "version": data["version"]}


def delete_draft(draft_id: str) -> bool:
    """删除草稿 JSON 及资产目录。"""
    p = _draft_path(draft_id)
    deleted = False
    if p.exists():
        p.unlink()
        deleted = True

    asset = drafts_dir() / "assets" / draft_id
    if asset.exists():
        shutil.rmtree(asset, ignore_errors=True)
        deleted = True

    if deleted:
        logger.info(f"删除草稿 {draft_id}")
    return deleted


def list_drafts() -> list[dict]:
    """列出所有草稿的摘要信息。"""
    root = drafts_dir()
    result: list[dict] = []
    for p in sorted(root.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True):
        try:
            d = json.loads(p.read_text("utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        result.append({
            "id": d.get("id", p.stem),
            "name": d.get("name", ""),
            "status": d.get("status", "unknown"),
            "archived": d.get("archived", None),
            "page_count": len(d.get("pages", [])),
            "created_at": d.get("created_at", ""),
            "updated_at": d.get("updated_at", ""),
        })
    return result
