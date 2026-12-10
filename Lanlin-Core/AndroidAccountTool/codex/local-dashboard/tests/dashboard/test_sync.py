from __future__ import annotations

import time

import pytest
from fastapi.testclient import TestClient

from android_dashboard.app import create_app
from android_dashboard.auth import Role
from android_dashboard.config import DashboardSettings
from android_dashboard.db import utc_now
from android_dashboard.field_policy import ALLOWED_FIELDS
from android_dashboard.repositories import SnapshotRepository, UserRepository
from android_dashboard.sync import SyncService, fetch_feishu_snapshot


PASSWORD = "dashboard password 123"


class FakeFeishuClient:
    def __init__(self, table_names=None, *, fail: bool = False):
        self.table_names = list(table_names or ALLOWED_FIELDS)
        self.fail = fail
        self.requested_fields: dict[str, list[str]] = {}
        self._names_by_id = {
            f"table-{index}": name
            for index, name in enumerate(self.table_names, 1)
        }

    def get_wiki_node(self, token):
        if self.fail:
            raise OSError("network unavailable")
        return {
            "obj_type": "bitable",
            "obj_token": "app-token",
            "title": "示例账号表",
        }

    def list_bitable_tables(self, app_token):
        return [
            {"table_id": table_id, "name": name}
            for table_id, name in self._names_by_id.items()
        ]

    def list_bitable_fields(self, app_token, table_id):
        name = self._names_by_id[table_id]
        return [
            *(
                {"field_id": f"field-{index}", "field_name": field}
                for index, field in enumerate(ALLOWED_FIELDS[name], 1)
            ),
            {"field_id": "password", "field_name": "密码"},
            {"field_id": "two-factor", "field_name": "2fa"},
        ]

    def get_bitable_records(self, app_token, table_id, **kwargs):
        name = self._names_by_id[table_id]
        self.requested_fields[name] = list(kwargs.get("field_names", []))
        fields = {field: f"示例-{field}" for field in ALLOWED_FIELDS[name]}
        fields.update({"密码": "never-store", "2fa": "never-store"})
        return iter([{"record_id": f"record-{table_id}", "fields": fields}])


def _wait_for_sync(client: TestClient, run_id: int) -> dict:
    for _ in range(100):
        response = client.get(f"/sync/{run_id}")
        assert response.status_code == 200
        payload = response.json()
        if payload["status"] != "running":
            return payload
        time.sleep(0.01)
    raise AssertionError("同步未在测试时限内结束")


def test_fetch_requests_only_allowed_fields():
    client = FakeFeishuClient()

    payload = fetch_feishu_snapshot(client, "wiki-token")

    assert client.requested_fields["Gmail池子"] == list(
        ALLOWED_FIELDS["Gmail池子"]
    )
    assert "密码" not in client.requested_fields["Gmail池子"]
    assert "2fa" not in client.requested_fields["邮箱进度表"]
    gmail = next(table for table in payload["tables"] if table["name"] == "Gmail池子")
    assert {field["field_name"] for field in gmail["fields"]} == set(
        ALLOWED_FIELDS["Gmail池子"]
    )


def test_only_one_sync_can_start(database):
    service = SyncService(
        database, client_factory=FakeFeishuClient, source="wiki-token"
    )

    first = service.start(actor_id=None, run_async=False)
    second = service.start(actor_id=None, run_async=False)

    assert first.status == "running"
    assert second.status == "already_running"
    assert second.run_id == first.run_id


def test_failed_sync_preserves_current_snapshot(database):
    snapshots = SnapshotRepository(database)
    original = snapshots.import_local(
        {"tables": []}, actor_id=None, partial=True
    )
    service = SyncService(
        database,
        client_factory=lambda: FakeFeishuClient(fail=True),
        source="wiki-token",
    )
    started = service.start(actor_id=None, run_async=False)

    service.run(started.run_id)

    assert snapshots.current().id == original
    assert service.get(started.run_id).status == "failed"


def test_missing_required_table_fails_without_publication(database):
    snapshots = SnapshotRepository(database)
    original = snapshots.import_local(
        {"tables": []}, actor_id=None, partial=True
    )
    service = SyncService(
        database,
        client_factory=lambda: FakeFeishuClient(["Gmail池子"]),
        source="wiki-token",
    )
    started = service.start(actor_id=None, run_async=False)

    service.run(started.run_id)

    run = service.get(started.run_id)
    assert run.status == "failed"
    assert "缺少必需表" in (run.error_summary or "")
    assert snapshots.current().id == original


def test_sync_error_summary_does_not_store_untrusted_details(database):
    class UnsafeErrorClient(FakeFeishuClient):
        def get_wiki_node(self, token):
            raise ValueError("invalid token secret-value")

    service = SyncService(
        database, client_factory=UnsafeErrorClient, source="wiki-token"
    )
    started = service.start(actor_id=None, run_async=False)

    service.run(started.run_id)

    summary = service.get(started.run_id).error_summary or ""
    assert "secret-value" not in summary
    assert summary == "同步数据校验失败"


def test_application_startup_interrupts_abandoned_sync(database):
    with database.transaction(immediate=True) as connection:
        run_id = connection.execute(
            "INSERT INTO sync_runs(status,stage,source,started_at) "
            "VALUES ('running','读取中','fixture',?)",
            (utc_now(),),
        ).lastrowid

    create_app(DashboardSettings(db_path=database.path))

    run = SyncService(
        database, client_factory=FakeFeishuClient, source="wiki-token"
    ).get(run_id)
    assert run.status == "interrupted"
    assert run.finished_at is not None


@pytest.mark.parametrize("role", [Role.ADMIN, Role.OPERATOR])
def test_admin_and_operator_can_both_start_sync(database, role):
    user = UserRepository(database).create_user("worker", PASSWORD, role)
    app = create_app(
        DashboardSettings(db_path=database.path),
        client_factory=FakeFeishuClient,
    )
    client = TestClient(app)
    login = client.post(
        "/login", data={"username": user.username, "password": PASSWORD}
    )
    assert login.status_code == 200

    response = client.post(
        "/sync/start",
        data={"csrf_token": client.cookies["dashboard_csrf"]},
    )

    assert response.status_code == 202
    result = _wait_for_sync(client, response.json()["run_id"])
    assert result["status"] == "completed"
    assert result["record_count"] == len(ALLOWED_FIELDS)
