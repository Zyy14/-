"""生成任务存储：每个任务一个 JSON 文件，支持状态流转和结果记录。"""
from __future__ import annotations

import json
import logging
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config

logger = logging.getLogger(__name__)

_TASKS_DIR = config.BASE_DIR / "designer_drafts" / "tasks"

STATUS_QUEUED = "queued"
STATUS_RUNNING = "running"
STATUS_DONE = "done"
STATUS_ERROR = "error"

# 任务记录（tasks/*.json）终态后超过这么多天自动清理，防止本地磁盘无限累积。
# 只清记录本身，不动草稿文档 / assets/<draft_id>/ 下的生成产物——那些按草稿
# 共享，可能被更晚创建的任务继续引用，不能因为某个任务过期就删（与
# candidates.py 的版本保留策略同构）。
# 见 docs/superpowers/specs/2026-09-17-仓库资源治理-design.md。
_TASK_RETENTION_DAYS = 14


def _ensure_dir() -> Path:
    _TASKS_DIR.mkdir(parents=True, exist_ok=True)
    return _TASKS_DIR


def _task_path(task_id: str) -> Path:
    safe = Path(task_id).name
    return _ensure_dir() / f"{safe}.json"


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cleanup_expired_tasks(retention_days: int = _TASK_RETENTION_DAYS) -> int:
    """清理终态（done/error）且 finished_at 超过 retention_days 天的任务记录。

    running/queued 状态、缺 finished_at 的异常数据永不清理（宁可少清不误删）。
    单个任务文件损坏/无法解析只跳过，不阻断其它文件的清理。清理失败（如文件
    被占用）只记 warning，不阻断任务创建。返回本次清理掉的任务数。
    """
    d = _ensure_dir()
    cutoff = datetime.now(timezone.utc).timestamp() - retention_days * 86400
    cleaned = 0
    for f in d.glob("*.json"):
        try:
            task = json.loads(f.read_text("utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if not isinstance(task, dict) or task.get("status") not in (STATUS_DONE, STATUS_ERROR):
            continue
        finished_at = task.get("finished_at")
        if not finished_at:
            continue
        try:
            finished_ts = datetime.fromisoformat(finished_at).timestamp()
        except ValueError:
            continue
        if finished_ts >= cutoff:
            continue
        try:
            f.unlink()
            cleaned += 1
        except OSError as e:
            logger.warning(f"清理过期生成任务记录失败（{f}）：{type(e).__name__}: {e}")
    return cleaned


def create_task(
    draft_id: str,
    draft_name: str,
    scope: str,
    page_indices: list[int],
    screenshot_path: str,
    product_doc: str = "",
    slogan: str = "",
    quality_gate: bool = False,
) -> dict:
    """创建一个新的生成任务并写入磁盘。顺手清理过期的历史任务记录。"""
    _cleanup_expired_tasks()
    task_id = str(uuid.uuid4())
    now = _now_iso()
    task = {
        "id": task_id,
        "draft_id": draft_id,
        "draft_name": draft_name,
        "scope": scope,
        "page_indices": page_indices,
        "screenshot_path": screenshot_path,
        "product_doc": product_doc,
        "slogan": slogan,
        "quality_gate": bool(quality_gate),
        "status": STATUS_QUEUED,
        "created_at": now,
        "started_at": None,
        "finished_at": None,
        "results": [],
        "error": None,
        "progress": {"done": 0, "total": len(page_indices)},
    }
    _task_path(task_id).write_text(
        json.dumps(task, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )
    logger.info(f"创建生成任务 {task_id}（草稿={draft_id} 范围={scope} 页数={len(page_indices)}）")
    return task


def load_task(task_id: str) -> dict:
    p = _task_path(task_id)
    if not p.exists():
        raise FileNotFoundError(f"任务不存在：{task_id}")
    return json.loads(p.read_text("utf-8"))


def save_task(task: dict) -> None:
    _task_path(task["id"]).write_text(
        json.dumps(task, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )


def update_status(task_id: str, status: str, **extra) -> dict:
    """原子更新任务状态。"""
    task = load_task(task_id)
    task["status"] = status
    if status == STATUS_RUNNING and not task["started_at"]:
        task["started_at"] = _now_iso()
    if status in (STATUS_DONE, STATUS_ERROR):
        task["finished_at"] = _now_iso()
    task.update(extra)
    save_task(task)
    return task


def add_page_result(
    task_id: str,
    index: int,
    url: str | None = None,
    error: str | None = None,
    final_prompt: str | None = None,
    model_used: str | None = None,
    title_note: str | None = None,
    intermediate_url: str | None = None,
    greenscreen_raw_url: str | None = None,
    greenscreen_keyed_url: str | None = None,
    elapsed_sec: float | None = None,
    quality: dict | None = None,
) -> dict:
    """记录单页生成结果，保留生成环境信息。"""
    task = load_task(task_id)
    result_entry: dict = {"index": index, "url": url, "error": error}
    if final_prompt:
        result_entry["final_prompt"] = final_prompt
    if model_used:
        result_entry["model_used"] = model_used
    if title_note:
        result_entry["title_note"] = title_note
    if intermediate_url:
        result_entry["intermediate_url"] = intermediate_url
    if greenscreen_raw_url:
        result_entry["greenscreen_raw_url"] = greenscreen_raw_url
    if greenscreen_keyed_url:
        result_entry["greenscreen_keyed_url"] = greenscreen_keyed_url
    if elapsed_sec is not None:
        result_entry["elapsed_sec"] = round(elapsed_sec, 1)
    if quality:
        result_entry["quality"] = quality
    task["results"].append(result_entry)
    task["progress"]["done"] = len(task["results"])
    save_task(task)
    return task


def list_tasks(draft_id: str | None = None, limit: int = 50) -> list[dict]:
    """列出任务摘要（最近 N 个），可按 draft_id 过滤。"""
    d = _ensure_dir()
    files = sorted(d.glob("*.json"), key=lambda f: f.stat().st_mtime, reverse=True)
    result: list[dict] = []
    for f in files[:limit * 2]:
        try:
            t = json.loads(f.read_text("utf-8"))
        except (json.JSONDecodeError, OSError):
            continue
        if draft_id and t.get("draft_id") != draft_id:
            continue
        result.append({
            "id": t["id"],
            "draft_id": t.get("draft_id"),
            "draft_name": t.get("draft_name", ""),
            "scope": t.get("scope"),
            "status": t["status"],
            "progress": t.get("progress", {}),
            "created_at": t.get("created_at"),
            "started_at": t.get("started_at"),
            "finished_at": t.get("finished_at"),
            "page_elapsed": [
                {
                    "index": r.get("index"),
                    "elapsed_sec": r.get("elapsed_sec"),
                    "error": bool(r.get("error")),
                }
                for r in (t.get("results") or [])
                if isinstance(r, dict)
            ],
            "error": t.get("error"),
        })
        if len(result) >= limit:
            break
    return result


def delete_task(task_id: str) -> bool:
    p = _task_path(task_id)
    if p.exists():
        p.unlink()
        return True
    return False
