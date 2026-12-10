#!/usr/bin/env python3
"""
第二部分 · 导出外部查询清单
从 OCR 结果表中筛「可用」料子，生成仅含：
  统一社会信用代码 / 公司名称 / 法定代表人
供外部企查查批量查询。
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from duns_fields import flag_is_yes


def _find_col(headers: list, *names: str) -> int | None:
    for i, h in enumerate(headers):
        if h and str(h).strip() in names:
            return i  # 0-based
    return None


def export_query_list(excel_path: Path, output_path: Path, usable_only: bool = True) -> tuple[int, Path]:
    wb = load_workbook(excel_path)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]

    col_code = _find_col(headers, "统一社会信用代码")
    col_company = _find_col(headers, "公司名称")
    col_legal = _find_col(headers, "法定代表人")
    col_usable = _find_col(headers, "是否有效", "是否可用")

    if col_code is None or col_company is None:
        raise SystemExit(f"源表缺少必要列。表头={headers}")

    out = Workbook()
    ows = out.active
    ows.title = "待查询"
    out_headers = ["统一社会信用代码", "公司名称", "法定代表人"]
    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    for i, h in enumerate(out_headers, 1):
        cell = ows.cell(1, i, h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin
    for i, w in enumerate([22, 36, 14], 1):
        ows.column_dimensions[get_column_letter(i)].width = w
    ows.freeze_panes = "A2"

    count = 0
    seen_codes: set[str] = set()
    for r in range(2, ws.max_row + 1):
        if usable_only and col_usable is not None:
            usable = str(ws.cell(r, col_usable + 1).value or "")
            if not flag_is_yes(usable):
                continue

        code = str(ws.cell(r, col_code + 1).value or "").strip()
        company = str(ws.cell(r, col_company + 1).value or "").strip()
        legal = ""
        if col_legal is not None:
            legal = str(ws.cell(r, col_legal + 1).value or "").strip()

        if not code and not company:
            continue
        # 按信用代码去重（无代码则按公司名）
        key = code.upper() if code else company
        if key in seen_codes:
            continue
        seen_codes.add(key)

        count += 1
        for i, v in enumerate([code, company, legal], 1):
            cell = ows.cell(count + 1, i, v)
            cell.font = Font(name="微软雅黑", size=10)
            cell.border = thin

    ows.auto_filter.ref = f"A1:C{count + 1}" if count else "A1:C1"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    out.save(output_path)
    wb.close()
    return count, output_path


def main():
    parser = argparse.ArgumentParser(description="导出外部企查查查询清单（三列）")
    parser.add_argument("--excel", required=True, help="OCR 结果表，如 output/证件信息_xxxx.xlsx")
    parser.add_argument("--output", default=None, help="输出路径（默认 output/待查询企业_时间戳.xlsx）")
    parser.add_argument("--all", action="store_true", help="导出全部有信用代码的行（默认仅「是否有效=是」）")
    args = parser.parse_args()

    base = Path(__file__).parent
    excel = Path(args.excel)
    if not excel.is_absolute():
        excel = base / excel
    if not excel.exists():
        print(f"❌ 文件不存在: {excel}")
        sys.exit(1)

    if args.output:
        output = Path(args.output)
        if not output.is_absolute():
            output = base / output
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = base / "output" / f"待查询企业_{ts}.xlsx"

    n, path = export_query_list(excel, output, usable_only=not args.all)
    print(f"✅ 已导出待查询清单: {path}")
    print(f"   企业数: {n}（{'全部' if args.all else '仅是否有效=是'}）")
    print("   列: 统一社会信用代码 / 公司名称 / 法定代表人")


if __name__ == "__main__":
    main()
