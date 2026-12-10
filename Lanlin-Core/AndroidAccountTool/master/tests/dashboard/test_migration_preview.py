from __future__ import annotations

import csv

import pytest
from fastapi.testclient import TestClient

from android_dashboard.app import create_app
from android_dashboard.auth import Role
from android_dashboard.config import DashboardSettings
from android_dashboard.migration_preview import (
    MigrationItem,
    MigrationPreview,
    build_migration_preview,
    write_confirmation_csv,
    write_preview_html,
)
from android_dashboard.repositories import SnapshotRepository, UserRepository

from .factories import account_payload


PASSWORD = "dashboard password 123"
CATEGORIES = {
    "可自动映射",
    "无法匹配",
    "重复关联",
    "IP超限",
    "状态冲突",
}


def _preview_with_locator(locator: str) -> MigrationPreview:
    item = MigrationItem(
        table="Gmail池子",
        record_id="gmail-1",
        locator=locator,
        category="状态冲突",
        current_value="历史可用",
        target_value="待确认",
        recommended_action="人工确认",
        reason="缺少两天检查证据",
    )
    return MigrationPreview(
        counts={category: int(category == "状态冲突") for category in CATEGORIES},
        items=(item,),
    )


def _logged_in_client(tmp_path, role: Role) -> TestClient:
    settings = DashboardSettings(db_path=tmp_path / f"{role.value}.sqlite3")
    app = create_app(settings)
    database = app.state.database
    UserRepository(database).create_user(role.value, PASSWORD, role)
    SnapshotRepository(database).import_local(
        account_payload(), actor_id=None, partial=True
    )
    client = TestClient(app)
    response = client.post(
        "/login", data={"username": role.value, "password": PASSWORD}
    )
    assert response.status_code == 200
    return client


def test_preview_uses_confirmed_categories():
    preview = build_migration_preview(account_payload())

    assert set(preview.counts) == CATEGORIES
    assert sum(preview.counts.values()) == len(preview.items)


def test_ip_over_limit_has_priority_over_other_issues():
    payload = account_payload()
    checks = next(
        table for table in payload["tables"] if table["name"] == "邮箱检查表"
    )["records"]
    for number in (2, 3):
        checks.append(
            {
                "record_id": f"check-{number}",
                "fields": {
                    "住宅IP管理池": [{"record_id": "ip-1"}],
                    "开始时间": 1788192000000 + number,
                    "第一天结果": "风控",
                },
            }
        )

    preview = build_migration_preview(payload)
    item = next(
        row
        for row in preview.items
        if row.table == "住宅IP管理池" and row.record_id == "ip-1"
    )

    assert item.category == "IP超限"
    assert item.recommended_action == "人工确认"


def test_confirmation_csv_has_fixed_action_column(tmp_path):
    path = write_confirmation_csv(
        _preview_with_locator("example@example.invalid"),
        tmp_path / "confirmation.csv",
    )

    rows = list(csv.DictReader(path.open(encoding="utf-8-sig")))

    assert rows[0].keys() >= {
        "table",
        "record_id",
        "category",
        "current_value",
        "target_value",
        "recommended_action",
        "confirmed_action",
        "reason",
    }
    assert rows[0]["confirmed_action"] == ""


@pytest.mark.parametrize("prefix", ("=", "+", "-", "@"))
def test_csv_escapes_spreadsheet_formulas(tmp_path, prefix):
    path = write_confirmation_csv(
        _preview_with_locator(f'{prefix}HYPERLINK("bad")'),
        tmp_path / "confirmation.csv",
    )

    assert f"'{prefix}HYPERLINK" in path.read_text(encoding="utf-8-sig")


def test_preview_html_escapes_record_values(tmp_path):
    path = write_preview_html(
        _preview_with_locator("<script>alert(1)</script>"),
        tmp_path / "preview.html",
    )

    content = path.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in content
    assert "&lt;script&gt;alert(1)&lt;/script&gt;" in content


def test_operator_can_view_preview_but_cannot_export(tmp_path):
    client = _logged_in_client(tmp_path, Role.OPERATOR)

    response = client.get("/quality/preview")

    assert response.status_code == 200
    assert "只读预览" in response.text
    assert client.get("/quality/preview.csv").status_code == 403
    assert client.get("/system/audit").status_code == 403
    assert client.get("/system/audit.csv").status_code == 403


def test_admin_can_export_preview_and_view_audit(tmp_path):
    client = _logged_in_client(tmp_path, Role.ADMIN)

    export = client.get("/quality/preview.csv")
    audit = client.get("/system/audit")

    assert export.status_code == 200
    assert export.content.startswith(b"\xef\xbb\xbf")
    assert "confirmed_action" in export.text
    assert audit.status_code == 200
    assert "login.succeeded" in audit.text
    assert ">migration.preview.exported</td>" in audit.text
    assert client.get("/system/audit.csv").status_code == 200


def test_task_page_has_no_execution_controls(tmp_path):
    client = _logged_in_client(tmp_path, Role.OPERATOR)

    response = client.get("/tasks")

    assert response.status_code == 200
    assert "暂未开放" in response.text
    assert "运行任务" not in response.text
    main = response.text.split("<main>", 1)[1].split("</main>", 1)[0]
    assert "<form" not in main
