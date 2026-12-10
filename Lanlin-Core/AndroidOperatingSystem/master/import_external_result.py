#!/usr/bin/env python3
"""
第二部分 · 回填外部企查查结果
输入：
  --excel   OCR 结果表
  --basic   企业基础工商信息.xlsx
  --risk    风险排查.xlsx
输出：
  证件信息_外部验证_时间戳.xlsx
  - 对照法人 / 公司名称
  - 写入英文名、企查查地址、登记状态
  - 重大异常（注销/撤销/吊销/清算、硬风险、名称/法人不符等）→ 不可用
  - 软风险（税务非正常户、经营异常、司法案件等）→ 只写备注，可试用
"""

from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from qcc_external import (
    format_hits,
    format_risk_detail,
    format_risk_summary,
    is_major_inactive_status,
    load_basic_info,
    load_risk_report,
    lookup_basic,
    lookup_risk,
    split_risk_hits,
)
from processor import _names_match
from address_fill import fill_english_addresses
from export_aftersales import export_aftersales


NEW_COLS = [
    ("企查查登记状态", 18),
    ("英文名称", 36),
    ("企查查企业地址", 40),
    ("企查查省份", 12),
    ("企查查城市", 12),
    ("企查查法定代表人", 12),
    ("企查查企业名称", 36),
    ("风险汇总", 28),
    ("风险详情", 60),
]


def _find_col(headers: list, *names: str) -> int | None:
    for i, h in enumerate(headers):
        if h and str(h).strip() in names:
            return i + 1  # 1-based
    return None


def _append_anomaly(existing: str, msg: str) -> str:
    if not msg:
        return existing or ""
    if not existing:
        return msg
    if msg in existing:
        return existing
    return existing + "; " + msg


def _join_notes(*parts: str) -> str:
    out = ""
    for p in parts:
        out = _append_anomaly(out, (p or "").strip())
    return out


def _ocr_blocks_usable(ocr_anomaly: str) -> bool:
    """第一部分留下的硬伤：严重重复 / 料子不全 / 法人不符等。"""
    a = ocr_anomaly or ""
    hard_kw = (
        "严重重复", "料子不全", "空文件夹", "法人与身份证姓名不符",
        "一人多公司异常", "处理异常",
    )
    return any(k in a for k in hard_kw)


def _copy_rows_to_workbook(src_ws, row_indices: list[int], sheet_title: str = "待人工排查"):
    """把指定行拷到新工作簿（含表头）。"""
    from copy import copy
    from openpyxl import Workbook

    wb = Workbook()
    ws = wb.active
    ws.title = sheet_title
    max_col = src_ws.max_column
    for c in range(1, max_col + 1):
        src = src_ws.cell(1, c)
        dst = ws.cell(1, c, src.value)
        if src.has_style:
            dst.font = copy(src.font)
            dst.fill = copy(src.fill)
            dst.alignment = copy(src.alignment)
            dst.border = copy(src.border)
        letter = get_column_letter(c)
        if src_ws.column_dimensions[letter].width:
            ws.column_dimensions[letter].width = src_ws.column_dimensions[letter].width

    # 追加人工结论列
    manual_col = max_col + 1
    cell = ws.cell(1, manual_col, "人工结论(可用/不可用)")
    cell.font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    cell.fill = PatternFill(start_color="ED7D31", end_color="ED7D31", fill_type="solid")
    cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
    ws.column_dimensions[get_column_letter(manual_col)].width = 18

    for i, r in enumerate(row_indices, 2):
        for c in range(1, max_col + 1):
            src = src_ws.cell(r, c)
            dst = ws.cell(i, c, src.value)
            if src.has_style:
                dst.font = copy(src.font)
                dst.fill = copy(src.fill)
                dst.alignment = copy(src.alignment)
                dst.border = copy(src.border)
        ws.cell(i, manual_col, "")

    ws.auto_filter.ref = f"A1:{get_column_letter(manual_col)}{len(row_indices) + 1}"
    ws.freeze_panes = "A2"
    return wb


def _norm_company(a: str, b: str) -> bool:
    """公司名宽松相等：去空白/括号后比较。"""
    import re
    def n(s):
        s = re.sub(r"\s+", "", (s or "").strip())
        s = re.sub(r"[（(][^)）]*[)）]", "", s)
        return s.lower()
    return bool(n(a) and n(b) and n(a) == n(b))


