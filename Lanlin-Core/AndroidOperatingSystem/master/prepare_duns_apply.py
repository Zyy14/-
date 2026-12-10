#!/usr/bin/env python3
"""
第三部分 · 桥接：在本批总表上补英文地址，再交给邓白氏脚本直接读总表。

流程：
1. 读取证件信息_外部验证_*.xlsx（或指定 --excel）
2. 筛「是否有效=是」，用总表「公司住址街道/城市/省份/邮编」（缺则 DeepSeek 补并写回总表）
3. 默认不再往 邓白氏申请表.xlsx 混批；邓白氏脚本 --excel 指向本批总表
4. --run 时启动 duns_auto_apply.py --excel <总表>
5. --write-apply-xlsx 才额外写 邓白氏查询/邓白氏申请表_<批次>.xlsx（旧工作表，可选）
"""

from __future__ import annotations

import argparse
import subprocess
import sys
from datetime import datetime
from pathlib import Path

from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from china_address_en import (
    deepseek_configured,
    translate_address,
    translate_addresses_deepseek_batch,
    translate_address_rules,
)
from duns_fields import flag_is_yes
from address_fill import fill_english_addresses

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parent / ".env")
except ImportError:
    pass

DUNS_HEADERS = [
    "公司中文名", "公司英文名", "公司地址", "城市", "省份", "邮政编码",
    "状态", "备注", "提交时间", "DUNS编码",
]

DEFAULT_DUNS_DIR = Path("/Users/yangyuxin/Desktop/邓白氏查询")
DEFAULT_DUNS_XLSX = DEFAULT_DUNS_DIR / "邓白氏申请表.xlsx"
DEFAULT_DUNS_SCRIPT = DEFAULT_DUNS_DIR / "duns_auto_apply.py"
SHEET_NAME = "新安卓料子池"


def batch_duns_xlsx(tag: str, duns_dir: Path = DEFAULT_DUNS_DIR) -> Path:
    """按批次名生成独立申请表路径，如 邓白氏申请表_第二批.xlsx。"""
    safe = (tag or "").strip().replace("/", "_").replace("\\", "_")
    if not safe:
        raise ValueError("批次 tag 不能为空")
    return duns_dir / f"邓白氏申请表_{safe}.xlsx"


def _find_col(headers: list, *names: str) -> int | None:
    for i, h in enumerate(headers):
        if h and str(h).strip() in names:
            return i + 1
    return None


