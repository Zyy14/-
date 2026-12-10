import time
from email.message import EmailMessage

from android_dashboard.forward_alerts import build_run_summary, classify_notable_labels, ForwardAlertNotifier
from android_dashboard.forward_service import ForwardTaskService, OutlookMailSender, create_mail_sender, load_sender_config
from android_dashboard.forward_repository import ForwardAlertRepository, ForwardCheckRepository, SenderMailboxRepository
from android_dashboard.forwarding import MailTemplate, generate_check_token, summarize_results
from datetime import datetime, timedelta, timezone


def test_outlook_provider_defaults():
    sender = OutlookMailSender()
    assert sender.host == "smtp.office365.com"
    assert sender.port == 587


def test_provider_factory_and_config(tmp_path):
    path = tmp_path / "senders.json"
    path.write_text('{"senders":[{"email":"a@example.com","password":"p","targets":["g@example.com"]}]}', encoding="utf-8")
    rows = load_sender_config(path)
    assert rows[0]["email"] == "a@example.com"
    assert create_mail_sender({"provider": "outlook"}).host == "smtp.office365.com"


def test_personal_provider_presets():
    assert (create_mail_sender({"provider": "gmail"}).host, create_mail_sender({"provider": "gmail"}).port) == ("smtp.gmail.com", 465)
    assert (create_mail_sender({"provider": "qq"}).host, create_mail_sender({"provider": "qq"}).port) == ("smtp.qq.com", 465)
    assert (create_mail_sender({"provider": "163"}).host, create_mail_sender({"provider": "163"}).port) == ("smtp.163.com", 465)


class _RecordingSender:
    def __init__(self, fail=False):
        self.fail = fail
        self.calls = []

    def send(self, *, sender, password, recipient, message, username=None):
        self.calls.append({"sender": sender, "username": username, "recipient": recipient, "subject": message["Subject"]})
        if self.fail:
            raise RuntimeError("smtp rejected")


def test_task_uses_sender_username_and_template_override(database):
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret", username="smtp-login")
    template = MailTemplate(name="自定义通知", category="notice", subject_template="自定义主题 {{check_token}}", body_template="正文 {{check_token}}")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run([{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}])
    provider = _RecordingSender()
    service = ForwardTaskService(database, sender_factory=lambda _: provider)
    service.run(run_id, templates={}, senders={sender.id: sender}, template_override=template)
    assert provider.calls[0]["username"] == "smtp-login"
    assert provider.calls[0]["subject"].startswith("自定义主题")
    assert ForwardCheckRepository(database).get_run(run_id)["status"] == "waiting"


def test_all_send_failures_end_task_immediately(database):
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    run_id = ForwardCheckRepository(database).create_run([{"target_email": "to@example.invalid", "sender_id": sender.id, "token": generate_check_token("test")}])
    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender(fail=True))
    service.run(run_id, templates={}, senders={sender.id: sender})
    run = ForwardCheckRepository(database).get_run(run_id)
    assert run["status"] == "failed"
    assert run["error_summary"] == "所有目标邮件发送失败"


def test_run_defaults_to_no_pacing_between_sends(database, monkeypatch):
    """Without an explicit send_interval_seconds (the default used by every
    existing caller/test), run() must send a whole batch back-to-back with
    no artificial delay, exactly like before this feature existed."""
    from android_dashboard import forward_service as forward_service_module

    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": f"to{i}@example.invalid", "sender_id": sender.id, "token": generate_check_token("test")}
        for i in range(3)
    ])
    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())
    assert service.send_interval_seconds == 0.0

    sleeps: list[float] = []
    monkeypatch.setattr(forward_service_module.time, "sleep", lambda seconds: sleeps.append(seconds))
    service.run(run_id, templates={}, senders={sender.id: sender})

    assert sleeps == []


def test_run_paces_sends_with_the_configured_interval(database, monkeypatch):
    """Sending an entire batch as one uninterrupted burst is what made large
    batches trip the per-minute sender limit almost immediately (see the
    sliding-window rate-limit fix). run() must instead pause
    send_interval_seconds between each pair of consecutive sends — and not
    sleep before the first send or after the last one."""
    from android_dashboard import forward_service as forward_service_module

    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": f"to{i}@example.invalid", "sender_id": sender.id, "token": generate_check_token("test")}
        for i in range(3)
    ])
    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender(), send_interval_seconds=2.5)

    sleeps: list[float] = []
    monkeypatch.setattr(forward_service_module.time, "sleep", lambda seconds: sleeps.append(seconds))
    service.run(run_id, templates={}, senders={sender.id: sender})

    assert sleeps == [2.5, 2.5]
    items = ForwardCheckRepository(database).list_items(run_id)
    assert all(item["send_status"] == "sent" for item in items)


def test_start_listener_also_polls_runs_that_are_still_sending(database):
    """Once sends are paced, a batch can stay in status='sending' for
    minutes. The listener must keep pulling the mailbox during that window
    too (not only once the whole batch flips to 'waiting'), otherwise a
    reply to an early item sits unprocessed until the batch finishes and
    gets recorded with an inflated received_at, misclassifying a fast
    forward as delayed/timeout."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}])
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
    repo.update_run(run_id, status="sending")  # batch is still mid-send, not yet 'waiting'

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {"uid": 1, "message_id": "<m1>", "subject": "转发", "body": "", "headers": {"X-Forward-Check-Token": token}},
    ]

    thread = service.start_listener(interval=0.02)
    try:
        deadline = time.monotonic() + 2
        while time.monotonic() < deadline:
            if repo.get_item_by_id(item["id"])["forward_status"] in ("success", "delayed"):
                break
            time.sleep(0.02)
    finally:
        service.listener_stop_event.set()
        thread.join(timeout=1)

    updated = repo.get_item_by_id(item["id"])
    assert updated["forward_status"] in ("success", "delayed")
    # The run itself is still 'sending' — polling it must not finalize/timeout it early.
    assert repo.get_run(run_id)["status"] == "sending"


def test_header_token_and_unrelated_mail_advance_uid(database):
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run([{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}])
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
    service.poll = lambda: [
        {"uid": 10, "message_id": "<unrelated>", "subject": "普通邮件", "body": "无 token", "headers": {}},
        {"uid": 11, "message_id": "<forwarded>", "subject": "转发邮件", "body": "", "headers": {"X-Forward-Check-Token": token}},
    ]
    assert service.poll_once(run_id) == 1
    assert repo.get_item_by_id(item["id"])["forward_status"] == "success"
    from android_dashboard.forward_repository import ForwardMessageRepository
    assert ForwardMessageRepository(database).last_uid() == 11


def test_poll_once_without_run_id_still_matches_items(database):
    """A manual "refresh" trigger (e.g. a UI button) has no run in mind; it
    must still match tokens to whichever run they belong to."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run([{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}])
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
    service.poll = lambda: [
        {"uid": 5, "message_id": "<unrelated>", "subject": "普通邮件", "body": "无 token", "headers": {}},
        {"uid": 6, "message_id": "<forwarded>", "subject": "转发邮件", "body": "", "headers": {"X-Forward-Check-Token": token}},
    ]
    assert service.poll_once() == 1
    assert repo.get_item_by_id(item["id"])["forward_status"] == "success"
    from android_dashboard.forward_repository import ForwardMessageRepository
    message_repo = ForwardMessageRepository(database)
    assert message_repo.last_uid() == 6
    unmatched = [m for m in message_repo.list(match_status="unmatched")]
    assert any(m["subject"] == "普通邮件" for m in unmatched)