def merge(
    excel_path: Path,
    basic_path: Path,
    risk_path: Path,
    output_path: Path,
) -> dict:
    basic_idx = load_basic_info(basic_path)
    risk_idx = load_risk_report(risk_path)

    wb = load_workbook(excel_path)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]

    col_name = _find_col(headers, "姓名")
    col_company = _find_col(headers, "公司名称")
    col_legal = _find_col(headers, "法定代表人")
    col_code = _find_col(headers, "统一社会信用代码")
    col_addr = _find_col(headers, "公司住所")
    col_anomaly = _find_col(headers, "异常备注")
    col_usable = _find_col(headers, "是否有效", "是否可用")

    if not col_code or not col_company:
        raise SystemExit("源表缺少 统一社会信用代码 / 公司名称 列")

    # 追加新列
    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    green = PatternFill(start_color="C6EFCE", end_color="C6EFCE", fill_type="solid")
    red = PatternFill(start_color="FFC7CE", end_color="FFC7CE", fill_type="solid")
    yellow = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")
    anomaly_fill = PatternFill(start_color="FFD9D9", end_color="FFD9D9", fill_type="solid")

    start_col = ws.max_column + 1
    col_map = {}
    for i, (name, width) in enumerate(NEW_COLS):
        c = start_col + i
        col_map[name] = c
        cell = ws.cell(1, c, name)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        cell.border = thin
        ws.column_dimensions[get_column_letter(c)].width = width

    stats = {
        "total": 0,
        "matched_basic": 0,
        "matched_risk": 0,
        "inactive": 0,
        "risk_hard": 0,
        "risk_soft": 0,
        "name_mismatch": 0,
        "legal_mismatch": 0,
        "no_basic": 0,
        "usable": 0,
        "unusable": 0,
        "pending_manual": 0,
    }

    pending_row_indices: list[int] = []
    orange = PatternFill(start_color="FCE4D6", end_color="FCE4D6", fill_type="solid")

    for r in range(2, ws.max_row + 1):
        code = str(ws.cell(r, col_code).value or "").strip()
        company = str(ws.cell(r, col_company).value or "").strip()
        ocr_legal = str(ws.cell(r, col_legal).value or "").strip() if col_legal else ""
        id_name = str(ws.cell(r, col_name).value or "").strip() if col_name else ""
        ocr_anomaly = str(ws.cell(r, col_anomaly).value or "").strip() if col_anomaly else ""

        if not code and not company:
            continue
        stats["total"] += 1

        block_msgs: list[str] = []
        note_msgs: list[str] = []
        need_manual = False

        basic = lookup_basic(basic_idx, code, company)
        risk = lookup_risk(risk_idx, code, company)

        # ---- 工商基本信息 ----
        if basic:
            stats["matched_basic"] += 1
            ws.cell(r, col_map["企查查登记状态"], basic.get("reg_status", ""))
            ws.cell(r, col_map["英文名称"], basic.get("english_name", ""))
            ws.cell(r, col_map["企查查企业地址"], basic.get("address", ""))
            ws.cell(r, col_map["企查查省份"], basic.get("province", ""))
            ws.cell(r, col_map["企查查城市"], basic.get("city", ""))
            ws.cell(r, col_map["企查查法定代表人"], basic.get("legal_person", ""))
            ws.cell(r, col_map["企查查企业名称"], basic.get("company_name", ""))

            # 公司住所为空时用企查查地址补全
            if col_addr:
                cur_addr = str(ws.cell(r, col_addr).value or "").strip()
                if not cur_addr and basic.get("address"):
                    ws.cell(r, col_addr, basic["address"])

            # 登记状态：仅注销/撤销/吊销/清算不可用
            status = basic.get("reg_status", "")
            if status and is_major_inactive_status(status):
                stats["inactive"] += 1
                block_msgs.append(f"登记状态异常: {status}")
                ws.cell(r, col_map["企查查登记状态"]).fill = red
            elif status:
                ws.cell(r, col_map["企查查登记状态"]).fill = green

            # 公司名称对比
            qcc_company = basic.get("company_name", "")
            if company and qcc_company and not _norm_company(company, qcc_company):
                stats["name_mismatch"] += 1
                block_msgs.append(
                    f"公司名称与企查查不符: OCR[{company}] / 企查查[{qcc_company}]"
                )

            # 法人对比（优先 OCR 法定代表人，否则用身份证姓名）
            qcc_legal = basic.get("legal_person", "")
            ocr_side = ocr_legal or id_name
            if ocr_side and qcc_legal and not _names_match(ocr_side, qcc_legal):
                stats["legal_mismatch"] += 1
                block_msgs.append(
                    f"法人与企查查不符: OCR[{ocr_side}] / 企查查[{qcc_legal}]"
                )
        else:
            stats["no_basic"] += 1
            need_manual = True
            # 备注文案在判定 blocked 后再写：已不可用的不写「待人工排查」
            for name in ("企查查登记状态", "英文名称", "企查查企业地址",
                         "企查查省份", "企查查城市",
                         "企查查法定代表人", "企查查企业名称"):
                ws.cell(r, col_map[name], "")

        # ---- 风险排查 ----
        if risk:
            stats["matched_risk"] += 1
            summary = format_risk_summary(risk)
            detail = format_risk_detail(risk)
            ws.cell(r, col_map["风险汇总"], summary)
            ws.cell(r, col_map["风险详情"], detail)

            soft_hits, hard_hits = split_risk_hits(risk.get("summary_hits"))
            soft_summary = format_hits(soft_hits)
            hard_summary = format_hits(hard_hits)

            if hard_hits:
                stats["risk_hard"] += 1
                block_msgs.append(f"风险排查命中: {hard_summary}")
                ws.cell(r, col_map["风险汇总"]).fill = red
                ws.cell(r, col_map["风险详情"]).fill = yellow
            elif soft_hits:
                stats["risk_soft"] += 1
                note_msgs.append(f"风险备注(可试用): {soft_summary}")
                ws.cell(r, col_map["风险汇总"]).fill = yellow
                ws.cell(r, col_map["风险详情"]).fill = yellow
            elif summary:
                # 有排查结果文案但无分项计数 → 当备注，不拦
                stats["risk_soft"] += 1
                note_msgs.append(f"风险备注(可试用): {summary}")
                ws.cell(r, col_map["风险汇总"]).fill = yellow
            else:
                ws.cell(r, col_map["风险汇总"]).fill = green
        else:
            ws.cell(r, col_map["风险汇总"], "未匹配到风险表")
            ws.cell(r, col_map["风险详情"], "")

        if col_usable:
            col_expired = _find_col(headers, "是否过期")
            expired = False
            if col_expired:
                expired = str(ws.cell(r, col_expired).value or "").strip() == "是"
            blocked = bool(block_msgs) or expired or _ocr_blocks_usable(ocr_anomaly)
            if need_manual:
                if blocked:
                    # 已因过期/硬风险等不可用：只附带工商未匹配，不进待人工排查
                    if expired:
                        note_msgs.append("身份证已过期（企查查亦未匹配，无需人工排查）")
                    else:
                        note_msgs.append("企查查工商信息未匹配（已不可用，无需人工排查）")
                else:
                    note_msgs.append("企查查工商信息未匹配到 → 待人工排查")
            anomaly = _join_notes(ocr_anomaly, *block_msgs, *note_msgs)
            if col_anomaly:
                ws.cell(r, col_anomaly, anomaly)
            if blocked:
                ws.cell(r, col_usable, "否")
                stats["unusable"] += 1
            elif need_manual:
                cell = ws.cell(r, col_usable, "待人工排查")
                cell.fill = orange
                stats["pending_manual"] += 1
                pending_row_indices.append(r)
            else:
                ws.cell(r, col_usable, "是")
                stats["usable"] += 1
        else:
            anomaly = _join_notes(ocr_anomaly, *block_msgs, *note_msgs)
            if col_anomaly:
                ws.cell(r, col_anomaly, anomaly)

        # 样式边框
        for c in col_map.values():
            cell = ws.cell(r, c)
            cell.font = Font(name="微软雅黑", size=10)
            cell.border = thin
            cell.alignment = Alignment(vertical="center", wrap_text=False)

    total_cols = ws.max_column
    ws.auto_filter.ref = f"A1:{get_column_letter(total_cols)}{ws.max_row}"
    ws.freeze_panes = "A2"

    output_path.parent.mkdir(parents=True, exist_ok=True)
    en_stats = fill_english_addresses(ws)
    stats["en_home"] = en_stats["home"]
    stats["en_company"] = en_stats["company"]
    stats["en_engine"] = en_stats["engine"]
    wb.save(output_path)

    pending_path = None
    if pending_row_indices:
        pending_path = output_path.with_name(
            output_path.name.replace("证件信息_外部验证_", "证件信息_工商未匹配_待排查_")
            if "证件信息_外部验证_" in output_path.name
            else f"证件信息_工商未匹配_待排查_{output_path.stem}.xlsx"
        )
        pwb = _copy_rows_to_workbook(ws, pending_row_indices)
        pwb.save(pending_path)
        pwb.close()
        stats["pending_path"] = str(pending_path)

    wb.close()

    tag = ""
    for p in (excel_path, output_path):
        for part in p.stem.split("_"):
            if "批" in part:
                tag = part
                break
        if tag:
            break
    after_name = (
        output_path.name.replace("证件信息_外部验证_", "售后异常_")
        if "证件信息_外部验证_" in output_path.name
        else f"售后异常_{output_path.stem}.xlsx"
    )
    after_path = output_path.with_name(after_name)
    try:
        as_stats = export_aftersales(output_path, after_path, tag=tag)
        stats["aftersales"] = as_stats["count"]
        stats["aftersales_path"] = as_stats["path"]
    except Exception as e:
        stats["aftersales"] = 0
        stats["aftersales_path"] = f"(导出售后失败: {e})"

    return stats


