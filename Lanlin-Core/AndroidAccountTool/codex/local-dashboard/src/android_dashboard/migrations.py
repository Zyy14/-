from __future__ import annotations

import json
from importlib import resources
from sqlite3 import Connection

from .db import Database, utc_now


def _table_columns(connection: Connection, table: str) -> set[str]:
    return {
        str(row[1])
        for row in connection.execute(f'PRAGMA table_info("{table}")')
    }


def _archive_legacy_tables(connection: Connection) -> None:
    legacy_tables = (
        ("users", "legacy_users", "id"),
        ("sync_runs", "legacy_sync_runs", "stage"),
    )
    for current, archived, current_marker in legacy_tables:
        columns = _table_columns(connection, current)
        if not columns or current_marker in columns:
            continue
        if _table_columns(connection, archived):
            raise RuntimeError(f"旧看板归档表已存在，无法迁移: {archived}")
        connection.execute(
            f'ALTER TABLE "{current}" RENAME TO "{archived}"'
        )


def _import_latest_legacy_snapshot(database: Database) -> None:
    with database.connect() as connection:
        current = connection.execute(
            "SELECT current_snapshot_id FROM dashboard_state WHERE id=1"
        ).fetchone()
        latest = connection.execute(
            "SELECT payload FROM snapshots ORDER BY id DESC LIMIT 1"
        ).fetchone()
    if current is None or current[0] is not None or latest is None:
        return
    try:
        payload = json.loads(str(latest[0]))
    except (json.JSONDecodeError, TypeError):
        return
    if not isinstance(payload, dict):
        return

    from .repositories import SnapshotRepository

    SnapshotRepository(database).import_local(
        payload, actor_id=None, partial=True
    )


def apply_migrations(database: Database) -> list[str]:
    applied: list[str] = []
    with database.connect() as connection:
        connection.execute(
            "CREATE TABLE IF NOT EXISTS schema_migrations "
            "(name TEXT PRIMARY KEY, applied_at TEXT NOT NULL)"
        )
        connection.commit()
        _archive_legacy_tables(connection)
        connection.commit()
        known = {
            str(row[0])
            for row in connection.execute("SELECT name FROM schema_migrations")
        }
        root = resources.files("android_dashboard").joinpath("migrations")
        for entry in sorted(root.iterdir(), key=lambda item: item.name):
            if not entry.name.endswith(".sql") or entry.name in known:
                continue
            name = entry.name.replace("'", "''")
            applied_at = utc_now().replace("'", "''")
            script = (
                "BEGIN IMMEDIATE;\n"
                + entry.read_text(encoding="utf-8")
                + "\nINSERT INTO schema_migrations(name, applied_at) "
                + f"VALUES ('{name}', '{applied_at}');\n"
                + "COMMIT;"
            )
            try:
                connection.executescript(script)
            except Exception:
                connection.rollback()
                raise
            applied.append(entry.name)
        _repair_forward_runtime_columns(connection)
        connection.commit()
    _import_latest_legacy_snapshot(database)
    return applied


def _repair_forward_runtime_columns(connection) -> None:
    """Repair databases that recorded 0004 before all ALTER statements existed."""
    table = {
        str(row[1])
        for row in connection.execute("PRAGMA table_info(forward_sender_mailboxes)")
    }
    if not table:
        return
    missing = {
        "max_per_minute": "INTEGER NOT NULL DEFAULT 20",
        "max_per_hour": "INTEGER NOT NULL DEFAULT 200",
        "failure_threshold": "INTEGER NOT NULL DEFAULT 3",
        "last_error": "TEXT",
        "connection_test_at": "TEXT",
        "connection_test_error": "TEXT",
    }
    for name, definition in missing.items():
        if name not in table:
            connection.execute(
                f"ALTER TABLE forward_sender_mailboxes ADD COLUMN {name} {definition}"
            )
