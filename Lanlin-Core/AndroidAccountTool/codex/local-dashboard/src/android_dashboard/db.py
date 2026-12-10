from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterator
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Database:
    path: Path

    def __init__(self, path: str | Path) -> None:
        object.__setattr__(self, "path", Path(path))

    def connect(self) -> sqlite3.Connection:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        connection = sqlite3.connect(self.path, timeout=30)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA journal_mode = WAL")
        return connection

    @contextmanager
    def transaction(
        self, immediate: bool = False
    ) -> Iterator[sqlite3.Connection]:
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE" if immediate else "BEGIN")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()


def connect(path: str | Path) -> sqlite3.Connection:
    database = Database(path)
    from .migrations import apply_migrations

    apply_migrations(database)
    # Compatibility for the existing app, which shares one connection across
    # FastAPI's synchronous worker threads until Task 3 replaces that design.
    connection = sqlite3.connect(database.path, timeout=30, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


def save_snapshot(connection: sqlite3.Connection, payload: dict[str, Any], source: str) -> int:
    cursor = connection.execute(
        "INSERT INTO snapshots(source, fetched_at, payload) VALUES (?, ?, ?)",
        (source, utc_now(), json.dumps(payload, ensure_ascii=False)),
    )
    connection.commit()
    return int(cursor.lastrowid)


def latest_snapshot(connection: sqlite3.Connection) -> dict[str, Any] | None:
    row = connection.execute("SELECT * FROM snapshots ORDER BY id DESC LIMIT 1").fetchone()
    if row is None:
        return None
    fetched_at = row["fetched_at"]
    local_time = datetime.fromisoformat(fetched_at).astimezone(ZoneInfo("Asia/Shanghai"))
    return {"id": row["id"], "source": row["source"], "fetched_at": fetched_at,
            "fetched_at_display": local_time.strftime("%Y-%m-%d %H:%M:%S"),
            "payload": json.loads(row["payload"])}