def test_poll_once_without_configured_poll_returns_zero(database):
    service = ForwardTaskService(database)
    assert service.poll_once() == 0


def test_poll_once_matches_by_match_phrase(database):
    """When an item has match_phrase, forwarded mail is matched by phrase in body."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([{
        "target_email": "target@example.com",
        "token": "XXXXXX",
        "sender_id": sender.id,
    }])
    items = repo.list_items(run_id)
    item_id = items[0]["id"]
    repo.update_item(item_id,
        send_status="sent",
        forward_status="waiting",
        sent_at=(datetime.now(timezone.utc) - timedelta(minutes=2)).isoformat(),
        match_phrase="Last time we had hotpot together was last summer",
    )
    repo.update_run(run_id, status="waiting")

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())
    service.poll = lambda uid=0: [{
        "uid": 100,
        "message_id": "<test@example.com>",
        "sender": "target@example.com",
        "subject": "Fwd: Long time no see",
        "body": "Hey there, last time we had hotpot together was last summer, how have you been?",
        "headers": {},
    }]

    matched = service.poll_once(run_id)
    assert matched == 1
    item = repo.get_item_by_id(item_id)
    assert item["forward_status"] in ("success", "delayed")


def test_run_uses_scenario_engine_when_available(database):
    """When scenario_engine is set, run() generates emails via LLM instead of templates."""
    from android_dashboard.scenario_engine import ScenarioEngine
    from android_dashboard.llm_provider import FakeLLMProvider
    from android_dashboard.forward_repository import ScenarioRepository, AccountProgressRepository, MatchPhraseRepository

    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    provider = _RecordingSender()
    scenario_repo = ScenarioRepository(database)
    llm = FakeLLMProvider("Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer.")
    engine = ScenarioEngine(scenario_repo, AccountProgressRepository(database), MatchPhraseRepository(database), llm)
    service = ForwardTaskService(database, sender_factory=lambda _: provider, scenario_engine=engine)
    repo = ForwardCheckRepository(database)

    run_id = repo.create_run([{
        "target_email": "target@example.com",
        "token": "XXXXXX",
        "sender_id": sender.id,
    }], template_mode="auto")

    service.run(run_id, templates={}, senders={sender.id: sender})

    item = repo.list_items(run_id)[0]
    assert item["send_status"] == "sent"
    assert item["scenario_slug"] == "老朋友"
    assert item["scenario_stage"] == 1
    assert item["match_phrase"]
    assert "Long time no see" in (item.get("message_subject") or "")


def test_scenario_engine_item_recovers_after_rate_limit_retry(database, monkeypatch):
    """Regression test for a bug where an auto-mode (LLM scenario) item that
    got rate-limited on the first pass was permanently stuck at
    send_status='pending': the retry-queue cleanup always called
    build_message(None, ...) for these items (their `template` is never
    resolved when using_auto=True), which unconditionally raised and just
    re-queued them forever instead of resending via the scenario engine."""
    from android_dashboard.scenario_engine import ScenarioEngine
    from android_dashboard.llm_provider import FakeLLMProvider
    from android_dashboard.forward_repository import ScenarioRepository, AccountProgressRepository, MatchPhraseRepository
    from android_dashboard import forward_service as forward_service_module

    monkeypatch.setattr(forward_service_module.time, "sleep", lambda _seconds: None)

    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    provider = _RecordingSender()
    scenario_repo = ScenarioRepository(database)
    llm = FakeLLMProvider("Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer.")
    engine = ScenarioEngine(scenario_repo, AccountProgressRepository(database), MatchPhraseRepository(database), llm)
    service = ForwardTaskService(database, sender_factory=lambda _: provider, scenario_engine=engine)
    repo = ForwardCheckRepository(database)

    run_id = repo.create_run([{
        "target_email": "target@example.com",
        "token": "XXXXXX",
        "sender_id": sender.id,
    }], template_mode="auto")

    sender_repo = SenderMailboxRepository(database)
    real_can_send = sender_repo.can_send
    calls = {"count": 0}

    def _flaky_can_send(sender_id):
        calls["count"] += 1
        if calls["count"] == 1:
            return False, "已达到每分钟发送上限"
        return real_can_send(sender_id)

    monkeypatch.setattr(SenderMailboxRepository, "can_send", lambda self, sender_id: _flaky_can_send(sender_id))

    service.run(run_id, templates={}, senders={sender.id: sender})

    item = repo.list_items(run_id)[0]
    assert item["send_status"] == "sent"
    assert item["scenario_slug"] == "老朋友"
    assert "Long time no see" in (item.get("message_subject") or "")
    assert len(provider.calls) == 1


def test_recheck_item_works_for_auto_mode_pending_item(database):
    """Regression test: recheck_item() used to build RenderedMessage(...)
    without the required `token` argument for auto-mode (LLM scenario)
    items, raising a bare TypeError before ever attempting to send. This
    made the "重新检测" button unusable for exactly the kind of item that
    gets stuck in send_status='pending' after a rate-limit retry failure."""
    from android_dashboard.scenario_engine import ScenarioEngine
    from android_dashboard.llm_provider import FakeLLMProvider
    from android_dashboard.forward_repository import ScenarioRepository, AccountProgressRepository, MatchPhraseRepository

    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    provider = _RecordingSender()
    llm = FakeLLMProvider("Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer.")
    engine = ScenarioEngine(ScenarioRepository(database), AccountProgressRepository(database), MatchPhraseRepository(database), llm)
    service = ForwardTaskService(database, sender_factory=lambda _: provider, scenario_engine=engine)
    repo = ForwardCheckRepository(database)

    run_id = repo.create_run([{
        "target_email": "target@example.com",
        "token": "XXXXXX",
        "sender_id": sender.id,
    }], template_mode="auto")
    item_id = repo.list_items(run_id)[0]["id"]
    # Simulate an item stuck at send_status='pending' (as happens when a
    # rate-limited retry never completes) rather than 'failed'.

    service.recheck_item(run_id, item_id, senders={sender.id: sender})

    item = repo.get_item_by_id(item_id)
    assert item["send_status"] == "sent"
    assert "Long time no see" in (item.get("message_subject") or "")
    assert len(provider.calls) == 1


def test_recheck_item_with_malformed_target_email_fails_instead_of_staying_pending(database):
    """Regression test: building the EmailMessage happened outside the
    try/except in recheck_item(), so a malformed target_email (e.g. one
    with an embedded newline from bad source data) raised an uncaught
    ValueError and left the item stuck at send_status='pending' forever
    instead of being recorded as a clear 'failed' with a reason."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run([{
        "target_email": "broken@example.com\nInjected-Header: x",
        "sender_id": sender.id,
        "token": token,
    }])
    provider = _RecordingSender()
    service = ForwardTaskService(database, sender_factory=lambda _: provider)
    repo = ForwardCheckRepository(database)
    item_id = repo.list_items(run_id)[0]["id"]

    try:
        service.recheck_item(run_id, item_id, senders={sender.id: sender})
    except ValueError:
        pass

    item = repo.get_item_by_id(item_id)
    assert item["send_status"] == "failed"
    assert item["send_error"]


