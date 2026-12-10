"""飞书电子表格同步模块（新表「设计批量生产记录表2.0」）。

与旧 feishu_sync.py 接口签名一致（鸭子类型），供 logo_workflow 运行时切换 DAO。
本表每行含「主题」列（C），用于 /batch 多主题批量生成。

表格列顺序（固定）：
  A: logo说明  B: APPName  C: 主题  D: logo(图片)  E: logo状态  F: 产品文档
  G: logo备注  H: logo mode  I: logo_sessionid
  J: 启动图说明  K: 启动图(图片)  L: 启动图状态  M: 启动图备注

与旧表差异：
  - 新增 C 列「主题」（人工填，cartoon/beauty/fruit/word）
  - 新增 F 列「产品文档」（人工填，仅 beauty 主题生效）
  - 图片写入 D 列（旧表写 C 列）
  - 启动图（splash）列为 J–M（旧表 H–K）；J–M 需在飞书端手工加表头
"""
from __future__ import annotations
import os, time
from pathlib import Path
import requests
from dotenv import load_dotenv
from utils.logger import logger

load_dotenv(Path(__file__).parent / ".env")

_APP_ID      = os.getenv("FEISHU_APP_ID", "")
_APP_SECRET  = os.getenv("FEISHU_APP_SECRET", "")
_SHEET_TOKEN = os.getenv("FEISHU_SHEET2_TOKEN", "I56ks25ylhdd0gtB8akcuXhQnHk")
_SHEET_ID    = os.getenv("FEISHU_SHEET2_ID", "421551")
_BASE        = "https://open.feishu.cn/open-apis"

# 列索引（0-based）
# F 列（COL_PRODUCT_DOC）为产品文档 URL（人工填，用于 beauty 主题按产品定制），
# 插入在 E(状态) 之后，原 备注/mode/session 顺延到 G/H/I。
COL_LOGO_DESC, COL_APP_NAME, COL_THEME, COL_LOGO_IMG, COL_LOGO_STATUS, \
    COL_PRODUCT_DOC, COL_LOGO_NOTE, COL_LOGO_MODE, COL_LOGO_SESSION = 0, 1, 2, 3, 4, 5, 6, 7, 8
# 启动图列（J–M）：与旧表 H–K 语义一致
COL_SPLASH_DESC, COL_SPLASH_IMG, COL_SPLASH_STATUS, COL_SPLASH_NOTE = 9, 10, 11, 12

_TOTAL_COLS = 13

# 合法主题白名单（与 logo_workflow._get_theme_config 一致）
_VALID_THEMES = {"cartoon", "beauty", "fruit", "word"}

STATUS_PENDING  = "待审核"
STATUS_APPROVED = "已通过"
STATUS_REJECTED = "已拒绝"

_token_cache: dict = {}


# ── Auth ──────────────────────────────────────────────────────────────────────

def _get_token() -> str:
    now = time.time()
    if _token_cache.get("token") and now < _token_cache.get("expire", 0) - 60:
        return _token_cache["token"]
    data = requests.post(
        f"{_BASE}/auth/v3/tenant_access_token/internal",
        json={"app_id": _APP_ID, "app_secret": _APP_SECRET},
        timeout=10,
    ).json()
    _token_cache["token"] = data["tenant_access_token"]
    _token_cache["expire"] = now + data.get("expire", 7200)
    return _token_cache["token"]


def _headers() -> dict:
    return {"Authorization": f"Bearer {_get_token()}"}


# ── 读取 ──────────────────────────────────────────────────────────────────────

