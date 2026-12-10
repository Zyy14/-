from __future__ import annotations

from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from android_dashboard.app import create_app
from android_dashboard.auth import Role
from android_dashboard.config import DashboardSettings
from android_dashboard.db import Database
from android_dashboard.forward_repository import SenderMailboxRepository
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


@pytest.fixture
def admin_client(database):
    UserRepository(database).create_user("admin", PASSWORD, Role.ADMIN)
    SnapshotRepository(database).import_local(
        account_payload(), actor_id=None, partial=True
    )
    client = TestClient(create_app(DashboardSettings(db_path=database.path)))
    response = client.post(
        "/login",
        data={"username": "admin", "password": PASSWORD},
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


def _developer_targets_fixture(count: int) -> tuple[dict, dict]:
    """Build a minimal (data, snapshot payload) pair with ``count``
    developer accounts, each resolvable to an email via the default
    "谷歌开发者账号池子"/"开发者邮箱" settings, plus a matching Gmail pool
    record so the country/language lookup has something to find."""
    accounts = [
        {"record_id": f"acct-{i}", "account": f"GG-{i}", "package": "", "owner": "", "lifecycle": ""}
        for i in range(count)
    ]
    pool_records = [
        {"record_id": f"acct-{i}", "fields": {"开发者邮箱": f"dev{i}@example.invalid"}}
        for i in range(count)
    ]
    gmail_records = [
        {"record_id": f"gmail-{i}", "fields": {"邮箱": f"dev{i}@example.invalid", "国家": "英国"}}
        for i in range(count)
    ]
    payload = {"tables": [
        {"name": "谷歌开发者账号池子", "records": pool_records},
        {"name": "Gmail池子", "records": gmail_records},
    ]}
    return {"accounts": accounts}, payload


def _fake_request(database, payload):
    return SimpleNamespace(
        app=SimpleNamespace(
            state=SimpleNamespace(
                snapshots=SimpleNamespace(current=lambda: SimpleNamespace(payload=payload)),
                database=database,
            )
        )
    )


def test_developer_targets_tag_placement_modules_excluding_high_retention(database):
    from android_dashboard.forward_repository import ForwardScheduleRepository
    from android_dashboard.forwarding import HIGH_RETENTION_SCHEDULE_NAME

    names = list("ABCDEFGHI")
    accounts = [
        {"record_id": f"acct-{name}", "account": f"GG-{name}", "package": "", "owner": "", "lifecycle": "投放阶段"}
        for name in names
    ]
    accounts.append({"record_id": "keep", "account": "GG-Z", "package": "", "owner": "", "lifecycle": "投放阶段"})
    accounts.append({"record_id": "prep", "account": "GG-PREP", "package": "", "owner": "", "lifecycle": "准备状态"})
    pool_records = [
        {"record_id": item["record_id"], "fields": {"开发者邮箱": f"{item['record_id']}@example.invalid"}}
        for item in accounts
    ]
    gmail_records = [
        {"record_id": f"gmail-{item['record_id']}", "fields": {"邮箱": f"{item['record_id']}@example.invalid", "国家": "英国"}}
        for item in accounts
    ]
    payload = {"tables": [
        {"name": "谷歌开发者账号池子", "records": pool_records},
        {"name": "Gmail池子", "records": gmail_records},
    ]}
    ForwardScheduleRepository(database).create(
        HIGH_RETENTION_SCHEDULE_NAME,
        "10:00",
        scope={"account_ids": ["keep"]},
    )

    result = system_routes._developer_targets(
        _fake_request(database, payload),
        {"accounts": accounts},
    )
    by_account = {item["google_account"]: item["placement_module"] for item in result}
    assert by_account["GG-PREP"] is None
    assert by_account["GG-Z"] is None
    assert [by_account[f"GG-{name}"] for name in names] == [1, 1, 1, 2, 2, 3, 3, 4, 4]


def test_developer_targets_query_count_does_not_scale_with_account_count(database, monkeypatch):
    """Regression test for the N+1 query pattern that made the forwarding
    task center slow to load: computing developer targets must issue a
    constant, small number of DB connections regardless of how many
    accounts exist, instead of ~2 extra queries per account."""
    connect_calls = {"count": 0}
    original_connect = Database.connect

    def counting_connect(self):
        connect_calls["count"] += 1
        return original_connect(self)

    monkeypatch.setattr(Database, "connect", counting_connect)

    data_small, payload_small = _developer_targets_fixture(2)
    connect_calls["count"] = 0
    result_small = system_routes._developer_targets(_fake_request(database, payload_small), data_small)
    small_connect_count = connect_calls["count"]

    data_large, payload_large = _developer_targets_fixture(25)
    connect_calls["count"] = 0
    result_large = system_routes._developer_targets(_fake_request(database, payload_large), data_large)
    large_connect_count = connect_calls["count"]

    assert len(result_small) == 2
    assert len(result_large) == 25
    # Same number of DB connections for 2 accounts and 25 accounts: the
    # work is batched, not looped per account.
    assert small_connect_count == large_connect_count
    assert large_connect_count <= 6


def _target(account_id: str, email: str, *, senders: list[int] | None = None, available: bool = True) -> dict:
    """Build a minimal target dict matching ``_developer_targets()``'s
    output shape, for testing ``_assign_senders_for_targets`` directly
    without needing a full snapshot payload."""
    return {
        "account_id": account_id,
        "target_email": email,
        "google_account": f"gg-{account_id}",
        "package": "pkg",
        "owner": "",
        "lifecycle": "",
        "language": "zh",
        "senders": senders or [],
        "available": available,
    }


def test_assign_senders_spreads_brand_new_targets_across_the_whole_pool(database):
    """Regression guard for the 'fill sender 1 first' bug: 9 brand-new
    targets against 3 equally-sized senders should land 3-3-3, not
    3-3-3-in-order-but-actually-3-0-6 or similar lopsided splits."""
    from collections import Counter

    sender_repo = SenderMailboxRepository(database)
    a = sender_repo.create("a@example.invalid", "secret")
    b = sender_repo.create("b@example.invalid", "secret")
    c = sender_repo.create("c@example.invalid", "secret")
    enabled_senders = {a.id: a, b.id: b, c.id: c}
    capacities = {a.id: 0, b.id: 0, c.id: 0}
    targets = [_target(f"acct-{i}", f"dev{i}@example.invalid") for i in range(9)]
    selected = {t["account_id"] for t in targets}

    rows = system_routes._assign_senders_for_targets(
        targets, selected, {}, sender_repo=sender_repo, enabled_senders=enabled_senders, capacities=capacities,
    )

    assert len(rows) == 9
    assert Counter(row["sender_id"] for row in rows) == {a.id: 3, b.id: 3, c.id: 3}


def test_assign_senders_reuses_an_existing_binding_over_rebalancing(database):
    """A target already bound to an enabled sender keeps using it, even
    though another sender in the pool is emptier — re-checking an account
    shouldn't silently move it to a different mailbox."""
    sender_repo = SenderMailboxRepository(database)
    busy = sender_repo.create("busy@example.invalid", "secret")
    empty = sender_repo.create("empty@example.invalid", "secret")
    enabled_senders = {busy.id: busy, empty.id: empty}
    capacities = {busy.id: 1, empty.id: 0}
    targets = [_target("acct-1", "bound@example.invalid", senders=[busy.id])]

    rows = system_routes._assign_senders_for_targets(
        targets, {"acct-1"}, {}, sender_repo=sender_repo, enabled_senders=enabled_senders, capacities=capacities,
    )

    assert rows[0]["sender_id"] == busy.id


def test_assign_senders_honors_an_explicit_override(database):
    sender_repo = SenderMailboxRepository(database)
    preferred = sender_repo.create("preferred@example.invalid", "secret")
    other = sender_repo.create("other@example.invalid", "secret")
    enabled_senders = {preferred.id: preferred, other.id: other}
    capacities = {preferred.id: 0, other.id: 0}
    targets = [_target("acct-1", "pinned@example.invalid")]

    rows = system_routes._assign_senders_for_targets(
        targets, {"acct-1"}, {"acct-1": preferred.id},
        sender_repo=sender_repo, enabled_senders=enabled_senders, capacities=capacities,
    )

    assert rows[0]["sender_id"] == preferred.id
    assert [t.target_email for t in sender_repo.list_targets(preferred.id, active_only=True)] == ["pinned@example.invalid"]


def test_assign_senders_override_raises_when_sender_is_already_full(database):
    sender_repo = SenderMailboxRepository(database)
    full = sender_repo.create("full@example.invalid", "secret", max_targets=1)
    sender_repo.add_target(full.id, "existing@example.invalid")
    enabled_senders = {full.id: full}
    capacities = {full.id: 1}
    targets = [_target("acct-1", "new@example.invalid")]

    with pytest.raises(ValueError, match="已达到最大绑定数"):
        system_routes._assign_senders_for_targets(
            targets, {"acct-1"}, {"acct-1": full.id},
            sender_repo=sender_repo, enabled_senders=enabled_senders, capacities=capacities,
        )


def test_assign_senders_override_raises_when_sender_not_enabled(database):
    sender_repo = SenderMailboxRepository(database)
    targets = [_target("acct-1", "new@example.invalid")]

    with pytest.raises(ValueError, match="不可用"):
        system_routes._assign_senders_for_targets(
            targets, {"acct-1"}, {"acct-1": 999},
            sender_repo=sender_repo, enabled_senders={}, capacities={},
        )


def test_assign_senders_skips_unselected_and_unavailable_targets(database):
    sender_repo = SenderMailboxRepository(database)
    sender = sender_repo.create("only@example.invalid", "secret")
    enabled_senders = {sender.id: sender}
    capacities = {sender.id: 0}
    targets = [
        _target("acct-1", "not-selected@example.invalid"),
        _target("acct-2", "not-available@example.invalid", available=False),
        _target("acct-3", "selected@example.invalid"),
    ]

    rows = system_routes._assign_senders_for_targets(
        targets, {"acct-2", "acct-3"}, {}, sender_repo=sender_repo, enabled_senders=enabled_senders, capacities=capacities,
    )

    assert [row["target_email"] for row in rows] == ["selected@example.invalid"]


@pytest.mark.parametrize(
    "raw, expected",
    [
        ("", {}),
        ("not json", {}),
        ("null", {}),
        ("[1, 2]", {}),
        ({}, {}),
        ({"acct-1": 3}, {"acct-1": 3}),
        ('{"1": "5", "bad": "oops"}', {"1": 5}),
        ('{"acct-1": 3}', {"acct-1": 3}),
    ],
)
def test_parse_sender_overrides(raw, expected):
    assert system_routes._parse_sender_overrides(raw) == expected


def test_assign_senders_soft_override_falls_back_when_sender_unavailable(database):
    sender_repo = SenderMailboxRepository(database)
    other = sender_repo.create("other@example.invalid", "secret")
    rows = system_routes._assign_senders_for_targets(
        [_target("acct-1", "new@example.invalid")],
        {"acct-1"},
        {"acct-1": 999},
        sender_repo=sender_repo,
        enabled_senders={other.id: other},
        capacities={other.id: 0},
        strict_overrides=False,
    )

    assert rows[0]["sender_id"] == other.id


def test_forwarding_task_center_combines_create_and_history(logged_in_client):
    response = logged_in_client.get("/forwarding/tasks")

    assert response.status_code == 200
    assert "任务中心" in response.text
    assert "新增任务" in response.text
    assert "历史任务" in response.text
    assert 'action="/forwarding/new"' in response.text
    assert 'href="/forwarding/schedules"' in response.text


def test_forwarding_task_dialog_lists_placement_module_filters(logged_in_client):
    from android_dashboard.forwarding import PLACEMENT_MODULE_FILTERS

    tasks = logged_in_client.get("/forwarding/tasks")
    schedules = logged_in_client.get("/forwarding/schedules")
    assert tasks.status_code == 200
    assert schedules.status_code == 200
    for label in PLACEMENT_MODULE_FILTERS:
        assert f'<option value="{label}">{label}</option>' in tasks.text
        assert f'<option value="{label}">{label}</option>' in schedules.text
    assert 'name="scope_stages" value="投放阶段 · 1组"' not in schedules.text
    assert 'value="投放阶段"' in schedules.text


def test_forwarding_keeps_entry_overview(logged_in_client):
    response = logged_in_client.get("/forwarding")

    assert response.status_code == 200
    assert "邮箱转发检查" in response.text
    assert "任务中心" in response.text
    assert "发件邮箱池" in response.text
    assert "定时任务" in response.text
    assert response.text.count("账号历史") == 1


def test_forwarding_senders_edit_hidden_for_operator(logged_in_client):
    """The 编辑 button on the senders page is admin-only."""
    from android_dashboard.forward_repository import SenderMailboxRepository

    database = logged_in_client.app.state.database
    SenderMailboxRepository(database).create(
        "sender@example.invalid", "secret", provider="smtp", host="smtp.example.invalid", port=587,
    )
    response = logged_in_client.get("/forwarding/senders")
    assert response.status_code == 200
    # The button markup (with its per-row data-id) must not render for an
    # operator; the shared JS selector string itself is always present.
    assert "data-edit-sender data-id=" not in response.text
    assert ">清空绑定</button>" not in response.text


def test_forwarding_senders_edit_visible_and_works_for_admin(admin_client):
    """Admins see the 编辑 button and can submit an update via the endpoint."""
    from android_dashboard.forward_repository import SenderMailboxRepository

    database = admin_client.app.state.database
    sender = SenderMailboxRepository(database).create(
        "sender@example.invalid", "secret", provider="smtp", host="smtp.example.invalid", port=587,
    )
    response = admin_client.get("/forwarding/senders")
    assert response.status_code == 200
    assert "data-edit-sender data-id=" in response.text
    assert f'data-id="{sender.id}"' in response.text

    csrf = admin_client.cookies.get("dashboard_csrf")
    edit_response = admin_client.post(
        f"/forwarding/senders/{sender.id}/edit",
        data={
            "csrf_token": csrf,
            "email": "updated@example.invalid",
            "username": "",
            "password": "",
            "provider": "smtp",
            "host": "smtp.example.invalid",
            "port": "587",
            "use_tls": "true",
            "failure_threshold": "5",
        },
        follow_redirects=False,
    )
    assert edit_response.status_code == 303
    assert f"#sender-{sender.id}" in edit_response.headers.get("location", "")
    updated = SenderMailboxRepository(database).get(sender.id)
    assert updated.email == "updated@example.invalid"
    assert updated.failure_threshold == 5


def test_forwarding_senders_edit_form_has_use_tls_control(admin_client):
    """The edit dialog exposes a use_tls checkbox with a hidden false fallback
    (checkbox appears after the fallback so a checked box still wins)."""
    from android_dashboard.forward_repository import SenderMailboxRepository

    SenderMailboxRepository(admin_client.app.state.database).create(
        "sender@example.invalid", "secret", provider="smtp", host="smtp.example.invalid", port=587,
    )
    response = admin_client.get("/forwarding/senders")
    body = response.text
    hidden_idx = body.index('<input type="hidden" name="use_tls" value="false">')
    checkbox_idx = body.index('name="use_tls" id="sender-edit-use-tls"')
    assert hidden_idx < checkbox_idx, "hidden fallback must precede the checkbox so a checked box wins"


def test_forwarding_senders_edit_checkbox_checked_preserves_use_tls_true(admin_client):
    """Simulates a real browser submit with the checkbox checked: both the
    hidden fallback and the checkbox value are sent, in DOM order."""
    from android_dashboard.forward_repository import SenderMailboxRepository

    database = admin_client.app.state.database
    sender = SenderMailboxRepository(database).create(
        "sender@example.invalid", "secret", provider="smtp", host="smtp.example.invalid", port=587, use_tls=False,
    )
    csrf = admin_client.cookies.get("dashboard_csrf")
    edit_response = admin_client.post(
        f"/forwarding/senders/{sender.id}/edit",
        data={
            "csrf_token": csrf,
            "email": sender.email,
            "username": "",
            "password": "",
            "provider": "smtp",
            "host": "smtp.example.invalid",
            "port": "587",
            "use_tls": ["false", "true"],
            "failure_threshold": "3",
        },
        follow_redirects=False,
    )
    assert edit_response.status_code == 303
    updated = SenderMailboxRepository(database).get(sender.id)
    assert updated.use_tls is True


def test_forwarding_senders_edit_checkbox_unchecked_sets_use_tls_false(admin_client):
    """Simulates a real browser submit with the checkbox unchecked: the
    browser omits the checkbox entirely, leaving only the hidden fallback."""
    from android_dashboard.forward_repository import SenderMailboxRepository

    database = admin_client.app.state.database
    sender = SenderMailboxRepository(database).create(
        "sender@example.invalid", "secret", provider="smtp", host="smtp.example.invalid", port=587, use_tls=True,
    )
    csrf = admin_client.cookies.get("dashboard_csrf")
    edit_response = admin_client.post(
        f"/forwarding/senders/{sender.id}/edit",
        data={
            "csrf_token": csrf,
            "email": sender.email,
            "username": "",
            "password": "",
            "provider": "smtp",
            "host": "smtp.example.invalid",
            "port": "587",
            "use_tls": "false",
            "failure_threshold": "3",
        },
        follow_redirects=False,
    )
    assert edit_response.status_code == 303
    updated = SenderMailboxRepository(database).get(sender.id)
    assert updated.use_tls is False


def test_forwarding_schedules_stays_separate_and_reuses_dialog(logged_in_client):
    response = logged_in_client.get("/forwarding/schedules")

    assert response.status_code == 200
    assert "定时任务" in response.text
    assert "新增定时任务" in response.text
    assert 'action="/forwarding/schedules"' in response.text
    assert 'data-target-filter' in response.text
    assert "指定发件邮箱" in response.text
    assert 'name="sender_overrides"' in response.text


def test_forwarding_senders_lists_google_account_on_targets(admin_client):
    from android_dashboard.forward_repository import SenderMailboxRepository

    repo = SenderMailboxRepository(admin_client.app.state.database)
    sender = repo.create("sender@example.invalid", "secret")
    repo.add_target(sender.id, "dev@example.invalid", google_account="GG-T1")

    response = admin_client.get("/forwarding/senders")

    assert response.status_code == 200
    assert "dev@example.invalid" in response.text
    assert "GG-T1" in response.text
    assert ">清空绑定</button>" in response.text


def test_forwarding_senders_clear_targets_unbinds_all(admin_client):
    from android_dashboard.forward_repository import SenderMailboxRepository

    repo = SenderMailboxRepository(admin_client.app.state.database)
    sender = repo.create("sender@example.invalid", "secret")
    repo.add_target(sender.id, "one@example.invalid", google_account="GG-1")
    repo.add_target(sender.id, "two@example.invalid", google_account="GG-2")
    csrf = admin_client.cookies.get("dashboard_csrf")

    response = admin_client.post(
        f"/forwarding/senders/{sender.id}/targets/clear",
        data={"csrf_token": csrf},
        headers={"Accept": "application/json"},
    )

    assert response.status_code == 200
    assert response.json()["removed"] == 2
    assert repo.list_targets(sender.id, active_only=True) == []


def test_forwarding_schedule_stores_sender_overrides(admin_client):
    from android_dashboard.forward_repository import ForwardScheduleRepository, SenderMailboxRepository

    sender = SenderMailboxRepository(admin_client.app.state.database).create(
        "preferred@example.invalid", "secret"
    )
    csrf = admin_client.cookies.get("dashboard_csrf")
    response = admin_client.post(
        "/forwarding/schedules",
        data={
            "csrf_token": csrf,
            "name": "每日均衡检查",
            "run_time": "10:00",
            "target_ids": ACCOUNT_IDS["pool"],
            "template_mode": "auto",
            "sender_overrides": f'{{"{ACCOUNT_IDS["pool"]}": {sender.id}}}',
        },
        follow_redirects=False,
    )

    assert response.status_code == 303
    schedules = ForwardScheduleRepository(admin_client.app.state.database).list()
    assert schedules[0]["scope"]["sender_overrides"] == {ACCOUNT_IDS["pool"]: sender.id}


def test_forwarding_messages_page_has_refresh_button_and_detail_dialog(logged_in_client):
    response = logged_in_client.get("/forwarding/messages")

    assert response.status_code == 200
    assert 'id="refresh-messages"' in response.text
    assert 'id="message-detail-dialog"' in response.text


def test_forwarding_messages_row_carries_message_id_for_detail_click(logged_in_client):
    from android_dashboard.forward_repository import ForwardMessageRepository

    message_id = ForwardMessageRepository(logged_in_client.app.state.database).record(
        run_id=None,
        item_id=None,
        message_uid="1",
        message_id="<row@example.invalid>",
        sender_email="sender@example.invalid",
        subject="行内点击",
        token=None,
        received_at="2026-09-10T00:00:00+00:00",
        headers={},
        body_excerpt="摘要",
        match_status="unmatched",
    )
    response = logged_in_client.get("/forwarding/messages?match_status=unmatched")
    assert response.status_code == 200
    assert f'data-message-id="{message_id}"' in response.text


def test_forwarding_scenarios_page_loads(logged_in_client):
    response = logged_in_client.get("/forwarding/scenarios")
    assert response.status_code == 200
    assert "场景管理" in response.text


def test_forwarding_settings_shows_llm_section(logged_in_client):
    response = logged_in_client.get("/forwarding/settings")
    assert response.status_code == 200
    body = response.text
    assert "LLM 配置" in body
    assert "llm_provider" in body
    assert "llm_api_key" in body


def test_forwarding_llm_settings_save_and_reload(admin_client):
    csrf = admin_client.cookies["dashboard_csrf"]
    response = admin_client.post(
        "/forwarding/settings/llm",
        data={
            "csrf_token": csrf,
            "llm_provider": "openai",
            "llm_api_key": "sk-test-key-1234",
            "llm_model": "gpt-4o",
            "llm_base_url": "",
            "llm_temperature": "0.7",
            "llm_max_tokens": "800",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    page = admin_client.get("/forwarding/settings")
    body = page.text
    assert 'value="gpt-4o"' in body
    assert 'value="0.7"' in body
    assert 'value="800"' in body
    assert "已配置" in body


def test_forwarding_llm_settings_preserves_key_on_sentinel(admin_client):
    """Submitting the masked sentinel value does not overwrite the real key."""
    from android_dashboard.forward_repository import ForwardRuntimeSettingsRepository
    db = admin_client.app.state.database
    ForwardRuntimeSettingsRepository(db).set_many({"llm_api_key": "sk-real-secret"})
    csrf = admin_client.cookies["dashboard_csrf"]
    admin_client.post(
        "/forwarding/settings/llm",
        data={
            "csrf_token": csrf,
            "llm_provider": "deepseek",
            "llm_api_key": "••••••••",
            "llm_model": "",
            "llm_base_url": "",
            "llm_temperature": "0.8",
            "llm_max_tokens": "500",
        },
        follow_redirects=False,
    )
    stored = ForwardRuntimeSettingsRepository(db).get_all()
    assert stored["llm_api_key"] == "sk-real-secret"


def test_forwarding_messages_poll_requires_login(logged_in_client):
    anonymous = TestClient(logged_in_client.app)
    response = anonymous.post("/api/forwarding/messages/poll")
    assert response.status_code == 401


def test_forwarding_messages_poll_triggers_service_without_run_id(logged_in_client):
    calls = []
    logged_in_client.app.state.forward_task_service.poll = lambda: []
    original_poll_once = logged_in_client.app.state.forward_task_service.poll_once

    def recording_poll_once(run_id=None):
        calls.append(run_id)
        return original_poll_once(run_id)

    logged_in_client.app.state.forward_task_service.poll_once = recording_poll_once
    csrf_token = logged_in_client.cookies["dashboard_csrf"]
    response = logged_in_client.post(
        "/api/forwarding/messages/poll", headers={"X-CSRF-Token": csrf_token}
    )
    assert response.status_code == 200
    assert response.json() == {"matched": 0}
    assert calls == [None]


def test_forwarding_message_detail_returns_full_record(logged_in_client):
    from android_dashboard.forward_repository import ForwardMessageRepository

    message_id = ForwardMessageRepository(logged_in_client.app.state.database).record(
        run_id=None,
        item_id=None,
        message_uid="42",
        message_id="<abc@example.invalid>",
        sender_email="sender@example.invalid",
        subject="测试主题",
        token=None,
        received_at="2026-09-10T00:00:00+00:00",
        headers={"X-Test": "1"},
        body_excerpt="正文摘要",
        match_status="unmatched",
    )
    response = logged_in_client.get(f"/api/forwarding/messages/{message_id}")
    assert response.status_code == 200
    data = response.json()
    assert data["subject"] == "测试主题"
    assert data["sender_email"] == "sender@example.invalid"
    assert data["headers"] == {"X-Test": "1"}
    assert data["body_excerpt"] == "正文摘要"


def test_forwarding_message_detail_missing_is_404(logged_in_client):
    response = logged_in_client.get("/api/forwarding/messages/999999")
    assert response.status_code == 404


def test_forwarding_run_page_allows_recheck_while_waiting(logged_in_client):
    from android_dashboard.forward_repository import ForwardCheckRepository, SenderMailboxRepository

    class _FakeSender:
        def send(self, **_kwargs):
            return None

    database = logged_in_client.app.state.database
    sender = SenderMailboxRepository(database).create(
        "from@example.invalid", "secret", provider="smtp", host="smtp.example.invalid", port=587,
    )
    runs = ForwardCheckRepository(database)
    run_id = runs.create_run([{
        "target_email": "wait@example.invalid",
        "sender_id": sender.id,
        "token": "WAITRECHECK",
    }])
    item = runs.get_item_by_token("WAITRECHECK")
    runs.update_item(item["id"], send_status="sent", forward_status="waiting")
    runs.update_run(run_id, status="waiting")
    logged_in_client.app.state.forward_task_service.sender_factory = lambda _sender: _FakeSender()

    page = logged_in_client.get(f"/forwarding/runs/{run_id}")
    assert page.status_code == 200
    assert 'data-recheck-item="%s"' % item["id"] in page.text
    assert "一键重发未成功项（1）" in page.text

    csrf = logged_in_client.cookies.get("dashboard_csrf")
    response = logged_in_client.post(
        f"/forwarding/runs/{run_id}/recheck-all",
        data={"csrf_token": csrf},
        headers={"Accept": "application/json"},
    )
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["total"] == 1
    assert body["succeeded"] == 1
    assert runs.get_item_by_id(item["id"])["send_status"] == "sent"


def test_forwarding_monitors_page_loads(logged_in_client):
    response = logged_in_client.get("/forwarding/monitors")
    assert response.status_code == 200
    assert "链路监控" in response.text


def test_forwarding_regressions_page_loads_and_lists_flagged_accounts(logged_in_client):
    from android_dashboard.forward_repository import ForwardCheckRepository

    database = logged_in_client.app.state.database
    runs = ForwardCheckRepository(database)
    runs.create_run([{
        "target_email": "flaky@example.invalid", "google_account": "gg-1", "token": "WEBREG01",
    }])
    runs.update_item(runs.get_item_by_token("WEBREG01")["id"], send_status="sent", forward_status="success")
    runs.create_run([{
        "target_email": "flaky@example.invalid", "google_account": "gg-1", "token": "WEBREG02",
    }])
    runs.update_item(runs.get_item_by_token("WEBREG02")["id"], send_status="sent", forward_status="timeout")

    response = logged_in_client.get("/forwarding/regressions")

    assert response.status_code == 200
    assert "转发退化" in response.text
    assert "flaky@example.invalid" in response.text


def test_forwarding_regressions_api_returns_flagged_accounts(logged_in_client):
    from android_dashboard.forward_repository import ForwardCheckRepository

    database = logged_in_client.app.state.database
    runs = ForwardCheckRepository(database)
    runs.create_run([{"target_email": "declining@example.invalid", "token": "WEBREG03"}])
    runs.update_item(runs.get_item_by_token("WEBREG03")["id"], send_status="sent", forward_status="success")
    runs.create_run([{"target_email": "declining@example.invalid", "token": "WEBREG04"}])
    runs.update_item(runs.get_item_by_token("WEBREG04")["id"], send_status="sent", forward_status="timeout")

    response = logged_in_client.get("/api/forwarding/regressions")

    assert response.status_code == 200
    emails = [r["target_email"] for r in response.json()["regressions"]]
    assert "declining@example.invalid" in emails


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
