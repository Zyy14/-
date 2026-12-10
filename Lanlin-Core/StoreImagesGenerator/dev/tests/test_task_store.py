"""生成任务存储单测（仓库资源治理：任务记录过期清理）。

覆盖：
- create_task 顺手清理终态（done/error）且 finished_at 超过 14 天的任务记录。
- 未过期的终态任务保留。
- running/queued 状态永不清理，不管多旧。
- 单个坏任务文件不阻断清理/创建（安全降级，跳过）。

只清理 tasks/*.json 记录本身，不动草稿文档或 assets/<draft_id>/ 下的生成产物
（那些按草稿共享，可能被更新的任务继续引用，见 candidates.py 同构的保留策略）。
"""
from __future__ import annotations

import json
from datetime import datetime, timedelta, timezone

import pytest

from core.designer import task_store as ts


@pytest.fixture
def tasks_dir(tmp_path, monkeypatch):
    d = tmp_path / "designer_drafts" / "tasks"
    monkeypatch.setattr(ts, "_TASKS_DIR", d)
    return d


def _write_task(tasks_dir, task_id, status, finished_at=None):
    tasks_dir.mkdir(parents=True, exist_ok=True)
    task = {
        "id": task_id,
        "draft_id": "d1",
        "status": status,
        "finished_at": finished_at,
        "results": [],
        "progress": {"done": 0, "total": 0},
    }
    (tasks_dir / f"{task_id}.json").write_text(
        json.dumps(task, ensure_ascii=False), encoding="utf-8",
    )
    return task


def test_create_task_cleans_up_expired_done_tasks(tasks_dir):
    old_time = (datetime.now(timezone.utc) - timedelta(days=15)).isoformat()
    _write_task(tasks_dir, "old-done", ts.STATUS_DONE, finished_at=old_time)

    ts.create_task("d2", "草稿2", "all", [0], "")

    assert not (tasks_dir / "old-done.json").exists()


def test_create_task_keeps_recent_done_tasks(tasks_dir):
    recent_time = (datetime.now(timezone.utc) - timedelta(days=1)).isoformat()
    _write_task(tasks_dir, "recent-done", ts.STATUS_DONE, finished_at=recent_time)

    ts.create_task("d2", "草稿2", "all", [0], "")

    assert (tasks_dir / "recent-done.json").exists()


def test_create_task_cleans_up_expired_error_tasks_too(tasks_dir):
    old_time = (datetime.now(timezone.utc) - timedelta(days=20)).isoformat()
    _write_task(tasks_dir, "old-error", ts.STATUS_ERROR, finished_at=old_time)

    ts.create_task("d2", "草稿2", "all", [0], "")

    assert not (tasks_dir / "old-error.json").exists()


def test_create_task_never_cleans_running_or_queued_tasks(tasks_dir):
    _write_task(tasks_dir, "old-running", ts.STATUS_RUNNING, finished_at=None)
    _write_task(tasks_dir, "old-queued", ts.STATUS_QUEUED, finished_at=None)

    ts.create_task("d2", "草稿2", "all", [0], "")

    assert (tasks_dir / "old-running.json").exists()
    assert (tasks_dir / "old-queued.json").exists()


def test_cleanup_ignores_corrupt_task_file(tasks_dir):
    tasks_dir.mkdir(parents=True, exist_ok=True)
    (tasks_dir / "corrupt.json").write_text("not valid json", encoding="utf-8")

    # 不应因为一个坏文件而抛异常阻断创建任务
    ts.create_task("d2", "草稿2", "all", [0], "")

    assert (tasks_dir / "corrupt.json").exists()


def test_cleanup_ignores_done_task_missing_finished_at(tasks_dir):
    """done 但缺 finished_at（异常数据）不清理，安全跳过，不当成"永久过期"误删。"""
    _write_task(tasks_dir, "done-no-finished", ts.STATUS_DONE, finished_at=None)

    ts.create_task("d2", "草稿2", "all", [0], "")

    assert (tasks_dir / "done-no-finished.json").exists()
