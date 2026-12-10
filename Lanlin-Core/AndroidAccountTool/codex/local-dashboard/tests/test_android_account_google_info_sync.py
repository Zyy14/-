from __future__ import annotations

from typing import Any

import pytest

from android_account.operations import google_info_sync_cli
from android_account.operations.google_info_sync import (
    build_google_info_sync_plan,
)


def account_info_table() -> dict[str, Any]:
    return {
        "name": "谷歌账号信息表",
        "fields": [
            {"field_name": "关联账号"},
            {"field_name": "谷歌账号系列", "is_primary": True},
            {"field_name": "谷歌后台账号详情截图"},
            {"field_name": "2fa(双重验证)"},
            {"field_name": "谷歌备用码"},
            {"field_name": "辅助邮箱信息"},
            {"field_name": "邮箱转发"},
        ],
    }


def progress(
    record_id: str,
    pool_id: Any = None,
    *,
    screenshot: Any = None,
    two_fa: Any = None,
    backup_code: Any = None,
    aux_email: Any = None,
    new_password: Any = None,
) -> dict[str, Any]:
    fields: dict[str, Any] = {}
    if pool_id is not None:
        fields["映射谷歌账号"] = pool_id
    if screenshot is not None:
        fields["谷歌信息截图"] = screenshot
    if two_fa is not None:
        fields["2fa"] = two_fa
    if backup_code is not None:
        fields["备用码"] = backup_code
    if aux_email is not None:
        fields["辅助邮箱"] = aux_email
    if new_password is not None:
        fields["新密码"] = new_password
    return {"record_id": record_id, "fields": fields}


def account_info(
    record_id: str,
    pool_id: Any,
    series: str = "GG-series",
    *,
    existing: dict[str, Any] | None = None,
) -> dict[str, Any]:
    fields = {"关联账号": pool_id, "谷歌账号系列": series}
    fields.update(existing or {})
    return {"record_id": record_id, "fields": fields}


def gmail(record_id: str, info_id: Any, password: Any = None) -> dict[str, Any]:
    fields: dict[str, Any] = {"关联Google账号": info_id}
    if password is not None:
        fields["密码"] = password
    return {"record_id": record_id, "fields": fields}


def test_plan_fills_empty_fields_and_password_when_chain_matches() -> None:
    email_progress_records = [
        progress(
            "prog-1",
            "pool-1",
            screenshot=[{"file_token": "tok-1"}],
            two_fa="222222",
            backup_code="AAAA-BBBB",
            aux_email="aux@example.com",
            new_password="new-secret-1",
        )
    ]
    account_info_records = [account_info("info-1", "pool-1")]
    gmail_records = [gmail("gmail-1", "info-1")]

    plan = build_google_info_sync_plan(
        account_info_table(), email_progress_records, account_info_records, gmail_records
    )

    assert len(plan.account_info_updates) == 1
    update = plan.account_info_updates[0]
    assert update.account_info_record_id == "info-1"
    assert update.email_progress_record_id == "prog-1"
    assert update.changed_fields == {
        "谷歌后台账号详情截图": [{"file_token": "tok-1"}],
        "2fa(双重验证)": "222222",
        "谷歌备用码": "AAAA-BBBB",
        "辅助邮箱信息": "aux@example.com",
        "邮箱转发": "aux@example.com",
    }
    assert update.record == {
        "record_id": "info-1",
        "fields": update.changed_fields,
    }

    assert len(plan.password_updates) == 1
    password_update = plan.password_updates[0]
    assert password_update.gmail_record_id == "gmail-1"
    assert password_update.new_password == "new-secret-1"
    assert password_update.record == {
        "record_id": "gmail-1",
        "fields": {"密码": "new-secret-1"},
    }

    assert plan.missing_pool_link_count == 0
    assert plan.missing_account_info_count == 0
    assert plan.duplicate_account_info_count == 0
    assert plan.already_filled_field_count == 0
    assert plan.missing_gmail_count == 0
    assert plan.duplicate_gmail_count == 0
    assert plan.password_already_filled_count == 0


def test_plan_skips_fields_and_password_already_filled() -> None:
    email_progress_records = [
        progress(
            "prog-1",
            "pool-1",
            two_fa="222222",
            backup_code="AAAA-BBBB",
            new_password="new-secret-1",
        )
    ]
    account_info_records = [
        account_info("info-1", "pool-1", existing={"2fa(双重验证)": "111111"})
    ]
    gmail_records = [gmail("gmail-1", "info-1", password="old-secret")]

    plan = build_google_info_sync_plan(
        account_info_table(), email_progress_records, account_info_records, gmail_records
    )

    assert len(plan.account_info_updates) == 1
    assert plan.account_info_updates[0].changed_fields == {"谷歌备用码": "AAAA-BBBB"}
    assert plan.already_filled_field_count == 1

    assert plan.password_updates == ()
    assert plan.password_already_filled_count == 1


