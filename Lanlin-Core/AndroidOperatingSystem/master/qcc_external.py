"""
外部企查查回填 — 公共解析工具
解析企查查批量导出的「企业基础工商信息」与「风险排查」Excel。
"""

from __future__ import annotations

import logging
import re
from collections import defaultdict
from pathlib import Path
from typing import Any, Optional

from openpyxl import load_workbook

logger = logging.getLogger(__name__)

# 风险统计表中计数字段白名单（与明细 sheet 名对应）
RISK_COUNT_TYPES = {
    "司法案件", "失信被执行人", "被执行人", "限制高消费", "终本案件",
    "裁判文书", "立案信息", "开庭公告", "破产重整", "股权冻结", "限制出境",
    "行政处罚", "经营异常", "严重违法", "环保处罚", "税务非正常户", "欠税公告",
    "税收违法", "惩戒名单", "不良行为", "股权出质", "股权质押", "动产抵押",
    "土地抵押", "简易注销", "注销备案", "公示催告",
}

# 存续类登记状态关键词
ACTIVE_STATUS_KW = ("存续", "在业", "开业", "在营", "正常")

# 重大登记状态：直接不可用
MAJOR_INACTIVE_STATUS_KW = ("注销", "撤销", "吊销", "清算")

# 可试用风险：只打备注，不因这些判不可用
# （「未公示年报」「经营场所联系不上」通常挂在经营异常明细里）
SOFT_RISK_TYPES = frozenset({
    "税务非正常户",
    "经营异常",
    "司法案件",
    "开庭公告",
    "裁判文书",
    "立案信息",
})


def _clean(val) -> str:
    if val is None:
        return ""
    s = str(val).strip()
    if s in ("-", "—", "None", "none", "null"):
        return ""
    return s


def _norm_name(s: str) -> str:
    s = re.sub(r"\s+", "", (s or "").strip())
    s = re.sub(r"[（(][^)）]*[)）]", "", s)
    return s.lower()


def _find_header_row(ws, scan: int = 8) -> tuple[int, list[str]]:
    """找含最多有效表头的行（跳过声明行）。"""
    best_i, best_headers, best_score = 1, [], -1
    for i in range(1, scan + 1):
        vals = [_clean(ws.cell(i, c).value) for c in range(1, ws.max_column + 1)]
        # 典型表头特征
        joined = "".join(vals)
        score = sum(1 for v in vals if v)
        if "企业名称" in vals or "统一社会信用代码" in vals or "排查结果" in vals:
            score += 50
        if "声明" in joined or "仅供参考" in joined:
            score -= 100
        if score > best_score:
            best_score, best_i, best_headers = score, i, vals
    return best_i, best_headers


def _row_dict(ws, row: int, headers: list[str]) -> dict[str, str]:
    d = {}
    for c, h in enumerate(headers, 1):
        if not h:
            continue
        d[h] = _clean(ws.cell(row, c).value)
    return d


# ------------------------------------------------------------------ #
#  企业基础工商信息
# ------------------------------------------------------------------ #

def load_basic_info(path: str | Path) -> dict[str, dict[str, str]]:
    """
    返回索引：credit_code → 记录，同时建立 company_name → 记录。
    同一企业两条键都指向同一 dict。
    """
    path = Path(path)
    wb = load_workbook(path, data_only=True)
    ws = wb.active
    hdr_row, headers = _find_header_row(ws)
    logger.info("工商信息表头行=%d 列数=%d 文件=%s", hdr_row, len([h for h in headers if h]), path.name)

    by_code: dict[str, dict] = {}
    by_name: dict[str, dict] = {}

    for r in range(hdr_row + 1, ws.max_row + 1):
        row = _row_dict(ws, r, headers)
        name = row.get("企业名称") or row.get("原文件导入名称") or ""
        code = (row.get("统一社会信用代码") or "").upper()
        if not name and not code:
            continue
        rec = {
            "company_name": name,
            "credit_code": code,
            "legal_person": row.get("法定代表人", ""),
            "reg_status": row.get("登记状态", ""),
            "english_name": row.get("英文名", ""),
            "address": row.get("企业地址", "") or row.get("通信地址", ""),
            "province": row.get("所属省份", ""),
            "city": row.get("所属城市", ""),
            "district": row.get("所属区县", ""),
            "reg_capital": row.get("注册资本", ""),
            "establish_date": row.get("成立日期", ""),
            "company_type": row.get("企业（机构）类型", "") or row.get("企业类型", ""),
            "match_method": row.get("匹配方式", ""),
            "history_names": row.get("曾用名", ""),
            "_source_row": r,
        }
        if code:
            by_code[code] = rec
        if name:
            by_name[_norm_name(name)] = rec

    wb.close()
    logger.info("工商信息加载: 信用代码 %d 条 / 企业名 %d 条", len(by_code), len(by_name))
    return {"by_code": by_code, "by_name": by_name}


def lookup_basic(index: dict, credit_code: str = "", company_name: str = "") -> Optional[dict]:
    code = (credit_code or "").strip().upper()
    if code and code in index["by_code"]:
        return index["by_code"][code]
    key = _norm_name(company_name)
    if key and key in index["by_name"]:
        return index["by_name"][key]
    return None


def is_active_status(status: str) -> bool:
    s = status or ""
    if any(kw in s for kw in ("注销", "吊销", "撤销", "迁出", "停业", "歇业", "关闭", "清算")):
        return False
    return any(kw in s for kw in ACTIVE_STATUS_KW)


