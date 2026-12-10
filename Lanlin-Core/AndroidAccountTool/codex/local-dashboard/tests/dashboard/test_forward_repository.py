from __future__ import annotations

import sqlite3

import pytest

from android_dashboard.db import Database
from android_dashboard.forward_repository import (
    AccountProgressRepository,
    ForwardAlertRepository,
    ForwardCheckRepository,
    ForwardMessageRepository,
    ForwardScheduleRepository,
    MatchPhraseRepository,
    ScenarioRepository,
    SenderMailboxRepository,
)
from android_dashboard.migrations import apply_migrations


@pytest.fixture
def database(tmp_path):
    value = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(value)
    return value


@pytest.fixture
def db(database):
    return database


def test_sender_repository_enforces_default_max_targets(database):
    senders = SenderMailboxRepository(database)
    sender = senders.create("sender@example.invalid", "local-password")
    assert sender.max_targets == 3
    for index in range(3):
        senders.add_target(sender.id, f"target-{index}@example.invalid", google_account=f"gg-{index}")
    with pytest.raises(sqlite3.IntegrityError, match="最大目标绑定数"):
        senders.add_target(sender.id, "target-3@example.invalid")
    assert len(senders.list_targets(sender.id)) == 3


def test_sender_max_targets_is_configurable(database):
    senders = SenderMailboxRepository(database)
    sender = senders.create("sender-big@example.invalid", "local-password", max_targets=5)
    assert sender.max_targets == 5
    for index in range(5):
        senders.add_target(sender.id, f"target-{index}@example.invalid")
    with pytest.raises(sqlite3.IntegrityError, match="最大目标绑定数"):
        senders.add_target(sender.id, "target-5@example.invalid")
    assert len(senders.list_targets(sender.id, active_only=True)) == 5
    senders.update(sender.id, max_targets=6)
    updated = senders.get(sender.id)
    assert updated.max_targets == 6
    senders.add_target(sender.id, "target-5@example.invalid")
    assert len(senders.list_targets(sender.id, active_only=True)) == 6


def test_sender_max_targets_must_be_positive(database):
    senders = SenderMailboxRepository(database)
    sender = senders.create("sender-v@example.invalid", "local-password")
    with pytest.raises(ValueError, match="正整数"):
        senders.update(sender.id, max_targets=0)
    with pytest.raises(ValueError, match="正整数"):
        senders.update(sender.id, max_targets=-1)


def test_find_for_target_matches_case_insensitively(database):
    """Regression guard: the column is COLLATE NOCASE, so lookups must
    stay case-insensitive after dropping the redundant lower() wrapper."""
    repo = SenderMailboxRepository(database)
    sender = repo.create("sender@example.invalid", "local-password")
    repo.add_target(sender.id, "Target@Example.Invalid", google_account="gg-1")

    bindings = repo.find_for_target("target@example.invalid")
    assert len(bindings) == 1
    assert bindings[0].google_account == "gg-1"


def test_find_for_targets_batches_lookup_and_is_case_insensitive(database):
    """find_for_targets is the batched replacement for calling
    find_for_target in a per-account loop; it must return the same
    bindings, keyed by casefolded email, in a single round trip."""
    repo = SenderMailboxRepository(database)
    sender_a = repo.create("sender-a@example.invalid", "local-password")
    sender_b = repo.create("sender-b@example.invalid", "local-password")
    repo.add_target(sender_a.id, "alpha@example.invalid", google_account="gg-a")
    repo.add_target(sender_b.id, "Beta@Example.Invalid", google_account="gg-b")

    result = repo.find_for_targets(["ALPHA@example.invalid", "beta@example.invalid", "missing@example.invalid"])

    assert set(result.keys()) == {"alpha@example.invalid", "beta@example.invalid"}
    assert result["alpha@example.invalid"][0].sender_id == sender_a.id
    assert result["beta@example.invalid"][0].sender_id == sender_b.id


def test_find_for_targets_handles_empty_input(database):
    repo = SenderMailboxRepository(database)
    assert repo.find_for_targets([]) == {}
    assert repo.find_for_targets(["", "  "]) == {}


