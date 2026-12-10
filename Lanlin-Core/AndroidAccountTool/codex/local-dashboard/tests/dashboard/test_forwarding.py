from datetime import datetime, timedelta, timezone

import pytest

from android_dashboard.forwarding import (
    AccountProgress,
    HIGH_RETENTION_SCHEDULE_NAME,
    MailTemplate,
    MatchPhraseTemplate,
    Scenario,
    ScenarioStage,
    SenderMailbox,
    SenderPoolError,
    allocate_sender,
    assign_placement_modules,
    classify_forward_result,
    default_templates,
    generate_check_token,
    generate_match_phrase,
    high_retention_account_ids,
    next_poll_interval,
    parse_llm_output,
    pick_least_loaded_sender,
    can_recheck_item,
    render_template,
    summarize_results,
    validate_sender_pool,
)
UTC = timezone.utc


def test_default_templates_are_meaningful_and_have_unique_categories():
    templates = default_templates()

    assert {item.category for item in templates} == {"daily_notice"}
    assert len(templates) == 1
    assert all(item.subject_template and item.body_template for item in templates)
    assert all("{{check_token}}" in item.body_template for item in templates)
    assert templates[0].subject_template == "日常安排｜请查阅"
    assert all("{{check_token}}" not in item.subject_template for item in templates)
    assert all("确认邮箱" not in item.body_template for item in templates)
    assert all("无需回复" not in item.body_template for item in templates)
    assert all("FC-pending" not in item.body_template for item in templates)
    assert all("Google Play" not in item.subject_template for item in templates)


def test_token_is_unique_and_safe_for_subject_and_body():
    now = datetime(2026, 9, 9, 12, 30, tzinfo=UTC)

    first = generate_check_token("run/1", now=now)
    second = generate_check_token("run/1", now=now)

    assert first != second
    assert len(first) == 6
    assert first.isalnum() and first.isupper()


def test_render_template_adds_token_to_text_and_matching_headers():
    template = MailTemplate(
        name="邀请",
        category="invitation",
        subject_template="邀请通知｜编号 {{check_token}}",
        body_template="您好，活动安排已更新。参考编号：{{check_token}}，任务：{{task_id}}。",
    )
    sent_at = datetime(2026, 9, 9, 12, 30, tzinfo=UTC)

    rendered = render_template(template, token="FC-run-1-ABC", task_id=17, sent_at=sent_at)

    assert rendered.subject == "邀请通知｜编号 FC-run-1-ABC"
    assert "FC-run-1-ABC" in rendered.body
    assert rendered.headers["X-Forward-Check-Token"] == "FC-run-1-ABC"
    assert rendered.headers["X-Forward-Check-Task"] == "17"


def test_render_template_rejects_unknown_variables():
    template = MailTemplate("x", "x", "通知 {{unknown}}", "内容")

    with pytest.raises(ValueError, match="unknown"):
        render_template(template, token="FC-1")


def test_sender_pool_enforces_three_fixed_targets_and_allocates_least_recently_used():
    now = datetime(2026, 9, 9, 12, 30, tzinfo=UTC)
    old = SenderMailbox(
        "old@outlook.example",
        "pw",
        ("a@gmail.com", "b@gmail.com"),
        last_sent_at=now - timedelta(minutes=5),
    )
    new = SenderMailbox("new@outlook.example", "pw", ("a@gmail.com",))

    pool = validate_sender_pool([old, new])

    assert allocate_sender(pool, "a@gmail.com", now=now) is new
    with pytest.raises(SenderPoolError):
        allocate_sender(pool, "other@gmail.com", now=now)


def test_sender_pool_rejects_more_than_three_targets_and_invalid_email():
    sender = SenderMailbox(
        "sender@outlook.example",
        "pw",
        ("a@gmail.com", "b@gmail.com", "c@gmail.com", "d@gmail.com"),
    )
    with pytest.raises(ValueError, match="3"):
        validate_sender_pool([sender])
    with pytest.raises(ValueError, match="格式无效"):
        validate_sender_pool([SenderMailbox("bad", "pw", ("a@gmail.com",))])


def test_sender_failure_and_rate_limits_make_sender_unavailable():
    now = datetime(2026, 9, 9, 12, 30, tzinfo=UTC)
    sender = SenderMailbox(
        "sender@outlook.example",
        "pw",
        ("a@gmail.com",),
        per_minute_limit=1,
    )
    sender.record_sent(at=now)
    assert not sender.can_send("a@gmail.com", now=now)
    sender.record_failure(authentication=True)
    assert sender.status == "auth_failed"
    assert not sender.can_send("a@gmail.com", now=now + timedelta(minutes=2))