def _latest_external_excel(output_dir: Path) -> Path | None:
    cands = sorted(
        output_dir.glob("证件信息_外部验证_*.xlsx"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if cands:
        return cands[0]
    # 兜底：任意证件信息表
    cands = sorted(
        [p for p in output_dir.glob("证件信息_*.xlsx") if not p.name.startswith("~$")],
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return cands[0] if cands else None


def _cell(ws, r, col) -> str:
    if not col:
        return ""
    v = ws.cell(r, col).value
    if v is None:
        return ""
    s = str(v).strip()
    return "" if s in ("-", "—", "None") else s


def _load_enrich_map(enrich_path: Path | None) -> dict[str, dict]:
    """按公司名补英文名 / 中文地址（证件信息_深度验证 等）。"""
    if not enrich_path or not enrich_path.exists():
        return {}
    wb = load_workbook(enrich_path, data_only=True)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    col_cn = _find_col(headers, "公司名称", "公司中文名称", "企查查企业名称")
    col_en = _find_col(headers, "英文名称", "公司英文名称", "公司英文名")
    col_addr = _find_col(headers, "公司住所", "企查查企业地址", "公司中文地址")
    out: dict[str, dict] = {}
    if not col_cn:
        wb.close()
        return out
    for r in range(2, ws.max_row + 1):
        cn = _cell(ws, r, col_cn)
        if not cn:
            continue
        out[cn] = {
            "en": _cell(ws, r, col_en),
            "addr": _cell(ws, r, col_addr),
        }
    wb.close()
    return out


def _is_duns_code(val: str) -> bool:
    digits = "".join(ch for ch in str(val or "") if ch.isdigit())
    return len(digits) == 9


def collect_usable_rows(
    excel_path: Path,
    sheet_name: str | None = None,
    ignore_usable: bool = False,
    enrich_path: Path | None = None,
    use_llm: bool | None = None,
) -> list[dict]:
    if use_llm is None:
        use_llm = deepseek_configured()

    wb = load_workbook(excel_path, data_only=True)
    if sheet_name and sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
    else:
        ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]

    col_usable = _find_col(headers, "是否有效", "是否可用")
    col_cn = _find_col(headers, "公司名称", "公司中文名称", "企查查企业名称", "公司中文名")
    col_en = _find_col(headers, "英文名称", "公司英文名称", "公司英文名")
    col_addr = _find_col(
        headers, "企查查企业地址", "公司住所", "公司中文地址", "公司地址",
    )
    col_addr2 = _find_col(headers, "公司住所", "公司中文地址")
    col_en_addr = _find_col(headers, "公司住址街道", "公司英文地址", "公司地址")
    col_prov = _find_col(headers, "公司住址省份", "省份", "企查查省份", "所属省份")
    col_city = _find_col(headers, "公司住址城市", "城市", "企查查城市", "所属城市")
    col_zip = _find_col(headers, "公司住址邮编", "邮政编码")
    col_duns = _find_col(headers, "邓白氏编码", "DUNS编码", "DUNS")

    enrich = _load_enrich_map(enrich_path)

    # 第一遍：收集行骨架与待翻译项
    drafts: list[dict] = []
    to_translate: list[dict] = []
    translate_map: dict[int, int] = {}  # draft_idx -> to_translate idx

    for r in range(2, ws.max_row + 1):
        if col_usable and not ignore_usable:
            usable = _cell(ws, r, col_usable)
            if not flag_is_yes(usable):
                continue

        cn = _cell(ws, r, col_cn)
        if not cn:
            continue

        en = _cell(ws, r, col_en)
        addr = _cell(ws, r, col_addr) or _cell(ws, r, col_addr2)
        if cn in enrich:
            en = en or enrich[cn].get("en", "")
            addr = addr or enrich[cn].get("addr", "")

        existing_duns = _cell(ws, r, col_duns)
        if existing_duns and not _is_duns_code(existing_duns):
            existing_duns = ""

        if not en:
            drafts.append({
                "公司中文名": cn,
                "公司英文名": "",
                "公司地址": "",
                "城市": "",
                "省份": "",
                "邮政编码": "",
                "状态": "失败",
                "备注": "缺少英文名称，跳过邓白氏",
                "提交时间": "",
                "DUNS编码": existing_duns,
                "_skip": True,
            })
            continue
        if not addr:
            drafts.append({
                "公司中文名": cn,
                "公司英文名": en,
                "公司地址": "",
                "城市": "",
                "省份": "",
                "邮政编码": "",
                "状态": "失败",
                "备注": "缺少中文地址，无法生成英文地址",
                "提交时间": "",
                "DUNS编码": existing_duns,
                "_skip": True,
            })
            continue

        en_addr = _cell(ws, r, col_en_addr)
        city = _cell(ws, r, col_city)
        prov = _cell(ws, r, col_prov)
        zcode = _cell(ws, r, col_zip)

        need_translate = not (en_addr and city and prov and zcode)
        draft_idx = len(drafts)
        drafts.append({
            "公司中文名": cn,
            "公司英文名": en,
            "公司地址": en_addr,
            "城市": city,
            "省份": prov,
            "邮政编码": zcode,
            "状态": "",
            "备注": "",
            "提交时间": "",
            "DUNS编码": existing_duns,
            "_cn_addr": addr,
            "_skip": False,
            "_need_translate": need_translate,
            "_existing_duns": existing_duns,
        })
        if need_translate:
            translate_map[draft_idx] = len(to_translate)
            to_translate.append({
                "address_cn": addr,
                "province_hint": prov if prov and not prov.isascii() else "",
                "city_hint": city if city and not city.isascii() else "",
                "postal_hint": zcode if zcode and zcode.isdigit() else "",
            })

    wb.close()

    # 批量翻译
    translated: list[dict] = []
    if to_translate:
        if use_llm:
            print(f"地址翻译: DeepSeek 批量 {len(to_translate)} 条…")
            try:
                translated = translate_addresses_deepseek_batch(to_translate)
                # 缺字段用规则补齐
                for i, tr in enumerate(translated):
                    src = to_translate[i]
                    if not tr.get("postal_code") or not tr.get("street_en"):
                        rules = translate_address_rules(
                            src["address_cn"],
                            src.get("province_hint") or "",
                            src.get("city_hint") or "",
                            src.get("postal_hint") or "",
                        )
                        if not tr.get("street_en"):
                            tr["street_en"] = rules["street_en"]
                        if not tr.get("city_en"):
                            tr["city_en"] = rules["city_en"]
                        if not tr.get("province_en"):
                            tr["province_en"] = rules["province_en"]
                        if not tr.get("postal_code") and rules.get("postal_code"):
                            tr["postal_code"] = rules["postal_code"]
                            tr.setdefault("warnings", []).append("邮编由规则表补齐，请核对")
                            tr["source"] = "deepseek+rules"
            except Exception as e:
                print(f"⚠ DeepSeek 批量失败，回退规则: {e}")
                translated = [
                    translate_address_rules(
                        it["address_cn"],
                        it.get("province_hint") or "",
                        it.get("city_hint") or "",
                        it.get("postal_hint") or "",
                    )
                    for it in to_translate
                ]
                for tr in translated:
                    tr["warnings"] = [f"DeepSeek 失败已回退规则: {e}"] + list(tr.get("warnings") or [])
                    tr["source"] = "rules_fallback"
        else:
            print(f"地址翻译: 规则/拼音 {len(to_translate)} 条…")
            translated = [
                translate_address(
                    it["address_cn"],
                    it.get("province_hint") or "",
                    it.get("city_hint") or "",
                    it.get("postal_hint") or "",
                    use_llm=False,
                )
                for it in to_translate
            ]

    rows: list[dict] = []
    for i, d in enumerate(drafts):
        if d.get("_skip"):
            rows.append(d)
            continue

        en_addr = d["公司地址"]
        city = d["城市"]
        prov = d["省份"]
        zcode = d["邮政编码"]
        remark = ""

        if d.get("_need_translate") and i in translate_map:
            tr = translated[translate_map[i]]
            en_addr = en_addr or tr.get("street_en", "")
            city = city if city and city.isascii() else tr.get("city_en", "")
            prov = prov if prov and prov.isascii() else tr.get("province_en", "")
            zcode = zcode or tr.get("postal_code", "")
            src = tr.get("source", "")
            warns = list(tr.get("warnings") or [])
            if warns:
                remark = "地址翻译待核: " + "；".join(warns)
            if src:
                remark = (remark + "；" if remark else "") + f"来源={src}"

        existing_duns = d.get("_existing_duns") or d.get("DUNS编码") or ""
        if existing_duns:
            status = "已获编码"
            remark = (remark + "；" if remark else "") + "源表已有邓白氏编码"
            skip = True
        else:
            status = "未处理"
            skip = False

        rows.append({
            "公司中文名": d["公司中文名"],
            "公司英文名": d["公司英文名"],
            "公司地址": en_addr,
            "城市": city,
            "省份": prov,
            "邮政编码": zcode,
            "状态": status,
            "备注": remark,
            "提交时间": "",
            "DUNS编码": existing_duns,
            "_cn_addr": d.get("_cn_addr", ""),
            "_skip": skip,
        })

    return rows


def write_duns_workbook(rows: list[dict], output_path: Path, sheet_name: str = SHEET_NAME) -> Path:
    wb = Workbook()
    ws = wb.active
    ws.title = sheet_name

    header_font = Font(name="微软雅黑", bold=True, size=11, color="FFFFFF")
    header_fill = PatternFill(start_color="4472C4", end_color="4472C4", fill_type="solid")
    thin = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin"),
    )
    yellow = PatternFill(start_color="FFEB9C", end_color="FFEB9C", fill_type="solid")

    for i, h in enumerate(DUNS_HEADERS, 1):
        cell = ws.cell(1, i, h)
        cell.font = header_font
        cell.fill = header_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
        cell.border = thin

    widths = [28, 36, 50, 14, 22, 10, 10, 36, 18, 14]
    for i, w in enumerate(widths, 1):
        ws.column_dimensions[get_column_letter(i)].width = w
    ws.freeze_panes = "A2"

    for r_i, row in enumerate(rows, 2):
        for c_i, h in enumerate(DUNS_HEADERS, 1):
            cell = ws.cell(r_i, c_i, row.get(h, ""))
            cell.font = Font(name="微软雅黑", size=10)
            cell.border = thin
            if row.get("备注") and h in ("公司地址", "备注", "状态"):
                cell.fill = yellow

    ws.auto_filter.ref = f"A1:J{max(1, len(rows) + 1)}"
    output_path.parent.mkdir(parents=True, exist_ok=True)
    wb.save(output_path)
    return output_path


def merge_into_existing(rows: list[dict], target: Path, sheet_name: str = SHEET_NAME) -> tuple[int, int]:
    """把新公司追加进已有邓白氏表（按中文名去重，不覆盖已提交）。返回 (新增, 跳过已有)。"""
    if not target.exists():
        write_duns_workbook(rows, target, sheet_name)
        return len(rows), 0

    wb = load_workbook(target)
    if sheet_name in wb.sheetnames:
        ws = wb[sheet_name]
    else:
        ws = wb.active

    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    # 确保表头齐全
    for h in DUNS_HEADERS:
        if h not in headers:
            headers.append(h)
            ws.cell(1, len(headers), h)

    col = {h: i + 1 for i, h in enumerate(headers) if h}
    existing = set()
    for r in range(2, ws.max_row + 1):
        name = str(ws.cell(r, col.get("公司中文名", 1)).value or "").strip()
        if name:
            existing.add(name)

    added = skipped = 0
    for row in rows:
        cn = row["公司中文名"]
        if cn in existing:
            skipped += 1
            continue
        r = ws.max_row + 1
        for h in DUNS_HEADERS:
            ws.cell(r, col[h], row.get(h, ""))
        existing.add(cn)
        added += 1

    wb.save(target)
    wb.close()
    return added, skipped


def main():
    parser = argparse.ArgumentParser(description="从外部验证表生成邓白氏申请表")
    parser.add_argument("--excel", default=None, help="证件信息_外部验证_*.xlsx（默认取 output 最新）")
    parser.add_argument("--sheet", default=None, help="读取指定 sheet（默认 active）")
    parser.add_argument(
        "--enrich-from",
        default=None,
        help="按公司名补英文名/地址（如证件信息_深度验证_已补全_*.xlsx）",
    )
    parser.add_argument(
        "--ignore-usable",
        action="store_true",
        help="不按「是否有效」过滤（料子池/剩余风险表用）",
    )
    parser.add_argument(
        "--tag",
        default=None,
        help="批次标签（强烈建议）。例: 第二批 → 邓白氏申请表_第二批.xlsx，不与其它批混表",
    )
    parser.add_argument(
        "--duns-xlsx",
        default=None,
        help="若同时 --write-apply-xlsx：邓白氏申请表路径",
    )
    parser.add_argument(
        "--write-apply-xlsx",
        action="store_true",
        help="额外写一份旧格式申请表（默认不写，邓白氏直接读总表）",
    )
    parser.add_argument(
        "--also-output",
        default=None,
        help="同时另存一份到 output/邓白氏申请表[_tag]_时间戳.xlsx",
    )
    parser.add_argument("--replace", action="store_true", help="覆盖写入邓白氏表（默认追加去重）")
    parser.add_argument("--run", action="store_true", help="生成后启动 duns_auto_apply.py")
    parser.add_argument(
        "--rules-only",
        action="store_true",
        help="强制用规则/拼音翻译地址（不用 DeepSeek）",
    )
    parser.add_argument(
        "--duns-script",
        default=str(DEFAULT_DUNS_SCRIPT),
        help="邓白氏脚本路径",
    )
    args = parser.parse_args()

    base = Path(__file__).parent
    output_dir = base / "output"
    tag = (args.tag or "").strip()

    excel = Path(args.excel) if args.excel else _latest_external_excel(output_dir)
    if excel and not excel.is_absolute():
        excel = base / excel
    if not excel or not excel.exists():
        print("❌ 未找到外部验证表。请先跑完第二部分，或用 --excel 指定")
        sys.exit(1)

    enrich = Path(args.enrich_from) if args.enrich_from else None
    if enrich and not enrich.is_absolute():
        enrich = base / enrich

    use_llm = False if args.rules_only else deepseek_configured()
    if args.rules_only:
        print("地址引擎: 规则/拼音（--rules-only）")
    elif use_llm:
        model = __import__("os").getenv("DEEPSEEK_MODEL", "deepseek-chat")
        print(f"地址引擎: DeepSeek（模型 {model}）")
    else:
        print("地址引擎: 规则/拼音（未配置 DEEPSEEK_API_KEY，可在 .env 填写）")

    print(f"读取: {excel}" + (f"  sheet={args.sheet}" if args.sheet else ""))
    if enrich:
        print(f"补全源: {enrich}")

    fill_wb = load_workbook(excel)
    fill_ws = fill_wb[args.sheet] if args.sheet and args.sheet in fill_wb.sheetnames else fill_wb.active
    en_stats = fill_english_addresses(fill_ws, use_llm=use_llm)
    fill_wb.save(excel)
    fill_wb.close()
    print(
        f"总表英文地址已写回: 家庭 {en_stats['home']} / 公司 {en_stats['company']}"
        f"（{en_stats['engine']}）"
    )

    rows = collect_usable_rows(
        excel,
        sheet_name=args.sheet,
        ignore_usable=args.ignore_usable,
        enrich_path=enrich,
        use_llm=use_llm,
    )
    ready = [r for r in rows if not r.get("_skip")]
    skipped_bad = [r for r in rows if r.get("_skip")]
    print(f"料子: {len(rows)}（可提交 {len(ready)}，跳过 {len(skipped_bad)}）")

    # 另存预览（含跳过行，便于核对）
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    tag_part = f"{tag}_" if tag else ""
    preview = (
        Path(args.also_output)
        if args.also_output
        else output_dir / f"邓白氏申请表_{tag_part}{ts}.xlsx"
    )
    if not preview.is_absolute():
        preview = base / preview
    write_duns_workbook(rows, preview)
    print(f"预览表: {preview}")

    duns_xlsx = excel
    if args.write_apply_xlsx or args.duns_xlsx:
        if args.duns_xlsx:
            duns_xlsx = Path(args.duns_xlsx)
        elif tag:
            duns_xlsx = batch_duns_xlsx(tag)
        else:
            duns_xlsx = DEFAULT_DUNS_XLSX
            print("\n⚠ 未指定 --tag：将写入历史总表（易混批）。建议加 --tag")
        sync_rows = ready
        do_replace = args.replace or (tag and not duns_xlsx.exists())
        if do_replace:
            write_duns_workbook(sync_rows, duns_xlsx)
            print(f"已覆盖写入申请表: {duns_xlsx}（{len(sync_rows)} 行可提交）")
        else:
            added, skipped = merge_into_existing(sync_rows, duns_xlsx)
            print(f"已同步到申请表: {duns_xlsx}（新增 {added}，已存在跳过 {skipped}）")
    else:
        print(f"邓白氏工作表=本批总表: {excel}")
        print(f"跑邓白氏请用: python duns_auto_apply.py --excel {excel}")

    if skipped_bad:
        print("\n⚠ 跳过（缺英文名/地址，或源表已有邓白氏）：")
        for r in skipped_bad[:10]:
            print(f"  - {r['公司中文名']}: {r['备注']}")
        if len(skipped_bad) > 10:
            print(f"  ... 共 {len(skipped_bad)} 条")

    print("\n样例（前 3 条可提交）：")
    for r in ready[:3]:
        print(f"  {r['公司中文名']}")
        print(f"    EN: {r['公司英文名']}")
        print(f"    ADDR: {r['公司地址']}")
        print(f"    {r['城市']} / {r['省份']} / {r['邮政编码']}")

    if args.run:
        script = Path(args.duns_script)
        if not script.exists():
            print(f"❌ 邓白氏脚本不存在: {script}")
            sys.exit(1)
        run_excel = excel
        cmd = [sys.executable, str(script), "--excel", str(run_excel)]
        if tag:
            cmd.extend(["--tag", tag])
        print(f"\n▶ 启动邓白氏脚本: {script}")
        print(f"   --excel {run_excel}")
        subprocess.run(cmd, cwd=str(script.parent), check=False)


if __name__ == "__main__":
    main()