def test_recheck_item_reactivates_a_completed_run_for_polling(database):
    """Regression test: resending an item in an already-completed run used
    to leave that item's forward_status stuck at 'waiting' forever, because
    nothing polls a run whose own status isn't 'waiting' — the mailbox
    listener only scans runs with status='waiting', and the run detail
    page's auto-refresh stops once the run leaves sending/waiting/preparing.
    recheck_item() must flip the run back to 'waiting' so both keep working
    and the caller can eventually see whether the resent item matched."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": generate_check_token("test")},
    ])
    item_id = repo.list_items(run_id)[0]["id"]
    repo.update_item(item_id, send_status="failed", send_error="boom")
    repo.update_run(run_id, status="completed", finished_at=datetime.now(timezone.utc).isoformat(), error_summary="所有目标邮件发送失败")

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())
    service.recheck_item(run_id, item_id, senders={sender.id: sender})

    run = repo.get_run(run_id)
    assert run["status"] == "waiting"
    assert run["error_summary"] is None
    assert repo.get_item_by_id(item_id)["forward_status"] == "waiting"


def test_recheck_item_resends_when_item_is_still_waiting(database):
    """A row that already sent and is sitting in forward_status=waiting
    must be retryable — operators asked to resend even before timeout."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": generate_check_token("test")},
    ])
    item_id = repo.list_items(run_id)[0]["id"]
    repo.update_item(item_id, send_status="sent", forward_status="waiting", sent_at="2026-09-17T00:00:00+00:00")
    repo.update_run(run_id, status="waiting", poll_started_at="2026-09-17T00:00:00+00:00")

    provider = _RecordingSender()
    service = ForwardTaskService(database, sender_factory=lambda _: provider)
    service.recheck_item(run_id, item_id, senders={sender.id: sender})

    item = repo.get_item_by_id(item_id)
    assert item["send_status"] == "sent"
    assert item["forward_status"] == "waiting"
    assert item["sent_at"] != "2026-09-17T00:00:00+00:00"
    assert len(provider.calls) == 1
    assert repo.get_run(run_id)["status"] == "waiting"


def test_recheck_item_leaves_an_already_active_run_untouched(database):
    """If the run is still sending/waiting/preparing, recheck_item() must
    not reset its poll_started_at or spawn a redundant poll thread."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": generate_check_token("test")},
    ])
    item_id = repo.list_items(run_id)[0]["id"]
    repo.update_item(item_id, send_status="failed", send_error="boom")
    original_poll_started_at = "2020-01-01T00:00:00+00:00"
    repo.update_run(run_id, status="waiting", poll_started_at=original_poll_started_at)

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())
    service.recheck_item(run_id, item_id, senders={sender.id: sender})

    run = repo.get_run(run_id)
    assert run["status"] == "waiting"
    assert run["poll_started_at"] == original_poll_started_at


def test_recheck_item_restarts_polling_thread_when_poll_is_configured(database, monkeypatch):
    """When the service has a real ``poll`` callable configured (as the
    deployed app always does), reactivating a finished run must actually
    kick off a background ``poll_until_done`` so the resent item's reply
    gets checked, instead of just flipping the status and leaving it."""
    import threading

    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": generate_check_token("test")},
    ])
    item_id = repo.list_items(run_id)[0]["id"]
    repo.update_item(item_id, send_status="failed", send_error="boom")
    repo.update_run(run_id, status="failed", finished_at=datetime.now(timezone.utc).isoformat())

    calls: list[int] = []
    done = threading.Event()

    def _fake_poll_until_done(rid, **_kwargs):
        calls.append(rid)
        done.set()

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender(), poll=lambda uid=0: [])
    monkeypatch.setattr(service, "poll_until_done", _fake_poll_until_done)

    service.recheck_item(run_id, item_id, senders={sender.id: sender})

    assert done.wait(timeout=2), "poll_until_done was never invoked"
    assert calls == [run_id]


def test_recheck_all_failed_items_reactivates_a_completed_run_once(database):
    """一键重发 on a completed run: the run must come back to 'waiting' so
    the resent items can eventually be matched or timed out, and only one
    reactivation should happen even though several items are resent."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "a@example.invalid", "sender_id": sender.id, "token": generate_check_token("a")},
        {"target_email": "b@example.invalid", "sender_id": sender.id, "token": generate_check_token("b")},
    ])
    item_a, item_b = repo.list_items(run_id)
    repo.update_item(item_a["id"], send_status="failed", send_error="boom")
    repo.update_item(item_b["id"], send_status="failed", send_error="boom")
    repo.update_run(run_id, status="completed", finished_at=datetime.now(timezone.utc).isoformat())

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())
    result = service.recheck_all_failed_items(run_id, senders={sender.id: sender})

    assert result["succeeded"] == 2
    run = repo.get_run(run_id)
    assert run["status"] == "waiting"


