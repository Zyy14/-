#!/usr/bin/env python3
"""
把早期批次灌进查重库，并可对已出总表补标严重重复。

默认来源：
  - 安卓火箭_新安卓料子池_表格.xlsx（5–7 月 GG-T，无证号，按公司名）
  - output/证件信息_20260810_122343.xlsx（8 月第一批，有证号）
"""

from __future__ import annotations

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path
from types import SimpleNamespace

from openpyxl import load_workbook

from blacklist import Blacklist, records_from_rocket_rows
from export_query_list import export_query_list
from exporter import _usable
from processor import PersonData

BASE = Path(__file__).parent
DEFAULT_ROCKET = BASE / "安卓火箭_新安卓料子池_表格.xlsx"
DEFAULT_AUG1 = BASE / "output" / "证件信息_20260810_122343.xlsx"


def records_from_ocr_excel(path: Path, source_dir: str = "") -> list[dict]:
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {str(h): i + 1 for i, h in enumerate(headers) if h}

    def cell(row: int, *names: str) -> str:
        for n in names:
            if n in idx:
                return str(ws.cell(row, idx[n]).value or "").strip()
        return ""

    out: list[dict] = []
    for r in range(2, ws.max_row + 1):
        rec = {
            "name": cell(r, "姓名"),
            "id_number": cell(r, "身份证号").upper(),
            "address": cell(r, "家庭住址"),
            "credit_code": cell(r, "统一社会信用代码").upper(),
            "company_name": cell(r, "公司名称"),
            "legal_person": cell(r, "法定代表人"),
            "folder_name": cell(r, "压缩包"),
            "source_dir": source_dir or cell(r, "数据来源") or path.stem,
        }
        if rec["id_number"] or rec["credit_code"] or rec["company_name"]:
            out.append(rec)
    wb.close()
    return out


def records_from_rocket_excel(path: Path) -> list[dict]:
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    idx = {str(h): i + 1 for i, h in enumerate(headers) if h}
    rows = []
    for r in range(2, ws.max_row + 1):
        rows.append({k: ws.cell(r, idx[k]).value for k in idx})
    wb.close()
    return records_from_rocket_rows(rows)


def _col(headers: list, *names: str) -> int | None:
    for i, h in enumerate(headers):
        if h and str(h).strip() in names:
            return i + 1
    return None


def recheck_master_table(
    excel_path: Path,
    blacklist: Blacklist,
    exclude_added_at_prefix: str = "",
) -> dict:
    """对照黑名单补写总表「异常备注 / 是否有效」。不含本批已登记记录，避免自己撞自己。"""
    kept = list(blacklist.history)
    if exclude_added_at_prefix:
        blacklist.history = [
            r
            for r in kept
            if not str(r.get("added_at") or "").startswith(exclude_added_at_prefix)
        ]

    wb = load_workbook(excel_path)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    c_name = _col(headers, "姓名")
    c_id = _col(headers, "身份证号")
    c_cc = _col(headers, "统一社会信用代码")
    c_co = _col(headers, "公司名称")
    c_lp = _col(headers, "法定代表人")
    c_addr = _col(headers, "家庭住址")
    c_src = _col(headers, "数据来源")
    c_zip = _col(headers, "压缩包")
    c_anom = _col(headers, "异常备注")
    c_usable = _col(headers, "是否有效") or _col(headers, "是否可用")
    c_exp = _col(headers, "是否过期")
    if not c_anom or not c_usable:
        wb.close()
        blacklist.history = kept
        raise SystemExit("总表缺少 异常备注 / 是否有效(或是否可用)")

    marked = 0
    newly_unusable = 0
    samples: list[str] = []
    for r in range(2, ws.max_row + 1):
        expired = str(ws.cell(r, c_exp).value or "").strip() == "是" if c_exp else False
        data = SimpleNamespace(
            name=str(ws.cell(r, c_name).value or "").strip() if c_name else "",
            id_number=str(ws.cell(r, c_id).value or "").strip() if c_id else "",
            address=str(ws.cell(r, c_addr).value or "").strip() if c_addr else "",
            credit_code=str(ws.cell(r, c_cc).value or "").strip() if c_cc else "",
            company_name=str(ws.cell(r, c_co).value or "").strip() if c_co else "",
            legal_person=str(ws.cell(r, c_lp).value or "").strip() if c_lp else "",
            folder_name=str(ws.cell(r, c_zip).value or "").strip() if c_zip else "",
            source_dir=str(ws.cell(r, c_src).value or "").strip() if c_src else "",
        )
        hits = [h for h in blacklist.check(data) if "严重重复" in h]
        if not hits:
            continue
        old = str(ws.cell(r, c_anom).value or "").strip()
        added = [h for h in hits if h not in old]
        if not added:
            continue
        new_anom = "；".join(p for p in (old, *added) if p)
        ws.cell(r, c_anom).value = new_anom
        person = PersonData(
            folder_name=data.folder_name,
            source_dir=data.source_dir,
            folder_path="",
            anomaly=new_anom,
            is_expired=expired,
        )
        was = str(ws.cell(r, c_usable).value or "").strip()
        now = _usable(person)
        ws.cell(r, c_usable).value = now
        marked += 1
        if was not in ("否", "不可用") and now == "否":
            newly_unusable += 1
        if len(samples) < 12:
            samples.append(f"{data.folder_name or data.name}: {added[0][:80]}")

    wb.save(excel_path)
    wb.close()
    blacklist.history = kept
    return {"marked": marked, "newly_unusable": newly_unusable, "samples": samples}


