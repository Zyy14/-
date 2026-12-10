import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from android_dashboard.app import create_app
from android_dashboard.auth import Role
from android_dashboard.cli import build_parser, main as dashboard_main
from android_dashboard.config import DashboardSettings
from android_dashboard.db import Database
from android_dashboard.field_policy import ALLOWED_FIELDS
from android_dashboard.migrations import apply_migrations
from android_dashboard.repositories import SnapshotRepository, UserRepository
from android_dashboard.status import migration_preview, normalize_email_status, summarize
from android_dashboard.sync import fetch_feishu_snapshot
from android_dashboard.projection import build_projection


TEST_PASSWORD = "admin password 123"
PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_dashboard_serve_defaults_to_lan_bind_address():
    args = build_parser().parse_args(["serve"])

    assert args.host == "0.0.0.0"
    assert args.port == 8765


def test_dashboard_without_command_starts_default_server(monkeypatch):
    received = []
    monkeypatch.setattr(
        "android_dashboard.cli._serve",
        lambda args: received.append(args) or 0,
    )

    assert dashboard_main([]) == 0
    assert received[0].command == "serve"
    assert received[0].host == "0.0.0.0"
    assert received[0].port == 8765


@pytest.mark.parametrize(
    "command",
    ("serve", "init-admin", "reset-password", "import-snapshot", "migration-preview"),
)
def test_dashboard_subcommand_help(command, capsys):
    with pytest.raises(SystemExit) as exc:
        dashboard_main([command, "--help"])

    assert exc.value.code == 0
    output = capsys.readouterr().out
    assert f"android-account-dashboard {command}" in output
    assert "--db" in output


def test_init_admin_prompts_instead_of_accepting_password_argument(
    monkeypatch, tmp_path
):
    answers = iter([TEST_PASSWORD, TEST_PASSWORD])
    monkeypatch.setattr(
        "android_dashboard.cli.getpass.getpass", lambda _: next(answers)
    )
    database_path = tmp_path / "dashboard.sqlite3"

    result = dashboard_main(
        [
            "init-admin",
            "--username",
            "admin",
            "--db",
            str(database_path),
        ]
    )

    assert result == 0
    user = UserRepository(Database(database_path)).authenticate(
        "admin", TEST_PASSWORD
    )
    assert user is not None
    assert user.role is Role.ADMIN


def test_reset_password_prompts_and_invalidates_existing_password(
    monkeypatch, tmp_path
):
    database_path = tmp_path / "dashboard.sqlite3"
    database = Database(database_path)
    apply_migrations(database)
    users = UserRepository(database)
    users.create_user("admin", "first sufficiently long password", Role.ADMIN)
    answers = iter(["second sufficiently long password"] * 2)
    monkeypatch.setattr(
        "android_dashboard.cli.getpass.getpass", lambda _: next(answers)
    )

    result = dashboard_main(
        ["reset-password", "--username", "admin", "--db", str(database_path)]
    )

    assert result == 0
    assert users.authenticate("admin", "first sufficiently long password") is None
    assert users.authenticate("admin", "second sufficiently long password")


def test_import_snapshot_and_write_migration_artifacts(tmp_path):
    snapshot_path = tmp_path / "snapshot.json"
    payload = {
        "tables": [
            {
                "name": "Gmail池子",
                "records": [
                    {
                        "record_id": "gmail-1",
                        "fields": {"邮箱": "cli@example.invalid"},
                    }
                ],
            },
            {"name": "邮箱检查表", "records": []},
            {
                "name": "住宅IP管理池",
                "records": [
                    {
                        "record_id": "ip-1",
                        "fields": {"ip": "192.0.2.50", "是否可用": "可用"},
                    }
                ],
            },
        ]
    }
    snapshot_path.write_text(
        json.dumps(payload, ensure_ascii=False), encoding="utf-8"
    )
    database_path = tmp_path / "dashboard.sqlite3"
    output_directory = tmp_path / "migration"

    assert dashboard_main(
        ["import-snapshot", str(snapshot_path), "--db", str(database_path)]
    ) == 0
    assert dashboard_main(
        [
            "migration-preview",
            "--output-dir",
            str(output_directory),
            "--db",
            str(database_path),
        ]
    ) == 0

    snapshot = SnapshotRepository(Database(database_path)).current()
    assert snapshot is not None
    assert snapshot.record_count == 2
    assert (output_directory / "preview.html").exists()
    assert (output_directory / "confirmation.csv").read_bytes().startswith(
        b"\xef\xbb\xbf"
    )


