from __future__ import annotations

import os
from pathlib import Path
from typing import Any, Dict, List
from urllib.parse import urlsplit, urlunsplit

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_DIR = BACKEND_DIR.parent
load_dotenv(PROJECT_DIR / ".env")

DATA_DIR = Path(os.getenv("ATLAS_DATA_DIR", str(BACKEND_DIR / "data")))
SEED_DIR = DATA_DIR / "seed"
DB_PATH = Path(os.getenv("ATLAS_DB_PATH", str(DATA_DIR / "atlas.db")))

LARK_CLI_BIN = os.getenv("LARK_CLI_BIN", "lark-cli")
LARK_IDENTITY = os.getenv("LARK_IDENTITY", "user")
SYNC_TIMEOUT_SECONDS = int(os.getenv("SYNC_TIMEOUT_SECONDS", "150"))

BASE_TOKEN = "IfpebbbH1aBXWLslcJNc2jM2nHb"
DEFAULT_PORTAL_URL = "http://192.168.11.15:8001"
PORTAL_SETTING_KEY = "portal_base_url"
PORTALS: Dict[str, Dict[str, Any]] = {
    "website": {
        "id": "website",
        "title": "官网 · 白包",
        "description": "内嵌官网验证与白包系统",
        "default_url": DEFAULT_PORTAL_URL,
        "setting_key": PORTAL_SETTING_KEY,
    },
    "materials-query": {
        "id": "materials-query",
        "title": "料子查询",
        "description": "内嵌料子查询系统",
        "default_url": "http://192.168.11.87:8765",
        "setting_key": "portal_materials_query_base_url",
    },
}

MODULES: Dict[str, Dict[str, Any]] = {
    "registration": {
        "key": "registration",
        "title": "注册状态",
        "subtitle": "REGISTRATION",
        "description": "追踪全部开发者账号的注册进度与验证结果，快速定位需要介入的账号。",
        "table_id": "tbloyJojkpSyZhUS",
        "view_id": "vewR1okVI0",
        "view_name": "原始表",
        "source_url": (
            "https://uag96dwdynp.feishu.cn/wiki/EYSKw86JyiixZ4kOk0gctLHNnLd"
            "?table=tbloyJojkpSyZhUS&view=vewR1okVI0"
        ),
        "search_fields": [
            "账号",
            "公司名称",
            "中国公司名称",
            "Google邮箱",
            "企业邮箱",
            "官网",
            "官网域名",
            "当前进度",
            "审核月份",
            "用户信息",
        ],
        "default_sort": "账号",
        "default_sort_direction": "asc",
        "default_columns": [
            "账号",
            "当前进度",
            "审核月份",
            "公司名称",
            "Google邮箱",
            "官网状态",
            "提交id验证的时间",
        ],
        "fixed_filters": [
            {"field": "审核月份", "label": "审核月份", "mode": "multi"},
            {"field": "当前进度", "label": "当前进度", "mode": "multi"},
        ],
        "month_field": "审核月份",
        "status_field": None,
        "status_order": [],
        "success_statuses": [
            "完成企业验证",
            "完成官网验证",
            "完成手机号验证",
            "完成开发者验证",
        ],
        "failure_statuses": ["身份验证失败", "注册失败"],
        "available": {
            "progress_statuses": ["未开始"],
            "prep_field": "前期准备-自动判定",
            "prep_value": "已准备好可以注册",
        },
    },
    "materials": {
        "key": "materials",
        "title": "研发原料状态",
        "subtitle": "R&D MATERIALS",
        "description": "聚焦已完成应用命名的研发原料，按审核状态查看提审、过审与下架情况。",
        "table_id": "tblFHsqanOV6jUpI",
        "view_id": "vewNheMZaU",
        "view_name": "表格",
        "source_url": (
            "https://uag96dwdynp.feishu.cn/wiki/EYSKw86JyiixZ4kOk0gctLHNnLd"
            "?table=tblFHsqanOV6jUpI&view=vewNheMZaU"
        ),
        "search_fields": [
            "应用名称",
            "账号",
            "包名",
            "谷歌邮箱",
            "企业邮箱",
            "研发原料状态",
            "审核状态",
            "提审月份",
            "原料编号",
            "官网",
        ],
        "default_sort": "原料编号",
        "default_sort_direction": "asc",
        "default_columns": [
            "应用名称",
            "账号",
            "审核状态",
            "研发原料状态",
            "提审月份",
            "官网状态",
            "包类型",
            "开发负责人",
        ],
        "fixed_filters": [
            {"field": "提审月份", "label": "提审月份", "mode": "multi"},
            {"field": "审核状态", "label": "审核状态", "mode": "multi"},
        ],
        "month_field": "提审月份",
        "status_field": "审核状态",
        "status_order": ["已提审", "过审", "下架", "被拒"],
    },
}

STATUS_LABELS = {
    "已提审": "已提审",
    "✅过审": "过审",
    "过审": "过审",
    "下架": "下架",
    "被拒": "被拒",
    "完成商店配置": "完成商店配置",
    "待配置": "待配置",
    "暂不提审": "暂不提审",
    "账号停用": "账号停用",
}

PROGRESS_TONES = {
    "完成注册": "success",
    "完成开发者验证": "info",
    "完成企业验证": "info",
    "完成官网验证": "info",
    "完成手机号验证": "info",
    "账号验证中": "info",
    "身份验证失败": "danger",
    "注册失败": "danger",
    "暂不注册": "neutral",
    "未开始": "neutral",
}

MATERIAL_STATUS_TONES = {
    "已提审": "info",
    "过审": "success",
    "下架": "dark",
    "被拒": "danger",
    "完成商店配置": "teal",
    "待配置": "warning",
    "暂不提审": "neutral",
    "账号停用": "dark",
}


def module_config(module: str) -> Dict[str, Any]:
    try:
        return MODULES[module]
    except KeyError as exc:
        raise ValueError(f"Unknown module: {module}") from exc


def portal_config(portal_id: str) -> Dict[str, Any]:
    try:
        return PORTALS[portal_id]
    except KeyError as exc:
        raise ValueError(f"Unknown portal: {portal_id}") from exc


def as_list(value: Any) -> List[Any]:
    if value is None:
        return []
    if isinstance(value, list):
        return value
    return [value]


def normalize_portal_url(value: str) -> str:
    """Normalize a user supplied portal host or URL.

    Accepts a bare host/IP (and optional port) as well as an http(s) URL.
    The iframe only needs a base address, so query strings and fragments are
    intentionally discarded.
    """
    text = (value or "").strip()
    if not text:
        raise ValueError("服务地址不能为空")
    if "://" not in text:
        text = f"http://{text}"
    parts = urlsplit(text)
    if parts.scheme not in {"http", "https"}:
        raise ValueError("服务地址只支持 http 或 https")
    if not parts.hostname:
        raise ValueError("服务地址缺少主机名或 IP")
    if parts.username or parts.password:
        raise ValueError("服务地址不能包含账号或密码")
    try:
        _ = parts.port
    except ValueError as exc:
        raise ValueError("服务地址端口格式不正确") from exc
    path = parts.path.rstrip("/")
    return urlunsplit((parts.scheme, parts.netloc, path, "", ""))
