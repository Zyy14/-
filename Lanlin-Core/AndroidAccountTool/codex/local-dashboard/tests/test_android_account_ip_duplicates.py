from __future__ import annotations

from pathlib import Path

from android_account.operations.ip_duplicates import (
    NewIp,
    find_ip_duplicates,
    load_new_ips,
    build_duplicate_report,
)


def ip_table() -> dict:
    return {
        "name": "住宅IP管理池",
        "fields": [
            {"field_name": "ip"},
            {
                "field_name": "是否可用",
                "property": {
                    "options": [
                        {"name": "可用", "id": "opt-available"},
                        {"name": "不可用", "id": "opt-unavailable"},
                    ]
                },
            },
        ],
    }


def test_finds_new_and_existing_duplicates_with_statuses() -> None:
    existing = [
        {"record_id": "old-1", "fields": {"ip": "1.1.1.1", "是否可用": "可用"}},
        {"record_id": "old-2", "fields": {"ip": "2.2.2.2", "是否可用": "opt-unavailable"}},
        {"record_id": "old-3", "fields": {"ip": "9.9.9.9", "是否可用": "可用"}},
    ]
    new_ips = [
        NewIp("1.1.1.1", "不可用"),
        NewIp("2.2.2.2", "可用"),
        NewIp("3.3.3.3", "可用"),
        NewIp("3.3.3.3", "可用"),
        NewIp("9.9.9.9", "可用"),
    ]

    duplicates = find_ip_duplicates(ip_table(), existing, new_ips)

    assert [item["ip"] for item in duplicates] == [
        "1.1.1.1",
        "2.2.2.2",
        "3.3.3.3",
        "9.9.9.9",
    ]
    assert duplicates[0]["duplicate_types"] == ["与已有 IP 重复"]
    assert duplicates[0]["availability_types"] == ["可用", "不可用"]
    assert duplicates[1]["existing_statuses"] == ["不可用"]
    assert duplicates[2]["duplicate_types"] == ["新增 IP 本身重复"]
    assert duplicates[3]["duplicate_types"] == ["与已有 IP 重复"]


def test_load_new_ips_supports_plain_lines_and_status_column(tmp_path: Path) -> None:
    path = tmp_path / "ips.csv"
    path.write_text("ip,是否可用\n4.4.4.4,可用\n5.5.5.5,不可用\n", encoding="utf-8")

    loaded = load_new_ips(["6.6.6.6"], [path], default_status="可用")

    assert [(item.value, item.status) for item in loaded] == [
        ("6.6.6.6", "可用"),
        ("4.4.4.4", "可用"),
        ("5.5.5.5", "不可用"),
    ]


def test_compares_proxy_values_by_ip_address_only() -> None:
    existing = [
        {
            "record_id": "old-1",
            "fields": {
                "ip": "103.130.248.11:7000:old-user:old-password",
                "是否可用": "不可用",
            },
        }
    ]
    new_ips = [
        NewIp("103.130.248.11:7063:new-user:new-password", "可用"),
        NewIp("103.130.248.11:8000:another-user:another-password", "可用"),
    ]

    duplicates = find_ip_duplicates(ip_table(), existing, new_ips)

    assert duplicates == [
        {
            "ip": "103.130.248.11",
            "duplicate_types": ["新增 IP 本身重复", "与已有 IP 重复"],
            "new_statuses": ["可用"],
            "existing_statuses": ["不可用"],
            "availability_types": ["可用", "不可用"],
        }
    ]


def test_build_duplicate_report_lists_only_current_input_ips() -> None:
    new_ips = [NewIp("1.1.1.1"), NewIp("2.2.2.2"), NewIp("3.3.3.3")]
    duplicates = [
        {
            "ip": "2.2.2.2",
            "duplicate_types": ["与已有 IP 重复"],
            "new_statuses": ["新增状态未提供"],
            "existing_statuses": ["可用"],
            "availability_types": ["可用"],
        }
    ]

    report = build_duplicate_report(new_ips, duplicates)

    assert report["checked_ips"] == ["1.1.1.1", "2.2.2.2", "3.3.3.3"]
    assert report["duplicate_ips"] == ["2.2.2.2"]
    assert report["non_duplicate_ips"] == ["1.1.1.1", "3.3.3.3"]
