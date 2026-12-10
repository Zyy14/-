"""全局模特池：读写 assets/{female,male}_models，变更后清 _model_refs 缓存。"""
from __future__ import annotations

import hashlib
from pathlib import Path

import config

GENDERS = ("female", "male")
ALLOWED_EXT = {".png", ".jpg", ".jpeg", ".webp"}


def _normalize_gender(gender: str) -> str:
    if gender not in GENDERS:
        raise ValueError(f"非法 gender：{gender!r}")
    return gender


def normalize_filename(filename: str) -> str:
    raw = (filename or "").strip()
    name = Path(raw).name
    if not raw or name != raw or name in {".", ".."}:
        raise ValueError(f"非法文件名：{filename!r}")
    return name


def _normalize_ext(ext: str) -> str:
    e = (ext or "").strip().lower()
    if not e.startswith("."):
        e = f".{e}"
    if e not in ALLOWED_EXT:
        raise ValueError(f"不支持的格式：{ext}")
    return e


def gender_dir(gender: str) -> Path:
    return config.ASSETS_DIR / f"{_normalize_gender(gender)}_models"


def invalidate_cache() -> None:
    from core import prompt_builder
    prompt_builder._model_refs.cache_clear()


def list_pool(gender: str | None = None) -> dict[str, list[dict]]:
    genders = GENDERS if gender is None else (_normalize_gender(gender),)
    out: dict[str, list[dict]] = {g: [] for g in GENDERS} if gender is None else {}
    for g in genders:
        items: list[dict] = []
        d = gender_dir(g)
        if d.exists():
            paths = sorted(
                (p for p in d.iterdir()
                 if p.is_file() and p.suffix.lower() in ALLOWED_EXT),
                key=lambda p: (-p.stat().st_mtime, p.name),
            )
            for p in paths:
                items.append({
                    "filename": p.name,
                    "gender": g,
                    "size": p.stat().st_size,
                })
        out[g] = items
    return out


def add_image(gender: str, data: bytes, ext: str) -> dict:
    g = _normalize_gender(gender)
    e = _normalize_ext(ext)
    if not data:
        raise ValueError("空文件")
    filename = f"{hashlib.md5(data).hexdigest()}{e}"
    dest_dir = gender_dir(g)
    dest_dir.mkdir(parents=True, exist_ok=True)
    dest = dest_dir / filename
    skipped = dest.exists()
    if not skipped:
        dest.write_bytes(data)
    invalidate_cache()
    return {"filename": filename, "gender": g, "skipped": skipped}


def delete_image(gender: str, filename: str) -> bool:
    dest = gender_dir(gender) / normalize_filename(filename)
    if not dest.is_file():
        return False
    ref = str(dest.resolve())
    dest.unlink()
    _drop_sidecar(ref)
    invalidate_cache()
    return True


def _drop_sidecar(ref: str) -> None:
    from core import model_blacklist as bl
    from core import model_usage as usage
    bl.drop_ref(ref)
    usage.drop_ref(ref)
