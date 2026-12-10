from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Query
from pydantic import BaseModel

from app import batch_store
from app.jobs import logs_root

router = APIRouter()

_PREVIEW_LINES = 20


class LogEntry(BaseModel):
    batch_id: str
    batch_name: str
    job_id: str
    path: str
    mtime: float
    preview_tail: str


def _preview_tail(path: Path, n: int = _PREVIEW_LINES) -> str:
    text = path.read_text(encoding="utf-8", errors="replace")
    lines = text.splitlines()
    return "\n".join(lines[-n:])


@router.get("/logs", response_model=list[LogEntry])
def list_logs(batch_id: str | None = Query(default=None)) -> list[LogEntry]:
    root = logs_root()
    if not root.exists():
        return []

    entries: list[LogEntry] = []
    for path in root.glob("**/*.log"):
        if not path.is_file():
            continue
        try:
            rel = path.relative_to(root)
        except ValueError:
            continue
        parts = rel.parts
        if len(parts) < 2:
            continue
        bid = parts[0]
        if batch_id is not None and bid != batch_id:
            continue
        job_id = path.stem
        batch = batch_store.get_batch(bid)
        batch_name = batch.name if batch is not None else ""
        entries.append(
            LogEntry(
                batch_id=bid,
                batch_name=batch_name,
                job_id=job_id,
                path=str(path),
                mtime=path.stat().st_mtime,
                preview_tail=_preview_tail(path),
            )
        )

    entries.sort(key=lambda e: e.mtime, reverse=True)
    return entries
