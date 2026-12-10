#!/usr/bin/env python3
"""将深度验证结果（含企查查状态 + 英文名）写入 Excel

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
    print("⏸ 企查查深度结果回写已暂时停用（write_deep_to_excel.QCC_ENABLED = False）")
    raise SystemExit(0)

parser = argparse.ArgumentParser(description="把企查查深度验证结果写回 Excel")
parser.add_argument("--excel", required=True, help="原始 OCR Excel")
parser.add_argument("--json", required=True, help="qcc_deep_verify 输出的 JSON")
parser.add_argument("--output", default=None, help="输出路径（默认 output/证件信息_深度验证_时间戳.xlsx）")
args = parser.parse_args()

base_dir = Path(__file__).parent

excel_path = Path(args.excel)
if not excel_path.is_absolute():
    excel_path = base_dir / excel_path
json_path = Path(args.json)
if not json_path.is_absolute():
    json_path = base_dir / json_path

with open(json_path) as f:
    verify_results = json.load(f)

verify_map = {r["row"]: r for r in verify_results}

wb = openpyxl.load_workbook(str(excel_path))
ws = wb.active

header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
header_align = Alignment(horizontal="center", vertical="center", wrap_text=True)
data_align = Alignment(vertical="center")
thin_border = Border(
    left=Side(style="thin"), right=Side(style="thin"),
    top=Side(style="thin"), bottom=Side(style="thin"),
)
green_fill = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
red_fill = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
yellow_fill = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")

new_cols = [
    ("企查查状态", 22),
    ("英文名称", 40),
    ("法定代表人", 14),
    ("注册资本", 14),
    ("成立日期", 14),
]

last_col = ws.max_column
for i, (col_name, width) in enumerate(new_cols):
    col_idx = last_col + 1 + i
    cell = ws.cell(row=1, column=col_idx, value=col_name)
    cell.font = header_font
    cell.fill = header_fill
    cell.alignment = header_align
    cell.border = thin_border
    ws.column_dimensions[get_column_letter(col_idx)].width = width

for r in range(2, ws.max_row + 1):
    if r not in verify_map:
        continue
    v = verify_map[r]
    status_label = v.get("status_label", "")

    values = [
        v.get("reg_status", ""),
        v.get("english_name", ""),
        v.get("legal_person", ""),
        v.get("reg_capital", ""),
        v.get("establish_date", ""),
    ]
    for i, value in enumerate(values):
        cell = ws.cell(row=r, column=last_col + 1 + i, value=value)
        cell.font = Font(name="微软雅黑", size=10)
        cell.alignment = data_align
        cell.border = thin_border

    if v.get("is_active"):
        fill = green_fill
    elif "注销" in v.get("reg_status", "") or "吊销" in v.get("reg_status", ""):
        fill = red_fill
    elif "API错误" in status_label or "积分不足" in status_label:
        fill = yellow_fill
    else:
        fill = None

    if fill:
        for c in range(last_col + 1, last_col + 6):
            ws.cell(row=r, column=c).fill = fill

ws.freeze_panes = "A2"
total_cols = last_col + len(new_cols)
ws.auto_filter.ref = f"A1:{get_column_letter(total_cols)}{ws.max_row}"

if args.output:
    output_path = Path(args.output)
    if not output_path.is_absolute():
        output_path = base_dir / output_path
else:
    output_path = base_dir / "output" / f"证件信息_深度验证_{datetime.now().strftime('%Y%m%d_%H%M%S')}.xlsx"

output_path.parent.mkdir(parents=True, exist_ok=True)
wb.save(str(output_path))
print(f"✅ Excel 已保存: {output_path}")
print("   企查查状态列: 绿色=存续/在业, 红色=注销/吊销, 黄色=待充值后查询")