def test_recheck_item_switches_to_bound_fallback_sender_when_original_is_invalid(database):
    """一键重发: when the mailbox originally bound to an item is no longer
    sendable (e.g. auth failure -> filtered out of `senders` by the route
    layer's `sendable_only=True` lookup), recheck_item() must automatically
    switch to another mailbox already bound to the same target email
    instead of failing outright."""
    sender_repo = SenderMailboxRepository(database)
    invalid_sender = sender_repo.create("invalid@example.invalid", "secret")
    healthy_sender = sender_repo.create("healthy@example.invalid", "secret")
    target_email = "to@example.invalid"
    sender_repo.add_target(invalid_sender.id, target_email)
    sender_repo.add_target(healthy_sender.id, target_email)

    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": target_email, "sender_id": invalid_sender.id, "token": generate_check_token("test")},
    ])
    repo = ForwardCheckRepository(database)
    item_id = repo.list_items(run_id)[0]["id"]
    repo.update_item(item_id, send_status="failed", send_error="auth failed")

    provider = _RecordingSender()
    service = ForwardTaskService(database, sender_factory=lambda _: provider)
    # `invalid_sender` is deliberately absent from `senders`, simulating
    # what the route passes after SenderMailboxRepository.list(sendable_only=True)
    # excludes a mailbox that has since become paused/auth_failed/disabled.
    service.recheck_item(run_id, item_id, senders={healthy_sender.id: healthy_sender})

    item = repo.get_item_by_id(item_id)
    assert item["send_status"] == "sent"
    assert item["sender_id"] == healthy_sender.id
    assert provider.calls[0]["sender"] == "healthy@example.invalid"


def test_recheck_item_fails_clearly_when_no_bound_fallback_sender(database):
    """If the original sender is invalid and no other mailbox is bound to
    the same target email, recheck_item() must fail with a clear reason
    instead of silently sending from an unrelated mailbox."""
    sender_repo = SenderMailboxRepository(database)
    invalid_sender = sender_repo.create("invalid@example.invalid", "secret")
    unrelated_sender = sender_repo.create("unrelated@example.invalid", "secret")
    target_email = "to@example.invalid"
    sender_repo.add_target(invalid_sender.id, target_email)
    sender_repo.add_target(unrelated_sender.id, "someone-else@example.invalid")

    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": target_email, "sender_id": invalid_sender.id, "token": generate_check_token("test")},
    ])
    repo = ForwardCheckRepository(database)
    item_id = repo.list_items(run_id)[0]["id"]
    repo.update_item(item_id, send_status="failed", send_error="auth failed")

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())

    raised = None
    try:
        service.recheck_item(run_id, item_id, senders={unrelated_sender.id: unrelated_sender})
    except ValueError as exc:
        raised = exc
    assert raised is not None and "失效" in str(raised)

    item = repo.get_item_by_id(item_id)
    assert item["send_status"] == "failed"
    assert "失效" in item["send_error"]


def test_recheck_all_failed_items_resends_multiple_and_skips_healthy_ones(database):
    """批量"一键重发": anything that is not already success/delayed is
    resent in one call; matched items stay untouched."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "ok@example.invalid", "sender_id": sender.id, "token": generate_check_token("ok")},
        {"target_email": "late@example.invalid", "sender_id": sender.id, "token": generate_check_token("late")},
        {"target_email": "fail1@example.invalid", "sender_id": sender.id, "token": generate_check_token("f1")},
        {"target_email": "fail2@example.invalid", "sender_id": sender.id, "token": generate_check_token("f2")},
        {"target_email": "wait@example.invalid", "sender_id": sender.id, "token": generate_check_token("w")},
    ])
    ok_item, delayed_item, fail_item1, fail_item2, wait_item = repo.list_items(run_id)
    repo.update_item(ok_item["id"], send_status="sent", forward_status="success")
    repo.update_item(delayed_item["id"], send_status="sent", forward_status="delayed")
    repo.update_item(fail_item1["id"], send_status="failed", send_error="boom")
    repo.update_item(fail_item2["id"], send_status="sent", forward_status="timeout", failure_reason="超时")
    repo.update_item(wait_item["id"], send_status="sent", forward_status="waiting")

    provider = _RecordingSender()
    service = ForwardTaskService(database, sender_factory=lambda _: provider)
    result = service.recheck_all_failed_items(run_id, senders={sender.id: sender})

    assert result == {"total": 3, "succeeded": 3, "failed": 0, "failures": []}
    assert len(provider.calls) == 3
    assert repo.get_item_by_id(ok_item["id"])["forward_status"] == "success"
    assert repo.get_item_by_id(delayed_item["id"])["forward_status"] == "delayed"
    assert repo.get_item_by_id(fail_item1["id"])["send_status"] == "sent"
    assert repo.get_item_by_id(fail_item2["id"])["send_status"] == "sent"
    assert repo.get_item_by_id(wait_item["id"])["send_status"] == "sent"


def test_recheck_all_failed_items_reports_partial_failures_without_stopping(database):
    """If one item's resend cannot be recovered (its sender has become
    invalid and no other mailbox is bound to its target), the bulk resend
    must still process the rest and report the individual failure instead
    of aborting the whole batch."""
    sender_repo = SenderMailboxRepository(database)
    good_sender = sender_repo.create("good@example.invalid", "secret")
    orphan_sender = sender_repo.create("orphan@example.invalid", "secret")
    sender_repo.add_target(good_sender.id, "recoverable@example.invalid")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "recoverable@example.invalid", "sender_id": good_sender.id, "token": generate_check_token("r")},
        {"target_email": "stuck@example.invalid", "sender_id": orphan_sender.id, "token": generate_check_token("s")},
    ])
    recoverable_item, stuck_item = repo.list_items(run_id)
    repo.update_item(recoverable_item["id"], send_status="failed", send_error="boom")
    repo.update_item(stuck_item["id"], send_status="failed", send_error="boom")

    provider = _RecordingSender()
    service = ForwardTaskService(database, sender_factory=lambda _: provider)
    # `orphan_sender` is deliberately absent from `senders` (simulating it
    # having become invalid), and no other mailbox is bound to
    # "stuck@example.invalid", so that item cannot be recovered while
    # `recoverable_item` still succeeds via `good_sender`.
    result = service.recheck_all_failed_items(run_id, senders={good_sender.id: good_sender})

    assert result["total"] == 2
    assert result["succeeded"] == 1
    assert result["failed"] == 1
    assert result["failures"] == [{
        "item_id": stuck_item["id"], "target_email": "stuck@example.invalid",
        "error": "原发件邮箱已失效（认证失败或已暂停），且没有绑定该目标邮箱的其他可用发件邮箱",
    }]
    assert repo.get_item_by_id(recoverable_item["id"])["send_status"] == "sent"
    assert repo.get_item_by_id(stuck_item["id"])["send_status"] == "failed"


def test_recheck_all_failed_items_with_no_candidates_returns_zero_totals(database):
    """When nothing in the run needs resending, the summary is all zeros
    instead of raising or attempting to send anything."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    repo = ForwardCheckRepository(database)
    run_id = repo.create_run([
        {"target_email": "ok@example.invalid", "sender_id": sender.id, "token": generate_check_token("ok")},
    ])
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="success")

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())
    result = service.recheck_all_failed_items(run_id, senders={sender.id: sender})
    assert result == {"total": 0, "succeeded": 0, "failed": 0, "failures": []}


