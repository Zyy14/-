from __future__ import annotations

from fastapi.testclient import TestClient

from android_dashboard.app import create_app
from android_dashboard.auth import Role
from android_dashboard.config import DashboardSettings
from android_dashboard.db import Database
from android_dashboard.migrations import apply_migrations
from android_dashboard.repositories import UserRepository


ADMIN_PASSWORD = "admin password 123"
OPERATOR_PASSWORD = "operator password 123"


def _app_with_admin(tmp_path):
    settings = DashboardSettings(db_path=tmp_path / "dashboard.sqlite3")
    database = Database(settings.db_path)
    apply_migrations(database)
    users = UserRepository(database)
    admin = users.create_user("admin", ADMIN_PASSWORD, Role.ADMIN)
    return create_app(settings), database, admin


def _login(client: TestClient, username: str, password: str):
    return client.post(
        "/login",
        data={"username": username, "password": password},
        follow_redirects=False,
    )


def _csrf(client: TestClient) -> str:
    return client.cookies["dashboard_csrf"]


def test_all_business_pages_require_login(tmp_path):
    app, _, _ = _app_with_admin(tmp_path)
    client = TestClient(app)

    for path in (
        "/",
        "/accounts",
        "/emails",
        "/ips",
        "/resources",
        "/quality",
        "/quality/preview",
        "/sources",
        "/system",
        "/tasks",
    ):
        assert client.get(path, follow_redirects=False).status_code == 303


def test_unauthenticated_api_returns_401(tmp_path):
    app, _, _ = _app_with_admin(tmp_path)

    response = TestClient(app).get("/api/overview")

    assert response.status_code == 401


def test_login_sets_opaque_server_session_cookie(tmp_path):
    app, database, _ = _app_with_admin(tmp_path)
    client = TestClient(app)

    response = _login(client, "admin", ADMIN_PASSWORD)

    assert response.status_code == 303
    token = response.cookies["dashboard_session"]
    assert "admin" not in token
    assert len(token) >= 32
    assert response.cookies["dashboard_csrf"]
    with database.connect() as connection:
        stored = connection.execute(
            "SELECT token_hash FROM sessions"
        ).fetchone()[0]
    assert stored != token


def test_failed_login_is_audited_without_password(tmp_path):
    app, database, _ = _app_with_admin(tmp_path)

    response = _login(TestClient(app), "admin", "wrong password")

    assert response.status_code == 401
    with database.connect() as connection:
        row = connection.execute(
            "SELECT action, details_json, result FROM audit_logs "
            "ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert row["action"] == "login.failed"
    assert "wrong password" not in row["details_json"]
    assert row["result"] == "failed"


def test_operator_cannot_manage_users(tmp_path):
    app, database, _ = _app_with_admin(tmp_path)
    UserRepository(database).create_user(
        "operator", OPERATOR_PASSWORD, Role.OPERATOR
    )
    client = TestClient(app)
    assert _login(client, "operator", OPERATOR_PASSWORD).status_code == 303

    response = client.get("/system/users")

    assert response.status_code == 403


def test_user_creation_requires_csrf(tmp_path):
    app, _, _ = _app_with_admin(tmp_path)
    client = TestClient(app)
    assert _login(client, "admin", ADMIN_PASSWORD).status_code == 303

    response = client.post(
        "/system/users",
        data={
            "username": "operator",
            "password": OPERATOR_PASSWORD,
            "role": "operator",
            "csrf_token": "wrong",
        },
    )

    assert response.status_code == 403


def test_admin_can_create_operator(tmp_path):
    app, database, admin = _app_with_admin(tmp_path)
    client = TestClient(app)
    assert _login(client, "admin", ADMIN_PASSWORD).status_code == 303

    response = client.post(
        "/system/users",
        data={
            "username": "operator",
            "password": OPERATOR_PASSWORD,
            "role": "operator",
            "csrf_token": _csrf(client),
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    created = UserRepository(database).get_by_username("operator")
    assert created is not None
    assert created.role is Role.OPERATOR
    with database.connect() as connection:
        audit = connection.execute(
            "SELECT actor_id, action FROM audit_logs ORDER BY id DESC LIMIT 1"
        ).fetchone()
    assert tuple(audit) == (admin.id, "user.created")


def test_last_active_admin_cannot_be_disabled(tmp_path):
    app, database, admin = _app_with_admin(tmp_path)
    client = TestClient(app)
    assert _login(client, "admin", ADMIN_PASSWORD).status_code == 303

    response = client.post(
        f"/system/users/{admin.id}/active",
        data={"active": "0", "csrf_token": _csrf(client)},
    )

    assert response.status_code == 400
    current = UserRepository(database).get(admin.id)
    assert current is not None
    assert current.active is True


def test_logout_revokes_session(tmp_path):
    app, _, _ = _app_with_admin(tmp_path)
    client = TestClient(app)
    assert _login(client, "admin", ADMIN_PASSWORD).status_code == 303

    response = client.post(
        "/logout",
        data={"csrf_token": _csrf(client)},
        follow_redirects=False,
    )

    assert response.status_code == 303
    assert client.get("/", follow_redirects=False).status_code == 303
