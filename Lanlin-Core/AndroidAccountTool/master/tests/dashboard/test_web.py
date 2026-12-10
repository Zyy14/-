from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from android_dashboard.app import create_app
from android_dashboard.auth import Role
from android_dashboard.config import DashboardSettings
from android_dashboard.repositories import SnapshotRepository, UserRepository
from android_dashboard import migration_preview as migration_preview_module
from android_dashboard.routes import dashboard as dashboard_routes
from android_dashboard.routes import system as system_routes

from .factories import ACCOUNT_IDS, account_payload


PASSWORD = "dashboard password 123"


@pytest.fixture
def logged_in_client(database):
    UserRepository(database).create_user("operator", PASSWORD, Role.OPERATOR)
    SnapshotRepository(database).import_local(
        account_payload(), actor_id=None, partial=True
    )
    client = TestClient(create_app(DashboardSettings(db_path=database.path)))
    response = client.post(
        "/login",
        data={"username": "operator", "password": PASSWORD},
    )
    assert response.status_code == 200
    return client


def test_overview_shows_confirmed_metrics(logged_in_client):
    response = logged_in_client.get("/")

    assert response.status_code == 200
    for label in (
        "可用邮箱",
        "邮箱缺口",
        "准备阻塞",
        "注册待处理",
        "白包审核中",
        "协议缺失",
        "可用IP",
        "可用信用卡",
        "可用手机卡",
    ):
        assert label in response.text


def test_account_list_links_to_detail(logged_in_client):
    response = logged_in_client.get("/accounts")

    assert response.status_code == 200
    assert f'/accounts/{ACCOUNT_IDS["pool"]}' in response.text


def test_account_detail_shows_parallel_preparation(logged_in_client):
    response = logged_in_client.get(f"/accounts/{ACCOUNT_IDS['pool']}")

    assert response.status_code == 200
    for label in (
        "料子",
        "邮箱/养号",
        "IP",
        "Host/官网",
        "信用卡",
        "白包",
        "协议",
    ):
        assert label in response.text
    assert "password" not in response.text.casefold()
    assert "2fa" not in response.text.casefold()


def test_missing_account_is_404(logged_in_client):
    assert logged_in_client.get("/accounts/missing").status_code == 404


def test_navigation_reuses_projection_until_snapshot_changes(
    logged_in_client, monkeypatch
):
    real_build_projection = dashboard_routes.build_projection
    projection_calls = 0

    def counted_build_projection(payload):
        nonlocal projection_calls
        projection_calls += 1
        return real_build_projection(payload)

    monkeypatch.setattr(
        dashboard_routes, "build_projection", counted_build_projection
    )
    logged_in_client.app.state.projection_cache_id = object()
    logged_in_client.app.state.projection_cache_value = None

    assert logged_in_client.get("/").status_code == 200
    assert logged_in_client.get("/accounts").status_code == 200
    assert projection_calls == 1

    SnapshotRepository(logged_in_client.app.state.database).import_local(
        account_payload(), actor_id=None, partial=True
    )
    assert logged_in_client.get("/emails").status_code == 200
    assert projection_calls == 2


def test_quality_reuses_dashboard_projection(logged_in_client, monkeypatch):
    real_build_projection = dashboard_routes.build_projection
    projection_calls = 0

    def counted_build_projection(payload):
        nonlocal projection_calls
        projection_calls += 1
        return real_build_projection(payload)

    monkeypatch.setattr(
        dashboard_routes, "build_projection", counted_build_projection
    )
    monkeypatch.setattr(
        migration_preview_module,
        "build_projection",
        counted_build_projection,
    )
    logged_in_client.app.state.projection_cache_id = object()
    logged_in_client.app.state.projection_cache_value = None

    assert logged_in_client.get("/").status_code == 200
    assert logged_in_client.get("/quality").status_code == 200
    assert projection_calls == 1


def test_quality_caches_preview_by_snapshot_version(logged_in_client, monkeypatch):
    real_build_preview = system_routes.build_migration_preview
    preview_calls = 0

    def counted_build_preview(*args, **kwargs):
        nonlocal preview_calls
        preview_calls += 1
        return real_build_preview(*args, **kwargs)

    monkeypatch.setattr(
        system_routes, "build_migration_preview", counted_build_preview
    )

    assert logged_in_client.get("/quality").status_code == 200
    assert logged_in_client.get("/quality").status_code == 200
    assert preview_calls == 1

    SnapshotRepository(logged_in_client.app.state.database).import_local(
        account_payload(), actor_id=None, partial=True
    )
    assert logged_in_client.get("/quality").status_code == 200
    assert preview_calls == 2


def test_authenticated_page_contains_navigation_loading_status(logged_in_client):
    response = logged_in_client.get("/")

    assert response.status_code == 200
    assert 'id="page-loading"' in response.text
    assert 'role="status"' in response.text


@pytest.mark.parametrize(
    "path",
    (
        "/accounts?page=0",
        "/emails?page_size=201",
        "/ips?page_size=0",
        "/resources?card_page_size=500",
    ),
)
def test_page_parameters_are_validated(logged_in_client, path):
    assert logged_in_client.get(path).status_code == 422