def test_recheck_all_failed_items_raises_for_missing_run(database):
    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender())
    try:
        service.recheck_all_failed_items(999999, senders={})
        assert False, "expected ValueError"
    except ValueError as exc:
        assert "不存在" in str(exc)


# ---------------------------------------------------------------------------
# Alert auto-resolve and completion summary
# ---------------------------------------------------------------------------


def test_complete_run_resolves_alerts_and_sends_summary(database):
    """When a run finishes, all related open alerts are resolved and
    a single summary is sent to the notification channels."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": token},
    ])
    alerts = ForwardAlertRepository(database)
    alert_id = alerts.create(kind="forward_timeout", level="high", message="timeout", run_id=run_id)

    sent_texts: list[str] = []

    class _FakeNotifier(ForwardAlertNotifier):
        def __init__(self, repo):
            self.repository = repo
            self.channels = []

        def notify(self, alert_id, *, title="邮箱转发检查告警"):
            return False

        def notify_run_summary(self, summary_text):
            sent_texts.append(summary_text)
            return True

    service = ForwardTaskService(database, sender_factory=lambda _: _RecordingSender(fail=True))
    service.notifier = _FakeNotifier(alerts)
    service.run(run_id, templates={}, senders={sender.id: sender})

    assert alerts.get(alert_id)["status"] == "resolved"
    assert len(sent_texts) == 1
    assert "失败" in sent_texts[0]


def test_classify_notable_labels_tags_active_advertising():
    assert classify_notable_labels({"lifecycle": "投放中"}) == ["投放中"]
    assert classify_notable_labels({"lifecycle": "已上架"}) == []
    assert classify_notable_labels({"lifecycle": ""}) == []


def test_classify_notable_labels_extra_classifier():
    def _fake_high_traffic(item):
        return "高流水" if item.get("target_email") == "vip@example.com" else None

    labels = classify_notable_labels(
        {"target_email": "vip@example.com", "lifecycle": "投放中"},
        extra_classifiers=[_fake_high_traffic],
    )
    assert "投放中" in labels
    assert "高流水" in labels

    labels_normal = classify_notable_labels(
        {"target_email": "normal@example.com", "lifecycle": "已上架"},
        extra_classifiers=[_fake_high_traffic],
    )
    assert labels_normal == []


def test_build_run_summary_includes_stats():
    run = {"id": 42, "status": "completed", "error_summary": None}
    items = [
        {"send_status": "sent", "forward_status": "success", "target_email": "a@x.com"},
        {"send_status": "sent", "forward_status": "timeout", "target_email": "b@x.com"},
        {"send_status": "failed", "forward_status": "pending", "target_email": "c@x.com"},
    ]
    stats = summarize_results(items)
    summary = build_run_summary(run, items, stats)
    assert "任务 #42" in summary
    assert "已完成" in summary
    assert "成功率" in summary


def test_build_run_summary_lists_all_problem_emails():
    """All timeout/delayed/send-failed emails appear; success ones don't."""
    run = {"id": 10, "status": "completed"}
    items = [
        {"send_status": "sent", "forward_status": "success", "target_email": "ok@x.com"},
        {"send_status": "sent", "forward_status": "timeout", "target_email": "timeout@x.com"},
        {"send_status": "sent", "forward_status": "delayed", "target_email": "slow@x.com"},
        {"send_status": "failed", "forward_status": "pending", "target_email": "fail@x.com", "send_error": "SMTP拒绝"},
    ]
    stats = summarize_results(items)
    summary = build_run_summary(run, items, stats)
    assert "异常邮箱明细" in summary
    assert "timeout@x.com" in summary
    assert "slow@x.com" in summary
    assert "fail@x.com" in summary
    assert "ok@x.com" not in summary


def test_build_run_summary_marks_notable_among_problems():
    """Notable emails (投放中) get a 🔴 marker among the problem list."""
    run = {"id": 10, "status": "completed"}
    items = [
        {"send_status": "sent", "forward_status": "timeout", "target_email": "ad@x.com", "lifecycle": "投放中"},
        {"send_status": "sent", "forward_status": "timeout", "target_email": "idle@x.com", "lifecycle": "已上架"},
        {"send_status": "sent", "forward_status": "success", "target_email": "ad-ok@x.com", "lifecycle": "投放中"},
    ]
    stats = summarize_results(items)
    summary = build_run_summary(run, items, stats)
    assert "🔴 ad@x.com" in summary
    assert "投放中" in summary
    assert "· idle@x.com" in summary
    # ad-ok@x.com is success, should NOT appear in problem list
    assert "ad-ok@x.com" not in summary


def test_build_run_summary_no_problems_no_detail_section():
    """When all emails succeed, the detail section is omitted."""
    run = {"id": 1, "status": "completed"}
    items = [
        {"send_status": "sent", "forward_status": "success", "target_email": "a@x.com"},
    ]
    stats = summarize_results(items)
    summary = build_run_summary(run, items, stats)
    assert "异常邮箱明细" not in summary
    assert "a@x.com" not in summary


# ---------------------------------------------------------------------------
# B4: _extract_message_text enhancements
# ---------------------------------------------------------------------------

import email
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from android_dashboard.forward_service import _extract_message_text, _strip_html, _try_decode_payload


def _make_message(body, content_type="text/plain", charset="utf-8"):
    """Build a simple single-part email.message.Message for testing."""
    msg = MIMEText(body, content_type.split("/")[1], charset)
    return msg


def test_extract_message_text_strips_script_and_style():
    html = (
        "<html><head><style>.x { color: red; }</style></head>"
        "<body><script>alert('xss')</script>"
        "<p>Last time we had hotpot together was last summer</p>"
        "</body></html>"
    )
    msg = _make_message(html, "text/html")
    text = _extract_message_text(msg)
    assert "alert" not in text
    assert "color: red" not in text
    assert "Last time we had hotpot together was last summer" in text


