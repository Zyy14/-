from __future__ import annotations

from typing import Any

from android_account.operations.registration import build_registration_plan


def tables() -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
    source = {
        "name": "谷歌开发者账号池子",
        "fields": [
            {
                "field_name": "谷歌账号系列",
                "is_primary": True,
            },
            {
                "field_name": "账号状态",
                "property": {"options": [{"name": "待处理", "id": "opt-pending"}]},
            },
            {"field_name": "开发者邮箱"},
        ],
    }
    email_progress = {
        "name": "邮箱进度表",
        "fields": [
            {"field_name": "映射谷歌账号"},
            {
                "field_name": "整体状态",
                "property": {
                    "options": [
                        {"name": "第三天完成", "id": "opt-complete"},
                        {"name": "异常", "id": "opt-abnormal"},
                    ]
                },
            },
        ],
    }
    target = {
        "name": "注册进度",
        "fields": [
            {"field_name": "关联"},
            {
                "field_name": "前期准备",
                "property": {
                    "options": [{"name": "未准备好", "id": "opt-not-ready"}]
                },
            },
        ],
    }
    return source, email_progress, target


def test_plan_selects_pending_with_email_and_deduplicates() -> None:
    source, email_progress, target = tables()
    source_records = [
        {"record_id": "source-1", "fields": {"谷歌账号系列": "GG-T001", "账号状态": "待处理", "开发者邮箱": ["mail"]}},
        {"record_id": "source-2", "fields": {"谷歌账号系列": "GG-T002", "账号状态": "opt-pending", "开发者邮箱": "mail-2"}},
        {"record_id": "source-3", "fields": {"谷歌账号系列": "GG-T003", "账号状态": "待处理", "开发者邮箱": ""}},
        {"record_id": "source-4", "fields": {"谷歌账号系列": "GG-T004", "账号状态": "已注册开发者", "开发者邮箱": "mail-4"}},
        {"record_id": "source-5", "fields": {"谷歌账号系列": "GG-T005", "账号状态": "待处理", "开发者邮箱": "mail-5"}},
        {"record_id": "source-6", "fields": {"谷歌账号系列": "GG-T006", "账号状态": "待处理", "开发者邮箱": "mail-6"}},
        {"record_id": "source-7", "fields": {"谷歌账号系列": "GG-T007", "账号状态": "待处理", "开发者邮箱": "mail-7"}},
    ]
    email_progress_records = [
        {"fields": {"映射谷歌账号": [{"record_id": "source-1"}], "整体状态": "第三天完成"}},
        {"fields": {"映射谷歌账号": [{"record_ids": ["source-2"]}], "整体状态": "opt-complete"}},
        {"fields": {"映射谷歌账号": ["source-6"], "整体状态": "异常"}},
        {"fields": {"映射谷歌账号": ["source-7"], "整体状态": None}},
    ]
    target_records = [{"fields": {"关联": [{"record_id": "source-1"}]}}]

    plan = build_registration_plan(
        source,
        email_progress,
        target,
        source_records,
        email_progress_records,
        target_records,
    )

    assert [item.source_record_id for item in plan.candidates] == ["source-2"]
    assert plan.candidates[0].account_series == "GG-T002"
    assert plan.candidates[0].email_progress_statuses == ("第三天完成",)
    assert plan.candidates[0].fields == {
        "关联": ["source-2"],
        "前期准备": "未准备好",
    }
    assert plan.duplicate_count == 1
    assert plan.missing_email_count == 1
    assert plan.missing_email_progress_count == 1
    assert plan.invalid_email_progress_count == 2


def test_plan_fails_when_target_option_is_missing() -> None:
    source, email_progress, target = tables()
    target["fields"][1]["property"]["options"] = []

    try:
        build_registration_plan(source, email_progress, target, [], [], [])
    except ValueError as exc:
        assert "未准备好" in str(exc)
    else:
        raise AssertionError("expected missing option error")