def test_sender_target_can_be_deactivated_without_deleting_history(database):
    repo = SenderMailboxRepository(database)
    sender = repo.create("sender@example.invalid", "local-password")
    target = repo.add_target(sender.id, "target@example.invalid", google_account="gg-1")

    assert repo.remove_target(sender.id, target.id) is True
    assert repo.list_targets(sender.id, active_only=True) == []
    historical = repo.list_targets(sender.id)
    assert len(historical) == 1
    assert historical[0].active is False
    assert repo.remove_target(sender.id, target.id) is False
    rebound = repo.add_target(sender.id, "target@example.invalid", google_account="gg-2")
    assert rebound.id == target.id
    assert repo.list_targets(sender.id, active_only=True)[0].google_account == "gg-2"


def test_sender_clear_targets_unbinds_every_active_binding(database):
    repo = SenderMailboxRepository(database)
    sender = repo.create("sender@example.invalid", "local-password")
    repo.add_target(sender.id, "one@example.invalid", google_account="gg-1")
    repo.add_target(sender.id, "two@example.invalid", google_account="gg-2")

    assert repo.clear_targets(sender.id) == 2
    assert repo.list_targets(sender.id, active_only=True) == []
    assert len(repo.list_targets(sender.id)) == 2
    assert repo.clear_targets(sender.id) == 0


def test_sender_limits_are_configurable_and_enforced(database):
    repo = SenderMailboxRepository(database)
    sender = repo.create("sender@example.invalid", "local-password")
    repo.update(sender.id, max_per_minute=2, max_per_hour=5)
    updated = repo.get(sender.id)
    assert updated is not None
    assert (updated.max_per_minute, updated.max_per_hour) == (2, 5)
    with pytest.raises(ValueError, match="每小时上限"):
        repo.update(sender.id, max_per_minute=6, max_per_hour=5)
    with pytest.raises(ValueError, match="正整数"):
        repo.update(sender.id, max_per_minute=0, max_per_hour=5)


def test_can_send_blocks_once_per_minute_limit_is_reached_by_steady_sends(database):
    """Regression test: the old design reset sent_count_minute/hour only
    when idle for 60s/3600s *since the last single send*, so steady sends
    (each one less than 60s after the previous) never reset it and the
    real per-minute rate never matched what was configured. Sending
    max_per_minute times back-to-back (no idle gap at all) must now block
    the very next send, and become sendable again only once the oldest of
    those sends ages out of the real 60-second window."""
    import time as time_module

    repo = SenderMailboxRepository(database)
    sender = repo.create("sender@example.invalid", "local-password")
    repo.update(sender.id, max_per_minute=3, max_per_hour=100)

    for _ in range(3):
        allowed, _ = repo.can_send(sender.id)
        assert allowed is True
        repo.record_send(sender.id, succeeded=True)
        time_module.sleep(0.01)  # keep all three sends well inside the same 60s window

    allowed, reason = repo.can_send(sender.id)
    assert allowed is False
    assert reason == "已达到每分钟发送上限"


def test_can_send_recovers_once_oldest_send_ages_out_of_the_minute_window(database, monkeypatch):
    """Once the oldest of the last N sends is more than 60s old, capacity
    must free up again even though sends have been continuous — the
    hallmark of a real sliding window, unlike the old "reset only after a
    full idle gap" behaviour."""
    from android_dashboard import forward_repository as repo_module
    from datetime import datetime, timedelta, timezone

    repo = SenderMailboxRepository(database)
    sender = repo.create("sender@example.invalid", "local-password")
    repo.update(sender.id, max_per_minute=1, max_per_hour=100)

    base = datetime(2026, 9, 19, 12, 0, 0, tzinfo=timezone.utc)

    class _FrozenDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return base

    monkeypatch.setattr(repo_module, "datetime", _FrozenDatetime)
    repo.record_send(sender.id, succeeded=True)
    allowed, reason = repo.can_send(sender.id)
    assert (allowed, reason) == (False, "已达到每分钟发送上限")

    class _LaterDatetime(datetime):
        @classmethod
        def now(cls, tz=None):
            return base + timedelta(seconds=61)

    monkeypatch.setattr(repo_module, "datetime", _LaterDatetime)
    allowed, reason = repo.can_send(sender.id)
    assert (allowed, reason) == (True, None)


