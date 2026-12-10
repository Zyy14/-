#!/usr/bin/env python3
"""
售后表：本批总表里已经确定有问题的料。

收入：
  - 是否有效/是否可用 = 否/不可用（缺料、空文件夹、过期、注销吊销、法人不符等）
  - 邓白氏已跑但无有效 9 位码（相似异常 / 未找到 / 失败等）
不收入：
  - 待人工排查（仍在人工查询表）
  - 有效/可用且已有邓白氏码
"""

from __future__ import annotations

import argparse
import re
import sys
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from duns_fields import normalize_flag

OUT_HEADERS = [
    "批次", "压缩包", "姓名", "身份证号", "公司名称", "统一社会信用代码",
    "是否有效", "异常备注", "邓白氏状态", "邓白氏备注", "DUNS编码",
    "异常大类", "异常原因",
]

DUNS_FAIL = {
    "相似异常", "未找到组织", "名称不匹配", "失败", "提交未跳转",
    "待人工审查", "地址不匹配", "待人工检查",
}


def _find_col(headers, *names):
    for i, h in enumerate(headers):
        if h and str(h).strip() in names:
            return i + 1
    return None


def _cell(ws, r, col) -> str:
    if not col:
        return ""
    v = ws.cell(r, col).value
    return "" if v is None else str(v).strip()


def _duns(val: str) -> str:
    d = re.sub(r"\D", "", str(val or ""))
    return d if len(d) == 9 else ""


def _usable_flag(row: dict) -> str:
    return str(row.get("是否有效") or row.get("是否可用") or "").strip()


def _is_yes(flag: str) -> bool:
    return flag in ("是", "可用")


def _is_no(flag: str) -> bool:
    return flag in ("否", "不可用")


def classify(row: dict) -> tuple[str, str] | None:
    usable = _usable_flag(row)
    note = row["异常备注"]
    duns_st = row["邓白氏状态"]
    duns = _duns(row["DUNS编码"]) or _duns(row["邓白氏备注"])

    if usable == "待人工排查":
        return None
    if _is_yes(usable) and duns:
        return None
    if _is_yes(usable) and not duns_st and not duns:
        return None  # 还没跑邓白氏

    if "空文件夹" in note:
        return "证件异常", note or "空文件夹"
    if "料子不全" in note:
        return "证件异常", note or "料子不全"
    if "过期" in note or row.get("是否过期") == "是":
        return "证件异常", note or "身份证已过期"
    if any(k in note for k in ("注销", "吊销", "撤销", "清算", "登记状态异常")):
        return "工商状态异常", note
    if "法人" in note and "不符" in note:
        return "法人不符", note
    if "风险排查命中" in note:
        return "硬风险", note
    if duns_st in DUNS_FAIL or (_is_yes(usable) and duns_st and not duns):
        return f"邓白氏{duns_st or '未出码'}", row["邓白氏备注"] or duns_st or note
    if _is_no(usable):
        return "其他不可用", note or "不可用"
    return None


def export_aftersales(excel_path: Path, output_path: Path, tag: str = "") -> dict:
    try:
        from finalize_usable import finalize_usable_flags

        finalize_usable_flags(excel_path)
    except Exception:
        pass

    wb = load_workbook(excel_path, data_only=True)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {str(h).strip(): i + 1 for i, h in enumerate(headers) if h}

    rows_out = []
    for r in range(2, ws.max_row + 1):
        row = {
            "批次": tag or _cell(ws, r, idx.get("数据来源")),
            "压缩包": _cell(ws, r, idx.get("压缩包")),
            "姓名": _cell(ws, r, idx.get("姓名")),
            "身份证号": _cell(ws, r, idx.get("身份证号")),
            "公司名称": _cell(ws, r, idx.get("公司名称")),
            "统一社会信用代码": _cell(ws, r, idx.get("统一社会信用代码")),
            "是否有效": _cell(ws, r, idx.get("是否有效") or idx.get("是否可用")),
            "是否可用": _cell(ws, r, idx.get("是否可用") or idx.get("是否有效")),
            "异常备注": _cell(ws, r, idx.get("异常备注")),
            "邓白氏状态": _cell(ws, r, idx.get("邓白氏状态") or idx.get("状态")),
            "邓白氏备注": _cell(ws, r, idx.get("邓白氏备注")),
            "DUNS编码": _cell(ws, r, idx.get("DUNS编码") or idx.get("邓白氏编码")),
            "是否过期": _cell(ws, r, idx.get("是否过期")),
        }
        hit = classify(row)
        if not hit:
            continue
        row["异常大类"], row["异常原因"] = hit
        raw_flag = row.get("是否有效") or row.get("是否可用") or ""
        row["是否有效"] = raw_flag if raw_flag == "待人工排查" else normalize_flag(raw_flag)
        rows_out.append(row)
    wb.close()

    out = Workbook()
    ows = out.active
    ows.title = "售后异常明细"
    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="C00000", end_color="C00000", fill_type="solid")
    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    for i, h in enumerate(OUT_HEADERS, 1):
        cell = ows.cell(1, i, h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin
    widths = [12, 22, 10, 20, 36, 22, 10, 40, 14, 28, 14, 16, 40]
    for i, w in enumerate(widths, 1):
        ows.column_dimensions[get_column_letter(i)].width = w
    ows.freeze_panes = "A2"

    for r_i, row in enumerate(rows_out, 2):
        for c_i, h in enumerate(OUT_HEADERS, 1):
            cell = ows.cell(r_i, c_i, row.get(h, ""))
            cell.font = Font(name="微软雅黑", size=10)
            cell.border = thin
            cell.alignment = Alignment(vertical="center", wrap_text=True)

    if rows_out:
        ows.auto_filter.ref = f"A1:{get_column_letter(len(OUT_HEADERS))}{len(rows_out) + 1}"

    summary = out.create_sheet("异常大类统计", 0)
    counts = Counter(r["异常大类"] for r in rows_out)
    summary.cell(1, 1, "异常大类")
    summary.cell(1, 2, "条数")
    for i, (k, n) in enumerate(counts.most_common(), 2):
        summary.cell(i, 1, k)
        summary.cell(i, 2, n)
    summary.cell(len(counts) + 2, 1, "合计")
    summary.cell(len(counts) + 2, 2, len(rows_out))

    output_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(output_path)
    out.close()
    return {"count": len(rows_out), "by_class": dict(counts), "path": str(output_path)}


def main():
    parser = argparse.ArgumentParser(description="从本批总表导出售后异常表")
    parser.add_argument("--excel", required=True, help="证件信息 或 证件信息_外部验证")
    parser.add_argument("--tag", default="", help="批次，如 第三批")
    parser.add_argument("--output", default=None)
    args = parser.parse_args()

    base = Path(__file__).parent
    excel = Path(args.excel)
    if not excel.is_absolute():
        excel = base / excel
    if not excel.exists():
        print(f"❌ 表不存在: {excel}")
        sys.exit(1)

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    tag = (args.tag or "").strip()
    tag_part = f"{tag}_" if tag else ""
    output = Path(args.output) if args.output else base / "output" / f"售后异常_{tag_part}{ts}.xlsx"
    if not output.is_absolute():
        output = base / output

    stats = export_aftersales(excel, output, tag=tag)
    print(f"售后 {stats['count']} 行 → {stats['path']}")
    for k, n in stats["by_class"].items():
        print(f"  {k}: {n}")


if __name__ == "__main__":
    main()
