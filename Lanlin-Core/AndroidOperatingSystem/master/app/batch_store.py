from __future__ import annotations

import json
import os
import sqlite3
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from app.db import init_db
from app.models import Batch

DEFAULT_PREP_STATUS: dict[str, Any] = {
    "ocr": "idle",
    "query_list": "idle",
    "qcc_import": "idle",
    "duns": "idle",
    "aftersales": "idle",
    "ocr_progress": 0,
    "duns_progress": 0,
}

_ALLOWED_UPDATE = {
    "name",
    "tag",
    "material_dir",
    "zip_start",
    "skip_compress",
    "stage",
    "prep_status",
    "artifact_paths",
}


def _db_path() -> Path:
    env = os.environ.get("BATCHES_DB")
    if env:
        return Path(env)
    return Path(__file__).resolve().parents[1] / "data" / "batches.db"


def db_path() -> Path:
    return _db_path()


def _connect() -> sqlite3.Connection:
    path = _db_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    if not path.exists():
        init_db(path)
    conn = sqlite3.connect(path)
    conn.row_factory = sqlite3.Row
    return conn


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _row_to_batch(row: sqlite3.Row) -> Batch:
    return Batch(
        id=row["id"],
        name=row["name"],
        tag=row["tag"],
        material_dir=row["material_dir"],
        zip_start=row["zip_start"],
        skip_compress=bool(row["skip_compress"]),
        stage=row["stage"],
        prep_status=json.loads(row["prep_status"]),
        artifact_paths=json.loads(row["artifact_paths"]),
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )


def create_batch(
    name: str,
    tag: str,
    material_dir: str,
    zip_start: str,
    skip_compress: bool = False,
) -> Batch:
    batch_id = str(uuid.uuid4())
    now = _now()
    prep_status = dict(DEFAULT_PREP_STATUS)
    artifact_paths: dict[str, Any] = {}
    conn = _connect()
    try:
        conn.execute(
            """
            INSERT INTO batches (
                id, name, tag, material_dir, zip_start, skip_compress,
                stage, prep_status, artifact_paths, created_at, updated_at
            ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                batch_id,
                name,
                tag,
                material_dir,
                zip_start,
                int(skip_compress),
                "prep",
                json.dumps(prep_status, ensure_ascii=False),
                json.dumps(artifact_paths, ensure_ascii=False),
                now,
                now,
            ),
        )
        conn.commit()
    finally:
        conn.close()
    return Batch(
        id=batch_id,
        name=name,
        tag=tag,
        material_dir=material_dir,
        zip_start=zip_start,
        skip_compress=skip_compress,
        stage="prep",
        prep_status=prep_status,
        artifact_paths=artifact_paths,
        created_at=now,
        updated_at=now,
    )


def list_batches() -> list[Batch]:
    conn = _connect()
    try:
        rows = conn.execute(
            "SELECT * FROM batches ORDER BY created_at DESC"
        ).fetchall()
        return [_row_to_batch(row) for row in rows]
    finally:
        conn.close()


def get_batch(id: str) -> Batch | None:
    conn = _connect()
    try:
        row = conn.execute(
            "SELECT * FROM batches WHERE id = ?", (id,)
        ).fetchone()
        if row is None:
            return None
        return _row_to_batch(row)
    finally:
        conn.close()


def update_batch_fields(id: str, **fields: Any) -> Batch:
    unknown = set(fields) - _ALLOWED_UPDATE
    if unknown:
        raise ValueError(f"Unknown fields: {sorted(unknown)}")
    if not fields:
        batch = get_batch(id)
        if batch is None:
            raise KeyError(id)
        return batch

    sets: list[str] = []
    values: list[Any] = []
    for key, value in fields.items():
        if key in ("prep_status", "artifact_paths"):
            values.append(json.dumps(value, ensure_ascii=False))
        elif key == "skip_compress":
            values.append(int(bool(value)))
        else:
            values.append(value)
        sets.append(f"{key} = ?")

    now = _now()
    sets.append("updated_at = ?")
    values.append(now)
    values.append(id)

    conn = _connect()
    try:
        cur = conn.execute(
            f"UPDATE batches SET {', '.join(sets)} WHERE id = ?",
            values,
        )
        conn.commit()
        if cur.rowcount == 0:
            raise KeyError(id)
    finally:
        conn.close()

    batch = get_batch(id)
    if batch is None:
        raise KeyError(id)
    return batch


def merge_prep_status(id: str, **updates: Any) -> Batch:
    batch = get_batch(id)
    if batch is None:
        raise KeyError(id)
    prep = dict(batch.prep_status)
    prep.update(updates)
    return update_batch_fields(id, prep_status=prep)


def merge_artifact_paths(id: str, **updates: Any) -> Batch:
    batch = get_batch(id)
    if batch is None:
        raise KeyError(id)
    paths = dict(batch.artifact_paths)
    paths.update(updates)
    return update_batch_fields(id, artifact_paths=paths)
