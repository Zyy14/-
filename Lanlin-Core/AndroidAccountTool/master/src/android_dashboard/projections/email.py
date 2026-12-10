from __future__ import annotations

from collections import defaultdict
from typing import Any

from ..index import SnapshotIndex, normalize_text
from .common import EmailRow, QualityIssue


_FAILURE_WORDS = ("风控", "不可用", "失败", "废弃", "封禁")
_PASS_WORDS = ("通过", "正常", "完成", "可用")


def _contains(value: str, words: tuple[str, ...]) -> bool:
    return any(word in value for word in words)


def evaluate_check(index: SnapshotIndex, record: dict[str, Any]) -> str:
    day1 = index.display(
        "邮箱检查表", "第一天结果", index.field("邮箱检查表", record, "第一天结果")
    )
    day2 = index.display(
        "邮箱检查表", "第二天结果", index.field("邮箱检查表", record, "第二天结果")
    )
    if day1 or day2:
        if _contains(f"{day1} {day2}", _FAILURE_WORDS):
            return "不可用"
        if _contains(day1, _PASS_WORDS) and _contains(day2, _PASS_WORDS):
            return "可用"
        if _contains(day1, _PASS_WORDS):
            return "检查中"
        return "待确认"

    legacy = " ".join(
        index.display(
            "邮箱检查表",
            name,
            index.field("邮箱检查表", record, name),
        )
        for name in (
            "整体状态",
            "原始整体状态",
            "第一天进度",
            "原始第一天进度",
            "风控状态",
        )
    )
    if _contains(legacy, _FAILURE_WORDS):
        return "不可用"
    if "第二天" in legacy and _contains(legacy, _PASS_WORDS):
        return "历史可用"
    if "邮箱状态正常" in legacy:
        return "历史可用"
    if any(word in legacy for word in ("检查", "第一天", "待", "进行")):
        return "检查中"
    return "检查中" if not legacy.strip() else "待确认"


def _fallback_state(index: SnapshotIndex, record: dict[str, Any]) -> str:
    old = " ".join(
        index.display(
            "Gmail池子", name, index.field("Gmail池子", record, name)
        )
        for name in ("验收状态（系统）", "是否可用", "原始是否可用")
    )
    if _contains(old, _FAILURE_WORDS):
        return "历史不可用"
    if _contains(old, _PASS_WORDS):
        return "历史可用"
    return "未建检查记录" if not old.strip() else "待确认"


def _aggregate_check_states(states: list[str], fallback: str) -> str:
    if not states:
        return fallback
    if "可用" in states:
        return "可用"
    if "检查中" in states:
        return "检查中"
    if states and all(state == "不可用" for state in states):
        return "不可用"
    if "历史可用" in states:
        return "历史可用"
    if "不可用" in states:
        return "不可用"
    return "待确认"


def project_emails(
    index: SnapshotIndex,
) -> tuple[list[EmailRow], list[QualityIssue]]:
    issues: list[QualityIssue] = []
    gmail_records = index.records("Gmail池子")
    gmail_ids = {
        str(record.get("record_id", "")) for record in gmail_records
    }
    ids_by_address: dict[str, list[str]] = defaultdict(list)
    for record in gmail_records:
        address = normalize_text(index.field("Gmail池子", record, "邮箱"))
        if address:
            ids_by_address[address.casefold()].append(
                str(record.get("record_id", ""))
            )

    checks_by_gmail: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for check in index.records("邮箱检查表"):
        check_id = str(check.get("record_id", ""))
        direct = [
            record_id
            for record_id in index.linked_ids(
                index.field("邮箱检查表", check, "关联 Gmail")
            )
            if record_id in gmail_ids
        ]
        if direct:
            if len(direct) > 1:
                issues.append(
                    QualityIssue(
                        "ambiguous_email_match",
                        "邮箱检查表",
                        check_id,
                        "一条检查记录关联了多个 Gmail",
                    )
                )
            for record_id in direct:
                checks_by_gmail[record_id].append(check)
            continue

        address = normalize_text(
            index.field("邮箱检查表", check, "邮箱账号")
            or index.field("邮箱检查表", check, "提前登录邮箱")
            or index.field("邮箱检查表", check, "邮箱")
        ).casefold()
        candidates = ids_by_address.get(address, []) if address else []
        if len(candidates) == 1:
            checks_by_gmail[candidates[0]].append(check)
        else:
            issues.append(
                QualityIssue(
                    "ambiguous_email_match",
                    "邮箱检查表",
                    check_id,
                    "旧检查记录无法唯一匹配 Gmail",
                )
            )

    rows: list[EmailRow] = []
    for record in gmail_records:
        record_id = str(record.get("record_id", ""))
        checks = checks_by_gmail.get(record_id, [])
        fallback = _fallback_state(index, record)
        state = _aggregate_check_states(
            [evaluate_check(index, check) for check in checks], fallback
        )
        rows.append(
            EmailRow(
                id=record_id,
                record_id=record_id,
                email=normalize_text(index.field("Gmail池子", record, "邮箱")),
                state=state,
                acceptance=state,
                source=index.display(
                    "Gmail池子",
                    "邮箱渠道",
                    index.field("Gmail池子", record, "邮箱渠道")
                    or index.field("Gmail池子", record, "Gmail来源"),
                ),
                country=index.display(
                    "Gmail池子",
                    "国家",
                    index.field("Gmail池子", record, "国家"),
                ),
                account_ids=index.linked_ids(
                    index.field("Gmail池子", record, "关联Google账号")
                ),
                check_ids=tuple(
                    str(check.get("record_id", "")) for check in checks
                ),
            )
        )
    return rows, issues
