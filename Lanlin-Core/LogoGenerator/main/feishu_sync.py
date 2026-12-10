"""飞书电子表格同步模块。

表格列顺序（固定）：
  A: logo说明  B: APPName  C: logo(图片)  D: logo状态  E: logo备注  F: logo mode  G: logo_sessionid
  H: 启动图说明  I: 启动图(图片)  J: 启动图状态  K: 启动图备注
"""
from __future__ import annotations
import os, time
from pathlib import Path
import requests
from dotenv import load_dotenv

load_dotenv(Path(__file__).parent / ".env")

_APP_ID      = os.getenv("FEISHU_APP_ID", "")
_APP_SECRET  = os.getenv("FEISHU_APP_SECRET", "")
_SHEET_TOKEN = os.getenv("FEISHU_SHEET_TOKEN", "F3zgs6am2hdNeptoWHJcXZDdnRb")
_SHEET_ID    = os.getenv("FEISHU_SHEET_ID", "78d029")
_BASE        = "https://open.feishu.cn/open-apis"

# 列索引（0-based）
COL_LOGO_DESC, COL_APP_NAME, COL_LOGO_IMG, COL_LOGO_STATUS, COL_LOGO_NOTE, COL_LOGO_MODE, COL_LOGO_SESSION = 0, 1, 2, 3, 4, 5, 6
COL_SPLASH_DESC, COL_SPLASH_IMG, COL_SPLASH_STATUS, COL_SPLASH_NOTE = 7, 8, 9, 10

_TOTAL_COLS = 11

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
    """读取表格所有数据行（跳过表头），返回结构化列表。"""
    resp = requests.get(
        f"{_BASE}/sheets/v2/spreadsheets/{_SHEET_TOKEN}/values/{_SHEET_ID}!A:K",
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
            "logo_img":     row[COL_LOGO_IMG],
            "logo_status":  row[COL_LOGO_STATUS],
            "logo_note":    row[COL_LOGO_NOTE],
            "logo_mode":    row[COL_LOGO_MODE],
            "logo_session": row[COL_LOGO_SESSION],
            "splash_desc":  row[COL_SPLASH_DESC],
            "splash_img":   row[COL_SPLASH_IMG],
            "splash_status":row[COL_SPLASH_STATUS],
            "splash_note":  row[COL_SPLASH_NOTE],
        })
    return [r for r in result if r["logo_desc"] or r["logo_session"] or r["app_name"]]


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


def get_pending_app_names() -> list[dict]:
    """读取有效待处理的 app_name 行：B列有名字 + A列为空 + D列为空（未生成过）。
    返回 [{"row_num": int, "app_name": str}, ...]
    """
    result = []
    for r in read_all_rows():
        app_name = r["app_name"]
        if not app_name or not str(app_name).strip():
            continue
        if r["logo_desc"] or r["logo_status"]:
            continue
        result.append({"row_num": r["row_num"], "app_name": str(app_name).strip()})
    return result


# ── 图片写入 ──────────────────────────────────────────────────────────────────

def write_image_to_cell(image_path: Path, cell: str) -> bool:
    """将图片写入指定单元格（单元格内图片，非浮动）。
    cell 格式：C2（不含 sheet_id）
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

    使用飞书 values_append 接口，由服务端决定追加位置，避免并发时的行号竞争。
    响应中 updatedRange 格式为 sheetId!A{row}:K{row}，从中解析行号。
    """
    import re as _re
    data = requests.post(
        f"{_BASE}/sheets/v2/spreadsheets/{_SHEET_TOKEN}/values_append",
        headers=_headers(),
        json={
            "valueRange": {
                "range": f"{_SHEET_ID}!A1:K1",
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
    """原子追加一行 LOGO 数据，再写入图片到 C 列，返回行号；失败返回 None。"""
    row = [""] * _TOTAL_COLS
    row[COL_LOGO_DESC]    = f"{logo.get('style_name', '')} | {logo.get('character', '')} | {logo.get('id', '')}"
    row[COL_APP_NAME]     = logo.get("app_name", "")
    row[COL_LOGO_STATUS]  = STATUS_PENDING
    row[COL_LOGO_NOTE]    = logo.get("note", "")
    row[COL_LOGO_MODE]    = mode
    row[COL_LOGO_SESSION] = session_id

    row_num = _append_row(row)
    if row_num is None:
        return None

    write_image_to_cell(image_path, f"C{row_num}")
    return row_num


def fill_logo_row(row_num: int, logo: dict, image_path: Path, session_id: str, mode: str = "") -> bool:
    """回填已有行（有 app_name 的行）的 LOGO 数据，写入图片到 C 列。"""
    app_name = logo.get("app_name", "")
    desc_parts = [logo.get('style_name', ''), logo.get('character', ''), logo.get('id', '')]
    if app_name:
        desc_parts.append(app_name)
    logo_desc = " | ".join(p for p in desc_parts if p)

    # 只回填 A、D、E、F、G 列，不覆盖 B 列（app_name 用户已填）
    if not _write_range(f"{_SHEET_ID}!A{row_num}:A{row_num}", [[logo_desc]]):
        return False
    if not _write_range(f"{_SHEET_ID}!D{row_num}:G{row_num}", [[
        STATUS_PENDING, logo.get("note", ""), mode, session_id
    ]]):
        return False
    write_image_to_cell(image_path, f"C{row_num}")
    return True


def update_splash_in_row(row_num: int, splash: dict, image_path: Path) -> bool:
    """在已有行的启动图列（H:K）回填文字数据，再写入图片到 I 列。"""
    row = [""] * 4
    row[0] = f"{splash.get('variant', '')} | {splash.get('id', '')}"
    row[2] = STATUS_PENDING
    row[3] = splash.get("note", "")
    if not _write_range(f"{_SHEET_ID}!H{row_num}:K{row_num}", [row]):
        return False
    write_image_to_cell(image_path, f"I{row_num}")
    return True


# ── 调试入口 ──────────────────────────────────────────────────────────────────

if __name__ == "__main__":
    import json
    print("读取飞书表格...")
    rows = read_all_rows()
    print(f"共 {len(rows)} 条数据行")
    for r in rows[:5]:
        print(f"  行{r['row_num']}: {r['logo_desc']} | app_name={r['app_name']} | 状态={r['logo_status']} | session={r['logo_session']}")
    print()
    pending = get_pending_app_names()
    print(f"待处理 app_name: {len(pending)} 条")
    for p in pending:
        print(f"  行{p['row_num']}: {p['app_name']}")
