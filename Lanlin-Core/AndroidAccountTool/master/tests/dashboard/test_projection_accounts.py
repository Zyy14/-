from __future__ import annotations

from copy import deepcopy

import pytest

from android_dashboard.projection import build_projection
from android_dashboard.query import filter_accounts

from .factories import (
    ACCOUNT_IDS,
    account_payload,
    project_card_fixture,
    project_phone_fixture,
    remove_white_package_and_protocol,
    set_field,
    set_material_domain,
    set_pool_month,
    set_target_month,
)


@pytest.fixture
def complete_account_payload():
    return account_payload()


def test_registration_ready_requires_exactly_five_items(complete_account_payload):
    account = build_projection(complete_account_payload)["accounts"][0]

    assert account["registration_ready"] is True
    assert account["blockers"] == []
    assert set(account["preparation"]) == {
        "material",
        "email",
        "ip",
        "card",
        "host",
    }


@pytest.mark.parametrize(
    ("table", "record_id", "field", "expected"),
    [
        ("新安卓料子池", ACCOUNT_IDS["material"], "是否有效", "料子未准备"),
        ("邮箱进度表", ACCOUNT_IDS["email_progress"], "养号状态", "邮箱/养号未完成"),
        ("住宅IP管理池", ACCOUNT_IDS["ip"], "是否可用", "IP未准备"),
        ("信用卡", ACCOUNT_IDS["card"], "信用卡状态", "信用卡未准备"),
        ("新安卓料子池", ACCOUNT_IDS["material"], "域名", "Host未购买"),
    ],
)
def test_each_registration_prerequisite_is_required(
    complete_account_payload, table, record_id, field, expected
):
    set_field(complete_account_payload, table, record_id, field, "")

    account = build_projection(complete_account_payload)["accounts"][0]

    assert account["registration_ready"] is False
    assert expected in account["blockers"]


def test_white_package_and_protocol_do_not_block_registration(
    complete_account_payload,
):
    remove_white_package_and_protocol(complete_account_payload)

    account = build_projection(complete_account_payload)["accounts"][0]

    assert account["registration_ready"] is True


def test_domain_is_host_purchase_requirement(complete_account_payload):
    set_material_domain(complete_account_payload, "")

    account = build_projection(complete_account_payload)["accounts"][0]

    assert account["registration_ready"] is False
    assert "Host未购买" in account["blockers"]


def test_month_comes_only_from_developer_pool(complete_account_payload):
    set_pool_month(complete_account_payload, "2026-08")
    set_target_month(complete_account_payload, "2026-09")

    assert build_projection(complete_account_payload)["accounts"][0][
        "month"
    ] == "2026-08"


def test_white_submission_requires_registration_package_and_protocol(
    complete_account_payload,
):
    account = build_projection(complete_account_payload)["accounts"][0]
    assert account["white_submission_ready"] is True

    missing_protocol = deepcopy(complete_account_payload)
    set_field(
        missing_protocol,
        "白包开发进度",
        ACCOUNT_IDS["white"],
        "儿童协议",
        "",
    )
    account = build_projection(missing_protocol)["accounts"][0]
    assert account["white_submission_ready"] is False
    assert "儿童协议" in account["protocol_missing"]


def test_legacy_lifecycle_is_displayed_as_preparation_candidate(
    complete_account_payload,
):
    set_field(
        complete_account_payload,
        "谷歌开发者账号池子",
        ACCOUNT_IDS["pool"],
        "账号状态",
        "养号阶段-【Gmail】",
    )

    account = build_projection(complete_account_payload)["accounts"][0]

    assert account["lifecycle"] == "准备状态"
    assert account["raw_lifecycle"] == "养号阶段-【Gmail】"


def test_unique_legacy_account_names_are_fallback_matches(
    complete_account_payload,
):
    for table, record_id, field in (
        ("安卓账号囤积进度表", ACCOUNT_IDS["progress"], "账号关联"),
        ("新安卓料子池", ACCOUNT_IDS["material"], "映射谷歌账号"),
        ("Gmail池子", ACCOUNT_IDS["gmail"], "关联Google账号"),
        ("邮箱进度表", ACCOUNT_IDS["email_progress"], "映射谷歌账号"),
        ("住宅IP管理池", ACCOUNT_IDS["ip"], "绑定的谷歌账号"),
        ("信用卡", ACCOUNT_IDS["card"], "绑定的谷歌账号"),
        ("注册进度", ACCOUNT_IDS["registration"], "关联"),
        ("白包开发进度", ACCOUNT_IDS["white"], "关联账号"),
    ):
        set_field(
            complete_account_payload,
            table,
            record_id,
            field,
            "示例账号-A01",
        )

    result = build_projection(complete_account_payload)

    assert result["accounts"][0]["registration_ready"] is True
    assert "fallback_account_match" in {
        issue["code"] for issue in result["quality"]
    }


def test_blocked_filter_uses_structured_blockers():
    account = {
        "account": "示例账号-A01",
        "month": "2026-08",
        "lifecycle": "准备状态",
        "current": "准备状态",
        "blockers": ["Host未购买"],
        "blocked": "",
    }

    result = filter_accounts([account], blocked="yes")

    assert result["total"] == 1


@pytest.mark.parametrize(
    ("bound", "account_state", "expected"),
    [
        (False, "", "待使用"),
        (True, "待处理", "已预占"),
        (True, "准备状态", "已使用"),
        (True, "封号", "已使用"),
    ],
)
def test_credit_card_state(bound, account_state, expected):
    assert project_card_fixture(bound, account_state).state == expected


def test_phone_card_stays_bound_until_manual_release():
    assert project_phone_fixture(account_state="封号", linked=True).state == "已绑定"