def read_all_rows() -> list[dict]:
    """读取表格所有数据行（跳过表头），返回结构化列表（含 theme 与 splash 列）。"""
    resp = requests.get(
        f"{_BASE}/sheets/v2/spreadsheets/{_SHEET_TOKEN}/values/{_SHEET_ID}!A:M",
        headers=_headers(), timeout=15,
    ).json()
    rows = resp["data"]["valueRange"]["values"]
    result = []
    for i, row in enumerate(rows[1:], start=2):
        while len(row) < _TOTAL_COLS:
            row.append(None)
        result.append({
            "row_num":      i,
            "logo_desc":    row[COL_LOGO_DESC],
            "app_name":     row[COL_APP_NAME],
            "theme":        row[COL_THEME],
            "logo_img":     row[COL_LOGO_IMG],
            "logo_status":  row[COL_LOGO_STATUS],
            "logo_note":    row[COL_LOGO_NOTE],
            "logo_mode":    row[COL_LOGO_MODE],
            "logo_session": row[COL_LOGO_SESSION],
            "product_doc":  row[COL_PRODUCT_DOC],
            "splash_desc":  row[COL_SPLASH_DESC],
            "splash_img":   row[COL_SPLASH_IMG],
            "splash_status":row[COL_SPLASH_STATUS],
            "splash_note":  row[COL_SPLASH_NOTE],
        })
    # 保留任一关键列非空的行；theme 也计入，使「只填主题、未填 APPName」的行不被丢弃
    return [r for r in result
            if r["logo_desc"] or r["logo_session"] or r["app_name"] or r["theme"]]


def get_approved_logos(session_id: str) -> list[dict]:
    return [r for r in read_all_rows()
            if r["logo_session"] == session_id and r["logo_status"] == STATUS_APPROVED]


def get_approved_splashes(session_id: str) -> list[dict]:
    return [r for r in read_all_rows()
            if r["logo_session"] == session_id and r["splash_status"] == STATUS_APPROVED]


def find_row_by_logo_id(session_id: str, logo_id: str) -> int | None:
    """根据 session_id + logo_id 找行号（logo_desc 末尾含 logo_id）。"""
    for r in read_all_rows():
        if r["logo_session"] == session_id and r["logo_desc"] and logo_id in r["logo_desc"]:
            return r["row_num"]
    return None


def get_pending_app_rows() -> dict:
    """读取有效待处理行 + 跳过行。

    有效行条件：A 列为空 + E 列为空（未生成过）。APPName（B 列）非必填：
    留空时生成无文字 logo，回填仍写回该行。
    在候选行基础上校验主题：
      - 主题为空 → skipped，reason="主题为空"
      - 主题非法（不在白名单）→ skipped，reason="非法主题: xxx"
      - 主题合法 → valid（app_name 可为空字符串）
    返回 {"valid": [{row_num, app_name, theme}, ...],
          "skipped": [{row_num, app_name, reason}, ...]}
    """
    valid: list[dict] = []
    skipped: list[dict] = []
    for r in read_all_rows():
        # 已生成过（A 列或 E 列有内容）→ 静默跳过
        if r["logo_desc"] or r["logo_status"]:
            continue
        # APPName 非必填：留空则以空字符串参与生成（无文字 logo）
        app_name = str(r["app_name"]).strip() if r["app_name"] else ""
        theme = (str(r["theme"]).strip() if r["theme"] else "")
        product_doc = str(r["product_doc"]).strip() if r["product_doc"] else ""
        if not theme:
            skipped.append({"row_num": r["row_num"], "app_name": app_name, "reason": "主题为空"})
            continue
        if theme not in _VALID_THEMES:
            skipped.append({"row_num": r["row_num"], "app_name": app_name,
                            "reason": f"非法主题: {theme}"})
            continue
        valid.append({"row_num": r["row_num"], "app_name": app_name, "theme": theme,
                      "product_doc": product_doc})
    return {"valid": valid, "skipped": skipped}


