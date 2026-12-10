"""从现有日志和产物汇总中转站调用与套图。

不改日志行的写法。每个文件记下路径、大小、修改时间和内容哈希：
大小和修改时间都没变就不再读取；内容曾经分析过（例如轮转改名）不重复计数。
源文件被删掉之后，已经同步进缓存的按日计数仍然保留。
"""
from __future__ import annotations

import hashlib
import json
import logging
import threading
from datetime import datetime
from pathlib import Path

import config

logger = logging.getLogger(__name__)

IMAGE_MODEL_UNNAMED = "生图（日志未写模型名）"
TEXT_MODEL_UNNAMED = "文本（日志未写模型名）"

_IMAGE_SUFFIXES = (".png", ".jpg", ".jpeg", ".webp")
_CACHE_VERSION = 3
_lock = threading.Lock()


def drafts_dir() -> Path:
    return config.BASE_DIR / "designer_drafts"


def cache_path() -> Path:
    return config.LOG_DIR / "usage_cache.json"


def _load_bytes(path: Path) -> bytes:
    return path.read_bytes()


def _blank_day() -> dict:
    return {
        "calls": {},
        "designer_sets": 0,
        "designer_images": 0,
        "formal_sets": 0,
        "formal_images": 0,
    }


def _call_key(host: str, model: str) -> str:
    return f"{host}\n{model}"


def _add_call(days: dict, day: str, host: str, model: str, ok: bool) -> None:
    bucket = days.setdefault(day, _blank_day())
    slot = bucket["calls"].setdefault(
        _call_key(host, model),
        {"host": host, "model": model, "ok": 0, "fail": 0},
    )
    slot["ok" if ok else "fail"] += 1


def _parse_log(data: bytes) -> dict:
    """从 app.log 抽出按日的中转站调用，以及设计台每次成功出图。

    设计台只计「生成完成」的张数，同一页多次成功各算一张。下载结果图的请求不计入。
    """
    import re

    ts_re = re.compile(r"^\[(\d{4}-\d{2}-\d{2}) ")
    http_re = re.compile(
        r'HTTP Request: [A-Z]+ https?://(?P<host>[^/\s]+)(?P<path>\S*) '
        r'"HTTP/[\d.]+ (?P<status>\d+)'
    )
    model_re = re.compile(r"/models/([^/:]+)")
    done_re = re.compile(r"任务 \S+ P\d+ 生成完成")
    days: dict = {}
    for raw in data.decode("utf-8", errors="replace").splitlines():
        ts = ts_re.match(raw)
        if not ts:
            continue
        if done_re.search(raw):
            bucket = days.setdefault(ts.group(1), _blank_day())
            bucket["designer_images"] += 1
        http = http_re.search(raw)
        if not http:
            continue
        path = http.group("path").split("?", 1)[0]
        model = None
        if ":generateContent" in path:
            found = model_re.search(path)
            model = found.group(1) if found else None
        elif path.startswith("/v1/images/edits") or path.startswith("/v1/images/generations"):
            model = IMAGE_MODEL_UNNAMED
        elif path.startswith("/v1/chat/completions"):
            model = TEXT_MODEL_UNNAMED
        if not model:
            continue
        status = int(http.group("status"))
        _add_call(days, ts.group(1), http.group("host"), model, 200 <= status < 300)
    return days


def _artifact_count(artifacts) -> int:
    count = 0
    for item in artifacts or []:
        if isinstance(item, str):
            name = item
        elif isinstance(item, dict):
            name = str(item.get("rel_path") or item.get("path") or item.get("name") or "")
        else:
            continue
        if name.lower().endswith(_IMAGE_SUFFIXES):
            count += 1
    return count


def _parse_collage(data: bytes) -> dict:
    """一份正式出图 meta：status=done 且至少一张图才算一套。"""
    text = data.decode("utf-8", errors="replace").strip()
    if not text:
        return {}
    doc = json.loads(text)
    if not isinstance(doc, dict) or doc.get("status") != "done":
        return {}
    stamp = str(doc.get("batch_stamp") or "")
    if len(stamp) < 8 or not stamp[:8].isdigit():
        return {}
    images = _artifact_count(doc.get("artifacts"))
    if images <= 0:
        return {}
    day = f"{stamp[:4]}-{stamp[4:6]}-{stamp[6:8]}"
    bucket = _blank_day()
    bucket["formal_sets"] = 1
    bucket["formal_images"] = images
    return {day: bucket}


def _parse(kind: str, data: bytes) -> dict:
    if kind == "log":
        return _parse_log(data)
    if kind == "collage":
        return _parse_collage(data)
    return {}


def _iter_sources():
    log_dir = config.LOG_DIR
    if log_dir.is_dir():
        current = log_dir / "app.log"
        if current.is_file():
            yield current, "log"
        numbered = []
        for path in log_dir.glob("app.log.*"):
            suffix = path.name.rsplit(".", 1)[-1]
            if path.is_file() and suffix.isdigit():
                numbered.append(path)
        for path in sorted(numbered, key=lambda p: int(p.name.rsplit(".", 1)[-1])):
            yield path, "log"

    out = config.OUTPUT_DIR
    if out.is_dir():
        for path in sorted(out.glob("*/collage/*/v*/meta.json")):
            if path.is_file():
                yield path, "collage"


