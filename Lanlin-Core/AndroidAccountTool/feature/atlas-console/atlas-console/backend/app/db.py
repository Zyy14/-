from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone, timedelta
from pathlib import Path
from typing import Any, Dict, Iterator, List, Optional

from .config import DB_PATH, MODULES, SEED_DIR

SHANGHAI = timezone(timedelta(hours=8))


def now_iso() -> str:
    return datetime.now(SHANGHAI).replace(microsecond=0).isoformat()


def _connect() -> sqlite3.Connection:
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    connection = sqlite3.connect(str(DB_PATH), timeout=30)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA journal_mode=WAL")
    connection.execute("PRAGMA foreign_keys=ON")
    return connection


@contextmanager
def connection() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with connection() as conn:
        conn.executescript(
            """
            CREATE TABLE IF NOT EXISTS module_records (
                module TEXT NOT NULL,
                record_id TEXT NOT NULL,
                position INTEGER NOT NULL DEFAULT 0,
                data TEXT NOT NULL,
                synced_at TEXT NOT NULL,
                PRIMARY KEY (module, record_id)
            );
            CREATE INDEX IF NOT EXISTS idx_module_records_module
                ON module_records (module, position);

            CREATE TABLE IF NOT EXISTS module_meta (
                module TEXT PRIMARY KEY,
                fields TEXT NOT NULL,
                synced_at TEXT NOT NULL,
                source_rev TEXT,
                record_count INTEGER NOT NULL DEFAULT 0
            );

            CREATE TABLE IF NOT EXISTS sync_logs (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                module TEXT NOT NULL,
                status TEXT NOT NULL,
                started_at TEXT NOT NULL,
                finished_at TEXT,
                record_count INTEGER,
                message TEXT
            );
            CREATE INDEX IF NOT EXISTS idx_sync_logs_module
                ON sync_logs (module, id DESC);

            CREATE TABLE IF NOT EXISTS saved_filters (
                module TEXT PRIMARY KEY,
                config TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );

            CREATE TABLE IF NOT EXISTS app_settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL,
                updated_at TEXT NOT NULL
            );
            """
        )
        existing = {
            row["module"]
            for row in conn.execute("SELECT module FROM module_meta").fetchall()
        }
        for module in MODULES:
            if module not in existing:
                _seed_module(conn, module)


def _seed_module(conn: sqlite3.Connection, module: str) -> None:
    seed_path = SEED_DIR / f"{module}.json"
    if not seed_path.exists():
        return
    payload = json.loads(seed_path.read_text(encoding="utf-8"))
    records = payload.get("records", [])
    synced_at = payload.get("synced_at") or now_iso()
    records = [record for record in records if record.get("record_id")]
    conn.executemany(
        """
        INSERT OR REPLACE INTO module_records
            (module, record_id, position, data, synced_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        [
            (
                module,
                record["record_id"],
                index,
                json.dumps(record, ensure_ascii=False, separators=(",", ":")),
                synced_at,
            )
            for index, record in enumerate(records)
        ],
    )
    conn.execute(
        """
        INSERT OR REPLACE INTO module_meta
            (module, fields, synced_at, source_rev, record_count)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            module,
            json.dumps(payload.get("fields", []), ensure_ascii=False),
            synced_at,
            str(payload.get("source_rev") or ""),
            len(records),
        ),
    )


def get_meta(module: str) -> Optional[Dict[str, Any]]:
    with connection() as conn:
        row = conn.execute(
            "SELECT * FROM module_meta WHERE module = ?", (module,)
        ).fetchone()
    if not row:
        return None
    return {
        "module": row["module"],
        "fields": json.loads(row["fields"]),
        "synced_at": row["synced_at"],
        "source_rev": row["source_rev"],
        "record_count": row["record_count"],
    }


def get_records(module: str) -> List[Dict[str, Any]]:
    with connection() as conn:
        rows = conn.execute(
            """
            SELECT data FROM module_records
            WHERE module = ?
            ORDER BY position ASC, rowid ASC
            """,
            (module,),
        ).fetchall()
    return [json.loads(row["data"]) for row in rows]


def get_record(module: str, record_id: str) -> Optional[Dict[str, Any]]:
    with connection() as conn:
        row = conn.execute(
            """
            SELECT data FROM module_records
            WHERE module = ? AND record_id = ?
            """,
            (module, record_id),
        ).fetchone()
    return json.loads(row["data"]) if row else None


