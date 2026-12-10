"""飞书只读 I/O 客户端（鉴权 / 读 bitable 行 / 读 docx 正文块 / 下载附件字节）。

只懂飞书开放平台协议，不含任何业务语义——把「哪列是 APP 文档、哪列是截图」
这类约定留给本模块外的编排层。鉴权范式复用参考项目
`chatgpt-image/feishu_sync.py`（`POST /auth/v3/tenant_access_token/internal`，
内存缓存 token、过期前 60s 复用），但 API 换成 bitable + docx + drive。

需要飞书自建应用开通的权限（只读）：
    - 多维表格 bitable 读取
    - 云文档 docx 读取
    - 云空间 drive 媒体下载（bitable 附件）

凭证读环境变量：
    FEISHU_APP_ID / FEISHU_APP_SECRET          # 鉴权
    FEISHU_BITABLE_APP_TOKEN / FEISHU_BITABLE_TABLE_ID  # 默认 bitable 定位
"""
from __future__ import annotations

import json
import logging
import os
import re
import time
from urllib.parse import parse_qs, unquote, urlparse

import requests

logger = logging.getLogger(__name__)

_BASE = "https://open.feishu.cn/open-apis"
_TIMEOUT = 15

# 内存 token 缓存：{"token": str, "expire": float(epoch 秒)}
_token_cache: dict = {}


class FeishuError(RuntimeError):
    """飞书接口调用失败，消息带上下文（接口名 / record_id / file_token 等）。"""


# ── 凭证 ────────────────────────────────────────────────────────────────────

def _app_id() -> str:
    return os.getenv("FEISHU_APP_ID", "")


def _app_secret() -> str:
    return os.getenv("FEISHU_APP_SECRET", "")


def _default_app_token() -> str:
    return os.getenv("FEISHU_BITABLE_APP_TOKEN", "")


def _default_table_id() -> str:
    return os.getenv("FEISHU_BITABLE_TABLE_ID", "")


# ── 鉴权 ────────────────────────────────────────────────────────────────────

def get_token() -> str:
    """取 tenant_access_token；内存缓存，过期前 60s 内复用。"""
    now = time.time()
    cached = _token_cache.get("token")
    if cached and now < _token_cache.get("expire", 0) - 60:
        return cached
    try:
        resp = requests.post(
            f"{_BASE}/auth/v3/tenant_access_token/internal",
            json={"app_id": _app_id(), "app_secret": _app_secret()},
            timeout=_TIMEOUT,
        )
        data = resp.json()
    except Exception as e:  # noqa: BLE001 网络/解析异常统一包装
        raise FeishuError(f"get_token 请求失败: {e}") from e
    token = data.get("tenant_access_token")
    if not token:
        raise FeishuError(
            f"get_token 未返回 tenant_access_token: code={data.get('code')} "
            f"msg={data.get('msg')}"
        )
    _token_cache["token"] = token
    _token_cache["expire"] = now + data.get("expire", 7200)
    return token


def _headers() -> dict:
    return {"Authorization": f"Bearer {get_token()}"}


def _get_json(
    url: str,
    *,
    params: dict | None = None,
    ctx: str = "",
    timeout: float | None = None,
    retries: int = 0,
) -> dict:
    """GET 一个返回 JSON 的飞书接口，校验 code==0，失败抛带上下文异常。

    timeout 缺省用模块级 _TIMEOUT。retries 只对读/连接超时生效，其它错误不重试。
    """
    timeout = _TIMEOUT if timeout is None else timeout
    attempts = max(1, int(retries) + 1)
    for attempt in range(attempts):
        try:
            resp = requests.get(url, headers=_headers(), params=params, timeout=timeout)
            data = resp.json()
        except requests.Timeout as e:
            if attempt + 1 < attempts:
                logger.warning(
                    "%s 读超时，第 %s/%s 次重试", ctx or url, attempt + 1, retries,
                )
                continue
            raise FeishuError(f"{ctx} 请求失败: {e}") from e
        except Exception as e:  # noqa: BLE001
            raise FeishuError(f"{ctx} 请求失败: {e}") from e
        if data.get("code") not in (0, None):
            raise FeishuError(
                f"{ctx} 接口报错: code={data.get('code')} msg={data.get('msg')}"
            )
        return data
    raise FeishuError(f"{ctx} 请求失败: 重试耗尽")


