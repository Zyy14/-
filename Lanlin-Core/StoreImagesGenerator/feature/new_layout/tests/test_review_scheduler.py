"""core.review_scheduler 单测：业务 job `_safe_sync` + start_scheduler 委托冒烟。

调度骨架（parse/seconds/loop/去重启动）已搬到 core/scheduler_base，由
tests/test_scheduler_base.py 覆盖，这里不再重复测。
全程不打真实飞书：monkeypatch review_sync.sync_all 与 feishu_notify.send。
"""
import threading

import pytest

from core import feishu_notify
from core import review_scheduler
from core import review_sync


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    """清掉 REVIEW_SYNC_TIME / WERKZEUG_RUN_MAIN，默认桩掉 feishu_notify.send。"""
    monkeypatch.delenv("REVIEW_SYNC_TIME", raising=False)
    monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
    monkeypatch.setattr(feishu_notify, "send", lambda text: True)
    yield


# ── _safe_sync ───────────────────────────────────────────────────────────────

def test_safe_sync_ok_does_not_raise(monkeypatch):
    called = {}
    sent = []

    def fake_sync():
        called["hit"] = True
        return {"updated": 1, "matched": 2, "skipped": 0, "unknown_raw": []}

    monkeypatch.setattr(review_sync, "sync_all", fake_sync)
    monkeypatch.setattr(feishu_notify, "send", lambda text: sent.append(text))
    review_scheduler._safe_sync()  # 不抛
    assert called.get("hit") is True
    # 起 + 止 两条播报
    assert len(sent) == 2
    assert "开始" in sent[0] and "完成" in sent[1]


def test_safe_sync_swallows_exception(monkeypatch):
    sent = []

    def boom():
        raise RuntimeError("飞书炸了")

    monkeypatch.setattr(review_sync, "sync_all", boom)
    monkeypatch.setattr(feishu_notify, "send", lambda text: sent.append(text))
    # 异常被吞、不外传，循环可继续
    review_scheduler._safe_sync()
    # 起 + 失败 两条播报
    assert len(sent) == 2
    assert "开始" in sent[0] and "失败" in sent[1]


# ── start_scheduler（委托 scheduler_base 后的冒烟）───────────────────────────────

def test_start_scheduler_off_returns_false_no_thread(monkeypatch):
    monkeypatch.setenv("REVIEW_SYNC_TIME", "off")
    before = threading.active_count()
    assert review_scheduler.start_scheduler() is False
    assert threading.active_count() == before


def test_start_scheduler_starts_once_then_dedup(monkeypatch):
    monkeypatch.setenv("REVIEW_SYNC_TIME", "23:00")
    name = "review-sync-scheduler"
    assert review_scheduler.start_scheduler() is True
    assert any(t.name == name and t.is_alive() for t in threading.enumerate())
    # 线程名去重：重复调用不再多起一个（幂等返回 False）
    assert review_scheduler.start_scheduler() is False
    assert sum(1 for t in threading.enumerate() if t.name == name) == 1
