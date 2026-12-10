"""按套分配出图、分析和审核名额。

全进程最多两套同时执行。只有一套时，出图 6、分析 4、审核 4 都给它。
两套同时在跑时，先开始的套是 4/3/3，后开始的套是 2/1/1。空着的名额不借给另一套。
已经领走的请求在第二套进入后可以继续持有，新的领取要等占用降回新上限。
"""
from __future__ import annotations

from contextlib import contextmanager
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from threading import Condition, Lock

PROCESS_LIMITS = {"generation": 6, "analysis": 4, "review": 4}
_PAIR_LIMITS = {
    "generation": (4, 2),
    "analysis": (3, 1),
    "review": (3, 1),
}
_MAX_ACTIVE_SETS = 2

_CURRENT_SET: ContextVar[int | None] = ContextVar("collage_set_seq", default=None)
_lock = Lock()
_cv = Condition(_lock)
_next_seq = 1
_epoch = 0
_sets: dict[int, "_Set"] = {}
_anonymous_holding: dict[str, int] = {}
_anonymous_waiting: dict[str, int] = {}
_detached: dict[str, int] = {}


@dataclass
class _Set:
    admitted: bool = False
    holding: dict[str, int] = field(default_factory=dict)
    waiting: dict[str, int] = field(default_factory=dict)


class SetTicket:
    """一次 enter_set 的凭证。离开时用它注销席位并恢复 ContextVar。"""

    def __init__(self, seq: int, token: Token):
        self.seq = seq
        self.token = token


class ResourceHold:
    """一次领到的名额。释放时必须交回同一个对象。"""

    def __init__(self, seq: int | None, resource: str):
        self.seq = seq
        self.resource = resource


def reset_for_tests() -> None:
    """清掉进程内的套和名额。只给测试用，避免上一例泄漏把下一例堵死。"""
    global _epoch
    with _lock:
        _epoch += 1
        _sets.clear()
        _anonymous_holding.clear()
        _anonymous_waiting.clear()
        _detached.clear()
        _cv.notify_all()
    _CURRENT_SET.set(None)


def enter_set() -> SetTicket:
    """登记一套并等到它成为最早的两套之一，然后把序号写入当前上下文。"""
    global _next_seq
    with _lock:
        seq = _next_seq
        _next_seq += 1
        epoch = _epoch
        _sets[seq] = _Set()
        while _older_alive(seq) >= _MAX_ACTIVE_SETS:
            _cv.wait()
            if epoch != _epoch or seq not in _sets:
                raise RuntimeError("公平池已重置")
        _sets[seq].admitted = True
    token = _CURRENT_SET.set(seq)
    return SetTicket(seq, token)


def leave_set(ticket: SetTicket) -> None:
    """注销一套。尚未归还的名额改记到脱离占用，等请求结束再减掉。"""
    with _lock:
        state = _sets.pop(ticket.seq, None)
        if state is not None:
            for resource, count in state.holding.items():
                if count:
                    _detached[resource] = _detached.get(resource, 0) + count
        _cv.notify_all()
    _CURRENT_SET.reset(ticket.token)


def scheduler_resource_limits() -> dict[str, int]:
    """返回当前套的步骤提交上限。没有登记套时返回进程总数。"""
    with _lock:
        seq = _CURRENT_SET.get()
        if seq is None or seq not in _sets or not _sets[seq].admitted:
            return dict(PROCESS_LIMITS)
        return {name: _ceiling(seq, name) for name in PROCESS_LIMITS}


@contextmanager
def resource_slot(resource: str):
    """领一个名额，离开 with 时归还。领不到就等，不把这次请求判失败。"""
    hold = acquire_resource(resource)
    try:
        yield
    finally:
        release_resource(hold)


def acquire_resource(resource: str) -> ResourceHold:
    if resource not in PROCESS_LIMITS:
        raise ValueError(f"未知资源 {resource!r}")
    with _lock:
        seq = _CURRENT_SET.get()
        epoch = _epoch
        _add(_waiting_table(seq), seq, resource, 1)
        try:
            while not _can_grant(seq, resource):
                _cv.wait()
                if epoch != _epoch or (seq is not None and seq not in _sets):
                    raise RuntimeError("套已结束")
            _add(_holding_table(seq), seq, resource, 1)
        finally:
            _add(_waiting_table(seq), seq, resource, -1)
    return ResourceHold(seq, resource)


def release_resource(hold: ResourceHold) -> None:
    with _lock:
        if hold.seq is None:
            _anonymous_holding[hold.resource] = _anonymous_holding.get(hold.resource, 0) - 1
        elif hold.seq in _sets:
            state = _sets[hold.seq]
            state.holding[hold.resource] = state.holding.get(hold.resource, 0) - 1
        else:
            _detached[hold.resource] = _detached.get(hold.resource, 0) - 1
        _cv.notify_all()


def pool_snapshot() -> dict:
    """测试观察占用和等待。返回的是拷贝。"""
    with _lock:
        return {
            "active": sorted(seq for seq, state in _sets.items() if state.admitted),
            "queued": sorted(seq for seq, state in _sets.items() if not state.admitted),
            "holding": {seq: dict(state.holding) for seq, state in _sets.items()},
            "waiting": {seq: dict(state.waiting) for seq, state in _sets.items()},
            "anonymous_holding": dict(_anonymous_holding),
            "anonymous_waiting": dict(_anonymous_waiting),
        }


def _older_alive(seq: int) -> int:
    return sum(1 for other in _sets if other < seq)


def _active_seqs() -> list[int]:
    return sorted(seq for seq, state in _sets.items() if state.admitted)


def _ceiling(seq: int, resource: str) -> int:
    active = _active_seqs()
    if len(active) <= 1 or seq not in active:
        return PROCESS_LIMITS[resource]
    index = min(active.index(seq), 1)
    return _PAIR_LIMITS[resource][index]


def _total(resource: str) -> int:
    total = _detached.get(resource, 0) + _anonymous_holding.get(resource, 0)
    for state in _sets.values():
        total += state.holding.get(resource, 0)
    return total


def _can_grant(seq: int | None, resource: str) -> bool:
    if _total(resource) >= PROCESS_LIMITS[resource]:
        return False
    if _earlier_waiting(seq, resource):
        return False
    if seq is None:
        return True
    state = _sets.get(seq)
    if state is None or not state.admitted:
        return False
    return state.holding.get(resource, 0) < _ceiling(seq, resource)


def _earlier_waiting(seq: int | None, resource: str) -> bool:
    for other, state in _sets.items():
        if not state.admitted:
            continue
        if seq is not None and other >= seq:
            continue
        if state.waiting.get(resource, 0) > 0 and state.holding.get(resource, 0) < _ceiling(other, resource):
            return True
    return False


def _waiting_table(seq: int | None):
    if seq is None:
        return _anonymous_waiting
    state = _sets.get(seq)
    return None if state is None else state.waiting


def _holding_table(seq: int | None):
    if seq is None:
        return _anonymous_holding
    state = _sets.get(seq)
    return None if state is None else state.holding


def _add(table: dict[str, int] | None, seq: int | None, resource: str, delta: int) -> None:
    del seq
    if table is None:
        return
    table[resource] = table.get(resource, 0) + delta
