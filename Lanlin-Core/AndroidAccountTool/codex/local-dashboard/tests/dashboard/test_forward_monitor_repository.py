from __future__ import annotations

import pytest
from android_dashboard.forward_monitor_repository import (
    ForwardMonitorRepository,
    ForwardMonitorEventRepository,
    extract_relay_email,
    generate_heartbeat_token,
)


SECRET = "test-hmac-secret-key"


def test_generate_heartbeat_token_is_stable():
    t1 = generate_heartbeat_token("user@gmail.com", SECRET)
    t2 = generate_heartbeat_token("user@gmail.com", SECRET)
    assert t1 == t2
    assert t1.startswith("HB-")
    assert len(t1) == 13  # "HB-" + 10 hex chars


def test_generate_heartbeat_token_differs_per_email():
    t1 = generate_heartbeat_token("a@gmail.com", SECRET)
    t2 = generate_heartbeat_token("b@gmail.com", SECRET)
    assert t1 != t2


@pytest.mark.parametrize(
    ("raw_value", "expected"),
    [
        # Plain relay email, no composite record.
        ("relay@163.com", "relay@163.com"),
        # "{中转邮箱}----{密码/2fa}----{其他备注}" composite record: the
        # *first* email-looking segment (the relay) wins, even when a later
        # segment also happens to look like an email address.
        (
            "relay@fuhrenmail.com----RyLNYyrl----dev@gmail.com",
            "relay@fuhrenmail.com",
        ),
        # Extra 2FA/backup-code segment between the relay and the rest.
        (
            "relay@smvmail.com----Pass123!----abc123def----dev@outlook.com",
            "relay@smvmail.com",
        ),
        # Leading/trailing empty segments from stray separators.
        (
            "----relay@myfreshmail.online----Pass123!----backupcode----",
            "relay@myfreshmail.online",
        ),
        # No email-looking segment at all (URL, random string, blank).
        ("https://sso.godaddy.com/login?app=email", ""),
        ("yRPDshEvkPXBGWQ1uNnz", ""),
        ("\n", ""),
        ("", ""),
        (None, ""),
    ],
)
def test_extract_relay_email(raw_value, expected):
    assert extract_relay_email(raw_value) == expected


def test_create_and_get_monitor(database):
    repo = ForwardMonitorRepository(database)
    monitor_id = repo.create(
        target_email="dev@gmail.com",
        relay_email="relay@example.com",
        heartbeat_token=generate_heartbeat_token("dev@gmail.com", SECRET),
    )
    monitor = repo.get(monitor_id)
    assert monitor is not None
    assert monitor["target_email"] == "dev@gmail.com"
    assert monitor["relay_email"] == "relay@example.com"
    assert monitor["setup_status"] == "pending_setup"
    assert monitor["health_status"] == "unknown"
    assert monitor["expected_interval_hours"] == 48


def test_get_by_email_case_insensitive(database):
    repo = ForwardMonitorRepository(database)
    repo.create(target_email="Dev@Gmail.com", heartbeat_token="HB-abc1234567")
    assert repo.get_by_email("dev@gmail.com") is not None
    assert repo.get_by_email("DEV@GMAIL.COM") is not None


def test_get_by_heartbeat_token(database):
    repo = ForwardMonitorRepository(database)
    token = generate_heartbeat_token("x@gmail.com", SECRET)
    repo.create(target_email="x@gmail.com", heartbeat_token=token)
    assert repo.get_by_heartbeat_token(token) is not None
    assert repo.get_by_heartbeat_token("HB-nonexistent") is None


def test_get_by_relay(database):
    repo = ForwardMonitorRepository(database)
    repo.create(target_email="a@gmail.com", relay_email="relay-a@corp.com",
                heartbeat_token="HB-aaaaaaaaaa")
    assert repo.get_by_relay("relay-a@corp.com") is not None
    assert repo.get_by_relay("Relay-A@Corp.com") is not None
    assert repo.get_by_relay("other@corp.com") is None


