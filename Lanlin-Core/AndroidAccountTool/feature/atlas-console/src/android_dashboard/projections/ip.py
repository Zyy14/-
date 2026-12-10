from __future__ import annotations

from collections import defaultdict
from datetime import datetime
from typing import Any

from ..index import SnapshotIndex, normalize_text
from .common import EmailRow, IpRow, QualityIssue
from .email import evaluate_check


def _timestamp(value: Any) -> float | None:
    raw = normalize_text(value)
    if not raw:
        return None
    try:
        return float(raw)
    except ValueError:
        try:
            return datetime.fromisoformat(raw.replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None


def project_ips(
    index: SnapshotIndex, emails: list[EmailRow]
) -> tuple[list[IpRow], list[QualityIssue]]:
    del emails
    issues: list[QualityIssue] = []
    ip_records = index.records("住宅IP管理池")
    ip_ids = {str(record.get("record_id", "")) for record in ip_records}
    ids_by_address: dict[str, list[str]] = defaultdict(list)
    for record in ip_records:
        address = normalize_text(
            index.field("住宅IP管理池", record, "ip")
            or index.field("住宅IP管理池", record, "住宅IP信息")
        )
        if address:
            ids_by_address[address].append(str(record.get("record_id", "")))

    checks_by_ip: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for check in index.records("邮箱检查表"):
        check_id = str(check.get("record_id", ""))
        direct = [
            record_id
            for record_id in index.linked_ids(
                index.field("邮箱检查表", check, "住宅IP管理池")
            )
            if record_id in ip_ids
        ]
        if direct:
            for record_id in direct:
                checks_by_ip[record_id].append(check)
            continue
        address = normalize_text(index.field("邮箱检查表", check, "ip"))
        candidates = ids_by_address.get(address, []) if address else []
        if len(candidates) == 1:
            checks_by_ip[candidates[0]].append(check)
        elif address:
            issues.append(
                QualityIssue(
                    "ambiguous_ip_match",
                    "邮箱检查表",
                    check_id,
                    "旧检查记录无法唯一匹配住宅 IP",
                )
            )

    rows: list[IpRow] = []
    for record in ip_records:
        record_id = str(record.get("record_id", ""))
        related = checks_by_ip.get(record_id, [])
        dated = [
            (
                _timestamp(index.field("邮箱检查表", check, "开始时间")),
                str(check.get("record_id", "")),
                check,
            )
            for check in related
        ]
        ambiguous_order = len(dated) >= 2 and any(
            started is None for started, _, _ in dated
        )
        if ambiguous_order:
            issues.append(
                QualityIssue(
                    "ambiguous_ip_attempt_order",
                    "住宅IP管理池",
                    record_id,
                    "两次历史邮箱检查缺少可比较的开始时间",
                )
            )
        ordered = [
            item[2]
            for item in sorted(
                dated,
                key=lambda item: (
                    item[0] is None,
                    item[0] if item[0] is not None else 0,
                    item[1],
                ),
            )
        ]
        states = [evaluate_check(index, check) for check in ordered]
        bound_ids = index.linked_ids(
            index.field("住宅IP管理池", record, "绑定的谷歌账号")
        )
        bound_text = normalize_text(
            index.field("住宅IP管理池", record, "绑定的谷歌账号")
        )
        base = index.display(
            "住宅IP管理池",
            "是否可用",
            index.field("住宅IP管理池", record, "是否可用"),
        ) or "待确认"

        if len(related) > 2:
            state = "超限异常"
        elif bound_ids or bound_text:
            state = "已绑定账号"
        elif ambiguous_order:
            state = "待确认"
        elif not related:
            state = "不可用" if "不可用" in base else "可分配第1个邮箱"
        elif any(state in ("可用", "历史可用") for state in states):
            state = "已占用待绑定"
        elif states[-1] == "检查中":
            state = "检查中（第1个）" if len(states) == 1 else "检查中（第2个）"
        elif len(states) == 1 and states[0] == "不可用":
            state = "可分配第2个邮箱"
        elif len(states) == 2 and all(value == "不可用" for value in states):
            state = "不可用"
        else:
            state = "待确认"

        address = normalize_text(
            index.field("住宅IP管理池", record, "ip")
            or index.field("住宅IP管理池", record, "住宅IP信息")
        )
        rows.append(
            IpRow(
                id=record_id,
                record_id=record_id,
                ip=address,
                base=base,
                base_state=base,
                state=state,
                attempts=len(related),
                country=index.display(
                    "住宅IP管理池",
                    "IP国家",
                    index.field("住宅IP管理池", record, "IP国家"),
                ),
                source=index.display(
                    "住宅IP管理池",
                    "来源",
                    index.field("住宅IP管理池", record, "来源"),
                ),
                bound_account_ids=bound_ids,
            )
        )
    return rows, issues
