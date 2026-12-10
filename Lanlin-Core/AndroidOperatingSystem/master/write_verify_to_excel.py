#!/usr/bin/env python3
"""将企查查验证结果写入 Excel 的新列

【暂时停用】依赖企查查 API 结果；企查查恢复后再用。
"""

# 暂时不使用企查查相关回写
QCC_ENABLED = False

import argparse
import json
from datetime import datetime
from pathlib import Path

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

if not QCC_ENABLED:
    print("⏸ 企查查结果回写已暂时停用（write_verify_to_excel.QCC_ENABLED = False）")
    raise SystemExit(0)

parser = argparse.ArgumentParser(description="把企查查匹配结果写回 Excel")
parser.add_argument("--excel", required=True, help="原始 OCR Excel")
parser.add_argument("--json", required=True, help="qcc_verify 输出的 JSON")
parser.add_argument("--output", default=None, help="输出路径（默认 output/证件信息_已验证_时间戳.xlsx）")
args = parser.parse_args()

base_dir = Path(__file__).parent

excel_path = Path(args.excel)
if not excel_path.is_absolute():
    excel_path = base_dir / excel_path
result_path = Path(args.json)
if not result_path.is_absolute():
    result_path = base_dir / result_path

with open(result_path) as f:
    verify_results = json.load(f)

verify_map = {r["row"]: r for r in verify_results}

wb = openpyxl.load_workbook(str(excel_path))
ws = wb.active

last_col = ws.max_column
new_col = last_col + 1

header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
data_align = Alignment(vertical="center")
thin_border = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"), bottom=Side(style="thin"),
)

cell = ws.cell(row=1, column=new_col, value="企查查验证")
cell.font = header_font
cell.fill = header_fill
cell.alignment = header_align
cell.border = thin_border

ws.column_dimensions[get_column_letter(new_col)].width = 14

verified = 0
failed = 0
for r in range(2, ws.max_row + 1):
    if r in verify_map:
        v = verify_map[r]
        status = v["status"]
        cell = ws.cell(row=r, column=new_col, value=status)
        if "匹配" in status:
            cell.fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
            verified += 1
        elif "不匹配" in status:
            cell.fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
            failed += 1
    else:
        cell = ws.cell(row=r, column=new_col, value="未验证")
        cell.fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")

    cell.font = Font(name="微软雅黑", size=10)
    cell.alignment = data_align
    cell.border = thin_border

if ws.auto_filter.ref:
    ws.auto_filter.ref = f"A1:{get_column_letter(new_col)}{ws.max_row}"

if args.output:
    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = base_dir / output_path
else:
    output_path = base_dir / "output" / f"证件信息_已验证_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

output_path.parent.mkdir(parents=True, exist_ok=True)
wb.save(str(output_path))
print(f"✅ 验证结果已写入: {output_path}")
print(f"   已验证匹配: {verified}")
print(f"   验证不匹配: {failed}")
