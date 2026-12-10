"""
Excel 导出模块：将处理结果写入 xlsx 文件
"""

import logging
import re
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from processor import PersonData

logger = logging.getLogger(__name__)

# 列定义（OCR 中文地址不动；英文字段回填/邓白氏时写入）
COLUMNS = [
    ("姓名", 10),
    ("性别", 6),
    ("出生日期", 14),
    ("家庭住址", 40),
    ("家庭住址街道", 36),
    ("家庭住址城市", 14),
    ("家庭住址省份", 16),
    ("家庭住址邮编", 12),
    ("身份证号", 22),
    ("身份证有效日期", 28),
    ("是否过期", 10),
    ("临近过期(6月内)", 16),
    ("统一社会信用代码", 22),
    ("公司名称", 36),
    ("法定代表人", 12),
    ("公司住所", 40),
    ("公司住址街道", 36),
    ("公司住址城市", 14),
    ("公司住址省份", 16),
    ("公司住址邮编", 12),
    ("压缩包", 28),
    ("数据来源", 16),
    ("异常备注", 40),
    ("是否有效", 10),
    ("DUNS编码", 14),
    ("邓白氏状态", 12),
    ("邓白氏提交时间", 18),
    ("邓白氏备注", 36),
]

POSTAL_COLS = {"家庭住址邮编", "公司住址邮编"}
POSTAL_NUMBER_FORMAT = "@"

# 表头样式
HEADER_FONT = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
HEADER_FILL = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
HEADER_ALIGNMENT = Alignment(horizontal="center", vertical="center", wrap_text=True)

# 数据行样式
DATA_ALIGNMENT = Alignment(vertical="center", wrap_text=False)

# 异常行样式（浅红底）
ANOMALY_FILL = PatternFill(start_color="FFD9D9", end_color="FFD9D9", fill_type="solid")

# 已过期样式（浅红底）
EXPIRED_FILL = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")

# 临近过期样式（浅黄底）
NEAR_EXPIRY_FILL = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")

# 边框
THIN_BORDER = Border(
    left=Side(style="thin"),
    right=Side(style="thin"),
    top=Side(style="thin"),
    bottom=Side(style="thin"),
)


def export_to_excel(results: list[PersonData], output_path: str) -> str:
    """
    将处理结果导出到 Excel 文件。
    返回生成的文件路径。
    """
    wb = Workbook()
    ws = wb.active
    ws.title = "证件信息"

    # ---- 写入表头 ----
    for col_idx, (col_name, _) in enumerate(COLUMNS, 1):
        cell = ws.cell(row=1, column=col_idx, value=col_name)
        cell.font = HEADER_FONT
        cell.fill = HEADER_FILL
        cell.alignment = HEADER_ALIGNMENT
        cell.border = THIN_BORDER

    # 设置列宽
    for col_idx, (_, width) in enumerate(COLUMNS, 1):
        ws.column_dimensions[get_column_letter(col_idx)].width = width

    # 冻结首行
    ws.freeze_panes = "A2"

    # ---- 写入数据（查重已在 OCR 阶段完成：历史+本批）----
    row_idx = 2
    for data in results:
        _write_row(ws, row_idx, data)
        row_idx += 1

    # ---- 自动筛选 ----
    if len(results) > 0:
        ws.auto_filter.ref = f"A1:{get_column_letter(len(COLUMNS))}{row_idx - 1}"

    # ---- 保存 ----
    wb.save(output_path)
    logger.info("Excel 已保存: %s", output_path)
    return output_path


def _write_row(ws, row_idx: int, data: PersonData):
    """写入一行数据"""

    # 格式化有效日期（起-止）
    valid_date_str = data.valid_period
    if not valid_date_str:
        valid_date_str = ""
    elif data.valid_period_start and data.valid_period_end:
        # 已经是解析好的
        pass

    by_name = {
        "姓名": data.name,
        "性别": data.gender,
        "出生日期": _fmt_birth_date(data.birth_date),
        "家庭住址": data.address,
        "身份证号": data.id_number,
        "身份证有效日期": valid_date_str,
        "是否过期": _bool_to_cn(data.is_expired),
        "临近过期(6月内)": _bool_to_cn(data.is_near_expiry),
        "统一社会信用代码": data.credit_code,
        "公司名称": data.company_name,
        "法定代表人": data.legal_person,
        "公司住所": data.company_address,
        "压缩包": _fmt_zip(data.zip_name),
        "数据来源": data.source_dir,
        "异常备注": data.anomaly,
        "是否有效": _usable(data),
    }

    for col_idx, (col_name, _) in enumerate(COLUMNS, 1):
        value = by_name.get(col_name, "")
        cell = ws.cell(row=row_idx, column=col_idx, value=value if value else "")
        cell.alignment = DATA_ALIGNMENT
        cell.border = THIN_BORDER
        cell.font = Font(name="微软雅黑", size=10)
        if col_name in POSTAL_COLS:
            cell.number_format = POSTAL_NUMBER_FORMAT

    # 条件格式：已过期 → 整行红底
    if data.is_expired:
        for col_idx in range(1, len(COLUMNS) + 1):
            ws.cell(row=row_idx, column=col_idx).fill = EXPIRED_FILL

    # 条件格式：临近过期 → 整行黄底
    elif data.is_near_expiry:
        for col_idx in range(1, len(COLUMNS) + 1):
            ws.cell(row=row_idx, column=col_idx).fill = NEAR_EXPIRY_FILL

    # 条件格式：有异常 → 整行浅红底（但不覆盖过期颜色）
    elif data.anomaly and not data.is_expired and not data.is_near_expiry:
        for col_idx in range(1, len(COLUMNS) + 1):
            ws.cell(row=row_idx, column=col_idx).fill = ANOMALY_FILL


def _usable(data: PersonData) -> str:
    """判断料子是否有效：异常或过期则否（取值 是/否）"""
    if data.is_expired:
        return "否"
    if data.anomaly:
        return "否"
    return "是"


def _bool_to_cn(val) -> str:
    """布尔值转中文"""
    if val is True:
        return "是"
    elif val is False:
        return "否"
    return ""


def _fmt_birth_date(raw: str) -> str:
    """格式化出生日期为 YYYY/MM/DD"""
    if not raw:
        return ""
    raw = raw.strip()
    # 提取数字
    digits = re.sub(r'\D', '', raw)
    if len(digits) == 8:
        return f"{digits[:4]}/{digits[4:6]}/{digits[6:8]}"
    # 已经是分隔格式（1986/08/21 或 1986.08.21）
    m = re.match(r'(\d{4})[./\-年](\d{1,2})[./\-月](\d{1,2})', raw)
    if m:
        return f"{m.group(1)}/{int(m.group(2)):02d}/{int(m.group(3)):02d}"
    return raw


def _fmt_zip(zip_name: str) -> str:
    """去掉 .zip 后缀"""
    if zip_name.endswith(".zip"):
        return zip_name[:-4]
    return zip_name