# ── URL 解析工具 ─────────────────────────────────────────────────────────────

def parse_bitable_url(url: str) -> tuple[str, str]:
    """从 bitable 链接解析 (app_token, table_id)。

    形如 https://xxx.feishu.cn/base/<app_token>?table=<table_id>&view=...
    解析不出时回落环境变量默认值；都没有则返回空串。
    """
    app_token, table_id = "", ""
    if isinstance(url, str) and url:
        parsed = urlparse(url)
        m = re.search(r"/(?:base|app)/([A-Za-z0-9]+)", parsed.path)
        if m:
            app_token = m.group(1)
        qs = parse_qs(parsed.query)
        if qs.get("table"):
            table_id = qs["table"][0]
    return app_token or _default_app_token(), table_id or _default_table_id()


def parse_docx_url(url: str) -> str:
    """从 docx 链接解析 document_id。

    形如 https://xxx.feishu.cn/docx/<document_id> 或 .../docs/<token>。
    解析不出时返回空串。
    """
    if not isinstance(url, str) or not url:
        return ""
    parsed = urlparse(url)
    m = re.search(r"/(?:docx|docs|wiki)/([A-Za-z0-9]+)", parsed.path)
    if m:
        return m.group(1)
    # 兜底：取路径最后一段
    seg = parsed.path.rstrip("/").rsplit("/", 1)[-1]
    return seg or ""


def parse_wiki_url(url: str) -> str:
    """从飞书 wiki 链接解析 node_token。

    形如 https://xxx.feishu.cn/wiki/<node_token>?from=...。
    链接可能被 URL-encode（`%2F` 等），先 unquote 再解析。解析不出回落空串。
    """
    if not isinstance(url, str) or not url:
        return ""
    decoded = unquote(url)
    parsed = urlparse(decoded)
    m = re.search(r"/wiki/([A-Za-z0-9]+)", parsed.path)
    if m:
        return m.group(1)
    return ""


# ── 读 bitable ───────────────────────────────────────────────────────────────

# 字段名约定：APP 文档列（链接型）与截图列（附件数组）
_DOCX_FIELD = os.getenv("FEISHU_FIELD_DOCX", "APP文档")
_ATTACH_FIELD = os.getenv("FEISHU_FIELD_ATTACH", "截图")


def _extract_link(value) -> str:
    """从 bitable 链接型字段值里取出 URL。

    飞书链接字段可能是 {"link": ..., "text": ...}、{"url": ...} 或纯字符串，
    也可能被包在单元素 list 里。容错取第一个能用的 URL。
    """
    if isinstance(value, list):
        for v in value:
            link = _extract_link(v)
            if link:
                return link
        return ""
    if isinstance(value, dict):
        return value.get("link") or value.get("url") or value.get("text") or ""
    if isinstance(value, str):
        return value
    return ""


def _extract_attachments(value) -> list[dict]:
    """从 bitable 附件型字段值里取出 [{file_token, name}, ...]。"""
    out: list[dict] = []
    if not isinstance(value, list):
        return out
    for item in value:
        if not isinstance(item, dict):
            continue
        token = item.get("file_token")
        if not token:
            continue
        out.append({"file_token": token, "name": item.get("name", "")})
    return out