def read_doc_content(url: str) -> str | None:
    """读取飞书云文档正文纯文本，供 beauty 主题按产品定制提炼主题摘要。

    入参 url 取自表格 F 列 product_doc（人工填的飞书文档链接）。
    支持两类 URL：
      - .../docx/{doc_id}  → docx raw_content
      - .../wiki/{node_token} → 先取 obj_token（obj_type=="docx"）再走 docx raw_content
    URL 为空 / HTTP code 非 0 / 异常 / 无法识别 → 记录告警日志并返回 None。
    """
    import re as _re
    if not url or not str(url).strip():
        return None
    url = str(url).strip()
    logger.info(f"开始读取产品文档: {url}")

    def _docx_raw(doc_id: str) -> str | None:
        try:
            data = requests.get(
                f"{_BASE}/docx/v1/documents/{doc_id}/raw_content",
                headers=_headers(), timeout=15,
            ).json()
        except Exception as e:
            logger.warning(f"读取文档失败（异常）: {e} | doc_id={doc_id}")
            return None
        if data.get("code") != 0:
            logger.warning(f"读取文档失败: code={data.get('code')} msg={data.get('msg')} | doc_id={doc_id}")
            return None
        content = data.get("data", {}).get("content")
        if not content or not content.strip():
            logger.warning(f"文档读取成功但正文为空: doc_id={doc_id}")
            return None
        logger.info(f"文档读取成功: doc_id={doc_id}, 正文长度={len(content)}")
        return content

    m = _re.search(r"/docx/([A-Za-z0-9]+)", url)
    if m:
        return _docx_raw(m.group(1))

    m = _re.search(r"/wiki/([A-Za-z0-9]+)", url)
    if m:
        node_token = m.group(1)
        try:
            data = requests.get(
                f"{_BASE}/wiki/v2/spaces/get_node",
                headers=_headers(), params={"token": node_token}, timeout=15,
            ).json()
        except Exception as e:
            logger.warning(f"读取 wiki 节点失败（异常）: {e} | token={node_token}")
            return None
        if data.get("code") != 0:
            logger.warning(f"读取 wiki 节点失败: code={data.get('code')} msg={data.get('msg')} | token={node_token}")
            return None
        node = data.get("data", {}).get("node", {})
        obj_type = node.get("obj_type")
        obj_token = node.get("obj_token")
        if obj_type == "docx" and obj_token:
            return _docx_raw(obj_token)
        logger.warning(f"wiki 节点非 docx 类型，暂不支持: obj_type={obj_type} | token={node_token}")
        return None

    logger.warning(f"无法识别的文档 URL: {url}")
    return None


# ── 图片写入 ──────────────────────────────────────────────────────────────────

def write_image_to_cell(image_path: Path, cell: str) -> bool:
    """将图片写入指定单元格（单元格内图片，非浮动）。
    cell 格式：D2（不含 sheet_id）
    """
    import base64
    image_bytes = image_path.read_bytes()
    b64 = base64.b64encode(image_bytes).decode()
    range_str = f"{_SHEET_ID}!{cell}:{cell}"
    data = requests.post(
        f"{_BASE}/sheets/v2/spreadsheets/{_SHEET_TOKEN}/values_image",
        headers={**_headers(), "Content-Type": "application/json"},
        json={"range": range_str, "image": b64, "name": image_path.name},
        timeout=60,
    ).json()
    if data.get("code") != 0:
        print(f"   ⚠️  图片写入失败: {data.get('msg')} | {image_path.name}")
        return False
    return True


# ── 写入 ──────────────────────────────────────────────────────────────────────

def _write_range(range_str: str, values: list[list]) -> bool:
    data = requests.put(
        f"{_BASE}/sheets/v2/spreadsheets/{_SHEET_TOKEN}/values",
        headers=_headers(),
        json={"valueRange": {"range": range_str, "values": values}},
        timeout=15,
    ).json()
    if data.get("code") != 0:
        print(f"   ⚠️  写入飞书失败: {data.get('msg')}")
        return False
    return True


def _append_row(values: list) -> int | None:
    """原子追加一行，返回实际写入的行号；失败返回 None。

    响应中 updatedRange 格式为 sheetId!A{row}:M{row}，从中解析行号。
    """
    import re as _re
    data = requests.post(
        f"{_BASE}/sheets/v2/spreadsheets/{_SHEET_TOKEN}/values_append",
        headers=_headers(),
        json={
            "valueRange": {
                "range": f"{_SHEET_ID}!A1:M1",
                "values": [values],
            }
        },
        timeout=15,
    ).json()
    if data.get("code") != 0:
        print(f"   ⚠️  追加行失败: {data.get('msg')}")
        return None
    updated = data.get("data", {}).get("updates", {}).get("updatedRange", "")
    m = _re.search(r":?[A-Z]+(\d+)$", updated)
    return int(m.group(1)) if m else None


