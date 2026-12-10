from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass
from typing import Any, Iterable

from ..validation import is_empty, readable_primary_value
from .registration import _linked_record_ids, _require_field


EMAIL_PROGRESS_TABLE_NAME = "邮箱进度表"
ACCOUNT_INFO_TABLE_NAME = "谷歌账号信息表"
GMAIL_POOL_TABLE_NAME = "Gmail池子"

EMAIL_PROGRESS_LINK_FIELD = "映射谷歌账号"
ACCOUNT_INFO_LINK_FIELD = "关联账号"
GMAIL_POOL_LINK_FIELD = "关联Google账号"

ACCOUNT_INFO_PRIMARY_FIELD = "谷歌账号系列"

EMAIL_PROGRESS_PASSWORD_FIELD = "新密码"
GMAIL_POOL_PASSWORD_FIELD = "密码"

# (邮箱进度表字段, 谷歌账号信息表字段)
# 注意：同一个来源字段可以对应多个目标字段（例如“辅助邮箱”会同时回填
# “辅助邮箱信息”和“邮箱转发”两列），每个目标字段仍然各自遵循“目标为空才回填”。
ACCOUNT_INFO_FIELD_MAPPING: tuple[tuple[str, str], ...] = (
    ("谷歌信息截图", "谷歌后台账号详情截图"),
    ("2fa", "2fa(双重验证)"),
    ("备用码", "谷歌备用码"),
    ("辅助邮箱", "辅助邮箱信息"),
    ("辅助邮箱", "邮箱转发"),
)


@dataclass(frozen=True)
class AccountInfoUpdate:
    """One 谷歌账号信息表 record that should receive fields from 邮箱进度表."""

    account_info_record_id: str
    account_series: str
    email_progress_record_id: str
    changed_fields: dict[str, Any]

    @property
    def record(self) -> dict[str, Any]:
        return {
            "record_id": self.account_info_record_id,
            "fields": dict(self.changed_fields),
        }


@dataclass(frozen=True)
class GmailPasswordUpdate:
    """One Gmail池子 record that should receive the new password."""

    gmail_record_id: str
    account_series: str
    email_progress_record_id: str
    new_password: Any

    @property
    def record(self) -> dict[str, Any]:
        return {
            "record_id": self.gmail_record_id,
            "fields": {GMAIL_POOL_PASSWORD_FIELD: self.new_password},
        }


@dataclass(frozen=True)
class GoogleInfoSyncPlan:
    account_info_updates: tuple[AccountInfoUpdate, ...]
    password_updates: tuple[GmailPasswordUpdate, ...]
    missing_pool_link_count: int
    missing_account_info_count: int
    duplicate_account_info_count: int
    already_filled_field_count: int
    missing_gmail_count: int
    duplicate_gmail_count: int
    password_already_filled_count: int


def _single_linked_id(value: Any) -> str | None:
    linked_ids = _linked_record_ids(value)
    if len(linked_ids) != 1:
        return None
    return next(iter(linked_ids))


