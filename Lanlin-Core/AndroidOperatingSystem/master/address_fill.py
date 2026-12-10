"""
总表英文地址：家庭/公司 街道·城市·省份·邮编
DeepSeek 优先，失败走 china_address_en 规则兜底。
OCR 的「家庭住址」「公司住所」不改。
"""

from __future__ import annotations

from openpyxl.styles import Alignment, Font
from openpyxl.utils import get_column_letter
from openpyxl.worksheet.worksheet import Worksheet

from china_address_en import (
    deepseek_configured,
    translate_address,
    translate_addresses_deepseek_batch,
    translate_address_rules,
)

HOME_CN = "家庭住址"
HOME_EN = ("家庭住址街道", "家庭住址城市", "家庭住址省份", "家庭住址邮编")
COMPANY_CN = "公司住所"
COMPANY_EN = ("公司住址街道", "公司住址城市", "公司住址省份", "公司住址邮编")
COMPANY_CN_FALLBACKS = ("企查查企业地址", "公司住所", "公司中文地址")
DUNS_COLS = ("DUNS编码", "邓白氏状态", "邓白氏提交时间", "邓白氏备注")
POSTAL_COLS = frozenset({"家庭住址邮编", "公司住址邮编"})
POSTAL_NUMBER_FORMAT = "@"

_HEADER_WIDTH = {
    "家庭住址街道": 36,
    "家庭住址城市": 14,
    "家庭住址省份": 16,
    "家庭住址邮编": 12,
    "公司住址街道": 36,
    "公司住址城市": 14,
    "公司住址省份": 16,
    "公司住址邮编": 12,
    "DUNS编码": 14,
    "邓白氏状态": 12,
    "邓白氏提交时间": 18,
    "邓白氏备注": 36,
}


def format_postal(code) -> str:
    """中国邮编 6 位文本，保留前导 0。"""
    digits = "".join(ch for ch in str(code or "") if ch.isdigit())
    if len(digits) == 6:
        return digits
    if digits.isdigit() and 0 < len(digits) < 6:
        return digits.zfill(6)
    return ""


def write_postal(cell, code) -> None:
    cell.value = format_postal(code)
    cell.number_format = POSTAL_NUMBER_FORMAT


def _headers(ws: Worksheet) -> list:
    return [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]


def _col_map(ws: Worksheet) -> dict[str, int]:
    return {str(h).strip(): i + 1 for i, h in enumerate(_headers(ws)) if h}


def ensure_master_columns(ws: Worksheet) -> dict[str, int]:
    """补齐英文化 / 邓白氏列（旧表没有时追加到末尾）。"""
    from openpyxl.styles import Border, PatternFill, Side

    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    col = _col_map(ws)
    needed = list(HOME_EN) + list(COMPANY_EN) + list(DUNS_COLS)
    for name in needed:
        if name in col:
            continue
        c = ws.max_column + 1
        cell = ws.cell(1, c, name)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin
        ws.column_dimensions[get_column_letter(c)].width = _HEADER_WIDTH.get(name, 16)
        col[name] = c
    return col


def _cell(ws, r, col) -> str:
    if not col:
        return ""
    v = ws.cell(r, col).value
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s in ("-", "—", "None") else s


def _need_fill(ws, r, cols: dict[str, int], en_names: tuple[str, ...]) -> bool:
    return not all(_cell(ws, r, cols.get(n)) for n in en_names)


def _write_en(ws, r, cols: dict[str, int], names: tuple[str, ...], tr: dict) -> None:
    street, city, prov, postal = names
    ws.cell(r, cols[street], tr.get("street_en") or "")
    ws.cell(r, cols[city], tr.get("city_en") or "")
    ws.cell(r, cols[prov], tr.get("province_en") or "")
    write_postal(ws.cell(r, cols[postal]), tr.get("postal_code") or "")
    for n in names:
        cell = ws.cell(r, cols[n])
        cell.font = Font(name="微软雅黑", size=10)
        cell.alignment = Alignment(vertical="center")


def fill_english_addresses(
    ws: Worksheet,
    *,
    use_llm: bool | None = None,
    overwrite: bool = False,
) -> dict:
    """
    按行填家庭/公司英文字段。公司优先企查查地址。
    overwrite=True 时覆盖已有英文（用于按谷歌地图写法重填）。
    返回 {"home": n, "company": n, "engine": str}
    """
    if use_llm is None:
        use_llm = deepseek_configured()

    cols = ensure_master_columns(ws)
    jobs: list[tuple[int, str, tuple[str, ...], str]] = []
    # (row, kind, en_names, cn_address)

    for r in range(2, ws.max_row + 1):
        home_cn = _cell(ws, r, cols.get(HOME_CN))
        if home_cn and (overwrite or _need_fill(ws, r, cols, HOME_EN)):
            jobs.append((r, "home", HOME_EN, home_cn))

        company_cn = ""
        for name in COMPANY_CN_FALLBACKS:
            company_cn = _cell(ws, r, cols.get(name))
            if company_cn:
                break
        if company_cn and (overwrite or _need_fill(ws, r, cols, COMPANY_EN)):
            jobs.append((r, "company", COMPANY_EN, company_cn))

    if not jobs:
        return {"home": 0, "company": 0, "engine": "skip"}

    # 同地址去重
    unique_addr: list[str] = []
    seen: dict[str, int] = {}
    for *_, addr in jobs:
        if addr not in seen:
            seen[addr] = len(unique_addr)
            unique_addr.append(addr)

    engine = "deepseek" if use_llm else "rules"
    payload = [{"address_cn": a} for a in unique_addr]
    translated: list[dict]
    if use_llm:
        try:
            translated = translate_addresses_deepseek_batch(payload)
            # 缺字段用规则补
            for i, tr in enumerate(translated):
                if tr.get("street_en") and tr.get("city_en") and tr.get("province_en") and format_postal(tr.get("postal_code")):
                    continue
                rules = translate_address_rules(unique_addr[i])
                for k in ("street_en", "city_en", "province_en", "postal_code"):
                    if not tr.get(k) and rules.get(k):
                        tr[k] = rules[k]
        except Exception as e:
            print(f"  ⚠ DeepSeek 英化失败，改用规则: {type(e).__name__}: {e}")
            engine = "rules_fallback"
            translated = [translate_address(a, use_llm=False) for a in unique_addr]
    else:
        translated = [translate_address(a, use_llm=False) for a in unique_addr]

    by_addr = {unique_addr[i]: translated[i] for i in range(len(unique_addr))}
    stats = {"home": 0, "company": 0, "engine": engine}
    for r, kind, en_names, addr in jobs:
        _write_en(ws, r, cols, en_names, by_addr.get(addr) or {})
        stats[kind] += 1
    return stats