def replace_module_records(
    module: str,
    records: List[Dict[str, Any]],
    fields: List[Dict[str, Any]],
    source_rev: str,
) -> None:
    timestamp = now_iso()
    with connection() as conn:
        conn.execute("DELETE FROM module_records WHERE module = ?", (module,))
        conn.executemany(
            """
            INSERT INTO module_records
                (module, record_id, position, data, synced_at)
            VALUES (?, ?, ?, ?, ?)
            """,
            [
                (
                    module,
                    record["record_id"],
                    index,
                    json.dumps(record, ensure_ascii=False, separators=(",", ":")),
                    timestamp,
                )
                for index, record in enumerate(records)
                if record.get("record_id")
            ],
        )
        conn.execute(
            """
            INSERT INTO module_meta
                (module, fields, synced_at, source_rev, record_count)
            VALUES (?, ?, ?, ?, ?)
            ON CONFLICT(module) DO UPDATE SET
                fields = excluded.fields,
                synced_at = excluded.synced_at,
                source_rev = excluded.source_rev,
                record_count = excluded.record_count
            """,
            (
                module,
                json.dumps(fields, ensure_ascii=False),
                timestamp,
                source_rev,
                len(records),
            ),
        )


def log_sync_start(module: str) -> int:
    with connection() as conn:
        cursor = conn.execute(
            """
            INSERT INTO sync_logs (module, status, started_at)
            VALUES (?, 'running', ?)
            """,
            (module, now_iso()),
        )
        return int(cursor.lastrowid)


def log_sync_finish(
    log_id: int,
    status: str,
    record_count: Optional[int] = None,
    message: Optional[str] = None,
) -> None:
    with connection() as conn:
        conn.execute(
            """
            UPDATE sync_logs
            SET status = ?, finished_at = ?, record_count = ?, message = ?
            WHERE id = ?
            """,
            (status, now_iso(), record_count, message, log_id),
        )


def latest_sync(module: Optional[str] = None) -> Optional[Dict[str, Any]]:
    query = "SELECT * FROM sync_logs"
    params: List[Any] = []
    if module:
        query += " WHERE module = ?"
        params.append(module)
    query += " ORDER BY id DESC LIMIT 1"
    with connection() as conn:
        row = conn.execute(query, params).fetchone()
    return dict(row) if row else None


def recent_syncs(limit: int = 8) -> List[Dict[str, Any]]:
    with connection() as conn:
        rows = conn.execute(
            "SELECT * FROM sync_logs ORDER BY id DESC LIMIT ?", (limit,)
        ).fetchall()
    return [dict(row) for row in rows]


def database_exists() -> bool:
    return DB_PATH.exists()


def reset_database_for_tests() -> None:
    path = Path(DB_PATH)
    if path.exists():
        path.unlink()
    init_db()


def get_saved_filter(module: str) -> Optional[Dict[str, Any]]:
    with connection() as conn:
        row = conn.execute(
            "SELECT module, config, updated_at FROM saved_filters WHERE module = ?",
            (module,),
        ).fetchone()
    if not row:
        return None
    try:
        config = json.loads(row["config"])
    except json.JSONDecodeError:
        return None
    return {
        "module": row["module"],
        "config": config,
        "updated_at": row["updated_at"],
    }


def save_filter(module: str, config: Dict[str, Any]) -> Dict[str, Any]:
    timestamp = now_iso()
    serialized = json.dumps(config, ensure_ascii=False, separators=(",", ":"))
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO saved_filters (module, config, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(module) DO UPDATE SET
                config = excluded.config,
                updated_at = excluded.updated_at
            """,
            (module, serialized, timestamp),
        )
    return {"module": module, "config": config, "updated_at": timestamp}


def get_app_setting(key: str) -> Optional[Dict[str, str]]:
    with connection() as conn:
        row = conn.execute(
            "SELECT key, value, updated_at FROM app_settings WHERE key = ?",
            (key,),
        ).fetchone()
    return dict(row) if row else None


def save_app_setting(key: str, value: str) -> Dict[str, str]:
    timestamp = now_iso()
    with connection() as conn:
        conn.execute(
            """
            INSERT INTO app_settings (key, value, updated_at)
            VALUES (?, ?, ?)
            ON CONFLICT(key) DO UPDATE SET
                value = excluded.value,
                updated_at = excluded.updated_at
            """,
            (key, value, timestamp),
        )
    return {"key": key, "value": value, "updated_at": timestamp}
