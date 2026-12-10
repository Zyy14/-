from __future__ import annotations

from typing import Any

import pytest

from android_account.operations import (
    AndroidAccountOperations,
    TableNotFoundError,
    filter_records,
    redact_record,
)


class FakeClient:
    def __init__(self) -> None:
        self.records = [
            {
                "record_id": "rec-1",
                "fields": {"账号": "A", "状态": "可用", "密码": "secret"},
            },
            {
                "record_id": "rec-2",
                "fields": {"账号": "B", "状态": "停用", "密码": "secret-2"},
            },
        ]

    def get_bitable_records(self, app_token: str, table_id: str, **_: Any):
        assert app_token == "base"
        assert table_id == "table-1"
        yield from self.records

    def batch_get_bitable_records(self, app_token: str, table_id: str, ids: list[str], **_: Any):
        assert app_token == "base"
        assert table_id == "table-1"
        return [item for item in self.records if item["record_id"] in ids]


def operation() -> AndroidAccountOperations:
    return AndroidAccountOperations(
        {
            "source": {"app_token": "base"},
            "tables": [
                {
                    "table_id": "table-1",
                    "name": "账号表",
                    "fields": [
                        {"field_id": "account", "field_name": "账号"},
                        {"field_id": "status", "field_name": "状态"},
                        {"field_id": "password", "field_name": "密码"},
                    ],
                }
            ],
        },
        client=FakeClient(),  # type: ignore[arg-type]
    )


def test_resolve_and_filter_records() -> None:
    tool = operation()

    records = tool.list_records("账号表", where=("状态", "可用"))

    assert [item["record_id"] for item in records] == ["rec-1"]
    assert tool.resolve_table("table-1")["name"] == "账号表"


def test_listing_tables_does_not_require_feishu_credentials() -> None:
    tool = AndroidAccountOperations(
        {"source": {"app_token": "base"}, "tables": [{"table_id": "t1", "name": "表"}]}
    )

    assert tool.list_tables()[0]["name"] == "表"


def test_get_record_and_unknown_table() -> None:
    tool = operation()

    assert tool.get_record("账号表", "rec-2")["fields"]["账号"] == "B"  # type: ignore[index]
    with pytest.raises(TableNotFoundError):
        tool.resolve_table("不存在")


def test_redact_record_does_not_mutate_input() -> None:
    record = {"fields": {"邮箱": "a@example.com", "账号": "A"}}

    redacted = redact_record(record)

    assert redacted["fields"]["邮箱"] == "[已隐藏]"
    assert redacted["fields"]["账号"] == "A"
    assert record["fields"]["邮箱"] == "a@example.com"


def test_filter_records_supports_list_values() -> None:
    records = [{"fields": {"状态": ["待处理", "可用"]}}]

    assert filter_records(records, "状态", "可用") == records
