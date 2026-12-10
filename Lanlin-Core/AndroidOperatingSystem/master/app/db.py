from __future__ import annotations

import sqlite3
from pathlib import Path


def init_db(path: Path) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(path)
    try:
        conn.execute(
            """
            CREATE TABLE IF NOT EXISTS batches (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                tag TEXT NOT NULL,
                material_dir TEXT NOT NULL,
                zip_start TEXT NOT NULL,
                skip_compress INTEGER NOT NULL DEFAULT 0,
                stage TEXT NOT NULL DEFAULT 'prep',
                prep_status TEXT NOT NULL,
                artifact_paths TEXT NOT NULL,
                created_at TEXT NOT NULL,
                updated_at TEXT NOT NULL
            )
            """
        )
        conn.commit()
    finally:
        conn.close()