def test_result_windows_and_poll_schedule():
    sent = datetime(2026, 9, 9, 12, 0, tzinfo=UTC)
    assert classify_forward_result(sent, sent + timedelta(minutes=4)) == "success"
    assert classify_forward_result(sent, sent + timedelta(minutes=10)) == "delayed"
    assert classify_forward_result(sent, None, now=sent + timedelta(minutes=36)) == "timeout"
    assert next_poll_interval(0) == 30
    assert next_poll_interval(299) == 30
    assert next_poll_interval(300) == 300
    assert next_poll_interval(2099) == 300
    assert next_poll_interval(2100) is None


@pytest.mark.parametrize(
    "item, expected",
    [
        ({"forward_status": "success"}, False),
        ({"forward_status": "delayed"}, False),
        ({"forward_status": "timeout"}, True),
        ({"forward_status": "failed"}, True),
        ({"forward_status": "waiting"}, True),
        ({"forward_status": "pending"}, True),
        ({"forward_status": "manual_review"}, True),
        ({"send_status": "failed", "forward_status": "pending"}, True),
    ],
)
def test_can_recheck_item_allows_everything_except_success_and_delayed(item, expected):
    assert can_recheck_item(item) is expected


def test_summarize_results_exposes_task_counters():
    summary = summarize_results(
        [
            {"send_status": "sent", "forward_status": "success"},
            {"send_status": "sent", "forward_status": "delayed"},
            {"send_status": "sent", "forward_status": "timeout"},
            {"send_status": "failed", "forward_status": "pending"},
        ]
    )

    assert summary["target_count"] == 4
    assert summary["sent_count"] == 3
    assert summary["received_count"] == 2
    assert summary["success_count"] == 1
    assert summary["delayed_count"] == 1
    assert summary["timeout_count"] == 1
    assert summary["send_failed_count"] == 1
    assert summary["success_rate"] == 0.25


def test_summarize_results_merges_duplicate_target_emails_into_their_best_outcome():
    """The same developer email can be tested through several app
    packages within one batch; the summary should count it once, using
    whichever attempt got the best result, instead of once per package."""
    summary = summarize_results(
        [
            {"target_email": "same@example.invalid", "send_status": "failed", "forward_status": "pending"},
            {"target_email": "same@example.invalid", "send_status": "sent", "forward_status": "delayed"},
            {"target_email": "other@example.invalid", "send_status": "sent", "forward_status": "timeout"},
        ]
    )

    assert summary["target_count"] == 2
    assert summary["sent_count"] == 2
    assert summary["send_failed_count"] == 0
    assert summary["success_count"] == 0
    assert summary["delayed_count"] == 1
    assert summary["timeout_count"] == 1
    assert summary["success_rate"] == 0.0


def test_summarize_results_merge_is_case_insensitive_on_target_email():
    summary = summarize_results(
        [
            {"target_email": "Case@Example.Invalid", "send_status": "sent", "forward_status": "success"},
            {"target_email": "case@example.invalid", "send_status": "failed", "forward_status": "pending"},
        ]
    )

    assert summary["target_count"] == 1
    assert summary["sent_count"] == 1
    assert summary["send_failed_count"] == 0
    assert summary["success_count"] == 1


def test_summarize_results_merge_prefers_best_forward_outcome_regardless_of_order():
    """Even if the successful attempt was sent before the failed-forward
    one, the email should still be reported by its best result."""
    summary = summarize_results(
        [
            {"target_email": "flaky@example.invalid", "send_status": "sent", "forward_status": "success"},
            {"target_email": "flaky@example.invalid", "send_status": "sent", "forward_status": "timeout"},
        ]
    )

    assert summary["target_count"] == 1
    assert summary["success_count"] == 1
    assert summary["timeout_count"] == 0


def test_summarize_results_does_not_merge_items_without_target_email():
    """Callers that pass generic dicts without a target_email (or with an
    empty one) shouldn't have unrelated items silently collapsed together."""
    summary = summarize_results(
        [
            {"send_status": "sent", "forward_status": "success"},
            {"target_email": "", "send_status": "failed", "forward_status": "pending"},
        ]
    )

    assert summary["target_count"] == 2


def test_pick_least_loaded_sender_prefers_the_emptiest_sender():
    """Regression guard for the old 'fill sender 1 first' behavior: with
    an already-uneven pool, the emptiest sender should win even if it
    isn't first in the dict."""
    sender_id = pick_least_loaded_sender(
        capacities={1: 2, 2: 0, 3: 1},
        max_targets={1: 3, 2: 3, 3: 3},
    )

    assert sender_id == 2


