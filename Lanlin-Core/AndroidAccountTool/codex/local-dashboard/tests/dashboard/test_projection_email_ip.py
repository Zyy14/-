from __future__ import annotations

import pytest

from android_dashboard.index import SnapshotIndex
from android_dashboard.projection import build_projection

from .factories import (
    new_shape_payload,
    old_shape_payload,
    project_ip_fixture,
)


def test_old_available_without_two_day_evidence_is_historical():
    result = build_projection(old_shape_payload(gmail_status="可用", checks=[]))

    assert result["emails"][0]["state"] == "历史可用"


def test_new_two_day_results_make_email_formally_available():
    result = build_projection(new_shape_payload(day1="通过", day2="通过"))

    assert result["emails"][0]["state"] == "可用"


def test_direct_email_relation_wins_over_duplicate_display_text():
    payload = new_shape_payload(day1="通过", day2="通过")
    payload["tables"][0]["records"].append(
        {
            "record_id": "gmail-2",
            "fields": {"邮箱": "a@example.invalid", "是否可用": "可用"},
        }
    )

    result = build_projection(payload)

    states = {item["id"]: item["state"] for item in result["emails"]}
    assert states == {"gmail-1": "可用", "gmail-2": "历史可用"}


def test_snapshot_index_resolves_option_ids_and_preserves_relation_ids():
    payload = new_shape_payload(day1="day-pass", day2="通过")
    payload["tables"][1]["fields"] = [
        {
            "field_id": "day-one",
            "field_name": "第一天结果",
            "property": {
                "options": [{"id": "day-pass", "name": "通过"}]
            },
        }
    ]
    index = SnapshotIndex(payload)
    record = index.records("邮箱检查表")[0]

    assert index.display(
        "邮箱检查表", "第一天结果", index.field("邮箱检查表", record, "第一天结果")
    ) == "通过"
    assert index.linked_ids(index.field("邮箱检查表", record, "关联 Gmail")) == (
        "gmail-1",
    )


def test_linked_ids_supports_record_ids_list_rendition():
    """Some Feishu link fields render as a lookup/text value carrying the
    linked record ids under "record_ids" (a list) instead of a single
    "record_id"; linked_ids() must resolve both shapes."""
    from android_dashboard.index import linked_ids

    value = [
        {
            "record_ids": ["rec-a", "rec-b"],
            "table_id": "tbl123",
            "text": "GG-T1",
            "type": "text",
        }
    ]
    assert linked_ids(value) == ("rec-a", "rec-b")


@pytest.mark.parametrize(
    ("attempts", "bound", "expected"),
    [
        (["检查中"], False, "检查中（第1个）"),
        (["不可用"], False, "可分配第2个邮箱"),
        (["可用"], False, "已占用待绑定"),
        (["不可用", "不可用"], False, "不可用"),
        (["不可用", "检查中"], False, "检查中（第2个）"),
        (["不可用", "不可用", "不可用"], False, "超限异常"),
        ([], True, "已绑定账号"),
    ],
)
def test_ip_state_machine(attempts, bound, expected):
    assert project_ip_fixture(attempts=attempts, bound=bound).state == expected


def test_two_historical_ip_attempts_without_dates_require_confirmation():
    payload = old_shape_payload(
        gmail_status="",
        checks=[
            {"ip": "192.0.2.1", "整体状态": "不可用"},
            {"ip": "192.0.2.1", "整体状态": "不可用"},
        ],
    )
    payload["tables"][2]["records"] = [
        {
            "record_id": "ip-1",
            "fields": {"ip": "192.0.2.1", "是否可用": "可用"},
        }
    ]

    result = build_projection(payload)

    assert result["ips"][0]["state"] == "待确认"
    assert "ambiguous_ip_attempt_order" in {
        issue["code"] for issue in result["quality"]
    }


def test_historical_second_day_pass_still_blocks_ip_reuse():
    payload = old_shape_payload(
        gmail_status="可用",
        checks=[
            {
                "ip": "192.0.2.1",
                "第一天进度": "第二天通过",
                "开始时间": 1788192000000,
            }
        ],
    )
    payload["tables"][2]["records"] = [
        {
            "record_id": "ip-1",
            "fields": {"ip": "192.0.2.1", "是否可用": "可用"},
        }
    ]

    result = build_projection(payload)

    assert result["emails"][0]["state"] == "历史可用"
    assert result["ips"][0]["state"] == "已占用待绑定"