def is_major_inactive_status(status: str) -> bool:
    """注销 / 撤销 / 吊销 / 清算 → 重大异常，不可用。"""
    s = status or ""
    return any(kw in s for kw in MAJOR_INACTIVE_STATUS_KW)


def split_risk_hits(summary_hits: dict | None) -> tuple[dict, dict]:
    """拆成 (soft_hits, hard_hits)。"""
    hits = summary_hits or {}
    soft, hard = {}, {}
    for k, v in hits.items():
        if k in SOFT_RISK_TYPES:
            soft[k] = v
        else:
            hard[k] = v
    return soft, hard


def format_hits(hits: dict) -> str:
    if not hits:
        return ""
    return "；".join(f"{k}×{v}" for k, v in hits.items())


# ------------------------------------------------------------------ #
#  风险排查
# ------------------------------------------------------------------ #

def load_risk_report(path: str | Path) -> dict[str, Any]:
    """
    返回:
      by_name / by_code → {
        summary_hits: {风险类型: 次数},
        detail_lines: [文字说明, ...],
        reg_status, legal_person, credit_code, ...
      }
    """
    path = Path(path)
    wb = load_workbook(path, data_only=True)

    # ---- 统计 sheet ----
    ws = wb["统计"] if "统计" in wb.sheetnames else wb.active
    hdr_row, headers = _find_header_row(ws)
    count_cols = [
        (i + 1, h) for i, h in enumerate(headers)
        if h in RISK_COUNT_TYPES
    ]

    by_name: dict[str, dict] = {}
    by_code: dict[str, dict] = {}

    for r in range(hdr_row + 1, ws.max_row + 1):
        row = _row_dict(ws, r, headers)
        name = row.get("企业名称", "")
        if not name:
            continue
        code = (row.get("统一社会信用代码") or "").upper()
        hits = {}
        for c, h in count_cols:
            raw = ws.cell(r, c).value
            try:
                n = float(raw or 0)
            except (TypeError, ValueError):
                n = 0
            if n > 0:
                hits[h] = int(n) if n == int(n) else n

        rec = {
            "company_name": name,
            "credit_code": code,
            "scan_result": _clean(row.get("排查结果")),
            "summary_hits": hits,
            "detail_lines": [],
            "reg_status": row.get("登记状态", ""),
            "legal_person": row.get("法定代表人", ""),
        }
        by_name[_norm_name(name)] = rec
        if code:
            by_code[code] = rec

    # ---- 各风险明细 sheet ----
    DETAIL_REASON_FIELDS = [
        "列入经营异常名录原因", "违法事实", "主要违法事实", "案件性质",
        "处罚结果", "注销结果", "公告名称", "案由", "案件名称", "文书标题",
        "欠税税种", "公告状态",
    ]
    DETAIL_EXTRA_FIELDS = [
        "列入日期", "处罚日期", "发布日期", "立案日期", "终本日期",
        "开庭时间", "公告期", "案号", "罚款金额（元）", "涉案金额(元)",
        "执行标的(元)", "欠税余额(元)", "作出决定机关（列入）", "处罚单位",
        "所属税务机关", "列入机关", "执行法院", "法院",
    ]

    for sn in wb.sheetnames:
        if sn == "统计":
            continue
        ws = wb[sn]
        hdr_row, headers = _find_header_row(ws)
        if "企业名称" not in headers:
            continue
        for r in range(hdr_row + 1, ws.max_row + 1):
            row = _row_dict(ws, r, headers)
            name = row.get("企业名称", "")
            if not name:
                continue
            key = _norm_name(name)
            rec = by_name.get(key)
            if not rec:
                # 统计表没有、明细有 → 补一条
                rec = {
                    "company_name": name,
                    "credit_code": "",
                    "scan_result": "",
                    "summary_hits": {sn: 1},
                    "detail_lines": [],
                    "reg_status": "",
                    "legal_person": "",
                }
                by_name[key] = rec

            reason_parts = []
            for f in DETAIL_REASON_FIELDS:
                if row.get(f):
                    reason_parts.append(row[f])
            extras = []
            for f in DETAIL_EXTRA_FIELDS:
                if row.get(f):
                    extras.append(f"{f}={row[f]}")
            body = "；".join(reason_parts) if reason_parts else "有记录"
            extra = f"（{'；'.join(extras[:4])}）" if extras else ""
            line = f"[{sn}] {body}{extra}"
            rec["detail_lines"].append(line)
            # 汇总命中也补上该类型
            if sn not in rec["summary_hits"]:
                rec["summary_hits"][sn] = rec["summary_hits"].get(sn, 0) + 1

    wb.close()
    logger.info("风险排查加载: %d 家企业", len(by_name))
    return {"by_name": by_name, "by_code": by_code}


def lookup_risk(index: dict, credit_code: str = "", company_name: str = "") -> Optional[dict]:
    code = (credit_code or "").strip().upper()
    if code and code in index["by_code"]:
        return index["by_code"][code]
    key = _norm_name(company_name)
    if key and key in index["by_name"]:
        return index["by_name"][key]
    return None


def format_risk_summary(rec: dict) -> str:
    hits = rec.get("summary_hits") or {}
    if not hits:
        return ""
    return "；".join(f"{k}×{v}" for k, v in hits.items())


def format_risk_detail(rec: dict, max_lines: int = 8) -> str:
    lines = rec.get("detail_lines") or []
    if not lines:
        # 无明细时用汇总兜底
        s = format_risk_summary(rec)
        return f"风险汇总: {s}" if s else ""
    shown = lines[:max_lines]
    more = f"；…共{len(lines)}条" if len(lines) > max_lines else ""
    return "；".join(shown) + more