def _load_cache() -> dict:
    path = cache_path()
    if not path.is_file():
        return {"files": {}, "blobs": {}, "archived": {}}
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        logger.warning("用量缓存无法读取，将重新分析", exc_info=True)
        return {"files": {}, "blobs": {}, "archived": {}}
    if not isinstance(doc, dict) or doc.get("version") != _CACHE_VERSION:
        return {"files": {}, "blobs": {}, "archived": {}}
    doc.setdefault("files", {})
    doc.setdefault("blobs", {})
    doc.setdefault("archived", {})
    return doc


def _save_cache(doc: dict) -> None:
    path = cache_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(path)


def _take_blob(blobs: dict, archived: dict, digest: str) -> bool:
    """内容哈希已有计数时复用，并从归档挪回活跃区。返回是否已有。"""
    if digest in blobs:
        archived.pop(digest, None)
        return True
    if digest in archived:
        blobs[digest] = archived.pop(digest)
        return True
    return False


def sync() -> dict:
    """扫描日志、设计台草稿和正式出图清单，跳过未改动的文件。"""
    with _lock:
        old = _load_cache()
        old_files = old.get("files") or {}
        blobs = dict(old.get("blobs") or {})
        archived = dict(old.get("archived") or {})
        new_files: dict = {}
        active: set[str] = set()
        parsed = 0
        skipped = 0

        for path, kind in _iter_sources():
            key = str(path.resolve())
            try:
                st = path.stat()
            except OSError:
                continue
            size = int(st.st_size)
            mtime_ns = int(getattr(st, "st_mtime_ns", int(st.st_mtime * 1_000_000_000)))
            prev = old_files.get(key)
            if (
                isinstance(prev, dict)
                and prev.get("size") == size
                and prev.get("mtime_ns") == mtime_ns
                and prev.get("sha256")
            ):
                digest = prev["sha256"]
                new_files[key] = {
                    "size": size,
                    "mtime_ns": mtime_ns,
                    "sha256": digest,
                    "kind": kind,
                }
                active.add(digest)
                _take_blob(blobs, archived, digest)
                skipped += 1
                continue

            try:
                data = _load_bytes(path)
            except OSError:
                logger.warning("用量统计读取失败：%s", path, exc_info=True)
                continue
            digest = hashlib.sha256(data).hexdigest()
            new_files[key] = {
                "size": size,
                "mtime_ns": mtime_ns,
                "sha256": digest,
                "kind": kind,
            }
            active.add(digest)
            if _take_blob(blobs, archived, digest):
                skipped += 1
                continue
            try:
                days = _parse(kind, data)
            except (json.JSONDecodeError, UnicodeError, ValueError):
                logger.warning("用量统计跳过无法解析的文件：%s", path)
                days = {}
            blobs[digest] = {"days": days}
            parsed += 1

        previous_hash = {
            path: meta.get("sha256")
            for path, meta in old_files.items()
            if isinstance(meta, dict)
        }
        for digest in list(blobs):
            if digest in active:
                continue
            superseded = any(
                old_digest == digest
                and path in new_files
                and new_files[path].get("sha256") != digest
                for path, old_digest in previous_hash.items()
            )
            if superseded:
                blobs.pop(digest, None)
            else:
                archived[digest] = blobs.pop(digest)

        synced_at = datetime.now().isoformat(timespec="seconds")
        _save_cache({
            "version": _CACHE_VERSION,
            "files": new_files,
            "blobs": blobs,
            "archived": archived,
            "synced_at": synced_at,
        })
        return {"parsed": parsed, "skipped": skipped, "synced_at": synced_at}


def _in_range(day: str, date_from: str | None, date_to: str | None) -> bool:
    if date_from and day < date_from:
        return False
    if date_to and day > date_to:
        return False
    return True


def _merge_bucket(into: dict, src: dict) -> None:
    into["designer_sets"] += int(src.get("designer_sets") or 0)
    into["designer_images"] += int(src.get("designer_images") or 0)
    into["formal_sets"] += int(src.get("formal_sets") or 0)
    into["formal_images"] += int(src.get("formal_images") or 0)
    for slot in (src.get("calls") or {}).values():
        if not isinstance(slot, dict):
            continue
        host = str(slot.get("host") or "")
        model = str(slot.get("model") or "")
        acc = into["calls"].setdefault(
            _call_key(host, model),
            {"host": host, "model": model, "ok": 0, "fail": 0},
        )
        acc["ok"] += int(slot.get("ok") or 0)
        acc["fail"] += int(slot.get("fail") or 0)


def query(date_from: str | None = None, date_to: str | None = None) -> dict:
    """按日期汇总最近一次同步的结果。同一内容只计一次。"""
    cache = _load_cache()
    merged = _blank_day()
    seen: set[str] = set()

    def absorb(digest: str, blob: dict) -> None:
        if not digest or digest in seen or not isinstance(blob, dict):
            return
        seen.add(digest)
        for day, bucket in (blob.get("days") or {}).items():
            if isinstance(bucket, dict) and _in_range(str(day), date_from, date_to):
                _merge_bucket(merged, bucket)

    for meta in (cache.get("files") or {}).values():
        if not isinstance(meta, dict):
            continue
        digest = meta.get("sha256")
        absorb(digest, (cache.get("blobs") or {}).get(digest))
    for digest, blob in (cache.get("archived") or {}).items():
        absorb(digest, blob)

    calls = sorted(
        merged["calls"].values(),
        key=lambda item: (-(item["ok"] + item["fail"]), item["host"], item["model"]),
    )
    return {
        "calls": calls,
        "sets": {
            "designer": {
                "sets": merged["designer_sets"],
                "images": merged["designer_images"],
            },
            "formal": {
                "sets": merged["formal_sets"],
                "images": merged["formal_images"],
            },
        },
        "synced_at": cache.get("synced_at"),
    }