def test_sent_count_today_counts_only_successful_sends_on_the_shanghai_calendar_day(database, monkeypatch):
    """The senders page column "今日发送" must be today's successful sends
    (Asia/Shanghai), not a lifetime total. Failed sends do not count, and
    the displayed number must drop to 0 after midnight even if nothing
    new has been sent yet."""
    from android_dashboard import forward_repository as repo_module
    from datetime import datetime, timedelta, timezone

    shanghai = timezone(timedelta(hours=8))
    day_one = datetime(2026, 9, 20, 22, 30, tzinfo=shanghai).astimezone(timezone.utc)
    day_two = datetime(2026, 9, 21, 0, 10, tzinfo=shanghai).astimezone(timezone.utc)

    repo = SenderMailboxRepository(database)
    sender = repo.create("sender@example.invalid", "local-password")
    assert repo.get(sender.id).sent_count_today == 0

    class _DayOne(datetime):
        @classmethod
        def now(cls, tz=None):
            return day_one if tz is None else day_one.astimezone(tz)

    monkeypatch.setattr(repo_module, "datetime", _DayOne)
    repo.record_send(sender.id, succeeded=True)
    repo.record_send(sender.id, succeeded=False, error="smtp rejected")
    repo.record_send(sender.id, succeeded=True)
    assert repo.get(sender.id).sent_count_today == 2

    class _DayTwo(datetime):
        @classmethod
        def now(cls, tz=None):
            return day_two if tz is None else day_two.astimezone(tz)

    monkeypatch.setattr(repo_module, "datetime", _DayTwo)
    assert repo.get(sender.id).sent_count_today == 0
    repo.record_send(sender.id, succeeded=True)
    assert repo.get(sender.id).sent_count_today == 1


def test_run_item_and_message_persist(database):
    runs = ForwardCheckRepository(database)
    run_id = runs.create_run([{
        "target_email": "target@example.invalid",
        "google_account": "gg-account",
        "package_name": "package-a",
        "token": "FC-test-001",
    }], scope={"package": "package-a"})
    item = runs.get_item_by_token("FC-test-001")
    assert item is not None
    runs.update_item(item["id"], send_status="sent", forward_status="success", sent_at="2026-09-09T00:00:00+00:00")
    runs.update_run(run_id, status="completed", sent_count=1, received_count=1, success_count=1)
    message_id = ForwardMessageRepository(database).record(
        run_id=run_id,
        item_id=item["id"],
        message_uid="uid-1",
        message_id="<message-1@example.invalid>",
        sender_email="forwarded@example.invalid",
        subject="活动通知 FC-test-001",
        token="FC-test-001",
        received_at="2026-09-09T00:01:00+00:00",
        headers={"X-Forward-Check-Token": "FC-test-001"},
        match_status="matched",
    )
    assert message_id > 0
    run = runs.get_run(run_id)
    assert run is not None
    assert (run["status"], run["success_count"], len(runs.list_items(run_id))) == ("completed", 1, 1)


def test_history_matches_target_email_case_insensitively(database):
    """Regression guard: target_email is COLLATE NOCASE and indexed; the
    query must keep matching case-insensitively without wrapping the
    column in lower(), which would defeat the index."""
    runs = ForwardCheckRepository(database)
    runs.create_run([{"target_email": "Target@Example.Invalid", "token": "CASE001"}])

    items = runs.history(target_email="target@example.invalid")

    assert len(items) == 1
    assert items[0]["token"] == "CASE001"


def test_latest_by_targets_returns_most_recent_item_per_email(database):
    """Batch replacement for calling history(target_email=..., limit=1)
    once per account; must pick the latest item (by created_at, id) for
    each requested email in a single query."""
    runs = ForwardCheckRepository(database)
    run_id = runs.create_run([
        {"target_email": "a@example.invalid", "token": "A1"},
        {"target_email": "b@example.invalid", "token": "B1"},
    ])
    # Give "a" a second, later item so we can assert the newest one wins.
    later_run_id = runs.create_run([{"target_email": "A@Example.Invalid", "token": "A2"}])
    runs.update_item(runs.get_item_by_token("A2")["id"], forward_status="delayed")

    result = runs.latest_by_targets(["a@example.invalid", "b@example.invalid", "missing@example.invalid"])

    assert set(result.keys()) == {"a@example.invalid", "b@example.invalid"}
    assert result["a@example.invalid"]["token"] == "A2"
    assert result["b@example.invalid"]["token"] == "B1"


