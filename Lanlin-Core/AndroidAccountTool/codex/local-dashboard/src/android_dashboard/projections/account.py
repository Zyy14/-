from __future__ import annotations

from typing import Any, Iterable

from ..index import SnapshotIndex, normalize_text
from .common import AccountRow, EmailRow, IpRow, QualityIssue


_MATERIAL_FIELDS = (
    "公司名称",
    "公司英文名称",
    "公司英文地址",
    "城市",
    "省份",
    "邮政编码",
    "邓白氏编码",
    "人员信息",
)
_PROTOCOL_FIELDS = (
    "协议压缩包",
    "儿童协议",
    "删除协议",
    "隐私\\用户协议\\儿童",
    "Logo和五图",
    "安卓产品文档",
)
_LEGACY_PREPARATION = ("注册官网阶段", "养号阶段-【Gmail】")
_REGISTERED_LIFECYCLES = (
    "已注册开发者",
    "投放阶段",
    "白包审核中",
    "白包通过",
)


def _direct_records(
    index: SnapshotIndex,
    table: str,
    fields: Iterable[str],
    account_id: str,
) -> list[dict[str, Any]]:
    return [
        record
        for record in index.records(table)
        if any(
            account_id
            in index.linked_ids(index.field(table, record, field))
            for field in fields
        )
    ]


def _account_records(
    index: SnapshotIndex,
    table: str,
    relation_fields: tuple[str, ...],
    account_id: str,
    account_name: str,
    name_fields: tuple[str, ...],
    issues: list[QualityIssue],
) -> list[dict[str, Any]]:
    direct = _direct_records(index, table, relation_fields, account_id)
    if direct:
        return direct
    fallback = [
        record
        for record in index.records(table)
        if any(
            normalize_text(index.field(table, record, field)).casefold()
            == account_name.casefold()
            for field in name_fields
        )
    ]
    if len(fallback) == 1:
        issues.append(
            QualityIssue(
                "fallback_account_match",
                table,
                str(fallback[0].get("record_id", "")),
                "记录通过唯一账号名称匹配，建议补直接关联",
            )
        )
        return fallback
    if len(fallback) > 1:
        issues.append(
            QualityIssue(
                "ambiguous_account_match",
                table,
                account_id,
                "多条记录使用相同账号名称，无法可靠关联",
            )
        )
    return []


def _display_any(
    index: SnapshotIndex,
    table: str,
    record: dict[str, Any] | None,
    *fields: str,
) -> str:
    if record is None:
        return ""
    for field in fields:
        value = index.display(table, field, index.field(table, record, field))
        if value:
            return value
    return ""


