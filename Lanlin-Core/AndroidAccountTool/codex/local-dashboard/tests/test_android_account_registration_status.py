from __future__ import annotations

from typing import Any

import pytest

from android_account.operations.registration_status import (
    build_registration_status_sync_plan,
)
from android_account.operations import registration_status_cli


def tables() -> tuple[dict[str, Any], dict[str, Any]]:
    source = {
        "name": "谷歌开发者账号池子",
        "fields": [
            {"field_name": "谷歌账号系列", "is_primary": True},
            {
                "field_name": "账号状态",
                "property": {
                    "options": [
                        {"name": "待处理", "id": "status-pending"},
                        {"name": "申请开发者中", "id": "status-registering"},
                        {"name": "已注册开发者", "id": "status-registered"},
                        {"name": "申述阶段", "id": "status-appeal"},
                    ]
                },
            },
        ],
    }
    registration = {
        "name": "注册进度",
        "fields": [
            {"field_name": "关联"},
            {
                "field_name": "当前进度",
                "property": {
                    "options": [
                        {"name": "未开始", "id": "progress-not-started"},
                        {"name": "完成开发者验证", "id": "progress-developer"},
                        {"name": "完成官网验证", "id": "progress-site"},
                        {"name": "完成手机号验证", "id": "progress-phone"},
                        {"name": "账号验证中", "id": "progress-review"},
                        {"name": "已完成", "id": "progress-complete"},
                        {"name": "注册失败", "id": "progress-failed"},
                    ]
                },
            },
        ],
    }
    return source, registration


def source(record_id: str, status: Any = "待处理") -> dict[str, Any]:
    return {
        "record_id": record_id,
        "fields": {"谷歌账号系列": f"GG-{record_id}", "账号状态": status},
    }


def registration(record_id: str, source_id: Any, progress: Any) -> dict[str, Any]:
    return {
        "record_id": record_id,
        "fields": {"关联": source_id, "当前进度": progress},
    }


def test_plan_maps_non_started_progress_for_pending_accounts() -> None:
    source_table, registration_table = tables()
    source_records = [
        source("one"),
        source("two", "status-pending"),
        source("three"),
        source("four"),
    ]
    registration_records = [
        registration("reg-one", [{"record_id": "one"}], "完成官网验证"),
        registration("reg-two", [{"record_ids": ["two"]}], "progress-complete"),
        registration("reg-three", ["three"], {"id": "progress-failed"}),
        registration("reg-four", ["four"], "progress-not-started"),
    ]

    plan = build_registration_status_sync_plan(
        source_table, registration_table, source_records, registration_records
    )

    assert [item.target_account_status for item in plan.updates] == [
        "申请开发者中",
        "已注册开发者",
        "申述阶段",
    ]
    assert plan.updates[0].record == {
        "record_id": "one",
        "fields": {"账号状态": "申请开发者中"},
    }
    assert plan.unstarted_count == 1


def test_plan_skips_non_pending_and_ambiguous_records() -> None:
    source_table, registration_table = tables()
    source_records = [
        source("advanced", "申请开发者中"),
        source("duplicate"),
        source("unknown"),
    ]
    registration_records = [
        registration("reg-advanced", ["advanced"], "已完成"),
        registration("reg-duplicate-1", ["duplicate"], "完成开发者验证"),
        registration("reg-duplicate-2", ["duplicate"], "完成官网验证"),
        registration("reg-unknown", ["unknown"], "新的进度"),
        registration("reg-missing-link", [], "已完成"),
        registration("reg-multiple-links", ["advanced", "unknown"], "已完成"),
        registration("reg-missing-source", ["missing"], "已完成"),
    ]

    plan = build_registration_status_sync_plan(
        source_table, registration_table, source_records, registration_records
    )

    assert plan.updates == ()
    assert plan.non_pending_count == 1
    assert plan.duplicate_registration_count == 2
    assert plan.unknown_progress_count == 1
    assert plan.missing_link_count == 2
    assert plan.missing_source_count == 1


def test_plan_requires_all_target_status_options() -> None:
    source_table, registration_table = tables()
    source_table["fields"][1]["property"]["options"] = [
        {"name": "待处理", "id": "status-pending"}
    ]

    missing_status_pattern = "申请开发者中|已注册开发者|申述阶段"
    with pytest.raises(ValueError, match=missing_status_pattern):
        build_registration_status_sync_plan(
            source_table, registration_table, [], []
        )


@pytest.mark.parametrize("apply", [False, True])
def test_cli_only_updates_with_apply(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    apply: bool,
) -> None:
    source_table, registration_table = tables()

    class FakeOperations:
        def __init__(self) -> None:
            self.updated: list[dict[str, Any]] = []

        def resolve_table(self, table_name: str) -> dict[str, Any]:
            return (
                source_table
                if table_name == "谷歌开发者账号池子"
                else registration_table
            )

        def list_records(
            self, table_name: str, **_: Any
        ) -> list[dict[str, Any]]:
            if table_name == "谷歌开发者账号池子":
                return [source("one")]
            return [registration("reg-one", ["one"], "完成开发者验证")]

        def update_records(
            self, table_name: str, records: list[dict[str, Any]]
        ) -> list[dict[str, Any]]:
            assert table_name == "谷歌开发者账号池子"
            self.updated.extend(records)
            return records

    operations = FakeOperations()
    monkeypatch.setattr(
        registration_status_cli.AndroidAccountOperations,
        "from_metadata",
        lambda _: operations,
    )

    argv = ["--apply"] if apply else []
    assert registration_status_cli.main(argv) == 0

    output = capsys.readouterr().out
    assert f'"applied": {str(apply).lower()}' in output
    assert len(operations.updated) == (1 if apply else 0)