def test_latest_by_targets_handles_empty_input(database):
    runs = ForwardCheckRepository(database)
    assert runs.latest_by_targets([]) == {}


def test_reset_item_for_recheck_resets_waiting_but_leaves_success_untouched(database):
    runs = ForwardCheckRepository(database)
    runs.create_run([
        {"target_email": "wait@example.invalid", "token": "WAIT01"},
        {"target_email": "ok@example.invalid", "token": "OK01"},
    ])
    waiting = runs.get_item_by_token("WAIT01")
    success = runs.get_item_by_token("OK01")
    runs.update_item(waiting["id"], send_status="sent", forward_status="waiting")
    runs.update_item(success["id"], send_status="sent", forward_status="success")

    reset_waiting = runs.reset_item_for_recheck(waiting["id"])
    reset_success = runs.reset_item_for_recheck(success["id"])

    assert reset_waiting["send_status"] == "pending"
    assert reset_waiting["forward_status"] == "pending"
    assert reset_success["send_status"] == "sent"
    assert reset_success["forward_status"] == "success"


def test_regressions_flags_previously_matched_account_that_now_fails(database):
    runs = ForwardCheckRepository(database)
    run1 = runs.create_run([{
        "target_email": "flaky@example.invalid", "google_account": "gg-1",
        "package_name": "pkg-1", "token": "REG001",
    }])
    runs.update_item(
        runs.get_item_by_token("REG001")["id"],
        send_status="sent", forward_status="success",
        sent_at="2026-09-01T00:00:00+00:00", received_at="2026-09-01T00:01:00+00:00",
    )
    run2 = runs.create_run([{
        "target_email": "flaky@example.invalid", "google_account": "gg-1",
        "package_name": "pkg-1", "token": "REG002",
    }])
    runs.update_item(
        runs.get_item_by_token("REG002")["id"],
        send_status="sent", forward_status="timeout",
        sent_at="2026-09-05T00:00:00+00:00", failure_reason="超过观察窗口未收到转发",
    )

    result = runs.regressions()

    assert len(result) == 1
    entry = result[0]
    assert entry["target_email"] == "flaky@example.invalid"
    assert entry["google_account"] == "gg-1"
    assert entry["latest_run_id"] == run2
    assert entry["latest_forward_status"] == "timeout"
    assert entry["latest_failure_reason"] == "超过观察窗口未收到转发"
    assert entry["last_matched_run_id"] == run1
    assert entry["unmatched_streak"] == 1


def test_regressions_excludes_account_that_never_matched(database):
    """An account that has always failed isn't a regression — it never
    worked in the first place, so there's nothing to compare against."""
    runs = ForwardCheckRepository(database)
    runs.create_run([{"target_email": "always-broken@example.invalid", "token": "REG010"}])
    runs.update_item(runs.get_item_by_token("REG010")["id"], send_status="sent", forward_status="timeout")

    assert runs.regressions() == []


def test_regressions_excludes_account_currently_matching(database):
    runs = ForwardCheckRepository(database)
    runs.create_run([{"target_email": "healthy@example.invalid", "token": "REG020"}])
    runs.update_item(runs.get_item_by_token("REG020")["id"], send_status="sent", forward_status="success")
    runs.create_run([{"target_email": "healthy@example.invalid", "token": "REG021"}])
    runs.update_item(runs.get_item_by_token("REG021")["id"], send_status="sent", forward_status="delayed")

    assert runs.regressions() == []


def test_regressions_excludes_account_with_in_progress_latest_check(database):
    """A latest check still 'waiting' is mid-flight, not a confirmed
    regression — it shouldn't show up until it resolves."""
    runs = ForwardCheckRepository(database)
    runs.create_run([{"target_email": "midflight@example.invalid", "token": "REG030"}])
    runs.update_item(runs.get_item_by_token("REG030")["id"], send_status="sent", forward_status="success")
    runs.create_run([{"target_email": "midflight@example.invalid", "token": "REG031"}])
    runs.update_item(runs.get_item_by_token("REG031")["id"], send_status="sent", forward_status="waiting")

    assert runs.regressions() == []