def _resolve(base: Path, p: str | None) -> Path | None:
    if not p:
        return None
    path = Path(p)
    return path if path.is_absolute() else base / path


def _pick_latest(folder: Path, keywords: tuple[str, ...]) -> Path | None:
    """在目录中按文件名关键词找最新的 xlsx。"""
    if not folder.is_dir():
        return None
    cands = []
    for f in folder.glob("*.xlsx"):
        if f.name.startswith("~$"):
            continue
        name = f.name
        if any(k in name for k in keywords):
            cands.append(f)
    if not cands:
        return None
    cands.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return cands[0]


def main():
    parser = argparse.ArgumentParser(
        description="回填外部企查查工商+风险结果（默认从 企业查询结果/ 自动找表）"
    )
    parser.add_argument("--excel", required=True, help="OCR 结果表")
    parser.add_argument(
        "--basic",
        default=None,
        help="企业基础工商信息.xlsx（默认自动取 企业查询结果/ 里最新一份）",
    )
    parser.add_argument(
        "--risk",
        default=None,
        help="风险排查.xlsx（默认自动取 企业查询结果/ 里最新一份）",
    )
    parser.add_argument(
        "--result-dir",
        default="企业查询结果",
        help="外部结果目录（默认: 企业查询结果）",
    )
    parser.add_argument("--output", default=None, help="输出路径")
    args = parser.parse_args()

    base = Path(__file__).parent
    result_dir = _resolve(base, args.result_dir) or (base / "企业查询结果")
    result_dir.mkdir(parents=True, exist_ok=True)

    excel = _resolve(base, args.excel)
    basic = _resolve(base, args.basic) or _pick_latest(
        result_dir, ("基础工商", "工商信息", "企业基础")
    )
    risk = _resolve(base, args.risk) or _pick_latest(
        result_dir, ("风险排查", "风险")
    )

    if not excel or not excel.exists():
        print(f"❌ OCR表不存在: {excel}")
        sys.exit(1)
    if not basic or not basic.exists():
        print(f"❌ 未找到工商信息表。请放到 {result_dir}/ 或用 --basic 指定")
        sys.exit(1)
    if not risk or not risk.exists():
        print(f"❌ 未找到风险排查表。请放到 {result_dir}/ 或用 --risk 指定")
        sys.exit(1)

    if args.output:
        output = _resolve(base, args.output)
    else:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output = base / "output" / f"证件信息_外部验证_{ts}.xlsx"

    print(f"OCR表:     {excel}")
    print(f"工商信息:   {basic}")
    print(f"风险排查:   {risk}")
    print(f"结果目录:   {result_dir}")
    stats = merge(excel, basic, risk, output)

    print()
    print("=" * 56)
    print("  外部企查查回填完成")
    print("=" * 56)
    print(f"  处理行数:       {stats['total']}")
    print(f"  匹配工商信息:   {stats['matched_basic']}")
    print(f"  未匹配工商:     {stats['no_basic']}")
    print(f"  匹配风险表:     {stats['matched_risk']}")
    print(f"  重大状态异常:   {stats['inactive']}（注销/撤销/吊销/清算）")
    print(f"  硬风险命中:     {stats['risk_hard']}（拦可用）")
    print(f"  软风险备注:     {stats['risk_soft']}（可试用）")
    print(f"  公司名不符:     {stats['name_mismatch']}")
    print(f"  法人不符:       {stats['legal_mismatch']}")
    print(f"  是 / 否:  {stats['usable']} / {stats['unusable']}")
    print(f"  待人工排查:     {stats['pending_manual']}（工商未匹配）")
    print(f"  英文地址:       家庭 {stats.get('en_home', 0)} / 公司 {stats.get('en_company', 0)}（{stats.get('en_engine', '')}）")
    if stats.get("pending_path"):
        print(f"  排查表: {stats['pending_path']}")
    if stats.get("aftersales_path"):
        print(f"  售后表: {stats['aftersales_path']}（{stats.get('aftersales', 0)} 行）")
    print(f"  输出: {output}")
    print("=" * 56)


if __name__ == "__main__":
    main()
