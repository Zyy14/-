"""用量统计每天同步一次：业务 job 吞异常，启动委托调度基座。"""
import threading

import pytest

from core import usage_scheduler


@pytest.fixture(autouse=True)
def _reset_env(monkeypatch):
    monkeypatch.delenv("USAGE_STATS_TIME", raising=False)
    monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)


def test_safe_sync_ok_does_not_raise(monkeypatch):
    called = {}

    def fake_sync():
        called["hit"] = True
        return {"parsed": 0, "skipped": 1}

    monkeypatch.setattr(usage_scheduler.usage_stats, "sync", fake_sync)
    usage_scheduler._safe_sync()
    assert called["hit"] is True


def test_safe_sync_swallows_exception(monkeypatch):
    def boom():
        raise RuntimeError("读日志失败")

    monkeypatch.setattr(usage_scheduler.usage_stats, "sync", boom)
    usage_scheduler._safe_sync()


def test_start_scheduler_off_returns_false_no_thread(monkeypatch):
    monkeypatch.setenv("USAGE_STATS_TIME", "off")
    before = threading.active_count()
    assert usage_scheduler.start_scheduler() is False
    assert threading.active_count() == before


def test_start_scheduler_starts_once_then_dedup(monkeypatch):
    monkeypatch.setenv("USAGE_STATS_TIME", "23:10")
    name = "usage-stats-scheduler"
    assert usage_scheduler.start_scheduler() is True
    assert any(t.name == name and t.is_alive() for t in threading.enumerate())
    assert usage_scheduler.start_scheduler() is False
    assert sum(1 for t in threading.enumerate() if t.name == name) == 1