def test_regressions_counts_consecutive_unmatched_attempts(database):
    runs = ForwardCheckRepository(database)
    runs.create_run([{"target_email": "declining@example.invalid", "token": "REG040"}])
    runs.update_item(runs.get_item_by_token("REG040")["id"], send_status="sent", forward_status="success")
    runs.create_run([{"target_email": "declining@example.invalid", "token": "REG041"}])
    runs.update_item(runs.get_item_by_token("REG041")["id"], send_status="sent", forward_status="timeout")
    runs.create_run([{"target_email": "declining@example.invalid", "token": "REG042"}])
    runs.update_item(runs.get_item_by_token("REG042")["id"], send_status="failed", send_error="smtp rejected")

    result = runs.regressions()

    assert len(result) == 1
    assert result[0]["unmatched_streak"] == 2
    assert result[0]["latest_send_status"] == "failed"
    assert result[0]["latest_failure_reason"] == "smtp rejected"


def test_regressions_orders_by_most_recent_regression_first(database):
    runs = ForwardCheckRepository(database)
    runs.create_run([{"target_email": "a@example.invalid", "token": "REG050"}])
    runs.update_item(
        runs.get_item_by_token("REG050")["id"],
        send_status="sent", forward_status="success", sent_at="2026-08-01T00:00:00+00:00",
    )
    runs.create_run([{"target_email": "a@example.invalid", "token": "REG051"}])
    runs.update_item(
        runs.get_item_by_token("REG051")["id"],
        send_status="sent", forward_status="timeout", sent_at="2026-08-02T00:00:00+00:00",
    )

    runs.create_run([{"target_email": "b@example.invalid", "token": "REG060"}])
    runs.update_item(
        runs.get_item_by_token("REG060")["id"],
        send_status="sent", forward_status="success", sent_at="2026-09-01T00:00:00+00:00",
    )
    runs.create_run([{"target_email": "b@example.invalid", "token": "REG061"}])
    runs.update_item(
        runs.get_item_by_token("REG061")["id"],
        send_status="sent", forward_status="timeout", sent_at="2026-09-02T00:00:00+00:00",
    )

    result = runs.regressions()

    assert [r["target_email"] for r in result] == ["b@example.invalid", "a@example.invalid"]


def test_regressions_respects_limit(database):
    runs = ForwardCheckRepository(database)
    for index in range(3):
        runs.create_run([{"target_email": f"acc{index}@example.invalid", "token": f"REGL{index}0"}])
        runs.update_item(runs.get_item_by_token(f"REGL{index}0")["id"], send_status="sent", forward_status="success")
        runs.create_run([{"target_email": f"acc{index}@example.invalid", "token": f"REGL{index}1"}])
        runs.update_item(runs.get_item_by_token(f"REGL{index}1")["id"], send_status="sent", forward_status="timeout")

    assert len(runs.regressions(limit=2)) == 2


def test_sender_can_be_deleted_with_targets_and_history(database):
    repo = SenderMailboxRepository(database)
    sender = repo.create("old@example.invalid", "secret")
    repo.add_target(sender.id, "target@example.invalid")

    runs = ForwardCheckRepository(database)
    run_id = runs.create_run([
        {"target_email": "target@example.invalid", "sender_id": sender.id, "token": "DEL001"},
    ])
    runs.update_run(run_id, status="completed")
    runs.update_item(
        runs.get_item_by_token("DEL001")["id"],
        send_status="sent", forward_status="success",
    )

    assert repo.delete(sender.id) is True
    assert repo.get(sender.id) is None
    assert repo.list_targets(sender.id) == []
    item = runs.get_item_by_token("DEL001")
    assert item is not None
    assert item["sender_id"] is None


def test_sender_delete_blocked_by_active_run(database):
    repo = SenderMailboxRepository(database)
    sender = repo.create("busy@example.invalid", "secret")

    runs = ForwardCheckRepository(database)
    run_id = runs.create_run([
        {"target_email": "target@example.invalid", "sender_id": sender.id, "token": "ACT001"},
    ])
    runs.update_run(run_id, status="sending")

    with pytest.raises(ValueError, match="正在执行"):
        repo.delete(sender.id)
    assert repo.get(sender.id) is not None


