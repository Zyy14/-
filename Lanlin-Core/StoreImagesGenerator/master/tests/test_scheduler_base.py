"""core.scheduler_base 单测：时间解析 / 秒数计算 / 通用每日调度启动器。

全程不打真实网络、不睡真实间隔：monkeypatch env、构造固定 now、用极短睡眠 + stop_event。
起线程的用例负责 join/清理，避免污染后续用例（线程名去重下重复调用返回 False 即验幂等）。
"""
import datetime
import threading

import pytest

from core import scheduler_base as base


@pytest.fixture(autouse=True)
def _clean_env(monkeypatch):
    monkeypatch.delenv("SCHED_TEST_TIME", raising=False)
    yield


# ── parse_daily_time ─────────────────────────────────────────────────────────

def test_parse_default_used_when_unset(monkeypatch):
    monkeypatch.delenv("SCHED_TEST_TIME", raising=False)
    assert base.parse_daily_time("SCHED_TEST_TIME", "23:00", "测试任务") == datetime.time(23, 0)


def test_parse_custom(monkeypatch):
    monkeypatch.setenv("SCHED_TEST_TIME", "22:30")
    assert base.parse_daily_time("SCHED_TEST_TIME", "23:00", "测试任务") == datetime.time(22, 30)


@pytest.mark.parametrize("val", ["", "off", "OFF", "Off", "  ", " off "])
def test_parse_empty_or_off_returns_none(monkeypatch, val):
    monkeypatch.setenv("SCHED_TEST_TIME", val)
    assert base.parse_daily_time("SCHED_TEST_TIME", "23:00", "测试任务") is None


@pytest.mark.parametrize("val", ["25:70", "abc", "23", "23:60"])
def test_parse_invalid_returns_none_and_warns(monkeypatch, caplog, val):
    monkeypatch.setenv("SCHED_TEST_TIME", val)
    with caplog.at_level("WARNING"):
        assert base.parse_daily_time("SCHED_TEST_TIME", "23:00", "测试任务") is None
    # WARNING 里含 env 名与任务标签
    assert any("SCHED_TEST_TIME" in r.message and "测试任务" in r.message
               for r in caplog.records)


# ── seconds_until_next ───────────────────────────────────────────────────────

def test_seconds_until_next_target_later_today():
    now = datetime.datetime(2026, 7, 13, 10, 0, 0)
    assert base.seconds_until_next(datetime.time(23, 0), now) == 13 * 3600


def test_seconds_until_next_target_already_passed():
    now = datetime.datetime(2026, 7, 13, 23, 30, 0)
    assert base.seconds_until_next(datetime.time(23, 0), now) == 23.5 * 3600


def test_seconds_until_next_now_equals_target_points_next_day():
    now = datetime.datetime(2026, 7, 13, 23, 0, 0)
    assert base.seconds_until_next(datetime.time(23, 0), now) == 86400


@pytest.mark.parametrize("hh,mm,nh,nm", [
    (0, 0, 0, 0), (23, 59, 0, 0), (12, 0, 12, 0),
    (6, 30, 18, 45), (18, 45, 6, 30),
])
def test_seconds_until_next_bounds(hh, mm, nh, nm):
    now = datetime.datetime(2026, 7, 13, nh, nm, 0)
    secs = base.seconds_until_next(datetime.time(hh, mm), now)
    assert 0 < secs <= 86400


# ── start_daily_scheduler ────────────────────────────────────────────────────

def test_start_off_returns_false_no_thread(monkeypatch):
    monkeypatch.setenv("SCHED_TEST_TIME", "off")
    before = threading.active_count()
    ok = base.start_daily_scheduler(
        thread_name="sched-base-test-off", env_name="SCHED_TEST_TIME",
        default_time="23:00", task_label="测试任务", job=lambda: None,
    )
    assert ok is False
    assert threading.active_count() == before
    assert not any(t.name == "sched-base-test-off" for t in threading.enumerate())


def test_start_starts_thread_returns_true_then_dedup(monkeypatch):
    monkeypatch.setenv("SCHED_TEST_TIME", "23:00")
    name = "sched-base-test-run"
    ok = base.start_daily_scheduler(
        thread_name=name, env_name="SCHED_TEST_TIME",
        default_time="23:00", task_label="测试任务", job=lambda: None,
    )
    assert ok is True
    assert any(t.name == name and t.is_alive() for t in threading.enumerate())
    # 同名活线程已在 → 幂等返回 False，不再多起一个
    count_named = sum(1 for t in threading.enumerate() if t.name == name)
    assert base.start_daily_scheduler(
        thread_name=name, env_name="SCHED_TEST_TIME",
        default_time="23:00", task_label="测试任务", job=lambda: None,
    ) is False
    assert sum(1 for t in threading.enumerate() if t.name == name) == count_named


def test_run_loop_calls_job_then_stops():
    """内部循环：定点到达后调一次 job，stop_event 置位则退出（不睡真实 24h）。"""
    calls = []
    stop_event = threading.Event()

    def job():
        calls.append(1)
        stop_event.set()  # 跑一次就停

    # target 设在当前时刻后 ~0.2s：循环极短 wait 后即触发一次 job，避免真睡 24h。
    now = datetime.datetime.now()
    target = (now + datetime.timedelta(seconds=0.2)).time()
    t = threading.Thread(
        target=base._run_loop, args=(target, job, stop_event), daemon=True,
    )
    t.start()
    t.join(timeout=3)
    assert calls == [1]
    assert not t.is_alive()