def test_extract_message_text_strips_html_comments():
    html = "<p>Hello</p><!-- hidden comment --><p>World</p>"
    msg = _make_message(html, "text/html")
    text = _extract_message_text(msg)
    assert "hidden comment" not in text
    assert "Hello" in text
    assert "World" in text


def test_extract_message_text_decodes_html_entities():
    html = "<p>Tom &amp; Jerry &lt;friends&gt;</p>"
    msg = _make_message(html, "text/html")
    text = _extract_message_text(msg)
    assert "Tom & Jerry <friends>" in text


def test_extract_message_text_plain_passthrough():
    msg = _make_message("Last time we went hiking together was two winters ago")
    text = _extract_message_text(msg)
    assert "Last time we went hiking together was two winters ago" in text


def test_extract_message_text_multipart_extracts_both():
    outer = MIMEMultipart("alternative")
    outer.attach(MIMEText("plain version: last time we had hotpot", "plain"))
    outer.attach(MIMEText("<p>html version: last time we had hotpot</p>", "html"))
    text = _extract_message_text(outer)
    assert "plain version: last time we had hotpot" in text
    assert "html version: last time we had hotpot" in text


def test_extract_message_text_charset_fallback():
    """GB18030-encoded body with a declared charset should decode correctly."""
    body_bytes = "上次一起吃火锅已经是去年夏天的事了".encode("gb18030")
    msg = email.message.Message()
    msg["Content-Type"] = "text/plain; charset=gb18030"
    msg.set_payload(body_bytes)
    text = _extract_message_text(msg)
    assert "上次一起吃火锅" in text


def test_extract_message_text_wrong_charset_fallback():
    """Declared charset is wrong; fallback chain should recover the text."""
    body_bytes = "Last time we had hotpot together".encode("utf-8")
    msg = email.message.Message()
    msg["Content-Type"] = "text/plain; charset=iso-8859-999"
    msg.set_payload(body_bytes)
    text = _extract_message_text(msg)
    assert "Last time we had hotpot together" in text


def test_strip_html_handles_cdata():
    html = "<![CDATA[secret data]]><p>visible</p>"
    assert "secret data" not in _strip_html(html)
    assert "visible" in _strip_html(html)


def test_strip_html_normalizes_whitespace():
    html = "<p>word1</p>   <p>word2</p>     <p>word3</p>"
    text = _strip_html(html)
    assert "  " not in text


# ---------------------------------------------------------------------------
# B2: ImapMailbox.fetch_since batch_size
# ---------------------------------------------------------------------------

from unittest.mock import MagicMock, patch


def test_imap_fetch_since_respects_batch_size():
    """batch_size caps the number of messages fetched in a single call."""
    mailbox = __import__("android_dashboard.forward_service", fromlist=["ImapMailbox"]).ImapMailbox(
        host="imap.example.com", username="u", password="p",
    )
    mock_client = MagicMock()
    mock_client.login.return_value = ("OK", [])
    mock_client.select.return_value = ("OK", [])
    uids = b" ".join(str(i).encode() for i in range(1, 501))
    mock_client.uid.side_effect = lambda cmd, *args, **kw: (
        ("OK", [uids]) if cmd == "search" else
        ("OK", [(b"1 (RFC822 {5}", b"From: test@example.com\r\n\r\nBody"), b")"])
    )
    with patch("android_dashboard.forward_service.imaplib") as mock_imap:
        mock_imap.IMAP4_SSL.return_value = mock_client
        result = mailbox.fetch_since(uid=0, batch_size=3)
    assert len(result) <= 3


def test_imap_fetch_since_limit_overrides_batch():
    """Explicit limit should cap results even when batch_size is larger."""
    mailbox = __import__("android_dashboard.forward_service", fromlist=["ImapMailbox"]).ImapMailbox(
        host="imap.example.com", username="u", password="p",
    )
    mock_client = MagicMock()
    mock_client.login.return_value = ("OK", [])
    mock_client.select.return_value = ("OK", [])
    uids = b" ".join(str(i).encode() for i in range(1, 501))
    mock_client.uid.side_effect = lambda cmd, *args, **kw: (
        ("OK", [uids]) if cmd == "search" else
        ("OK", [(b"1 (RFC822 {5}", b"From: test@example.com\r\n\r\nBody"), b")"])
    )
    with patch("android_dashboard.forward_service.imaplib") as mock_imap:
        mock_imap.IMAP4_SSL.return_value = mock_client
        result = mailbox.fetch_since(uid=0, limit=2, batch_size=200)
    assert len(result) <= 2


# ---------------------------------------------------------------------------
# B1: _retry_unmatched_messages compensating scan
# ---------------------------------------------------------------------------


def test_retry_unmatched_recovers_late_arriving_item(database):
    """A message recorded as 'unmatched' is matched on retry once the
    corresponding check item transitions to 'waiting'."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": token},
    ])
    from android_dashboard.forward_repository import ForwardMessageRepository
    message_repo = ForwardMessageRepository(database)
    message_repo.record(
        run_id=None, item_id=None, message_uid="100",
        message_id="<late@example.com>", sender_email="to@example.invalid",
        subject="Fwd: daily", token=token,
        received_at=datetime.now(timezone.utc).isoformat(),
        body_excerpt=f"forwarded content with token {token}",
        match_status="unmatched",
    )
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting",
                     sent_at=datetime.now(timezone.utc).isoformat())
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: []
    matched = service.poll_once(run_id)
    assert matched >= 1
    updated_item = repo.get_item_by_id(item["id"])
    assert updated_item["forward_status"] in ("success", "delayed")
    updated_msg = message_repo.list(match_status="matched")
    assert any(m["message_uid"] == "100" for m in updated_msg)


def test_retry_unmatched_recovers_by_match_phrase(database):
    """Retry matches by match_phrase content in body_excerpt."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": "XXXXXX"},
    ])
    from android_dashboard.forward_repository import ForwardMessageRepository
    message_repo = ForwardMessageRepository(database)
    message_repo.record(
        run_id=None, item_id=None, message_uid="200",
        message_id="<phrase@example.com>", sender_email="to@example.invalid",
        subject="Fwd: catch up", token=None,
        received_at=datetime.now(timezone.utc).isoformat(),
        body_excerpt="Hey there, last time we had hotpot together was last summer, how are you?",
        match_status="unmatched",
    )
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting",
                     sent_at=datetime.now(timezone.utc).isoformat(),
                     match_phrase="last time we had hotpot together was last summer")
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: []
    matched = service.poll_once(run_id)
    assert matched >= 1
    updated_item = repo.get_item_by_id(item["id"])
    assert updated_item["forward_status"] in ("success", "delayed")


