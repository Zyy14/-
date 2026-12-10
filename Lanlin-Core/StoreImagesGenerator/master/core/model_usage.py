"""模特参考图「采用计数」：某套被确认选用时，其库存模特各 +1，满 3 次不再可用。

与 model_blacklist（只对 OpenAI 内容审核拦截计数）是**互相独立**的两套机制：
- 黑名单：被内容审核拦截 >= 3 次 → 永久拉黑（图本身有问题）；
- 采用计数（本模块）：被实际选用 >= 3 次 → 不再抽取（雨露均沾、避免撞脸）。
两者最终都并入 pick_model_refs 的 exclude，一起从可抽池里剔除。

数据落 `assets/model_usage.json`，结构：
- `{ref_key: {count, last}}`：ref_key 是 `core.asset_ref.to_storage_key` 归一后的
  存储 key——落在 assets/ 下的参考图存相对路径（如 `"female_models/abc.jpg"`），
  跨机器/跨 checkout 目录一致；count = 该参考图累计被采用次数，last = 最近一次
  ISO 时间戳；
- `"__alert_state__": {gender: "below"|"ok"}`：记录各性别池上次是否已在告警阈值下，
  供「跨阈值只报一次」的防刷屏判定（不是模特路径，读写时单独隔离）。

读写全程容错：文件缺失 / 损坏 / 非法结构一律安全降级为空，绝不抛异常，不因计数
读写失败阻断确认选套。读改写用文件锁串行化，防多进程写坏 JSON。

对调用方（`record_adoption` 的入参、`exhausted_refs` 的返回值）完全透明：入参
出参仍是调用方熟悉的绝对路径，只有落盘的 JSON key 换成了可移植的相对路径
（详见 `core/asset_ref.py` 与 `docs/superpowers/specs/2026-09-17-仓库资源治理-design.md`）。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

import config
from core.asset_ref import to_display_ref, to_storage_key

logger = logging.getLogger(__name__)

_USAGE_PATH = config.ASSETS_DIR / "model_usage.json"
_THRESHOLD = 3  # count >= 3 即不再可用
_ALERT_KEY = "__alert_state__"  # 保留键：存告警防抖状态，非模特路径


def _path() -> Path:
    """采用计数文件路径（独立函数便于测试 monkeypatch）。"""
    return _USAGE_PATH


def _load(path: Path) -> dict:
    """读采用计数 JSON；缺失/损坏/非法结构一律返回空 dict，绝不抛。"""
    try:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            logger.warning(f"模特采用计数结构非法（非 dict），降级为空：{path}")
            return {}
        return data
    except (json.JSONDecodeError, OSError, ValueError) as e:
        logger.warning(f"读取模特采用计数失败，降级为空：{type(e).__name__}: {e}")
        return {}


def _save(path: Path, data: dict) -> None:
    """原子写采用计数：先写临时文件再 rename，避免写一半损坏。"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(path)
    except OSError as e:
        logger.warning(f"写入模特采用计数失败（忽略，不阻断选套）：{type(e).__name__}: {e}")


def record_adoption(ref_paths) -> None:
    """记一次「采用」：对给定库存模特路径去重后各 count +1，写回。

    ref_paths：本套实际用到的库存模特路径列表（调用方已过滤到仅库存池、去重）。
    空/None 忽略；内部再做一次去重与空串过滤兜底。满阈值（count>=3）记 WARNING
    提示该图已不再可用。读改写用文件锁串行化，防并发损坏。
    """
    if not ref_paths:
        return
    uniq = {to_storage_key(p) for p in ref_paths if p and p != _ALERT_KEY}
    if not uniq:
        return
    path = _path()
    reached: list[tuple[str, int]] = []
    with _file_guard(path):
        data = _load(path)
        now = datetime.now().isoformat(timespec="seconds")
        for key in uniq:
            entry = data.get(key)
            count = (entry.get("count", 0) if isinstance(entry, dict) else 0) + 1
            data[key] = {"count": count, "last": now}
            if count >= _THRESHOLD:
                reached.append((key, count))
        _save(path, data)
    for key, count in reached:
        logger.warning(f"模特参考图已被采用 {count} 次，达阈值不再抽取：{to_display_ref(key)}")


def drop_ref(ref_path: str) -> None:
    """从采用计数 JSON 里删掉一条路径；不存在或保留键则忽略。"""
    if not ref_path or ref_path == _ALERT_KEY:
        return
    key = to_storage_key(ref_path)
    path = _path()
    with _file_guard(path):
        data = _load(path)
        if key not in data:
            return
        data.pop(key, None)
        _save(path, data)


def exhausted_refs() -> set[str]:
    """返回累计被采用 >= 阈值（3 次）的参考图路径集合（当前机器可用的绝对路径）。

    读失败降级为空集。存储 key 按当前 `config.ASSETS_DIR` 还原成绝对路径，
    与调用方（如 `prompt_builder.pick_model_refs` 的池）路径格式一致。
    """
    data = _load(_path())
    out: set[str] = set()
    for ref, entry in data.items():
        if ref == _ALERT_KEY:
            continue
        if isinstance(entry, dict) and int(entry.get("count", 0) or 0) >= _THRESHOLD:
            out.add(to_display_ref(ref))
    return out


def usage_counts() -> dict[str, dict]:
    """返回全部采用记录 `{存储key: {count, last}}`（含未满阈值的），供只读可视化。

    key 保持落盘的存储 key；跳过 `__alert_state__` 保留键与非法条目，读失败降级为空，绝不抛。
    """
    out: dict[str, dict] = {}
    for ref, entry in _load(_path()).items():
        if ref == _ALERT_KEY or not isinstance(entry, dict):
            continue
        try:
            count = int(entry.get("count", 0) or 0)
        except (TypeError, ValueError):
            continue
        out[ref] = {"count": count, "last": entry.get("last") or ""}
    return out


def load_alert_state() -> dict:
    """读各性别池的告警防抖状态 {gender: "below"|"ok"}；缺失/非法降级为空 dict。"""
    state = _load(_path()).get(_ALERT_KEY)
    return dict(state) if isinstance(state, dict) else {}


def set_alert_state(gender: str, below: bool) -> None:
    """把某性别池的告警状态写回（below→"below"，否则"ok"）。锁内读改写。"""
    if not gender:
        return
    path = _path()
    with _file_guard(path):
        data = _load(path)
        state = data.get(_ALERT_KEY)
        if not isinstance(state, dict):
            state = {}
        state[gender] = "below" if below else "ok"
        data[_ALERT_KEY] = state
        _save(path, data)


class _file_guard:
    """轻量文件锁上下文：优先 fcntl.flock（POSIX），不可用时降级为无操作。

    仅用于把「读-改-写」串行化，防多进程同时写坏 JSON。锁失败绝不阻断，
    最坏退化到「无锁 + 原子写」，仍不会写出半个文件。
    """

    def __init__(self, path: Path):
        self._lockfile = path.with_suffix(path.suffix + ".lock")
        self._fh = None

    def __enter__(self):
        try:
            import fcntl

            self._lockfile.parent.mkdir(parents=True, exist_ok=True)
            self._fh = self._lockfile.open("w")
            fcntl.flock(self._fh.fileno(), fcntl.LOCK_EX)
        except (ImportError, OSError):
            self._fh = None
        return self

    def __exit__(self, *exc):
        if self._fh is not None:
            try:
                import fcntl

                fcntl.flock(self._fh.fileno(), fcntl.LOCK_UN)
            except (ImportError, OSError):
                pass
            finally:
                self._fh.close()
                self._fh = None
        return False