def test_example_snapshot_covers_dashboard_business_states():
    payload = json.loads(
        (PROJECT_ROOT / "examples/data/dashboard_snapshot.example.json").read_text(
            encoding="utf-8"
        )
    )

    assert {table["name"] for table in payload["tables"]} == set(ALLOWED_FIELDS)
    rendered = json.dumps(payload, ensure_ascii=False).casefold()
    for sensitive in ("password", "2fa", "backup code", "token", "webhook"):
        assert sensitive not in rendered

    projection = build_projection(payload)
    assert any(account["registration_ready"] for account in projection["accounts"])
    assert any(account["blockers"] for account in projection["accounts"])
    assert {"可用", "历史可用"} <= {
        email["state"] for email in projection["emails"]
    }
    assert {
        "可分配第1个邮箱",
        "检查中（第1个）",
        "可分配第2个邮箱",
        "检查中（第2个）",
        "已占用待绑定",
        "已绑定账号",
        "不可用",
        "超限异常",
        "待确认",
    } <= {ip["state"] for ip in projection["ips"]}
    assert {"待使用", "已预占", "已使用"} <= {
        card["state"] for card in projection["cards"]
    }
    assert {"可分配", "已绑定"} <= {
        phone["state"] for phone in projection["phones"]
    }


def dashboard_client(tmp_path, payload):
    settings = DashboardSettings(db_path=tmp_path / "dashboard.sqlite3")
    database = Database(settings.db_path)
    apply_migrations(database)
    UserRepository(database).create_user("admin", TEST_PASSWORD, Role.ADMIN)
    client = TestClient(create_app(settings, payload))
    response = client.post(
        "/login",
        data={"username": "admin", "password": TEST_PASSWORD},
        follow_redirects=False,
    )
    assert response.status_code == 303
    return client


def test_query_layer_filters_and_aggregates_by_account_month():
    from android_dashboard.query import account_overview, filter_accounts
    data = {"accounts": [
        {"account": "A", "month": "2026-01", "lifecycle": "待处理", "current": "准备状态", "stages": {}, "blocked": ""},
        {"account": "B", "month": "2026-02", "lifecycle": "投放阶段", "current": "投放阶段", "stages": {}, "blocked": ""},
    ]}
    assert account_overview(data["accounts"])["2026-01"] == 1
    result = filter_accounts(data["accounts"], month="2026-02", lifecycle="投放阶段", search="B")
    assert [row["account"] for row in result["items"]] == ["B"]


def test_query_layer_filters_email_and_ip_resources():
    from android_dashboard.query import filter_emails, filter_ips, filter_cards, filter_phones, resource_overview
    assert filter_emails([{"email": "a@example.invalid", "state": "可用", "country": "英国", "source": "A"}], state="可用")["total"] == 1
    assert filter_ips([{"ip": "192.0.2.1", "state": "可分配第1个邮箱", "base": "可用", "country": "英国", "source": "A", "attempts": 0}], state="可分配第1个邮箱")["total"] == 1
    assert resource_overview({"cards": [{"state": "待使用", "region": "英国", "channel": "A"}], "phones": []})["cards"]["待使用"] == 1
    assert filter_cards([{"state": "待使用", "region": "英国", "channel": "A"}], region="英国")["total"] == 1
    assert filter_phones([{"state": "可分配", "channel": "A", "location": "盒1"}], location="盒1")["total"] == 1


def test_source_catalog_describes_origin_and_calculation():
    from android_dashboard.sources import source_catalog
    catalog = source_catalog()
    email = next(item for item in catalog if item["key"] == "email_available")
    assert "Gmail池子" in email["tables"]
    assert "邮箱检查表" in email["tables"]
    assert email["join"]
    assert "第二天" in email["calculation"]