# ---------------------------------------------------------------------------
# B6: UID anomaly classification
# ---------------------------------------------------------------------------


def test_poll_once_records_manual_review_for_missing_uid(database):
    """Messages with no UID are recorded with match_status='manual_review'."""
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {"uid": None, "message_id": "<no-uid@example.com>", "subject": "no UID", "body": "body", "headers": {}},
    ]
    service.poll_once()
    from android_dashboard.forward_repository import ForwardMessageRepository
    msgs = ForwardMessageRepository(database).list(match_status="manual_review")
    assert len(msgs) == 1
    assert msgs[0]["subject"] == "no UID"


def test_poll_once_skips_duplicate_uid(database):
    """A message whose UID was already processed is silently skipped."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run([
        {"target_email": "to@example.invalid", "sender_id": sender.id, "token": token},
    ])
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting",
                     sent_at=datetime.now(timezone.utc).isoformat())
    from android_dashboard.forward_repository import ForwardMessageRepository
    message_repo = ForwardMessageRepository(database)
    message_repo.record(
        run_id=run_id, item_id=item["id"], message_uid="50",
        message_id="<first@example.com>", sender_email="test@example.com",
        subject="first", token=token,
        received_at=datetime.now(timezone.utc).isoformat(),
        match_status="matched",
    )
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {"uid": 50, "message_id": "<dup@example.com>", "subject": "duplicate", "body": "body " + token, "headers": {"X-Forward-Check-Token": token}},
    ]
    matched = service.poll_once(run_id)
    assert matched == 0


def test_exists_by_uid(database):
    from android_dashboard.forward_repository import ForwardMessageRepository
    message_repo = ForwardMessageRepository(database)
    assert not message_repo.exists_by_uid("999")
    message_repo.record(
        run_id=None, item_id=None, message_uid="999",
        message_id=None, sender_email=None, subject=None, token=None,
        received_at=datetime.now(timezone.utc).isoformat(),
    )
    assert message_repo.exists_by_uid("999")


# ---------------------------------------------------------------------------
# poll_until_done: a transient mailbox fetch error must not override a run
# that has already been fully resolved, and must be retried a few times
# before giving up on a run that still has targets waiting for a reply.
# ---------------------------------------------------------------------------


def test_poll_until_done_transient_error_completes_already_resolved_run(database):
    """A mailbox fetch error (e.g. a reset TCP connection) on a run whose
    single target already forwarded successfully must not flip the run to
    'failed' with an unrelated error summary — it should just finish as
    'completed', matching the already-successful item stats."""
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run(
        [{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}]
    )
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="success",
                     sent_at=datetime.now(timezone.utc).isoformat(),
                     received_at=datetime.now(timezone.utc).isoformat())
    repo.update_run(run_id, status="waiting", sent_count=1, success_count=1)

    def _boom(uid=0):
        raise OSError("[Errno 54] Connection reset by peer")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = _boom
    service.poll_until_done(run_id, fast_seconds=60, total_seconds=60)

    run = repo.get_run(run_id)
    assert run["status"] == "completed"
    assert run["error_summary"] != "公共邮箱拉取失败：[Errno 54] Connection reset by peer"


def test_poll_until_done_retries_transient_error_before_failing_pending_run(database, monkeypatch):
    """A run with a target still waiting for its forwarded reply should
    survive a couple of transient mailbox errors, and only be marked
    'failed' once the error persists."""
    from android_dashboard import forward_service as forward_service_module

    monkeypatch.setattr(forward_service_module.time, "sleep", lambda _seconds: None)
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run(
        [{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}]
    )
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting",
                     sent_at=datetime.now(timezone.utc).isoformat())
    repo.update_run(run_id, status="waiting", sent_count=1)

    calls = {"count": 0}

    def _boom(uid=0):
        calls["count"] += 1
        raise OSError("[Errno 54] Connection reset by peer")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = _boom
    service.poll_until_done(run_id, fast_seconds=60, total_seconds=60)

    run = repo.get_run(run_id)
    assert run["status"] == "failed"
    assert "公共邮箱拉取失败" in run["error_summary"]
    # Retried at least once instead of giving up on the very first error.
    assert calls["count"] >= 2


# ---------------------------------------------------------------------------
# Heartbeat / natural traffic matching in poll_once
# ---------------------------------------------------------------------------


def test_poll_once_matches_heartbeat_token(database):
    """Heartbeat mail is matched to its monitor, not recorded as unmatched."""
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        ForwardMonitorEventRepository,
        generate_heartbeat_token,
    )
    from android_dashboard.forward_repository import ForwardMessageRepository

    secret = "test-secret"
    token = generate_heartbeat_token("dev@gmail.com", secret)
    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="dev@gmail.com",
        heartbeat_token=token,
        relay_email="relay@corp.com",
    )
    mon_repo.update(mid, setup_status="awaiting_heartbeat")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {
            "uid": 50,
            "message_id": "<hb-1>",
            "sender": "dev@gmail.com",
            "subject": "Daily Update 09-11 #x3kf",
            "body": f"项目进度更新\n\n参考编号：{token}\n整理时间：2026-09-11T08:00",
            "headers": {},
        },
    ]
    service._heartbeat_secret = secret
    matched = service.poll_once()

    # Monitor should be updated
    monitor = mon_repo.get(mid)
    assert monitor["last_heartbeat_at"] is not None
    assert monitor["setup_status"] == "active"  # auto-promoted from awaiting

    # Event should be recorded
    events = ForwardMonitorEventRepository(database).list_by_monitor(mid)
    assert len(events) == 1
    assert events[0]["event_type"] == "heartbeat"

    # Should NOT appear as unmatched in forward_check_messages
    unmatched = ForwardMessageRepository(database).list(match_status="unmatched")
    assert len(unmatched) == 0


def test_poll_once_matches_self_heartbeat_by_sender_without_token(database):
    """Free-form heartbeat mail (no token, no fixed phrase) still matches.

    The Apps Script heartbeat sends directly as the monitored account, so
    matching relies purely on the message's own ``From`` address — the
    body can be arbitrary small talk instead of a structured template.
    """
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        ForwardMonitorEventRepository,
    )
    from android_dashboard.forward_repository import ForwardMessageRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(target_email="dev2@gmail.com", heartbeat_token="HB-aaaaaaaaaa")
    mon_repo.update(mid, setup_status="awaiting_heartbeat")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {
            "uid": 71,
            "message_id": "<chat-1>",
            "sender": "dev2@gmail.com",
            "subject": "在吗",
            "body": "最近怎么样呀，好久没聊了，抽空聊聊呗。",
            "headers": {},
        },
    ]
    service.poll_once()

    monitor = mon_repo.get(mid)
    assert monitor["last_heartbeat_at"] is not None
    assert monitor["setup_status"] == "active"

    events = ForwardMonitorEventRepository(database).list_by_monitor(mid)
    assert len(events) == 1
    assert events[0]["event_type"] == "heartbeat"

    unmatched = ForwardMessageRepository(database).list(match_status="unmatched")
    assert len(unmatched) == 0


def test_poll_once_legacy_token_fallback_when_sender_is_unrelated(database):
    """Older deployed scripts embedding an HB- token still match via fallback.

    Even when the mail arrives from an address other than target_email
    (e.g. relayed through some other path), the legacy token regex should
    still pick it up so already-deployed scripts keep working.
    """
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        ForwardMonitorEventRepository,
        generate_heartbeat_token,
    )

    secret = "test-secret"
    token = generate_heartbeat_token("dev3@gmail.com", secret)
    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(target_email="dev3@gmail.com", heartbeat_token=token)
    mon_repo.update(mid, setup_status="awaiting_heartbeat")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {
            "uid": 72,
            "message_id": "<hb-legacy>",
            "sender": "someone-else@example.invalid",
            "subject": "Daily Update 09-11 #x3kf",
            "body": f"项目进度更新\n\n参考编号：{token}\n整理时间：2026-09-11T08:00",
            "headers": {},
        },
    ]
    service._heartbeat_secret = secret
    service.poll_once()

    monitor = mon_repo.get(mid)
    assert monitor["last_heartbeat_at"] is not None
    assert monitor["setup_status"] == "active"

    events = ForwardMonitorEventRepository(database).list_by_monitor(mid)
    assert len(events) == 1
    assert events[0]["event_type"] == "heartbeat"


def test_poll_once_heartbeat_does_not_steal_run_token(database):
    """Active check tokens take priority over heartbeat matching."""
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        generate_heartbeat_token,
    )
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run(
        [{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}]
    )
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting",
                     sent_at=datetime.now(timezone.utc).isoformat())

    # Also create a monitor (should not interfere)
    mon_repo = ForwardMonitorRepository(database)
    hb_token = generate_heartbeat_token("to@example.invalid", "secret")
    mon_repo.create(target_email="to@example.invalid", heartbeat_token=hb_token)

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {"uid": 20, "message_id": "<fwd>", "subject": "转发",
         "body": f"内容 {token}", "headers": {"X-Forward-Check-Token": token}},
    ]
    service._heartbeat_secret = "secret"
    assert service.poll_once(run_id) == 1
    # Run item should be matched, not the monitor
    assert repo.get_item_by_id(item["id"])["forward_status"] == "success"


def test_poll_once_natural_traffic_attribution(database):
    """Messages from a known relay address update the monitor's natural signal."""
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        ForwardMonitorEventRepository,
    )

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="dev@gmail.com",
        relay_email="relay-dev@corp.com",
        heartbeat_token="HB-1234567890",
    )
    mon_repo.update(mid, setup_status="active")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {
            "uid": 60,
            "message_id": "<natural-1>",
            "sender": "relay-dev@corp.com",
            "subject": "Google 验证码",
            "body": "您的验证码是 123456",
            "headers": {"From": "relay-dev@corp.com"},
        },
    ]
    service._heartbeat_secret = "secret"
    service.poll_once()

    monitor = mon_repo.get(mid)
    assert monitor["last_natural_at"] is not None

    events = ForwardMonitorEventRepository(database).list_by_monitor(mid)
    assert len(events) == 1
    assert events[0]["event_type"] == "natural"


