from __future__ import annotations

from android_account.validation import (
    _matches_condition,
    build_validation_report,
    format_validation_notification,
    is_empty,
    normalize_value,
    readable_primary_value,
    render_validation_html,
)


def metadata() -> dict:
    return {
        "source": {"app_token": "base"},
        "tables": [
            {
                "table_id": "table-1",
                "name": "账号表",
                "fields": [
                    {
                        "field_id": "primary",
                        "field_name": "账号",
                        "type": 1,
                        "is_primary": True,
                    },
                    {"field_id": "email", "field_name": "邮箱", "type": 1},
                ],
            }
        ],
    }


def rules() -> dict:
    return {
        "schema_version": 1,
        "primary_field": {"required": "error", "unique": "warning"},
        "primary_required_exempt_tables": [],
        "primary_unique_exempt_tables": [],
        "fields": [
            {
                "table": "账号表",
                "field": "邮箱",
                "required": "error",
                "unique": "error",
                "normalize": "email",
                "when": {"field": "账号", "in": ["A", "B"]},
            }
        ],
    }


def test_empty_and_normalization() -> None:
    assert is_empty("  ")
    assert is_empty([])
    assert not is_empty(0)
    assert normalize_value(" User@Example.COM ", "email") == "user@example.com"
    assert normalize_value("https://Example.com/", "domain") == "example.com"
    assert normalize_value(["X@a.com"], "email") == normalize_value(
        [" x@A.COM "], "email"
    )
    assert readable_primary_value([{"text": "GG-T100", "type": "text"}]) == "GG-T100"
    record = {"fields": {"状态": ["active"]}}
    assert _matches_condition(record, {"field": "状态", "in": ["active"]})
    assert not _matches_condition(record, {"field": "状态", "not_in": ["active"]})
    assert not _matches_condition(
        {"fields": {}}, {"field": "状态", "not_in": ["disabled"]}
    )
    assert _matches_condition(
        {"fields": {"状态": "active"}},
        {"field": "状态", "equals": ["active", "opt-active"]},
    )
    assert not _matches_condition(
        {"fields": {"状态": ["opt-active"]}},
        {"field": "状态", "not_equals": ["active", "opt-active"]},
    )


def test_report_finds_empty_and_normalized_duplicates() -> None:
    records = {
        "table-1": [
            {"record_id": "rec-1", "fields": {"账号": "A", "邮箱": "X@a.com"}},
            {"record_id": "rec-2", "fields": {"账号": "A", "邮箱": " x@A.com "}},
            {"record_id": "rec-3", "fields": {"账号": "B", "邮箱": ""}},
            {"record_id": "rec-4", "fields": {"账号": "C", "邮箱": ""}},
        ]
    }

    report = build_validation_report(metadata(), rules(), records)

    assert report["summary"]["record_count"] == 4
    assert report["summary"]["error_check_count"] == 2
    assert report["summary"]["warning_check_count"] == 1
    assert report["summary"]["issue_occurrence_count"] == 5
    assert report["summary"]["affected_record_count"] == 3
    issues = report["tables"][0]["issues"]
    assert next(item for item in issues if item["field_name"] == "邮箱" and item["check"] == "unique")["group_count"] == 1
    assert next(item for item in issues if item["field_name"] == "邮箱" and item["check"] == "required")["count"] == 1
    assert report["tables"][0]["field_profiles"][1]["empty_count"] == 2
    notification = format_validation_notification(report)
    assert "2 类错误" in notification
    assert "账号表 / 邮箱" in notification
    assert "X@a.com" not in notification

    html = render_validation_html(report)
    assert "<!doctype html>" in html
    assert "Android 账号生产表校验报告" in html
    assert "账号表" in html
    assert "A" in html
    assert "rec-1" not in html
    assert "查看重复组的主键" in html
    assert "规则覆盖" in html
    assert "必填检查" in html


def test_required_any_of_and_unique_together() -> None:
    sample_metadata = metadata()
    sample_metadata["tables"][0]["fields"].extend(
        [
            {"field_id": "backup", "field_name": "备用邮箱", "type": 1},
            {"field_id": "region", "field_name": "地区", "type": 1},
        ]
    )
    sample_rules = {
        "schema_version": 1,
        "primary_field": {},
        "primary_required_exempt_tables": [],
        "primary_unique_exempt_tables": [],
        "fields": [
            {
                "table": "账号表",
                "field": "邮箱",
                "required": "error",
                "required_any_of": ["邮箱", "备用邮箱"],
            }
        ],
        "unique_together": [
            {
                "table": "账号表",
                "fields": ["邮箱", "地区"],
                "severity": "warning",
            }
        ],
    }
    records = {
        "table-1": [
            {"record_id": "1", "fields": {"账号": "A", "邮箱": "x@a.com", "地区": "HK"}},
            {"record_id": "2", "fields": {"账号": "B", "邮箱": "x@a.com", "地区": "HK"}},
            {"record_id": "3", "fields": {"账号": "C", "备用邮箱": "b@a.com"}},
            {"record_id": "4", "fields": {"账号": "D"}},
        ]
    }

    report = build_validation_report(sample_metadata, sample_rules, records)
    issues = report["tables"][0]["issues"]

    required = next(issue for issue in issues if issue["check"] == "required")
    duplicate = next(issue for issue in issues if issue["check"] == "unique")
    assert required["field_name"] == "邮箱 / 备用邮箱"
    assert required["count"] == 1
    assert duplicate["group_count"] == 1


def test_table_record_exclusion_applies_to_primary_and_custom_rules() -> None:
    sample_rules = rules()
    sample_rules["exclude_records"] = [
        {
            "table": "账号表",
            "when": {"field": "账号", "equals": "废弃"},
        }
    ]
    records = {
        "table-1": [
            {"record_id": "1", "fields": {"账号": "废弃", "邮箱": ""}},
            {"record_id": "2", "fields": {"账号": "A", "邮箱": ""}},
        ]
    }

    report = build_validation_report(metadata(), sample_rules, records)
    issues = report["tables"][0]["issues"]
    email_required = next(
        issue
        for issue in issues
        if issue["field_name"] == "邮箱" and issue["check"] == "required"
    )

    assert email_required["count"] == 1
