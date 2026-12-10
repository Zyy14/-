from __future__ import annotations

import json
import sqlite3

import pytest

from android_dashboard.config import DashboardSettings
from android_dashboard.db import Database
from android_dashboard.migrations import apply_migrations
from android_dashboard.repositories import SnapshotRepository


EXPECTED_TABLES = {
    "users",
    "sessions",
    "audit_logs",
    "sync_runs",
    "snapshot_versions",
    "snapshot_tables",
    "dashboard_state",
    "migration_runs",
    "migration_items",
}


def test_settings_use_explicit_database_path(tmp_path):
    path = tmp_path / "dashboard.sqlite3"

    settings = DashboardSettings.from_env(path)

    assert settings.db_path == path
    assert settings.session_hours == 12
    assert settings.cookie_secure is False


def test_migrations_are_idempotent(tmp_path):
    database = Database(tmp_path / "dashboard.sqlite3")

    assert apply_migrations(database) == ["0001_core.sql", "0002_forwarding.sql", "0003_forward_schedules.sql", "0003_sender_provider.sql", "0004_forward_runtime.sql", "0005_forward_language.sql", "0006_forward_target_rebind.sql", "0007_forward_template_snapshot.sql", "0008_forward_settings.sql", "0009_forward_listener_state.sql", "0010_alert_enhancements.sql", "0011_scenario_templates.sql", "0012_item_lifecycle.sql", "0013_sender_max_targets.sql", "0014_drop_mail_templates.sql", "0015_forward_monitors.sql", "0016_sender_rate_window.sql"]
    assert apply_migrations(database) == []

    with database.connect() as connection:
        names = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        state = connection.execute(
            "SELECT id, current_snapshot_id FROM dashboard_state"
        ).fetchone()

    assert EXPECTED_TABLES <= names
    assert tuple(state) == (1, None)


def test_legacy_database_is_upgraded_without_losing_latest_snapshot(tmp_path):
    database = Database(tmp_path / "dashboard.sqlite3")
    payload = {
        "tables": [
            {
                "name": "Gmail池子",
                "records": [
                    {
                        "record_id": "gmail-legacy",
                        "fields": {"邮箱": "legacy@example.invalid"},
                    }
                ],
            }
        ]
    }
    with database.connect() as connection:
        connection.executescript(
            """
            CREATE TABLE users (
              username TEXT PRIMARY KEY,
              password_hash TEXT NOT NULL,
              role TEXT NOT NULL
            );
            CREATE TABLE sync_runs (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              started_at TEXT NOT NULL,
              finished_at TEXT,
              status TEXT NOT NULL,
              source TEXT NOT NULL,
              message TEXT
            );
            CREATE TABLE snapshots (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              source TEXT NOT NULL,
              fetched_at TEXT NOT NULL,
              payload TEXT NOT NULL
            );
            CREATE TABLE migration_previews (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
              created_at TEXT NOT NULL,
              source TEXT NOT NULL,
              payload TEXT NOT NULL
            );
            """
        )
        connection.execute(
            "INSERT INTO users(username,password_hash,role) "
            "VALUES ('legacy-admin','legacy-sha256','admin')"
        )
        connection.execute(
            "INSERT INTO snapshots(source,fetched_at,payload) VALUES (?,?,?)",
            ("feishu-read-only", "2026-08-27T00:00:00+00:00", json.dumps(payload)),
        )
        connection.commit()

    assert apply_migrations(database) == ["0001_core.sql", "0002_forwarding.sql", "0003_forward_schedules.sql", "0003_sender_provider.sql", "0004_forward_runtime.sql", "0005_forward_language.sql", "0006_forward_target_rebind.sql", "0007_forward_template_snapshot.sql", "0008_forward_settings.sql", "0009_forward_listener_state.sql", "0010_alert_enhancements.sql", "0011_scenario_templates.sql", "0012_item_lifecycle.sql", "0013_sender_max_targets.sql", "0014_drop_mail_templates.sql", "0015_forward_monitors.sql", "0016_sender_rate_window.sql"]
    assert apply_migrations(database) == []

    with database.connect() as connection:
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type='table'"
            )
        }
        user_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(users)")
        }
        sync_columns = {
            row[1] for row in connection.execute("PRAGMA table_info(sync_runs)")
        }
        legacy_user_count = connection.execute(
            "SELECT COUNT(*) FROM legacy_users"
        ).fetchone()[0]
        snapshot_version_count = connection.execute(
            "SELECT COUNT(*) FROM snapshot_versions"
        ).fetchone()[0]

    assert {"legacy_users", "legacy_sync_runs"} <= tables
    assert {"id", "active", "session_epoch"} <= user_columns
    assert {"stage", "table_index", "snapshot_version_id"} <= sync_columns
    assert legacy_user_count == 1
    assert snapshot_version_count == 1
    current = SnapshotRepository(database).current()
    assert current is not None
    assert current.record_count == 1
    assert current.payload["tables"][0]["records"][0]["record_id"] == (
        "gmail-legacy"
    )


def test_transaction_rolls_back_on_error(tmp_path):
    database = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(database)

    with pytest.raises(RuntimeError, match="stop"):
        with database.transaction(immediate=True) as connection:
            connection.execute(
                "INSERT INTO users("
                "username,password_hash,role,active,session_epoch,created_at,updated_at"
                ") VALUES ('broken','x','operator',1,0,'now','now')"
            )
            raise RuntimeError("stop")

    with database.connect() as connection:
        count = connection.execute("SELECT COUNT(*) FROM users").fetchone()[0]

    assert count == 0


def test_scenario_tables_exist_after_migration(database):
    with database.connect() as conn:
        tables = {row[0] for row in conn.execute(
            "SELECT name FROM sqlite_master WHERE type='table'"
        )}
        assert "forward_scenarios" in tables
        assert "forward_scenario_stages" in tables
        assert "forward_account_progress" in tables
        assert "forward_match_phrases" in tables

        columns = {row[1] for row in conn.execute("PRAGMA table_info(forward_check_items)")}
        assert "scenario_slug" in columns
        assert "match_phrase" in columns
        assert "llm_provider" in columns

        scenarios = conn.execute("SELECT slug FROM forward_scenarios ORDER BY sort_order").fetchall()
        assert len(scenarios) >= 6
        assert scenarios[0][0] == "老朋友"

        stages = conn.execute("SELECT COUNT(*) FROM forward_scenario_stages").fetchone()
        assert stages[0] == 18

        phrases = conn.execute("SELECT COUNT(*) FROM forward_match_phrases").fetchone()
        assert phrases[0] >= 7


def test_only_one_running_sync_is_allowed(tmp_path):
    database = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(database)

    with database.connect() as connection:
        values = ("running", "连接飞书", "fixture", "now")
        connection.execute(
            "INSERT INTO sync_runs(status,stage,source,started_at) VALUES (?,?,?,?)",
            values,
        )
        with pytest.raises(sqlite3.IntegrityError):
            connection.execute(
                "INSERT INTO sync_runs(status,stage,source,started_at) VALUES (?,?,?,?)",
                values,
            )