def test_update_heartbeat_sets_timestamps(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="h@gmail.com", heartbeat_token="HB-hhhhhhhhhh")
    repo.update_heartbeat(mid, "2026-09-11T08:00:00+00:00")
    m = repo.get(mid)
    assert m["last_heartbeat_at"] == "2026-09-11T08:00:00+00:00"
    assert m["last_signal_at"] == "2026-09-11T08:00:00+00:00"


def test_update_natural_sets_timestamps(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="n@gmail.com", heartbeat_token="HB-nnnnnnnnnn")
    repo.update_natural(mid, "2026-09-11T10:00:00+00:00")
    m = repo.get(mid)
    assert m["last_natural_at"] == "2026-09-11T10:00:00+00:00"
    assert m["last_signal_at"] == "2026-09-11T10:00:00+00:00"


def test_list_filters_by_status(database):
    repo = ForwardMonitorRepository(database)
    repo.create(target_email="a@gmail.com", heartbeat_token="HB-aaaaaaaaaa")
    mid_b = repo.create(target_email="b@gmail.com", heartbeat_token="HB-bbbbbbbbbb")
    repo.update(mid_b, setup_status="active")
    assert len(repo.list_all(setup_status="pending_setup")) == 1
    assert len(repo.list_all(setup_status="active")) == 1
    assert len(repo.list_all()) == 2


def test_event_record_and_list(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="e@gmail.com", heartbeat_token="HB-eeeeeeeeee")
    events = ForwardMonitorEventRepository(database)
    events.record(mid, "heartbeat", message_uid="100", sender_email="e@gmail.com",
                  subject="Daily Update", received_at="2026-09-11T08:00:00+00:00")
    events.record(mid, "natural", message_uid="101", sender_email="noreply@google.com",
                  subject="验证码", received_at="2026-09-11T09:00:00+00:00")
    rows = events.list_by_monitor(mid)
    assert len(rows) == 2
    assert rows[0]["event_type"] == "natural"  # newest first


def test_event_cleanup(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="c@gmail.com", heartbeat_token="HB-cccccccccc")
    events = ForwardMonitorEventRepository(database)
    events.record(mid, "heartbeat", received_at="2026-07-01T00:00:00+00:00")
    events.record(mid, "heartbeat", received_at="2026-09-10T00:00:00+00:00")
    deleted = events.cleanup(retention_days=30)
    assert deleted == 1
    assert len(events.list_by_monitor(mid)) == 1


def test_bulk_upsert_from_sync(database):
    repo = ForwardMonitorRepository(database)
    accounts = [
        {"target_email": "new@gmail.com", "relay_email": "r1@corp.com",
         "google_account": "gg-1", "lifecycle": "投放阶段"},
        {"target_email": "early@gmail.com", "relay_email": "r2@corp.com",
         "google_account": "gg-2", "lifecycle": "白包审核中"},
    ]
    result = repo.bulk_upsert_from_sync(
        accounts, SECRET,
        monitored_stages=["白包通过", "投放阶段"],
    )
    assert result["created"] == 2
    m1 = repo.get_by_email("new@gmail.com")
    assert m1["setup_status"] == "pending_setup"
    m2 = repo.get_by_email("early@gmail.com")
    assert m2["setup_status"] == "excluded"

    # Second sync: update lifecycle → auto-promote
    accounts_v2 = [
        {"target_email": "early@gmail.com", "relay_email": "r2@corp.com",
         "google_account": "gg-2", "lifecycle": "投放阶段"},
    ]
    result2 = repo.bulk_upsert_from_sync(
        accounts_v2, SECRET,
        monitored_stages=["白包通过", "投放阶段"],
    )
    assert result2["updated"] >= 1
    m2 = repo.get_by_email("early@gmail.com")
    assert m2["setup_status"] == "pending_setup"