def test_plan_treats_dual_target_fields_from_same_source_independently() -> None:
    """辅助邮箱同时回填 辅助邮箱信息 和 邮箱转发，两个目标字段各自判断是否已有值。"""
    email_progress_records = [
        progress("prog-1", "pool-1", aux_email="aux@example.com")
    ]
    account_info_records = [
        account_info(
            "info-1", "pool-1", existing={"辅助邮箱信息": "existing@example.com"}
        )
    ]

    plan = build_google_info_sync_plan(
        account_info_table(), email_progress_records, account_info_records, []
    )

    assert len(plan.account_info_updates) == 1
    assert plan.account_info_updates[0].changed_fields == {
        "邮箱转发": "aux@example.com"
    }
    assert plan.already_filled_field_count == 1


def test_plan_skips_missing_or_multiple_pool_links() -> None:
    email_progress_records = [
        progress("prog-missing"),
        progress("prog-multiple", ["pool-1", "pool-2"], two_fa="1"),
    ]

    plan = build_google_info_sync_plan(account_info_table(), email_progress_records, [], [])

    assert plan.account_info_updates == ()
    assert plan.missing_pool_link_count == 2


def test_plan_skips_missing_and_duplicate_account_info_matches() -> None:
    email_progress_records = [
        progress("prog-no-info", "pool-orphan", two_fa="1"),
        progress("prog-dup", "pool-dup", two_fa="1"),
    ]
    account_info_records = [
        account_info("info-dup-1", "pool-dup"),
        account_info("info-dup-2", "pool-dup"),
    ]

    plan = build_google_info_sync_plan(
        account_info_table(), email_progress_records, account_info_records, []
    )

    assert plan.account_info_updates == ()
    assert plan.missing_account_info_count == 1
    assert plan.duplicate_account_info_count == 1


def test_plan_skips_missing_and_duplicate_gmail_matches() -> None:
    email_progress_records = [
        progress("prog-no-gmail", "pool-1", new_password="pw-1"),
        progress("prog-dup-gmail", "pool-2", new_password="pw-2"),
    ]
    account_info_records = [
        account_info("info-1", "pool-1"),
        account_info("info-2", "pool-2"),
    ]
    gmail_records = [
        gmail("gmail-dup-1", "info-2"),
        gmail("gmail-dup-2", "info-2"),
    ]

    plan = build_google_info_sync_plan(
        account_info_table(), email_progress_records, account_info_records, gmail_records
    )

    assert plan.password_updates == ()
    assert plan.missing_gmail_count == 1
    assert plan.duplicate_gmail_count == 1


@pytest.mark.parametrize("apply", [False, True])
@pytest.mark.parametrize("include_sensitive", [False, True])
def test_cli_preview_redacts_and_apply_writes(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    apply: bool,
    include_sensitive: bool,
) -> None:
    table = account_info_table()
    email_progress_records = [
        progress(
            "prog-1",
            "pool-1",
            two_fa="222222",
            new_password="new-secret-1",
        )
    ]
    account_info_records = [account_info("info-1", "pool-1", series="GG-1")]
    gmail_records = [gmail("gmail-1", "info-1")]

    class FakeOperations:
        def __init__(self) -> None:
            self.updated: dict[str, list[dict[str, Any]]] = {}

        def resolve_table(self, table_name: str) -> dict[str, Any]:
            assert table_name == "谷歌账号信息表"
            return table

        def list_records(self, table_name: str, **_: Any) -> list[dict[str, Any]]:
            if table_name == "邮箱进度表":
                return email_progress_records
            if table_name == "谷歌账号信息表":
                return account_info_records
            assert table_name == "Gmail池子"
            return gmail_records

        def update_records(
            self, table_name: str, records: list[dict[str, Any]]
        ) -> list[dict[str, Any]]:
            self.updated.setdefault(table_name, []).extend(records)
            return records

    operations = FakeOperations()
    monkeypatch.setattr(
        google_info_sync_cli.AndroidAccountOperations,
        "from_metadata",
        lambda _: operations,
    )

    argv: list[str] = []
    if apply:
        argv.append("--apply")
    if include_sensitive:
        argv.append("--include-sensitive")

    assert google_info_sync_cli.main(argv) == 0
    output = capsys.readouterr().out

    assert f'"applied": {str(apply).lower()}' in output
    if include_sensitive:
        assert "222222" in output
        assert "new-secret-1" in output
    else:
        assert "222222" not in output
        assert "new-secret-1" not in output
        assert "[将回填]" in output

    if apply:
        assert operations.updated["谷歌账号信息表"] == [
            {"record_id": "info-1", "fields": {"2fa(双重验证)": "222222"}}
        ]
        assert operations.updated["Gmail池子"] == [
            {"record_id": "gmail-1", "fields": {"密码": "new-secret-1"}}
        ]
    else:
        assert operations.updated == {}