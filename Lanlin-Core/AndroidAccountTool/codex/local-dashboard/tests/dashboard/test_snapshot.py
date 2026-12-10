from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from android_dashboard.app import create_app
from android_dashboard.auth import Role
from android_dashboard.config import DashboardSettings
from android_dashboard.field_policy import ALLOWED_FIELDS, sanitize_snapshot
from android_dashboard.repositories import SnapshotRepository, UserRepository


def complete_payload(*, marker: str = ""):
    return {
        "schema_version": 1,
        "source": {
            "title": "示例看板",
            "obj_type": "bitable",
            "wiki_token": "must-not-store",
            "app_token": "must-not-store",
        },
        "tables": [
            {
                "table_id": f"table-{index}",
                "name": name,
                "fields": [],
                "records": (
                    [
                        {
                            "record_id": "gmail-1",
                            "fields": {
                                "邮箱": "demo@example.invalid",
                                "备注": marker,
                            },
                        }
                    ]
                    if name == "Gmail池子"
                    else []
                ),
            }
            for index, name in enumerate(ALLOWED_FIELDS, 1)
        ],
    }


def test_snapshot_drops_sensitive_fields_and_source_tokens():
    payload = {
        "source": {
            "title": "示例看板",
            "wiki_token": "must-not-store",
            "app_token": "must-not-store",
        },
        "tables": [
            {
                "name": "Gmail池子",
                "fields": [
                    {"field_name": "邮箱"},
                    {"field_name": "密码"},
                    {"field_name": "2fa"},
                ],
                "records": [
                    {
                        "record_id": "gmail-1",
                        "fields": {
                            "邮箱": "demo@example.invalid",
                            "密码": "never-store",
                            "2fa": "never-store",
                        },
                    }
                ],
            },
            {
                "name": "实验表",
                "records": [{"record_id": "other-1", "fields": {}}],
            },
        ],
    }

    clean = sanitize_snapshot(payload)

    assert clean["source"] == {"title": "示例看板"}
    assert [table["name"] for table in clean["tables"]] == ["Gmail池子"]
    table = clean["tables"][0]
    assert table["fields"] == [{"field_name": "邮箱"}]
    assert table["records"][0]["fields"] == {
        "邮箱": "demo@example.invalid"
    }


def test_publish_switches_current_snapshot_atomically(database):
    snapshots = SnapshotRepository(database)

    first = snapshots.publish(complete_payload(marker="first"), "fixture", None)
    second = snapshots.publish(
        complete_payload(marker="second"), "fixture", None
    )

    assert snapshots.current().id == second
    assert snapshots.current().payload["tables"][3]["records"][0][
        "fields"
    ]["备注"] == "second"
    assert snapshots.get(first).status == "superseded"
    assert snapshots.get(second).status == "current"


def test_incomplete_publish_preserves_current_snapshot(database):
    snapshots = SnapshotRepository(database)
    current_id = snapshots.publish(complete_payload(), "fixture", None)

    with pytest.raises(ValueError, match="缺少必需表"):
        snapshots.publish(
            {"tables": [{"name": "Gmail池子", "records": []}]},
            "feishu-read-only",
            None,
        )

    assert snapshots.current().id == current_id


def test_local_partial_import_is_explicitly_supported(database):
    snapshots = SnapshotRepository(database)
    payload = {
        "tables": [
            {"name": "Gmail池子", "records": [], "fields": []}
        ]
    }

    version_id = snapshots.import_local(
        payload, actor_id=None, partial=True
    )

    assert snapshots.current().id == version_id
    assert snapshots.current().payload["tables"][0]["name"] == "Gmail池子"


def test_web_app_reads_only_the_current_versioned_snapshot(database):
    snapshots = SnapshotRepository(database)
    snapshots.import_local(
        {
            "tables": [
                {
                    "name": "Gmail池子",
                    "records": [
                        {
                            "record_id": "mail-old",
                            "fields": {"邮箱": "old@example.invalid"},
                        }
                    ],
                }
            ]
        },
        actor_id=None,
        partial=True,
    )
    snapshots.import_local(
        {
            "tables": [
                {
                    "name": "Gmail池子",
                    "records": [
                        {
                            "record_id": "mail-current-1",
                            "fields": {"邮箱": "one@example.invalid"},
                        },
                        {
                            "record_id": "mail-current-2",
                            "fields": {"邮箱": "two@example.invalid"},
                        },
                    ],
                }
            ]
        },
        actor_id=None,
        partial=True,
    )
    UserRepository(database).create_user(
        "admin", "admin password 123", Role.ADMIN
    )
    settings = DashboardSettings(db_path=database.path)
    client = TestClient(create_app(settings))
    login = client.post(
        "/login",
        data={"username": "admin", "password": "admin password 123"},
    )
    assert login.status_code == 200

    overview = client.get("/api/overview")

    assert overview.status_code == 200
    assert overview.json()["record_count"] == 2