def build_google_info_sync_plan(
    account_info_table: dict[str, Any],
    email_progress_records: Iterable[dict[str, Any]],
    account_info_records: Iterable[dict[str, Any]],
    gmail_pool_records: Iterable[dict[str, Any]],
) -> GoogleInfoSyncPlan:
    """Plan回填谷歌账号信息表和 Gmail池子的字段，不修改远端记录。

    匹配链路：邮箱进度表.映射谷歌账号 -> 谷歌开发者账号池子记录
    <- 谷歌账号信息表.关联账号（同一个池子记录，反向唯一匹配）
    <- Gmail池子.关联Google账号（同一条谷歌账号信息表记录，反向唯一匹配）。

    任一环节找不到唯一对应记录都会跳过并计数，不会猜测或报错中断。
    目标字段已经有值时不覆盖，只回填当前为空的字段。
    """

    _require_field(account_info_table, ACCOUNT_INFO_LINK_FIELD)
    _require_field(account_info_table, ACCOUNT_INFO_PRIMARY_FIELD)

    account_info_by_id: dict[str, dict[str, Any]] = {}
    info_ids_by_pool: dict[str, list[str]] = defaultdict(list)
    for record in account_info_records:
        info_id = str(record.get("record_id", "")).strip()
        if not info_id:
            raise ValueError("谷歌账号信息表记录缺少 record_id")
        account_info_by_id[info_id] = record
        pool_id = _single_linked_id(
            record.get("fields", {}).get(ACCOUNT_INFO_LINK_FIELD)
        )
        if pool_id is not None:
            info_ids_by_pool[pool_id].append(info_id)

    gmail_by_id: dict[str, dict[str, Any]] = {}
    gmail_ids_by_info: dict[str, list[str]] = defaultdict(list)
    for record in gmail_pool_records:
        gmail_id = str(record.get("record_id", "")).strip()
        if not gmail_id:
            raise ValueError("Gmail池子记录缺少 record_id")
        gmail_by_id[gmail_id] = record
        info_id = _single_linked_id(
            record.get("fields", {}).get(GMAIL_POOL_LINK_FIELD)
        )
        if info_id is not None:
            gmail_ids_by_info[info_id].append(gmail_id)

    account_info_updates: list[AccountInfoUpdate] = []
    password_updates: list[GmailPasswordUpdate] = []
    missing_pool_link_count = 0
    missing_account_info_count = 0
    duplicate_account_info_count = 0
    already_filled_field_count = 0
    missing_gmail_count = 0
    duplicate_gmail_count = 0
    password_already_filled_count = 0

    for progress in email_progress_records:
        progress_id = str(progress.get("record_id", "")).strip()
        if not progress_id:
            raise ValueError("邮箱进度表记录缺少 record_id")
        progress_fields = progress.get("fields", {})

        pool_id = _single_linked_id(progress_fields.get(EMAIL_PROGRESS_LINK_FIELD))
        if pool_id is None:
            missing_pool_link_count += 1
            continue

        info_ids = info_ids_by_pool.get(pool_id, [])
        if len(info_ids) != 1:
            if info_ids:
                duplicate_account_info_count += 1
            else:
                missing_account_info_count += 1
            continue
        info_id = info_ids[0]
        info_fields = account_info_by_id[info_id].get("fields", {})
        account_series = readable_primary_value(
            info_fields.get(ACCOUNT_INFO_PRIMARY_FIELD)
        )

        changed_fields: dict[str, Any] = {}
        for source_field, target_field in ACCOUNT_INFO_FIELD_MAPPING:
            source_value = progress_fields.get(source_field)
            if is_empty(source_value):
                continue
            if not is_empty(info_fields.get(target_field)):
                already_filled_field_count += 1
                continue
            changed_fields[target_field] = source_value
        if changed_fields:
            account_info_updates.append(
                AccountInfoUpdate(
                    account_info_record_id=info_id,
                    account_series=account_series,
                    email_progress_record_id=progress_id,
                    changed_fields=changed_fields,
                )
            )

        new_password = progress_fields.get(EMAIL_PROGRESS_PASSWORD_FIELD)
        if is_empty(new_password):
            continue

        gmail_ids = gmail_ids_by_info.get(info_id, [])
        if len(gmail_ids) != 1:
            if gmail_ids:
                duplicate_gmail_count += 1
            else:
                missing_gmail_count += 1
            continue
        gmail_id = gmail_ids[0]
        gmail_fields = gmail_by_id[gmail_id].get("fields", {})
        if not is_empty(gmail_fields.get(GMAIL_POOL_PASSWORD_FIELD)):
            password_already_filled_count += 1
            continue
        password_updates.append(
            GmailPasswordUpdate(
                gmail_record_id=gmail_id,
                account_series=account_series,
                email_progress_record_id=progress_id,
                new_password=new_password,
            )
        )

    return GoogleInfoSyncPlan(
        account_info_updates=tuple(account_info_updates),
        password_updates=tuple(password_updates),
        missing_pool_link_count=missing_pool_link_count,
        missing_account_info_count=missing_account_info_count,
        duplicate_account_info_count=duplicate_account_info_count,
        already_filled_field_count=already_filled_field_count,
        missing_gmail_count=missing_gmail_count,
        duplicate_gmail_count=duplicate_gmail_count,
        password_already_filled_count=password_already_filled_count,
    )