def append_logo_row(logo: dict, image_path: Path, session_id: str, mode: str = "") -> int | None:
    """原子追加一行 LOGO 数据，再写入图片到 D 列，返回行号；失败返回 None。

    batch 流程行均由人工预填（B/C 已有值），故实际走 fill_logo_row；
    此函数为接口对齐保留，新建行时会写入 app_name 与（若有）theme。
    """
    row = [""] * _TOTAL_COLS
    row[COL_LOGO_DESC]    = f"{logo.get('style_name', '')} | {logo.get('character', '')} | {logo.get('id', '')}"
    row[COL_APP_NAME]     = logo.get("app_name", "")
    row[COL_THEME]        = logo.get("theme", "")
    row[COL_LOGO_STATUS]  = STATUS_PENDING
    row[COL_LOGO_NOTE]    = logo.get("note", "")
    row[COL_LOGO_MODE]    = mode
    row[COL_LOGO_SESSION] = session_id

    row_num = _append_row(row)
    if row_num is None:
        return None

    write_image_to_cell(image_path, f"D{row_num}")
    return row_num


def fill_logo_row(row_num: int, logo: dict, image_path: Path, session_id: str, mode: str = "") -> bool:
    """回填已有行（人工已填 B 列 app_name + C 列主题）的 LOGO 数据，写入图片到 D 列。

    只回填 A、E、G、H、I 列，不覆盖 B 列 app_name、C 列主题、F 列产品文档（均人工填）。
    """
    app_name = logo.get("app_name", "")
    desc_parts = [logo.get('style_name', ''), logo.get('character', ''), logo.get('id', '')]
    if app_name:
        desc_parts.append(app_name)
    logo_desc = " | ".join(p for p in desc_parts if p)

    # A 列：logo说明
    if not _write_range(f"{_SHEET_ID}!A{row_num}:A{row_num}", [[logo_desc]]):
        return False
    # E 列：状态（单独写，避免覆盖 F 列人工填的产品文档）
    if not _write_range(f"{_SHEET_ID}!E{row_num}:E{row_num}", [[STATUS_PENDING]]):
        return False
    # G:I 列：备注 / mode / session
    if not _write_range(f"{_SHEET_ID}!G{row_num}:I{row_num}", [[
        logo.get("note", ""), mode, session_id
    ]]):
        return False
    write_image_to_cell(image_path, f"D{row_num}")
    return True


def update_splash_in_row(row_num: int, splash: dict, image_path: Path) -> bool:
    """在已有行的启动图列（J:M）回填文字数据，再写入图片到 K 列。"""
    row = [""] * 4
    row[0] = f"{splash.get('variant', '')} | {splash.get('id', '')}"
    row[2] = STATUS_PENDING
    row[3] = splash.get("note", "")
    if not _write_range(f"{_SHEET_ID}!J{row_num}:M{row_num}", [row]):
        return False
    write_image_to_cell(image_path, f"K{row_num}")
    return True


# ── 调试入口 ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    print("读取飞书新表（设计批量生产记录表2.0）...")
    rows = read_all_rows()
    print(f"共 {len(rows)} 条数据行")
    for r in rows[:5]:
        print(f"  行{r['row_num']}: {r['logo_desc']} | app={r['app_name']} | 主题={r['theme']} | 状态={r['logo_status']}")
    print()
    result = get_pending_app_rows()
    print(f"有效待处理: {len(result['valid'])} 条")
    for p in result["valid"]:
        print(f"  行{p['row_num']}: {p['app_name']} [{p['theme']}]")
    print(f"跳过: {len(result['skipped'])} 条")
    for s in result["skipped"]:
        print(f"  行{s['row_num']}: {s['app_name']} — {s['reason']}")
