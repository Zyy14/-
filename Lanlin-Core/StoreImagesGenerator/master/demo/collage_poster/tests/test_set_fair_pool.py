"""套级公平池：最多两套同时执行，出图/分析/审核按套切开。"""
from __future__ import annotations

import threading
import time
from contextvars import copy_context

import pytest

from demo.collage_poster import set_fair_pool as pool


@pytest.fixture(autouse=True)
def _reset_pool():
    pool.reset_for_tests()
    yield
    pool.reset_for_tests()


def _wait_until(predicate, timeout=2.0):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.01)
    raise AssertionError("条件在超时内没有成立")


def _waiting(seq, resource):
    return pool.pool_snapshot()["waiting"].get(seq, {}).get(resource, 0)


def _holding(seq, resource):
    return pool.pool_snapshot()["holding"].get(seq, {}).get(resource, 0)


def _start_in_set(fn):
    """在当前套的上下文里跑 fn，和 parallel_runner 复制 ContextVar 的方式一致。"""
    thread = threading.Thread(target=copy_context().run, args=(fn,), daemon=True)
    thread.start()
    return thread


def test_single_set_can_hold_full_process_limits():
    ticket = pool.enter_set()
    try:
        assert pool.scheduler_resource_limits() == {
            "generation": 6, "analysis": 4, "review": 4,
        }
        holds = (
            [pool.acquire_resource("generation") for _ in range(6)]
            + [pool.acquire_resource("analysis") for _ in range(4)]
            + [pool.acquire_resource("review") for _ in range(4)]
        )
        assert _holding(ticket.seq, "generation") == 6
        assert _holding(ticket.seq, "analysis") == 4
        assert _holding(ticket.seq, "review") == 4
        for hold in holds:
            pool.release_resource(hold)
    finally:
        pool.leave_set(ticket)


def test_two_sets_use_split_ceilings_and_do_not_lend_idle_quota():
    limits = {}
    entered = threading.Event()
    later_ready = threading.Event()
    release = threading.Event()

    def earlier():
        ticket = pool.enter_set()
        try:
            entered.set()
            assert later_ready.wait(timeout=2)
            limits["earlier"] = pool.scheduler_resource_limits()
            release.set()
        finally:
            pool.leave_set(ticket)

    def later():
        ticket = pool.enter_set()
        try:
            holds = [pool.acquire_resource("generation") for _ in range(2)]
            got = threading.Event()

            def third():
                hold = pool.acquire_resource("generation")
                got.set()
                pool.release_resource(hold)

            child = _start_in_set(third)
            _wait_until(lambda: _waiting(ticket.seq, "generation") == 1)
            assert not got.is_set()
            assert _holding(ticket.seq, "generation") == 2
            limits["later"] = pool.scheduler_resource_limits()
            later_ready.set()
            assert release.wait(timeout=2)
            pool.release_resource(holds.pop())
            child.join(timeout=2)
            assert not child.is_alive()
            for hold in holds:
                pool.release_resource(hold)
        finally:
            pool.leave_set(ticket)

    first = threading.Thread(target=earlier)
    second = threading.Thread(target=later)
    first.start()
    assert entered.wait(timeout=2)
    second.start()
    first.join(timeout=2)
    second.join(timeout=2)
    assert not first.is_alive()
    assert not second.is_alive()
    assert limits["earlier"] == {"generation": 4, "analysis": 3, "review": 3}
    assert limits["later"] == {"generation": 2, "analysis": 1, "review": 1}