def test_sender_delete_nonexistent_returns_false(database):
    repo = SenderMailboxRepository(database)
    assert repo.delete(99999) is False


def test_alert_resolve_by_run(database):
    """Alerts tied to a run are bulk-resolved when the run finishes."""
    alerts = ForwardAlertRepository(database)
    runs = ForwardCheckRepository(database)
    run_id = runs.create_run([{"target_email": "t@example.invalid", "token": "TOK1"}])
    other_run_id = runs.create_run([{"target_email": "t2@example.invalid", "token": "TOK2"}])

    a1 = alerts.create(kind="forward_timeout", level="high", message="timeout 1", run_id=run_id)
    a2 = alerts.create(kind="sender_failure", level="high", message="fail", run_id=run_id)
    a3 = alerts.create(kind="forward_timeout", level="high", message="timeout other", run_id=other_run_id)

    resolved_count = alerts.resolve_by_run(run_id)
    assert resolved_count == 2
    assert alerts.get(a1)["status"] == "resolved"
    assert alerts.get(a2)["status"] == "resolved"
    assert alerts.get(a3)["status"] == "open"


def test_scenario_repository_list_returns_seed_data(db):
    repo = ScenarioRepository(db)
    scenarios = repo.list()
    assert len(scenarios) >= 6
    assert scenarios[0].slug == "老朋友"
    assert scenarios[0].category == "交友"


def test_scenario_repository_list_eager_loads_stages(db):
    """list() must return the same stages as get() in one batched query,
    instead of forcing callers to loop and call get() per scenario (that
    was an N+1 query pattern behind the slow scenario dropdown)."""
    repo = ScenarioRepository(db)
    scenarios = {s.slug: s for s in repo.list()}
    scenario = scenarios["老朋友"]
    assert len(scenario.stages) == 3
    assert [stage.stage for stage in scenario.stages] == [1, 2, 3]
    assert scenario.stages == repo.get("老朋友").stages


def test_scenario_repository_get_with_stages(db):
    repo = ScenarioRepository(db)
    scenario = repo.get("老朋友")
    assert scenario is not None
    assert scenario.slug == "老朋友"
    assert len(scenario.stages) == 3
    assert scenario.stages[0].stage == 1
    assert scenario.stages[1].stage == 2
    assert scenario.stages[2].stage == 3


def test_scenario_repository_create_and_delete(db):
    repo = ScenarioRepository(db)
    repo.create("测试场景", name="测试", category="测试分类", description="desc")
    result = repo.get("测试场景")
    assert result is not None
    assert result.name == "测试"
    repo.delete("测试场景")
    assert repo.get("测试场景") is None


def test_account_progress_advance_and_complete(db):
    repo = AccountProgressRepository(db)

    progress = repo.get("test@example.com", "老朋友")
    assert progress is None

    repo.advance("test@example.com", "老朋友", current_stage=1, max_stage=3)
    progress = repo.get("test@example.com", "老朋友")
    assert progress is not None
    assert progress.current_stage == 2
    assert not progress.completed

    repo.advance("test@example.com", "老朋友", current_stage=2, max_stage=3)
    progress = repo.get("test@example.com", "老朋友")
    assert progress.current_stage == 3
    assert not progress.completed

    repo.advance("test@example.com", "老朋友", current_stage=3, max_stage=3)
    progress = repo.get("test@example.com", "老朋友")
    assert progress.completed


def test_match_phrase_repository_list_by_category(db):
    repo = MatchPhraseRepository(db)
    phrases = repo.list("交友")
    assert len(phrases) >= 4
    assert all(p.category == "交友" for p in phrases)


def test_run_and_schedule_can_be_deleted(database):
    runs = ForwardCheckRepository(database)
    run_id = runs.create_run([], scope={"account_ids": []})
    runs.delete_run(run_id)
    assert runs.get_run(run_id) is None

    schedules = ForwardScheduleRepository(database)
    schedule_id = schedules.create("daily", "10:00", scope={"account_ids": ["account-1"]})
    assert [item["id"] for item in schedules.list()] == [schedule_id]
    schedules.delete(schedule_id)
    assert schedules.get(schedule_id) is None