def test_pick_least_loaded_sender_cycles_evenly_across_equal_senders():
    """Repeatedly assigning new, unbound targets should spread across the
    whole pool round-robin style instead of filling sender 1 to its cap
    before ever touching sender 2 or 3."""
    capacities = {1: 0, 2: 0, 3: 0}
    max_targets = {1: 3, 2: 3, 3: 3}
    picks = []
    for _ in range(9):
        sender_id = pick_least_loaded_sender(capacities, max_targets)
        picks.append(sender_id)
        capacities[sender_id] += 1

    assert picks == [1, 2, 3, 1, 2, 3, 1, 2, 3]
    assert capacities == {1: 3, 2: 3, 3: 3}


def test_pick_least_loaded_sender_balances_by_fraction_full_not_raw_count():
    """A sender with a bigger max_targets shouldn't be treated as 'more
    loaded' just because its raw count is higher; fairness is based on
    how full each sender is relative to its own limit."""
    sender_id = pick_least_loaded_sender(
        capacities={1: 2, 2: 4},
        max_targets={1: 3, 2: 10},
    )

    # sender 1 is 2/3 full (~67%), sender 2 is 4/10 full (40%) — sender 2
    # has more relative room even though its raw count is higher.
    assert sender_id == 2


def test_pick_least_loaded_sender_returns_none_when_pool_is_full():
    assert pick_least_loaded_sender(capacities={1: 3, 2: 3}, max_targets={1: 3, 2: 3}) is None


def test_generate_match_phrase_fills_template_variables():
    templates = [
        MatchPhraseTemplate(
            id=1,
            category="交友",
            phrase_template="Last time we {activity} together was {time_expr}",
            variables={
                "activity": ["had hotpot", "went hiking"],
                "time_expr": ["last summer", "two winters ago"],
            },
            enabled=True,
        ),
    ]
    phrase = generate_match_phrase("交友", templates, existing_phrases=set())
    assert "Last time we" in phrase
    assert "together was" in phrase
    assert "{activity}" not in phrase
    assert "{time_expr}" not in phrase


def test_generate_match_phrase_avoids_duplicates():
    templates = [
        MatchPhraseTemplate(
            id=1,
            category="交友",
            phrase_template="Fixed sentence {x}",
            variables={"x": ["alpha", "beta"]},
            enabled=True,
        ),
    ]
    existing = {"Fixed sentence alpha"}
    phrase = generate_match_phrase("交友", templates, existing_phrases=existing)
    assert phrase == "Fixed sentence beta"


def test_parse_llm_output_extracts_subject_and_body():
    raw = "Subject: Long time no see\nBody: Hey there, last time we had hotpot together was last summer, how have you been?"
    result = parse_llm_output(raw, match_phrase="last time we had hotpot together was last summer")
    assert result.subject == "Long time no see"
    assert "last time we had hotpot together was last summer" in result.body


def test_parse_llm_output_appends_phrase_if_missing():
    raw = "Subject: Hello\nBody: The weather has been nice lately."
    result = parse_llm_output(raw, match_phrase="last time we went hiking together was two winters ago")
    assert "last time we went hiking together was two winters ago" in result.body


def test_parse_llm_output_handles_bad_format():
    raw = "Just a plain email, last time we had hotpot together was last summer and it was great"
    result = parse_llm_output(raw, match_phrase="last time we had hotpot together was last summer")
    assert result.subject  # 有一个兜底主题
    assert "last time we had hotpot together was last summer" in result.body


def _placement_target(account_id: str, google_account: str, lifecycle: str = "投放阶段") -> dict:
    return {
        "account_id": account_id,
        "google_account": google_account,
        "lifecycle": lifecycle,
        "target_email": f"{account_id}@example.invalid",
    }


def test_assign_placement_modules_splits_evenly_and_skips_excluded_accounts():
    targets = [
        _placement_target("prep", "GG-PREP", "准备状态"),
        _placement_target("keep", "GG-Z"),
        *[_placement_target(f"acct-{name}", f"GG-{name}") for name in "ABCDEFGHI"],
    ]

    assign_placement_modules(targets, exclude_ids={"keep"})

    by_account = {item["google_account"]: item["placement_module"] for item in targets}
    assert by_account["GG-PREP"] is None
    assert by_account["GG-Z"] is None
    assert [by_account[f"GG-{name}"] for name in "ABCDEFGHI"] == [1, 1, 1, 2, 2, 3, 3, 4, 4]


def test_high_retention_account_ids_reads_named_schedule_scope():
    schedules = [
        {"name": "其他任务", "scope": {"account_ids": ["other"]}},
        {
            "name": HIGH_RETENTION_SCHEDULE_NAME,
            "scope": {"account_ids": ["keep-1", "keep-2"]},
        },
    ]

    assert high_retention_account_ids(schedules) == {"keep-1", "keep-2"}
    assert high_retention_account_ids([]) == set()
