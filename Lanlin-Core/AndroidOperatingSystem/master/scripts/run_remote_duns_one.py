#!/usr/bin/env python3
"""本机执行局域网远程提交的一家邓白氏申请。

用法（须用邓白氏目录的 venv）:
  /path/to/邓白氏查询/venv/bin/python -u scripts/run_remote_duns_one.py job.json
"""

from __future__ import annotations

import json
import sys
import time
import traceback
from datetime import datetime
from pathlib import Path

DUNS_DIR = Path("/Users/yangyuxin/Desktop/邓白氏查询")
sys.path.insert(0, str(DUNS_DIR))

from openpyxl import load_workbook  # noqa: E402
from playwright.sync_api import sync_playwright  # noqa: E402

import duns_auto_apply as d  # noqa: E402


def _update_excel(excel: str, row: int, company: dict, status: str, remark: str, duns: str = "") -> None:
    path = Path(excel)
    if not path.is_file():
        print(f"⚠️ 总表不存在，跳过回写: {excel}", flush=True)
        return
    wb = load_workbook(path)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    col = {str(h).strip(): i + 1 for i, h in enumerate(headers) if h}
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

    # 若未指定行，按公司名匹配
    target = row if row and row >= 2 else 0
    if not target and "公司名称" in col:
        want = company.get("公司中文名") or ""
        for r in range(2, ws.max_row + 1):
            if str(ws.cell(r, col["公司名称"]).value or "").strip() == want:
                target = r
                break
    if not target:
        print("⚠️ 找不到对应行，跳过回写", flush=True)
        wb.close()
        return

    if "邓白氏状态" in col:
        ws.cell(target, col["邓白氏状态"], status)
    if "邓白氏备注" in col:
        ws.cell(target, col["邓白氏备注"], remark or duns or status)
    if "邓白氏提交时间" in col:
        ws.cell(target, col["邓白氏提交时间"], now)
    if duns and "DUNS编码" in col:
        ws.cell(target, col["DUNS编码"], duns)
    us_c = col.get("是否有效") or col.get("是否可用")
    if us_c:
        if duns:
            ws.cell(target, us_c, "是")
        elif status and status not in ("未处理", "填写中", ""):
            ws.cell(target, us_c, "否")
    wb.save(path)
    wb.close()
    try:
        sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
        from finalize_usable import finalize_usable_flags

        finalize_usable_flags(path)
    except Exception as exc:
        print(f"⚠️ 终态是否有效回写跳过: {exc}", flush=True)
    print(f"💾 已回写总表 row={target} status={status}", flush=True)


def main() -> int:
    if len(sys.argv) < 2:
        print("用法: run_remote_duns_one.py job.json", flush=True)
        return 2
    job_path = Path(sys.argv[1])
    job = json.loads(job_path.read_text(encoding="utf-8"))
    company = dict(job.get("company") or {})
    region = str(company.get("国家地区") or d.REGION_VALUE).strip() or d.REGION_VALUE
    d.REGION_VALUE = region
    d.AUTO_APPLE_LOGIN = True
    d.load_account_pool()

    print(f"远程任务 {job.get('job_id')} · {company.get('公司中文名')}", flush=True)
    print(f"国家/地区: {region}", flush=True)
    print(f"省份: {company.get('省份')} 城市: {company.get('城市')}", flush=True)

    job["status"] = "running"
    job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")

    pw = sync_playwright().start()
    ctx = None
    try:
        ctx = d.launch_browser_context(pw)
        page = ctx.pages[0] if ctx.pages else ctx.new_page()
        page, _icloud = d.bootstrap_dual_login(ctx, page)
        if not d._duns_login_ready(page):
            raise RuntimeError("DUNS 登录未就绪")

        ok, status, remark = d.fill_company_form(page, company)
        duns = ""
        # 备注里有时带编码；已获编码时从页面/备注抽
        import re

        m = re.search(r"\b(\d{9})\b", str(remark or ""))
        if m:
            duns = m.group(1)
        if status == d.STATUS_GOT_DUNS and not duns:
            # 尝试读编码列逻辑之外：remark 本身可能就是码
            digits = re.sub(r"\D", "", str(remark or ""))
            if len(digits) == 9:
                duns = digits

        _update_excel(
            str(job.get("excel") or ""),
            int(job.get("row") or 0),
            company,
            status,
            str(remark or ""),
            duns=duns,
        )
        job["status"] = "done" if ok else "finished"
        job["result"] = {"ok": ok, "status": status, "remark": remark, "duns": duns}
        print(f"✅ 结束 ok={ok} status={status} remark={remark}", flush=True)
        # 短暂停一下方便本机看结果页
        time.sleep(2)
        return 0 if ok else 1
    except Exception as exc:
        traceback.print_exc()
        job["status"] = "error"
        job["error"] = str(exc)
        try:
            _update_excel(
                str(job.get("excel") or ""),
                int(job.get("row") or 0),
                company,
                d.STATUS_FAILED,
                f"远程执行失败: {exc}",
            )
        except Exception:
            pass
        return 1
    finally:
        job["finished_at"] = datetime.now().isoformat(timespec="seconds")
        try:
            job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")
        except OSError:
            pass
        try:
            if ctx:
                ctx.close()
        except Exception:
            pass
        try:
            pw.stop()
        except Exception:
            pass


if __name__ == "__main__":
    raise SystemExit(main())
