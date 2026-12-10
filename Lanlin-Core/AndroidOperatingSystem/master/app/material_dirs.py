from __future__ import annotations

from pathlib import Path


def _project_root() -> Path:
    return Path(__file__).resolve().parents[1]


def list_material_dirs(root: Path | None = None) -> list[str]:
    mats = root if root is not None else _project_root() / "料子资源"
    if not mats.is_dir():
        return []
    names = [
        p.name
        for p in mats.iterdir()
        if p.is_dir() and not p.name.startswith(".")
    ]
    names.sort()
    return [f"料子资源/{name}" for name in names]


def _norm(s: str) -> str:
    return s.replace("批次", "批").replace("料子", "").replace("/", "")


def suggest_material_dir(name: str, dirs: list[str] | None = None) -> str:
    """Pick an existing 料子资源 folder for a batch name; fall back to guessed path."""
    dirs = dirs if dirs is not None else list_material_dirs()
    raw = (name or "").strip()
    if not raw:
        return dirs[0] if dirs else "料子资源/"

    candidates = [
        f"料子资源/{raw}料子",
        f"料子资源/{raw}",
        f"料子资源/{raw.replace('批次', '批')}料子",
        f"料子资源/{raw.replace('批次', '批')}",
    ]
    if "批次" not in raw:
        candidates.extend(
            [
                f"料子资源/{raw.replace('批', '批次')}料子",
                f"料子资源/{raw.replace('批', '批次')}",
            ]
        )
    for path in candidates:
        if path in dirs:
            return path

    key = _norm(raw)
    hits = [d for d in dirs if key and key in _norm(d)]
    if hits:
        hits.sort(key=lambda d: (len(_norm(d)), d))
        return hits[0]
    return f"料子资源/{raw}料子"