def test_sources_page_is_available_after_login(tmp_path):
    client = dashboard_client(tmp_path, {"tables": []})
    response = client.get("/sources")
    assert response.status_code == 200
    assert "数据来源与计算口径" in response.text
    assert "邮箱检查表" in response.text


def test_overview_contains_operations_sections_and_month_aggregation(tmp_path):
    client = dashboard_client(tmp_path, {"tables": []})
    response = client.get("/")
    assert response.status_code == 200
    assert "需要关注" in response.text
    assert "账号月份产出" in response.text
    assert "数据来源与计算方式" in response.text


def test_status_summary_and_preview_are_local_only():
    payload = {"tables": [{"name": "Gmail池子", "records": [
        {"fields": {"邮箱": "a@example.invalid", "验收状态（系统）": "可用"}},
        {"fields": {"邮箱": "a@example.invalid", "验收状态（系统）": "风控"}},
    ]}]}
    summary = summarize(payload)
    assert summary["record_count"] == 2
    assert summary["counts"]["email:可用"] == 1
    assert migration_preview(payload)["status"] == "preview"
    assert normalize_email_status("第一天检查") == "检查中"


def test_dashboard_requires_login_and_serves_snapshot(tmp_path):
    settings = DashboardSettings(db_path=tmp_path / "dashboard.sqlite3")
    database = Database(settings.db_path)
    apply_migrations(database)
    UserRepository(database).create_user("admin", TEST_PASSWORD, Role.ADMIN)
    app = create_app(settings, {"tables": []})
    client = TestClient(app)
    assert client.get("/health").json()["status"] == "ok"
    assert client.get("/", follow_redirects=False).status_code == 303
    response = client.post(
        "/login",
        data={"username": "admin", "password": TEST_PASSWORD},
        follow_redirects=True,
    )
    assert response.status_code == 200
    assert "生产总览" in response.text
    assert client.get("/api/overview").status_code == 200


def test_feishu_snapshot_uses_read_only_client_methods():
    class Client:
        def get_wiki_node(self, token): return {"obj_type": "bitable", "obj_token": "app", "title": "demo"}
        def list_bitable_tables(self, app): return [{"table_id": "tbl", "name": "Gmail池子"}]
        def list_bitable_fields(self, app, table): return [{"field_name": "邮箱"}]
        def get_bitable_records(self, app, table, **kwargs): return iter([{"record_id": "rec", "fields": {"邮箱": "x@example.invalid"}}])
    result = fetch_feishu_snapshot(Client(), "wiki-token")
    assert result["tables"][0]["records"][0]["record_id"] == "rec"


def test_dashboard_settings_includes_llm_config():
    import os
    os.environ["LLM_PROVIDER"] = "deepseek"
    os.environ["LLM_API_KEY"] = "sk-test-key"
    os.environ["LLM_MODEL"] = "deepseek-chat"
    try:
        from android_dashboard.config import DashboardSettings
        settings = DashboardSettings.from_env()
        assert settings.llm_provider_name == "deepseek"
        assert settings.llm_api_key == "sk-test-key"
        assert settings.llm_model == "deepseek-chat"
    finally:
        for key in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL"):
            os.environ.pop(key, None)


def test_dashboard_settings_llm_provider_none_without_key():
    import os
    for key in ("LLM_PROVIDER", "LLM_API_KEY", "LLM_MODEL"):
        os.environ.pop(key, None)
    from android_dashboard.config import DashboardSettings
    settings = DashboardSettings.from_env()
    assert settings.create_llm_provider() is None


def test_projection_follows_email_and_ip_rules():
    payload = {"tables": [
        {"name": "Gmail池子", "records": [{"fields": {"邮箱": "a@example.invalid", "是否可用": "可用"}}]},
        {"name": "邮箱检查表", "records": [{"fields": {"邮箱账号": "a@example.invalid", "第一天进度": "第二天通过", "ip": "192.0.2.1"}}]},
        {"name": "住宅IP管理池", "records": [{"fields": {"ip": "192.0.2.1", "是否可用": "可用"}}]},
    ]}
    result = build_projection(payload)
    assert result["emails"][0]["state"] == "历史可用"
    assert result["ips"][0]["state"] == "已占用待绑定"
