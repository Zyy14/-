"""模特参考图黑名单：只对 OpenAI `moderation_blocked` 计数，满 3 次永久拉黑。

数据落 `assets/model_blacklist.json`，结构 `{ref_path: {count, reason, last}}`：
- count：该参考图累计被 OpenAI 内容审核拦截的次数；
- reason：最近一次拦截原因（固定 "moderation_blocked"）；
- last：最近一次命中的 ISO 时间戳。

只认 OpenAI moderation（gemini blocked、网关/网络错误一律不由本模块计数，由调用方
把关）。读写全程容错：文件缺失 / 损坏 / 非法结构一律安全降级为空，绝不抛异常，
不因黑名单读写失败阻断出图。读改写用文件锁做简单并发保护，防多进程写坏 JSON。
"""
from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path

import config

logger = logging.getLogger(__name__)

_BLACKLIST_PATH = config.ASSETS_DIR / "model_blacklist.json"
_THRESHOLD = 3  # count >= 3 即永久拉黑


def _path() -> Path:
    """黑名单文件路径（独立函数便于测试 monkeypatch）。"""
    return _BLACKLIST_PATH


def _load(path: Path) -> dict:
    """读黑名单 JSON；缺失/损坏/非法结构一律返回空 dict，绝不抛。"""
    try:
        if not path.exists():
            return {}
        with path.open("r", encoding="utf-8") as f:
            data = json.load(f)
        if not isinstance(data, dict):
            logger.warning(f"模特黑名单结构非法（非 dict），降级为空：{path}")
            return {}
        return data
    except (json.JSONDecodeError, OSError, ValueError) as e:
        logger.warning(f"读取模特黑名单失败，降级为空：{type(e).__name__}: {e}")
        return {}


def _save(path: Path, data: dict) -> None:
    """原子写黑名单：先写临时文件再 rename，避免写一半损坏。"""
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        tmp = path.with_suffix(path.suffix + ".tmp")
        with tmp.open("w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        tmp.replace(path)
    except OSError as e:
        logger.warning(f"写入模特黑名单失败（忽略，不阻断出图）：{type(e).__name__}: {e}")


def record_moderation_hit(ref_path: str) -> None:
    """记一次 OpenAI 内容审核拦截：对 ref_path 的 count +1，写回。

    满阈值（count>=3）时记 WARNING，提示该图已被永久拉黑。空 ref_path 忽略。
    读改写用文件锁串行化，防并发损坏。
    """
    if not ref_path:
        return
    path = _path()
    # 简单文件保护：加进程内锁 + 原子写。跨进程用 flock 兜底（不可用则降级为原子写）。
    with _file_guard(path):
        data = _load(path)
        entry = data.get(ref_path)
        count = (entry.get("count", 0) if isinstance(entry, dict) else 0) + 1
        data[ref_path] = {
            "count": count,
            "reason": "moderation_blocked",
            "last": datetime.now().isoformat(timespec="seconds"),
        }
        _save(path, data)
    if count >= _THRESHOLD:
        logger.warning(
            f"模特参考图已被内容审核拦截 {count} 次，永久拉黑，后续不再抽取：{ref_path}"
        )
    else:
        logger.info(f"模特参考图内容审核拦截计数 {count}/{_THRESHOLD}：{ref_path}")


def blacklisted_refs() -> set[str]:
    """返回累计被拦截 >= 阈值（3 次）的参考图路径集合。读失败降级为空集。"""
    data = _load(_path())
    out: set[str] = set()
    for ref, entry in data.items():
        if isinstance(entry, dict) and int(entry.get("count", 0) or 0) >= _THRESHOLD:
            out.add(ref)
    return out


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
