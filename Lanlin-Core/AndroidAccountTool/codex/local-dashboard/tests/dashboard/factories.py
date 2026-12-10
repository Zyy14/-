from __future__ import annotations

from copy import deepcopy
from types import SimpleNamespace
from typing import Any

from android_dashboard.projection import build_projection


ACCOUNT_IDS = {
    "pool": "pool-1",
    "progress": "progress-1",
    "material": "material-1",
    "gmail": "gmail-1",
    "email_progress": "email-progress-1",
    "ip": "ip-1",
    "card": "card-1",
    "registration": "registration-1",
    "white": "white-1",
}


def relation(record_id: str) -> list[dict[str, str]]:
    return [{"record_id": record_id}]


def old_shape_payload(
    gmail_status: str, checks: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "tables": [
            {
                "table_id": "gmail-table",
                "name": "Gmail池子",
                "fields": [],
                "records": [
                    {
                        "record_id": "gmail-1",
                        "fields": {
                            "邮箱": "a@example.invalid",
                            "是否可用": gmail_status,
                        },
                    }
                ],
            },
            {
                "table_id": "check-table",
                "name": "邮箱检查表",
                "fields": [],
                "records": [
                    {
                        "record_id": f"check-{index}",
                        "fields": {
                            "提前登录邮箱": "a@example.invalid",
                            **fields,
                        },
                    }
                    for index, fields in enumerate(checks, 1)
                ],
            },
            {
                "table_id": "ip-table",
                "name": "住宅IP管理池",
                "fields": [],
                "records": [],
            },
        ]
    }


def new_shape_payload(day1: str, day2: str) -> dict[str, Any]:
    return {
        "tables": [
            {
                "table_id": "gmail-table",
                "name": "Gmail池子",
                "fields": [],
                "records": [
                    {
                        "record_id": "gmail-1",
                        "fields": {"邮箱": "a@example.invalid"},
                    }
                ],
            },
            {
                "table_id": "check-table",
                "name": "邮箱检查表",
                "fields": [],
                "records": [
                    {
                        "record_id": "check-1",
                        "fields": {
                            "关联 Gmail": [{"record_id": "gmail-1"}],
                            "第一天结果": day1,
                            "第二天结果": day2,
                            "ip": "192.0.2.1",
                            "开始时间": 1788192000000,
                        },
                    }
                ],
            },
            {
                "table_id": "ip-table",
                "name": "住宅IP管理池",
                "fields": [],
                "records": [
                    {
                        "record_id": "ip-1",
                        "fields": {"ip": "192.0.2.1", "是否可用": "可用"},
                    }
                ],
            },
        ]
    }


def project_ip_fixture(attempts: list[str], bound: bool) -> SimpleNamespace:
    payload = new_shape_payload("", "")
    gmail_table = payload["tables"][0]
    check_table = payload["tables"][1]
    ip_table = payload["tables"][2]
    gmail_table["records"] = []
    check_table["records"] = []
    for index, state in enumerate(attempts, 1):
        gmail_id = f"gmail-{index}"
        gmail_table["records"].append(
            {
                "record_id": gmail_id,
                "fields": {"邮箱": f"mail-{index}@example.invalid"},
            }
        )
        day1, day2 = {
            "可用": ("通过", "通过"),
            "不可用": ("风控", ""),
            "检查中": ("通过", "待检查"),
        }[state]
        check_table["records"].append(
            {
                "record_id": f"check-{index}",
                "fields": {
                    "关联 Gmail": [{"record_id": gmail_id}],
                    "住宅IP管理池": [{"record_id": "ip-1"}],
                    "ip": "192.0.2.1",
                    "第一天结果": day1,
                    "第二天结果": day2,
                    "开始时间": 1788192000000 + index,
                },
            }
        )
    if bound:
        ip_table["records"][0]["fields"]["绑定的谷歌账号"] = [
            {"record_id": "account-1"}
        ]
    result = build_projection(deepcopy(payload))
    return SimpleNamespace(**result["ips"][0])