def project_accounts(
    index: SnapshotIndex,
    emails: list[EmailRow],
    ips: list[IpRow],
) -> tuple[list[AccountRow], list[QualityIssue]]:
    issues: list[QualityIssue] = []
    email_by_id = {email.record_id: email for email in emails}
    rows: list[AccountRow] = []
    for pool in index.records("谷歌开发者账号池子"):
        account_id = str(pool.get("record_id", ""))
        account_name = normalize_text(
            index.field("谷歌开发者账号池子", pool, "谷歌账号系列")
        ) or "未命名"
        progress_records = _account_records(
            index,
            "安卓账号囤积进度表",
            ("账号关联",),
            account_id,
            account_name,
            ("账号",),
            issues,
        )
        progress = progress_records[0] if len(progress_records) == 1 else None
        if len(progress_records) > 1:
            issues.append(
                QualityIssue(
                    "account_multiple_progress_rows",
                    "安卓账号囤积进度表",
                    account_id,
                    "一个账号关联了多条囤积进度记录",
                )
            )

        materials = _account_records(
            index,
            "新安卓料子池",
            ("映射谷歌账号",),
            account_id,
            account_name,
            ("映射谷歌账号",),
            issues,
        )
        material = materials[0] if len(materials) == 1 else None
        if len(materials) > 1:
            issues.append(
                QualityIssue(
                    "account_multiple_materials",
                    "新安卓料子池",
                    account_id,
                    "一个账号关联了多个料子",
                )
            )
        material_valid = _display_any(
            index, "新安卓料子池", material, "是否有效"
        ) in ("是", "有效", "可用", "true", "True", "1")
        material_complete = bool(material) and all(
            normalize_text(index.field("新安卓料子池", material, field))
            for field in _MATERIAL_FIELDS
        )
        domain = normalize_text(
            index.field("新安卓料子池", material, "域名")
        ) if material else ""

        account_emails = [
            email for email in emails if account_id in email.account_ids
        ]
        if not account_emails:
            legacy_gmail = _account_records(
                index,
                "Gmail池子",
                ("关联Google账号",),
                account_id,
                account_name,
                ("关联Google账号",),
                issues,
            )
            legacy_ids = {
                str(record.get("record_id", "")) for record in legacy_gmail
            }
            account_emails = [
                email for email in emails if email.record_id in legacy_ids
            ]
        progress_rows = _account_records(
            index,
            "邮箱进度表",
            ("映射谷歌账号",),
            account_id,
            account_name,
            ("映射谷歌账号",),
            issues,
        )
        for email_progress in progress_rows:
            for gmail_id in index.linked_ids(
                index.field("邮箱进度表", email_progress, "邮箱账号")
            ):
                email = email_by_id.get(gmail_id)
                if email is not None and email not in account_emails:
                    account_emails.append(email)
        email_ready = False
        for email in account_emails:
            for email_progress in progress_rows:
                progress_gmail_ids = index.linked_ids(
                    index.field("邮箱进度表", email_progress, "邮箱账号")
                )
                if progress_gmail_ids and email.record_id not in progress_gmail_ids:
                    continue
                overall = _display_any(
                    index, "邮箱进度表", email_progress, "整体状态"
                )
                nurture = _display_any(
                    index, "邮箱进度表", email_progress, "养号状态"
                )
                if (
                    email.acceptance == "可用"
                    and overall == "彻底完成"
                    and nurture == "完成养号"
                ):
                    email_ready = True
                    break
            if email_ready:
                break

        account_ips = [
            ip for ip in ips if account_id in ip.bound_account_ids
        ]
        if not account_ips:
            legacy_ips = _account_records(
                index,
                "住宅IP管理池",
                ("绑定的谷歌账号",),
                account_id,
                account_name,
                ("绑定的谷歌账号",),
                issues,
            )
            legacy_ip_ids = {
                str(record.get("record_id", "")) for record in legacy_ips
            }
            account_ips = [
                ip for ip in ips if ip.record_id in legacy_ip_ids
            ]
        ip_ready = any(ip.base_state == "可用" for ip in account_ips)

        cards = _account_records(
            index,
            "信用卡",
            ("绑定的谷歌账号",),
            account_id,
            account_name,
            ("绑定的谷歌账号",),
            issues,
        )
        card_ready = False
        ready_card_id = ""
        for card in cards:
            bound_ids = index.linked_ids(
                index.field("信用卡", card, "绑定的谷歌账号")
            )
            unique_legacy_bound = (
                not bound_ids
                and normalize_text(
                    index.field("信用卡", card, "绑定的谷歌账号")
                ).casefold()
                == account_name.casefold()
            )
            card_status = _display_any(
                index, "信用卡", card, "信用卡状态"
            )
            abnormal = not card_status or any(
                word in card_status
                for word in ("异常", "不可用", "废弃", "重复", "冻结", "失败")
            )
            if (
                len(set(bound_ids)) == 1 or unique_legacy_bound
            ) and not abnormal:
                card_ready = True
                ready_card_id = str(card.get("record_id", ""))
                break

        preparation = {
            "material": material_valid and material_complete,
            "email": email_ready,
            "ip": ip_ready,
            "card": card_ready,
            "host": bool(domain),
        }
        blocker_labels = {
            "material": "料子未准备",
            "email": "邮箱/养号未完成",
            "ip": "IP未准备",
            "card": "信用卡未准备",
            "host": "Host未购买",
        }
        blockers = [
            blocker_labels[key] for key, ready in preparation.items() if not ready
        ]

        registration_records = _account_records(
            index,
            "注册进度",
            ("关联",),
            account_id,
            account_name,
            ("账号",),
            issues,
        )
        registration_record = (
            registration_records[0] if len(registration_records) == 1 else None
        )
        registration = _display_any(
            index, "注册进度", registration_record, "当前进度"
        ) or "未开始"

        white_records = _account_records(
            index,
            "白包开发进度",
            ("关联账号",),
            account_id,
            account_name,
            ("账号",),
            issues,
        )
        white = white_records[0] if len(white_records) == 1 else None
        white_package = _display_any(
            index, "白包开发进度", white, "当前进度"
        ) or "未安排"
        protocol_missing = [
            field
            for field in _PROTOCOL_FIELDS
            if white is not None
            and not normalize_text(index.field("白包开发进度", white, field))
        ]
        protocol = (
            "不适用"
            if white is None
            else ("已齐全" if not protocol_missing else "资料不全")
        )

        raw_lifecycle = _display_any(
            index, "谷歌开发者账号池子", pool, "账号状态"
        ) or _display_any(
            index,
            "安卓账号囤积进度表",
            progress,
            "账号阶段",
        ) or "待处理"
        lifecycle = (
            "准备状态" if raw_lifecycle in _LEGACY_PREPARATION else raw_lifecycle
        )
        if raw_lifecycle in _LEGACY_PREPARATION:
            issues.append(
                QualityIssue(
                    "lifecycle_migration_candidate",
                    "谷歌开发者账号池子",
                    account_id,
                    f"{raw_lifecycle} 待迁移为准备状态",
                )
            )
        elif raw_lifecycle == "待处理" and any(preparation.values()):
            lifecycle = "准备状态"
            issues.append(
                QualityIssue(
                    "lifecycle_migration_candidate",
                    "谷歌开发者账号池子",
                    account_id,
                    "待处理账号已有可靠准备动作",
                )
            )

        registration_complete = (
            registration == "已完成" or lifecycle in _REGISTERED_LIFECYCLES
        )
        white_ready = white_package in ("已Android化", "未提审")
        white_submission_ready = (
            registration_complete
            and white_ready
            and white is not None
            and not protocol_missing
        )
        next_action = (
            blockers[0]
            if blockers
            else (
                "可以开始开发者注册"
                if not registration_complete
                else (
                    "可以提交白包审核"
                    if white_submission_ready
                    else "按当前生命周期继续处理"
                )
            )
        )
        stages = {
            "官网准备": "Host已购买" if domain else "Host未购买",
            "注册": registration,
            "白包开发": white_package,
            "协议资料": protocol,
            "提审": (
                "可提审"
                if white_submission_ready
                else (
                    lifecycle
                    if lifecycle in ("白包审核中", "白包通过")
                    else "未就绪"
                )
            ),
        }
        rows.append(
            AccountRow(
                id=account_id,
                record_id=account_id,
                account=account_name,
                month=_display_any(
                    index, "谷歌开发者账号池子", pool, "创建月份"
                ) or "未归档月份",
                lifecycle=lifecycle,
                raw_lifecycle=raw_lifecycle,
                current=lifecycle,
                preparation=preparation,
                registration_ready=all(preparation.values()),
                registration=registration,
                white_package=white_package,
                protocol=protocol,
                protocol_missing=protocol_missing,
                white_submission_ready=white_submission_ready,
                next_action=next_action,
                blockers=blockers,
                stages=stages,
                next=next_action,
                blocked="、".join(blockers),
                relations={
                    "progress": str(progress.get("record_id", "")) if progress else "",
                    "material": str(material.get("record_id", "")) if material else "",
                    "email": (
                        account_emails[0].record_id if account_emails else ""
                    ),
                    "ip": account_ips[0].record_id if account_ips else "",
                    "card": ready_card_id,
                    "registration": (
                        str(registration_record.get("record_id", ""))
                        if registration_record
                        else ""
                    ),
                    "white": str(white.get("record_id", "")) if white else "",
                },
            )
        )
    return rows, issues