def list_records(
    app_token: str | None = None,
    table_id: str | None = None,
    *,
    page_size: int = 100,
    field_names: list[str] | None = None,
    timeout: float | None = None,
    retries: int = 0,
) -> list[dict]:
    """读 bitable 全部行，分页聚合。

    每行解析为
        {"record_id": str, "docx_url": str, "attachments": [{file_token, name}, ...]}
    `docx_url` 取「APP文档」列（链接型），`attachments` 取「截图」列（附件数组）。
    app_token / table_id 缺省回落环境变量默认值。
    field_names 非空时只向飞书要这些列（query 值为 JSON 数组字符串）。
    timeout / retries 缺省仍是全局 15 秒、不重试；过审同步等大表调用方自行放宽。
    """
    app_token = app_token or _default_app_token()
    table_id = table_id or _default_table_id()
    if not app_token or not table_id:
        raise FeishuError(
            "list_records 缺少 app_token / table_id（参数与环境变量均为空）"
        )

    url = f"{_BASE}/bitable/v1/apps/{app_token}/tables/{table_id}/records"
    records: list[dict] = []
    page_token = None
    while True:
        params: dict = {"page_size": page_size}
        if page_token:
            params["page_token"] = page_token
        if field_names:
            params["field_names"] = json.dumps(list(field_names), ensure_ascii=False)
        data = _get_json(
            url, params=params, ctx="list_records", timeout=timeout, retries=retries,
        )
        body = data.get("data") or {}
        for item in body.get("items") or []:
            if not isinstance(item, dict):
                continue
            fields = item.get("fields") or {}
            records.append({
                "record_id": item.get("record_id", ""),
                "docx_url": _extract_link(fields.get(_DOCX_FIELD)),
                "attachments": _extract_attachments(fields.get(_ATTACH_FIELD)),
                # 原始 fields 附带回传，供 review_sync 等编排层按需读其它列
                # （包名 / 包状态 / 下架状态），不影响既有 record_id/docx_url/attachments。
                "fields": fields,
            })
        if body.get("has_more") and body.get("page_token"):
            page_token = body["page_token"]
            continue
        break
    return records


# ── 读 docx 正文块 ───────────────────────────────────────────────────────────

def read_docx(docx_url: str, *, page_size: int = 500) -> list[dict]:
    """从 docx 链接解析 document_id，分页读取全部正文块，返回块序列。

    返回的 list[dict] 原样交给 doc_parser.extract 解析；不含任何业务语义。
    """
    document_id = parse_docx_url(docx_url)
    if not document_id:
        raise FeishuError(f"read_docx 无法从 URL 解析 document_id: {docx_url!r}")
    url = f"{_BASE}/docx/v1/documents/{document_id}/blocks"
    blocks: list[dict] = []
    page_token = None
    while True:
        params = {"page_size": page_size}
        if page_token:
            params["page_token"] = page_token
        data = _get_json(url, params=params, ctx=f"read_docx(document_id={document_id})")
        body = data.get("data") or {}
        for blk in body.get("items") or []:
            if isinstance(blk, dict):
                blocks.append(blk)
        if body.get("has_more") and body.get("page_token"):
            page_token = body["page_token"]
            continue
        break
    return blocks


# ── 下载附件 ──────────────────────────────────────────────────────────────────

def download_attachment(file_token: str, *, extra=None) -> bytes:
    """下载 bitable 附件字节。

    bitable 附件须走 drive medias 接口，并带 `extra` 指明所属 app/table/record，
    否则 403。`extra` 可传 dict（内部 JSON 序列化）或已序列化字符串。
    """
    if not file_token:
        raise FeishuError("download_attachment 缺少 file_token")
    url = f"{_BASE}/drive/v1/medias/{file_token}/download"
    params = {}
    if extra is not None:
        if isinstance(extra, (dict, list)):
            import json

            params["extra"] = json.dumps(extra, ensure_ascii=False)
        else:
            params["extra"] = str(extra)
    try:
        resp = requests.get(
            url, headers=_headers(), params=params, timeout=_TIMEOUT
        )
    except Exception as e:  # noqa: BLE001
        raise FeishuError(
            f"download_attachment 请求失败(file_token={file_token}): {e}"
        ) from e
    ctype = resp.headers.get("Content-Type", "")
    # 出错时飞书返回 JSON 错误体而非二进制
    if "application/json" in ctype:
        try:
            data = resp.json()
        except Exception:  # noqa: BLE001
            data = {}
        if data.get("code") not in (0, None):
            raise FeishuError(
                f"download_attachment 接口报错(file_token={file_token}): "
                f"code={data.get('code')} msg={data.get('msg')}"
            )
    return resp.content


# ── wiki 知识库 ───────────────────────────────────────────────────────────────

