from __future__ import annotations

from typing import Any


ALLOWED_FIELDS: dict[str, tuple[str, ...]] = {
    "谷歌开发者账号池子": (
        "谷歌账号系列",
        "账号状态",
        "账号类型",
        "账号来源",
        "开发者邮箱",
        "账号国家",
        "账号序列号",
        "创建月份",
        "账号是否可用",
        "异常备注",
    ),
    "安卓账号囤积进度表": (
        "账号",
        "账号关联",
        "账号阶段",
        "当前账号进度",
        "创建月份",
        "囤积月份目标",
        "料子进展",
        "Gmail准备",
        "住宅IP",
        "信用卡申请",
        "养号进度",
        "账号注册进度",
        "白包状态",
        "缺失步骤",
    ),
    "新安卓料子池": (
        "公司名称",
        "映射谷歌账号",
        "邓白氏编码",
        "域名",
        "官网",
        "人员信息",
        "公司英文名称",
        "公司英文地址",
        "城市",
        "省份",
        "邮政编码",
        "是否有效",
        "风控状态",
        "备注",
    ),
    "Gmail池子": (
        "邮箱",
        "关联Google账号",
        "提前登录谷歌账号",
        "Gmail来源",
        "国家",
        "邮箱渠道",
        "是否可用",
        "原始是否可用",
        "验收状态（系统）",
        "绑定日期",
        "囤积月份",
        "ip",
        "邮箱检查记录",
        "备注",
    ),
    "邮箱检查表": (
        "编号",
        "映射谷歌账号",
        "关联 Gmail",
        "邮箱",
        "邮箱账号",
        "提前登录邮箱",
        "ip",
        "住宅IP管理池",
        "开始时间",
        "第一天结果",
        "第二天结果",
        "验收状态（系统）",
        "整体状态",
        "原始整体状态",
        "第一天进度",
        "原始第一天进度",
        "风控状态",
        "地区",
        "邮箱来源",
        "ip渠道",
        "待补关联",
        "备注",
    ),
    "邮箱进度表": (
        "编号",
        "邮箱账号",
        "映射谷歌账号",
        "ip",
        "整体状态",
        "养号状态",
        "养号开始时间",
        "养号结束时间",
        "第一天进度",
        "第二天改绑操作",
        "第三天改密码",
        "邮箱废弃",
        "提前登录邮箱",
        "人工标记",
        "备注",
    ),
    "住宅IP管理池": (
        "住宅IP信息",
        "ip",
        "IP国家",
        "是否可用",
        "绑定的谷歌账号",
        "账号序列号",
        "账号情况",
        "来源",
        "提前登录的谷歌账号",
        "邮箱占用状态（系统）",
        "备注",
    ),
    "注册进度": (
        "账号",
        "关联",
        "当前进度",
        "前期准备",
        "官网",
        "官网域名",
        "公司名称",
        "公司英文地址",
        "邓白氏",
        "Google邮箱",
        "审核月份",
        "安全等级",
        "备注",
    ),
    "白包开发进度": (
        "账号",
        "关联账号",
        "包类型",
        "产品原始文档",
        "Logo和五图",
        "协议压缩包",
        "儿童协议",
        "删除协议",
        "安卓产品文档",
        "隐私\\用户协议\\儿童",
        "域名",
        "包名",
        "仓库地址",
        "当前进度",
        "提审月份",
    ),
    "信用卡": (
        "绑定的谷歌账号",
        "信用卡状态",
        "账号状态",
        "发卡地区",
        "发卡渠道",
    ),
    "手机卡管理": (
        "账号关联",
        "盒子编号",
        "安卓账号",
        "盒子位置",
        "渠道来源",
        "激活时间",
        "最近一次续期时间",
        "新英国卡下次续期时间",
        "续费状态",
        "异常备注",
        "账号是否可用",
    ),
    # Only the account link and the forwarding/relay mailbox address are
    # exposed for this table. It also holds highly sensitive fields
    # (密码、2fa、谷歌备用码、IP地址 etc.) that must never be pulled into the
    # dashboard's local snapshot.
    "谷歌账号信息表": (
        "关联账号",
        "邮箱转发",
    ),
}


def allowed_fields(table_name: str) -> tuple[str, ...]:
    return ALLOWED_FIELDS.get(table_name, ())


def sanitize_snapshot(payload: dict[str, Any]) -> dict[str, Any]:
    clean_tables: list[dict[str, Any]] = []
    for table in payload.get("tables", []):
        name = str(table.get("name") or table.get("table_name") or "")
        allowed = set(allowed_fields(name))
        if not allowed:
            continue
        fields = [
            dict(field)
            for field in table.get("fields", [])
            if field.get("field_name") in allowed
        ]
        records = []
        for record in table.get("records", []):
            values = record.get("fields", record)
            clean_values = {
                key: value for key, value in values.items() if key in allowed
            }
            records.append(
                {
                    "record_id": str(record.get("record_id", "")),
                    "fields": clean_values,
                }
            )
        clean_tables.append(
            {
                "table_id": str(table.get("table_id", name)),
                "name": name,
                "fields": fields,
                "records": records,
            }
        )
    source = payload.get("source", {})
    clean_source = {
        key: source[key]
        for key in ("title", "obj_type")
        if key in source and source[key] not in (None, "")
    }
    return {
        "schema_version": int(payload.get("schema_version", 1)),
        "source": clean_source,
        "tables": clean_tables,
    }
