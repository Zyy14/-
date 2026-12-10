from __future__ import annotations

from collections import Counter

from ..index import SnapshotIndex, normalize_text
from .common import CardRow, PhoneRow, QualityIssue


_CARD_FAILURE_WORDS = ("异常", "不可用", "废弃", "重复", "冻结", "失败")


def project_resources(
    index: SnapshotIndex,
) -> tuple[list[CardRow], list[PhoneRow], list[QualityIssue]]:
    issues: list[QualityIssue] = []
    account_states = {
        str(record.get("record_id", "")): index.display(
            "谷歌开发者账号池子",
            "账号状态",
            index.field("谷歌开发者账号池子", record, "账号状态"),
        )
        for record in index.records("谷歌开发者账号池子")
    }

    cards: list[CardRow] = []
    for record in index.records("信用卡"):
        record_id = str(record.get("record_id", ""))
        bound_ids = index.linked_ids(
            index.field("信用卡", record, "绑定的谷歌账号")
        )
        status = index.display(
            "信用卡", "信用卡状态", index.field("信用卡", record, "信用卡状态")
        )
        abnormal = not status or any(word in status for word in _CARD_FAILURE_WORDS)
        duplicate = len(set(bound_ids)) > 1
        if duplicate:
            issues.append(
                QualityIssue(
                    "card_multiple_accounts",
                    "信用卡",
                    record_id,
                    "一张信用卡关联了多个账号",
                )
            )
        if abnormal or duplicate:
            state = "异常"
        elif not bound_ids:
            state = "待使用"
        elif all(account_states.get(account_id, "") == "待处理" for account_id in bound_ids):
            state = "已预占"
        else:
            state = "已使用"
        cards.append(
            CardRow(
                id=record_id,
                record_id=record_id,
                state=state,
                region=index.display(
                    "信用卡",
                    "发卡地区",
                    index.field("信用卡", record, "发卡地区"),
                ),
                channel=index.display(
                    "信用卡",
                    "发卡渠道",
                    index.field("信用卡", record, "发卡渠道"),
                ),
                bound_account_ids=bound_ids,
                abnormal=abnormal,
                duplicate=duplicate,
            )
        )

    relation_counts = Counter(
        account_id
        for record in index.records("手机卡管理")
        for account_id in index.linked_ids(
            index.field("手机卡管理", record, "账号关联")
        )
    )
    phones: list[PhoneRow] = []
    for record in index.records("手机卡管理"):
        record_id = str(record.get("record_id", ""))
        bound_ids = index.linked_ids(
            index.field("手机卡管理", record, "账号关联")
        )
        abnormal_note = normalize_text(
            index.field("手机卡管理", record, "异常备注")
        )
        if any(relation_counts[account_id] > 1 for account_id in bound_ids):
            issues.append(
                QualityIssue(
                    "account_multiple_phone_cards",
                    "手机卡管理",
                    record_id,
                    "一个账号关联了多张手机卡",
                )
            )
        state = "已绑定" if bound_ids else ("异常" if abnormal_note else "可分配")
        phones.append(
            PhoneRow(
                id=record_id,
                record_id=record_id,
                state=state,
                channel=index.display(
                    "手机卡管理",
                    "渠道来源",
                    index.field("手机卡管理", record, "渠道来源"),
                ),
                location=normalize_text(
                    index.field("手机卡管理", record, "盒子位置")
                ),
                renewal=normalize_text(
                    index.field(
                        "手机卡管理", record, "新英国卡下次续期时间"
                    )
                ),
                bound_account_ids=bound_ids,
            )
        )
    return cards, phones, issues
