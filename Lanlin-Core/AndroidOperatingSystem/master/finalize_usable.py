"""总表「是否有效」终态回写：有邓白氏码才是；其余结论性无码 → 否并记原因。"""

from __future__ import annotations

import re
from pathlib import Path

from openpyxl import load_workbook

from duns_fields import find_usable_col_1based, normalize_flag

# 已跑出结论、但尚无有效码 → 不得保留「是否有效=是」
CONCLUSIVE_NO_CODE = frozenset(
    {
        "相似异常",
        "未找到组织",
        "名称不匹配",
        "失败",
        "提交未跳转",
        "地址不匹配",
        "待人工审查",
        "待人工检查",
        "已提交",
    }
)

# 申请进行中 / 未开始：不改是否有效（留给后续申请当入场资格）
IN_FLIGHT = frozenset({"", "(空)", "未处理", "填写中", "—", "-"})


def _digits9(*vals) -> str:
    for v in vals:
        d = re.sub(r"\D", "", str(v or ""))
        if len(d) == 9:
            return d
    return ""


def _note_tag(status: str) -> str:
    st = status or "无状态"
    return f"未获邓白氏({st})，最终无效"


def finalize_usable_flags(excel_path: str | Path) -> dict:
    """按最终有效口径回写总表。

    - 有 9 位邓白氏码 → 是否有效=是
    - 邓白氏状态属结论性无码 → 是否有效=否，异常备注补「未获邓白氏(…)，最终无效」
    - 未跑/填写中等中间态 → 不动（仍可作申请入场）
    - 「待人工排查」不动
    """
    path = Path(excel_path)
    if not path.is_file():
        raise FileNotFoundError(str(path))

    wb = load_workbook(path)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    col = {str(h).strip(): i + 1 for i, h in enumerate(headers) if h}
    us_c = find_usable_col_1based(headers)
    if not us_c:
        wb.close()
        return {"ok": False, "reason": "无是否有效列", "to_yes": 0, "to_no": 0, "unchanged": 0}

    st_c = col.get("邓白氏状态")
    duns_c = col.get("DUNS编码") or col.get("邓白氏编码")
    rem_c = col.get("邓白氏备注")
    note_c = col.get("异常备注")

    to_yes = to_no = unchanged = 0
    for r in range(2, ws.max_row + 1):
        usable_raw = ws.cell(r, us_c).value
        usable = normalize_flag(usable_raw)
        if usable == "待人工排查":
            unchanged += 1
            continue

        st = str(ws.cell(r, st_c).value or "").strip() if st_c else ""
        duns_val = ws.cell(r, duns_c).value if duns_c else None
        rem_val = ws.cell(r, rem_c).value if rem_c else None
        code = _digits9(duns_val, rem_val)

        if code:
            if usable != "是":
                ws.cell(r, us_c, "是")
                to_yes += 1
            else:
                unchanged += 1
            continue

        if st in CONCLUSIVE_NO_CODE:
            tag = _note_tag(st)
            if usable != "否":
                ws.cell(r, us_c, "否")
                to_no += 1
            else:
                unchanged += 1
            if note_c:
                old = str(ws.cell(r, note_c).value or "").strip()
                if tag not in old and "未获邓白氏" not in old:
                    ws.cell(r, note_c, (old + "; " if old else "") + tag)
            continue

        # 中间态或空状态：不动
        unchanged += 1

    wb.save(path)
    wb.close()
    return {
        "ok": True,
        "excel": str(path),
        "to_yes": to_yes,
        "to_no": to_no,
        "unchanged": unchanged,
    }


def restore_usable_for_retry(excel_path: str | Path, rows: list[int]) -> int:
    """异常重跑前：把指定行是否有效改回「是」，以便再次进入申请池。"""
    path = Path(excel_path)
    wb = load_workbook(path)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    us_c = find_usable_col_1based(headers)
    if not us_c:
        wb.close()
        return 0
    n = 0
    for r in rows:
        if r < 2 or r > ws.max_row:
            continue
        ws.cell(r, us_c, "是")
        n += 1
    wb.save(path)
    wb.close()
    return n