def resolve_wiki_node(node_token: str) -> tuple[str, str]:
    """把 wiki node_token 解析成它实际承载的对象。

    调 `wiki/v2/spaces/get_node`，返回 (obj_type, obj_token)。
    obj_type 形如 docx / sheet / bitable / doc；obj_token 才是去对应 API 用的真实 token。
    失败抛 FeishuError。
    """
    if not node_token:
        raise FeishuError("resolve_wiki_node 缺少 node_token")
    url = f"{_BASE}/wiki/v2/spaces/get_node"
    data = _get_json(url, params={"token": node_token}, ctx=f"resolve_wiki_node({node_token})")
    node = (data.get("data") or {}).get("node") or {}
    obj_type = node.get("obj_type") or ""
    obj_token = node.get("obj_token") or ""
    if not obj_token:
        raise FeishuError(
            f"resolve_wiki_node 未返回 obj_token(node_token={node_token}): {node!r}"
        )
    return obj_type, obj_token


# ── 电子表格 sheet ───────────────────────────────────────────────────────────

def list_sheets(spreadsheet_token: str) -> list[dict]:
    """列出一个电子表格的全部工作表。

    返回 [{sheet_id, title, row_count, col_count}, ...]。失败抛 FeishuError。
    """
    if not spreadsheet_token:
        raise FeishuError("list_sheets 缺少 spreadsheet_token")
    url = f"{_BASE}/sheets/v3/spreadsheets/{spreadsheet_token}/sheets/query"
    data = _get_json(url, ctx=f"list_sheets({spreadsheet_token})")
    out: list[dict] = []
    for s in (data.get("data") or {}).get("sheets") or []:
        if not isinstance(s, dict):
            continue
        grid = s.get("grid_properties") or {}
        out.append({
            "sheet_id": s.get("sheet_id", ""),
            "title": s.get("title", ""),
            "row_count": grid.get("row_count"),
            "col_count": grid.get("column_count"),
        })
    return out


def read_sheet_values(
    spreadsheet_token: str,
    sheet_id: str,
    *,
    rng: str | None = None,
) -> list[list]:
    """读电子表格某工作表的单元格矩阵（行优先）。

    `valueRenderOption=FormattedValue` 必须——否则 A 列超链接、B 列附件结构取不到，
    只会得到纯文本。`rng` 形如 "A1:Z200"；缺省时回落整张表第 1 列起。
    返回的每个单元格可能是字符串、None，或富文本/附件 list/dict（原样交给业务层解析）。
    """
    if not spreadsheet_token or not sheet_id:
        raise FeishuError("read_sheet_values 缺少 spreadsheet_token / sheet_id")
    cell_range = f"{sheet_id}!{rng}" if rng else sheet_id
    url = f"{_BASE}/sheets/v2/spreadsheets/{spreadsheet_token}/values/{cell_range}"
    data = _get_json(
        url,
        params={"valueRenderOption": "FormattedValue"},
        ctx=f"read_sheet_values({spreadsheet_token}!{sheet_id})",
    )
    value_range = (data.get("data") or {}).get("valueRange") or {}
    values = value_range.get("values")
    return values if isinstance(values, list) else []


def download_media(file_token: str) -> bytes:
    """下载云空间媒体（电子表格附件等），无需 bitable 的 extra 上下文。

    与 download_attachment 同接口，但 sheet 附件裸下载即可（实测 200）。
    出错时飞书返回 JSON 错误体，校验后抛 FeishuError。
    """
    if not file_token:
        raise FeishuError("download_media 缺少 file_token")
    url = f"{_BASE}/drive/v1/medias/{file_token}/download"
    try:
        # 附件可能是数 MB 的 zip，给足下载超时（独立于接口默认 _TIMEOUT）。
        resp = requests.get(url, headers=_headers(), timeout=120)
    except Exception as e:  # noqa: BLE001
        raise FeishuError(
            f"download_media 请求失败(file_token={file_token}): {e}"
        ) from e
    ctype = resp.headers.get("Content-Type", "")
    if "application/json" in ctype:
        try:
            data = resp.json()
        except Exception:  # noqa: BLE001
            data = {}
        if data.get("code") not in (0, None):
            raise FeishuError(
                f"download_media 接口报错(file_token={file_token}): "
                f"code={data.get('code')} msg={data.get('msg')}"
            )
    return resp.content