def test_earlier_waiter_is_served_before_the_later_set():
    earlier_holding = threading.Event()
    later_in = threading.Event()
    anonymous_full = threading.Event()
    earlier_got = threading.Event()
    later_got = threading.Event()
    finish = threading.Event()
    seqs = {}

    def earlier():
        ticket = pool.enter_set()
        seqs["earlier"] = ticket.seq
        try:
            holds = [pool.acquire_resource("generation") for _ in range(3)]
            earlier_holding.set()
            assert anonymous_full.wait(timeout=2)
            assert later_in.wait(timeout=2)

            def fourth():
                pool.acquire_resource("generation")
                earlier_got.set()

            _start_in_set(fourth)
            _wait_until(lambda: _waiting(ticket.seq, "generation") == 1)
            _wait_until(lambda: _waiting(seqs["later"], "generation") == 1)
            assert anonymous_full.wait(timeout=2)
            seqs["release_one"].set()
            assert earlier_got.wait(timeout=2)
            assert not later_got.is_set()
            assert _holding(ticket.seq, "generation") == 4
            assert _holding(seqs["later"], "generation") == 0
            finish.set()
            for hold in holds:
                pool.release_resource(hold)
        finally:
            pool.leave_set(ticket)

    def later():
        assert earlier_holding.wait(timeout=2)
        ticket = pool.enter_set()
        seqs["later"] = ticket.seq
        try:
            assert anonymous_full.wait(timeout=2)
            later_in.set()

            def first():
                try:
                    pool.acquire_resource("generation")
                except RuntimeError:
                    return
                later_got.set()

            _start_in_set(first)
            finish.wait(timeout=2)
        finally:
            pool.leave_set(ticket)

    def fill_anonymous():
        assert earlier_holding.wait(timeout=2)
        holds = [pool.acquire_resource("generation") for _ in range(3)]
        anonymous_full.set()
        assert seqs["release_one"].wait(timeout=2)
        pool.release_resource(holds.pop())
        finish.wait(timeout=2)
        for hold in holds:
            pool.release_resource(hold)

    seqs["release_one"] = threading.Event()
    threads = [
        threading.Thread(target=earlier),
        threading.Thread(target=later),
        threading.Thread(target=fill_anonymous),
    ]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=3)
        assert not thread.is_alive()


def test_third_set_waits_outside_until_one_leaves_and_limits_follow_the_new_pair():
    started = []
    lock = threading.Lock()
    third_entered = threading.Event()
    limits = {}

    def run_set(name, hold):
        ticket = pool.enter_set()
        try:
            with lock:
                started.append(name)
            if name == "third":
                limits["third"] = pool.scheduler_resource_limits()
                third_entered.set()
            hold.wait(timeout=2)
        finally:
            pool.leave_set(ticket)

    holds = [threading.Event(), threading.Event(), threading.Event()]
    threads = [
        threading.Thread(target=run_set, args=("first", holds[0])),
        threading.Thread(target=run_set, args=("second", holds[1])),
        threading.Thread(target=run_set, args=("third", holds[2])),
    ]
    for thread in threads:
        thread.start()
    _wait_until(lambda: {"first", "second"} <= set(started))
    time.sleep(0.05)
    assert "third" not in started
    holds[0].set()
    assert third_entered.wait(timeout=2)
    assert limits["third"] == {"generation": 2, "analysis": 1, "review": 1}
    holds[1].set()
    holds[2].set()
    for thread in threads:
        thread.join(timeout=2)
        assert not thread.is_alive()


def test_in_flight_above_new_ceiling_is_kept_and_freed_slots_fill_the_later_set():
    holding_six = threading.Event()
    later_waiting = threading.Event()
    extra_got = threading.Event()
    later_full = threading.Event()
    finish = threading.Event()
    seqs = {}

    def earlier():
        ticket = pool.enter_set()
        seqs["earlier"] = ticket.seq
        try:
            holds = [pool.acquire_resource("generation") for _ in range(6)]
            holding_six.set()
            assert later_waiting.wait(timeout=2)

            def extra():
                try:
                    pool.acquire_resource("generation")
                except RuntimeError:
                    return
                extra_got.set()

            _start_in_set(extra)
            _wait_until(lambda: _waiting(ticket.seq, "generation") == 1)
            pool.release_resource(holds.pop())
            pool.release_resource(holds.pop())
            assert later_full.wait(timeout=2)
            assert not extra_got.is_set()
            assert _holding(ticket.seq, "generation") == 4
            finish.wait(timeout=2)
            for hold in holds:
                pool.release_resource(hold)
        finally:
            pool.leave_set(ticket)

    def later():
        assert holding_six.wait(timeout=2)
        ticket = pool.enter_set()
        seqs["later"] = ticket.seq
        try:
            def take():
                pool.acquire_resource("generation")
                pool.acquire_resource("generation")
                later_full.set()

            _start_in_set(take)
            _wait_until(lambda: _waiting(ticket.seq, "generation") == 1)
            later_waiting.set()
            finish.wait(timeout=2)
        finally:
            pool.leave_set(ticket)

    threads = [threading.Thread(target=earlier), threading.Thread(target=later)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=3)
        assert not thread.is_alive()


def test_leave_after_exception_frees_the_seat():
    with pytest.raises(RuntimeError, match="boom"):
        ticket = pool.enter_set()
        try:
            raise RuntimeError("boom")
        finally:
            pool.leave_set(ticket)
    assert pool.pool_snapshot()["active"] == []
    again = pool.enter_set()
    pool.leave_set(again)
