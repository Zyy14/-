from __future__ import annotations

import hashlib
import math
import random
import threading
from collections.abc import Sequence

from .store import PromptDataStore

FREQ_EXPONENT = 1.25
RECENCY_TAU = 15.0
RECENCY_FLOOR = 0.06


def option_weight(*, count: int, age: int | None) -> float:
    """次数越多越轻；刚出过的仍 > 0，隔得越久越接近未用过。"""
    freq = (1 + max(0, int(count))) ** (-FREQ_EXPONENT)
    if age is None:
        recency = 1.0
    else:
        recency = RECENCY_FLOOR + (1.0 - RECENCY_FLOOR) * (1.0 - math.exp(-max(0, int(age)) / RECENCY_TAU))
    return freq * recency


class DrawLedger:
    def __init__(self, seq: int = 0, stats: dict | None = None, package_hash: str = "") -> None:
        self.seq = int(seq)
        self.stats = {str(key): dict(value) for key, value in (stats or {}).items()}
        self.package_hash = package_hash

    def weight_for(self, option_id: str) -> float:
        rec = self.stats.get(option_id) or {}
        count = int(rec.get("count") or 0)
        last = rec.get("last_seq")
        age = None if last is None else max(0, self.seq - int(last))
        return option_weight(count=count, age=age)

    def pick(self, option_ids: Sequence[str], exclude: set[str], rng=None) -> str:
        rng = rng or random
        pool = [option_id for option_id in option_ids if option_id not in exclude]
        if not pool:
            pool = list(option_ids)
        weights = [self.weight_for(option_id) for option_id in pool]
        return rng.choices(pool, weights=weights, k=1)[0]

    def record(self, option_id: str) -> None:
        self.seq += 1
        rec = self.stats.setdefault(option_id, {"count": 0, "last_seq": 0})
        rec["count"] = int(rec.get("count") or 0) + 1
        rec["last_seq"] = self.seq

    def to_dict(self) -> dict:
        return {"seq": self.seq, "stats": self.stats, "package_hash": self.package_hash}

    @classmethod
    def from_dict(cls, payload: dict, *, package_hash: str) -> DrawLedger:
        stored_hash = str(payload.get("package_hash") or "")
        if stored_hash != package_hash:
            return cls(package_hash=package_hash)
        return cls(
            seq=int(payload.get("seq") or 0),
            stats=dict(payload.get("stats") or {}),
            package_hash=package_hash,
        )


class FairDrawStore:
    def __init__(self, store: PromptDataStore) -> None:
        self.store = store
        self._locks: dict[str, threading.Lock] = {}
        self._guard = threading.Lock()

    @staticmethod
    def app_key(app_name: str) -> str:
        return hashlib.sha256((app_name or "").strip().encode("utf-8")).hexdigest()[:16]

    def _relative(self, theme: str, dim_id: str, app_name: str) -> tuple[str, ...]:
        return ("draw-stats", theme, dim_id, f"{self.app_key(app_name)}.json")

    def _lock(self, relative: tuple[str, ...]) -> threading.Lock:
        token = "/".join(relative)
        with self._guard:
            return self._locks.setdefault(token, threading.Lock())

    def load(self, theme: str, dim_id: str, app_name: str, package_hash: str) -> DrawLedger:
        try:
            payload = self.store.read_json(self._relative(theme, dim_id, app_name))
        except FileNotFoundError:
            return DrawLedger(package_hash=package_hash)
        return DrawLedger.from_dict(payload, package_hash=package_hash)

    def save(self, theme: str, dim_id: str, app_name: str, ledger: DrawLedger) -> None:
        self.store.write_json(self._relative(theme, dim_id, app_name), ledger.to_dict())

    def draw_batch(
        self,
        theme: str,
        dim_id: str,
        app_name: str,
        package_hash: str,
        option_ids: Sequence[str],
        count: int,
        rng=None,
    ) -> list[str]:
        relative = self._relative(theme, dim_id, app_name)
        with self._lock(relative):
            ledger = self.load(theme, dim_id, app_name, package_hash)
            picks: list[str] = []
            exclude: set[str] = set()
            for _ in range(max(0, int(count))):
                chosen = ledger.pick(option_ids, exclude, rng=rng)
                ledger.record(chosen)
                exclude.add(chosen)
                picks.append(chosen)
            self.save(theme, dim_id, app_name, ledger)
            return picks