def account_payload() -> dict[str, Any]:
    pool = ACCOUNT_IDS["pool"]
    gmail = ACCOUNT_IDS["gmail"]
    ip = ACCOUNT_IDS["ip"]
    return {
        "tables": [
            {
                "name": "谷歌开发者账号池子",
                "records": [
                    {
                        "record_id": pool,
                        "fields": {
                            "谷歌账号系列": "示例账号-A01",
                            "账号状态": "准备状态",
                            "创建月份": "2026-08",
                        },
                    }
                ],
            },
            {
                "name": "安卓账号囤积进度表",
                "records": [
                    {
                        "record_id": ACCOUNT_IDS["progress"],
                        "fields": {
                            "账号": "示例账号-A01",
                            "账号关联": relation(pool),
                            "账号阶段": "准备状态",
                            "囤积月份目标": "2026-09",
                        },
                    }
                ],
            },
            {
                "name": "新安卓料子池",
                "records": [
                    {
                        "record_id": ACCOUNT_IDS["material"],
                        "fields": {
                            "映射谷歌账号": relation(pool),
                            "公司名称": "示例科技有限公司",
                            "公司英文名称": "Example Technology Limited",
                            "公司英文地址": "1 Example Road",
                            "城市": "London",
                            "省份": "London",
                            "邮政编码": "EC1A 1AA",
                            "邓白氏编码": "000000001",
                            "人员信息": "示例负责人",
                            "是否有效": "是",
                            "域名": "example.invalid",
                        },
                    }
                ],
            },
            {
                "name": "Gmail池子",
                "records": [
                    {
                        "record_id": gmail,
                        "fields": {
                            "邮箱": "account@example.invalid",
                            "关联Google账号": relation(pool),
                        },
                    }
                ],
            },
            {
                "name": "邮箱检查表",
                "records": [
                    {
                        "record_id": "check-1",
                        "fields": {
                            "关联 Gmail": relation(gmail),
                            "住宅IP管理池": relation(ip),
                            "第一天结果": "通过",
                            "第二天结果": "通过",
                            "开始时间": 1788192000000,
                        },
                    }
                ],
            },
            {
                "name": "邮箱进度表",
                "records": [
                    {
                        "record_id": ACCOUNT_IDS["email_progress"],
                        "fields": {
                            "邮箱账号": relation(gmail),
                            "映射谷歌账号": relation(pool),
                            "整体状态": "彻底完成",
                            "养号状态": "完成养号",
                        },
                    }
                ],
            },
            {
                "name": "住宅IP管理池",
                "records": [
                    {
                        "record_id": ip,
                        "fields": {
                            "ip": "192.0.2.1",
                            "是否可用": "可用",
                            "绑定的谷歌账号": relation(pool),
                        },
                    }
                ],
            },
            {
                "name": "信用卡",
                "records": [
                    {
                        "record_id": ACCOUNT_IDS["card"],
                        "fields": {
                            "绑定的谷歌账号": relation(pool),
                            "信用卡状态": "正常",
                            "发卡地区": "英国",
                            "发卡渠道": "示例渠道",
                        },
                    }
                ],
            },
            {
                "name": "注册进度",
                "records": [
                    {
                        "record_id": ACCOUNT_IDS["registration"],
                        "fields": {
                            "账号": "示例账号-A01",
                            "关联": relation(pool),
                            "当前进度": "已完成",
                        },
                    }
                ],
            },
            {
                "name": "白包开发进度",
                "records": [
                    {
                        "record_id": ACCOUNT_IDS["white"],
                        "fields": {
                            "账号": "示例账号-A01",
                            "关联账号": relation(pool),
                            "当前进度": "已Android化",
                            "Logo和五图": "已完成",
                            "协议压缩包": "protocols.zip",
                            "儿童协议": "children.html",
                            "删除协议": "delete.html",
                            "安卓产品文档": "product.docx",
                            "隐私\\用户协议\\儿童": "privacy.html",
                        },
                    }
                ],
            },
            {"name": "手机卡管理", "records": []},
        ]
    }


def set_field(
    payload: dict[str, Any],
    table: str,
    record_id: str,
    field: str,
    value: Any,
) -> None:
    source = next(item for item in payload["tables"] if item["name"] == table)
    record = next(
        item for item in source["records"] if item["record_id"] == record_id
    )
    record["fields"][field] = value


def set_material_domain(payload: dict[str, Any], value: str) -> None:
    set_field(
        payload, "新安卓料子池", ACCOUNT_IDS["material"], "域名", value
    )


def set_pool_month(payload: dict[str, Any], value: str) -> None:
    set_field(
        payload,
        "谷歌开发者账号池子",
        ACCOUNT_IDS["pool"],
        "创建月份",
        value,
    )


def set_target_month(payload: dict[str, Any], value: str) -> None:
    set_field(
        payload,
        "安卓账号囤积进度表",
        ACCOUNT_IDS["progress"],
        "囤积月份目标",
        value,
    )


def remove_white_package_and_protocol(payload: dict[str, Any]) -> None:
    table = next(
        item for item in payload["tables"] if item["name"] == "白包开发进度"
    )
    table["records"] = []


def project_card_fixture(
    bound: bool, account_state: str
) -> SimpleNamespace:
    pool = {
        "name": "谷歌开发者账号池子",
        "records": [
            {
                "record_id": "pool-1",
                "fields": {
                    "谷歌账号系列": "示例账号-A01",
                    "账号状态": account_state,
                },
            }
        ],
    }
    card_fields: dict[str, Any] = {
        "信用卡状态": "正常",
        "发卡地区": "英国",
        "发卡渠道": "示例渠道",
    }
    if bound:
        card_fields["绑定的谷歌账号"] = relation("pool-1")
    payload = {
        "tables": [
            pool,
            {
                "name": "信用卡",
                "records": [{"record_id": "card-1", "fields": card_fields}],
            },
        ]
    }
    return SimpleNamespace(**build_projection(payload)["cards"][0])


def project_phone_fixture(
    account_state: str, linked: bool
) -> SimpleNamespace:
    phone_fields: dict[str, Any] = {
        "盒子位置": "盒子-1",
        "渠道来源": "示例渠道",
    }
    if linked:
        phone_fields["账号关联"] = relation("pool-1")
    payload = {
        "tables": [
            {
                "name": "谷歌开发者账号池子",
                "records": [
                    {
                        "record_id": "pool-1",
                        "fields": {
                            "谷歌账号系列": "示例账号-A01",
                            "账号状态": account_state,
                        },
                    }
                ],
            },
            {
                "name": "手机卡管理",
                "records": [{"record_id": "phone-1", "fields": phone_fields}],
            },
        ]
    }
    return SimpleNamespace(**build_projection(payload)["phones"][0])