def main() -> None:
    parser = argparse.ArgumentParser(description="灌入早期 GG-T / 8月第一批，并重查总表")
    parser.add_argument("--rocket", default=str(DEFAULT_ROCKET), help="火箭料子池 xlsx")
    parser.add_argument("--aug1", default=str(DEFAULT_AUG1), help="8月第一批 OCR 总表")
    parser.add_argument(
        "--recheck",
        default="",
        help="要补标的总表，如 output/证件信息_9月第一批_xxx.xlsx",
    )
    parser.add_argument(
        "--exclude-added-at",
        default="2026-09-02",
        help="重查时排除这一天写入的本批记录，避免自己撞自己",
    )
    args = parser.parse_args()

    bl_path = BASE / "blacklist_history.json"
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    bak = BASE / f"blacklist_history.bak_{stamp}.json"
    if bl_path.exists():
        shutil.copy2(bl_path, bak)
        print(f"  黑名单已备份: {bak.name}")

    bl = Blacklist(bl_path)
    before = bl.load()
    print(f"  当前历史: {before} 条")

    rocket = Path(args.rocket)
    if rocket.exists():
        recs = records_from_rocket_excel(rocket)
        n = bl.merge_records(recs, added_at="2026-07-01 00:00:00")
        print(f"  火箭池 {rocket.name}: 读到 {len(recs)}，新增 {n}")
    else:
        print(f"  ⚠ 没有火箭池: {rocket}")

    aug1 = Path(args.aug1)
    if aug1.exists():
        recs = records_from_ocr_excel(aug1, source_dir="8月第一批")
        n = bl.merge_records(recs, added_at="2026-08-10 00:00:00")
        print(f"  8月第一批: 读到 {len(recs)}，新增 {n}")
    else:
        print(f"  ⚠ 没有 8月第一批总表: {aug1}")

    bl.save()
    print(f"  黑名单合计: {len(bl.history)} 条 → {bl_path}")

    if not args.recheck:
        return

    excel = Path(args.recheck)
    if not excel.is_absolute():
        excel = BASE / excel
    if not excel.exists():
        print(f"❌ 总表不存在: {excel}")
        sys.exit(1)

    xbak = excel.with_name(excel.stem + f".bak_{stamp}" + excel.suffix)
    shutil.copy2(excel, xbak)
    print(f"  总表已备份: {xbak.name}")

    stats = recheck_master_table(excel, bl, exclude_added_at_prefix=args.exclude_added_at)
    print(f"  新标严重重复: {stats['marked']}（其中新变不可用 {stats['newly_unusable']}）")
    for s in stats["samples"]:
        print(f"    - {s}")

    qpath = excel.with_name(excel.name.replace("证件信息_", "待查询企业_"))
    n, qpath = export_query_list(excel, qpath, usable_only=True)
    print(f"  待查询已重出: {qpath.name}  企业数 {n}")


if __name__ == "__main__":
    main()