# ---------------------------------------------------------------------------
# Monitor health check
# ---------------------------------------------------------------------------


def test_check_monitor_health_detects_heartbeat_missing(database):
    """Active monitor with overdue heartbeat transitions to heartbeat_missing."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="dev@gmail.com",
        heartbeat_token="HB-1111111111",
        expected_interval_hours=48,
        grace_factor=1.5,
    )
    # Set to active with a heartbeat from 4 days ago (> 72h threshold)
    four_days_ago = (datetime.now(timezone.utc) - timedelta(days=4)).isoformat()
    mon_repo.update(mid, setup_status="active", health_status="healthy",
                    last_heartbeat_at=four_days_ago, last_signal_at=four_days_ago,
                    last_natural_at=datetime.now(timezone.utc).isoformat())

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result["heartbeat_missing"] >= 1

    monitor = mon_repo.get(mid)
    assert monitor["health_status"] == "heartbeat_missing"


def test_check_monitor_health_detects_silent(database):
    """Active monitor with all signals overdue transitions to silent."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="gone@gmail.com",
        heartbeat_token="HB-2222222222",
        expected_interval_hours=48,
        grace_factor=1.5,
        natural_silence_hours=120,
    )
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    mon_repo.update(mid, setup_status="active", health_status="healthy",
                    last_heartbeat_at=old, last_natural_at=old, last_signal_at=old)

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result["silent"] >= 1

    monitor = mon_repo.get(mid)
    assert monitor["health_status"] == "silent"


def test_check_monitor_health_ignores_non_active(database):
    """Monitors not in 'active' status are not checked."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="pending@gmail.com",
        heartbeat_token="HB-3333333333",
    )
    # stays as pending_setup, no heartbeat ever
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result.get("heartbeat_missing", 0) == 0
    assert result.get("silent", 0) == 0


def test_check_monitor_health_recovery(database):
    """Monitor that was heartbeat_missing recovers when heartbeat arrives."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="recover@gmail.com",
        heartbeat_token="HB-4444444444",
        expected_interval_hours=48,
        grace_factor=1.5,
    )
    recent = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    mon_repo.update(mid, setup_status="active", health_status="heartbeat_missing",
                    last_heartbeat_at=recent, last_signal_at=recent)

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result.get("recovered", 0) >= 1

    monitor = mon_repo.get(mid)
    assert monitor["health_status"] == "healthy"


# ---------------------------------------------------------------------------
# Task 5: heartbeat secret on service
# ---------------------------------------------------------------------------


def test_heartbeat_secret_on_service(database):
    """Service should accept a heartbeat secret."""
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service._heartbeat_secret = "my-secret"
    assert service._heartbeat_secret == "my-secret"
