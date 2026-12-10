"""
历史 + 本批 重复检测

数据文件：blacklist_history.json（与安卓火箭表无关）

规则：
1. 仅同名（如张伟）但身份证号不同 → 正常，不报
2. 同一人（身份证号相同）+ 不同营业执照 + 法人一致 → 一人多公司，可用（不报错）
3. 个人资料 + 营业执照都相同 → 严重重复
4. 仅信用代码相同（执照重复）→ 严重重复
5. 公司名称相同（含无证号的早期 GG-T 料子池）→ 严重重复
"""

from __future__ import annotations

import json
import logging
import re
from datetime import datetime
from pathlib import Path
from typing import Any, Optional

logger = logging.getLogger(__name__)

DEFAULT_HISTORY_FILE = "blacklist_history.json"


class Blacklist:
    """历史重复黑名单 + 本批查重"""

    def __init__(self, history_path: str | Path | None = None):
        self.history_path = Path(history_path) if history_path else Path(DEFAULT_HISTORY_FILE)
        self.history: list[dict[str, Any]] = []
        self.batch: list[dict[str, Any]] = []
        self.loaded: bool = False

    # ------------------------------------------------------------------ #
    #  加载 / 保存
    # ------------------------------------------------------------------ #

    def load(self, history_path: str | Path | None = None) -> int:
        if history_path:
            self.history_path = Path(history_path)

        if not self.history_path.exists():
            self.history = []
            self.loaded = True
            self._save(self.history)  # 建空文件
            logger.info("已创建空黑名单文件: %s", self.history_path)
            return 0

        try:
            with open(self.history_path, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (json.JSONDecodeError, OSError) as e:
            logger.warning("黑名单文件读取失败，将使用空列表: %s", e)
            self.history = []
            self.loaded = True
            return 0

        if isinstance(raw, dict):
            self.history = list(raw.get("records") or [])
        elif isinstance(raw, list):
            self.history = raw
        else:
            self.history = []

        self.loaded = True
        logger.info("黑名单已加载: %d 条历史记录 (%s)", len(self.history), self.history_path)
        return len(self.history)

    def save(self) -> None:
        """把本批新记录合并进历史并落盘（按身份证号+信用代码去重）"""
        merged = list(self.history)
        existing = {_record_key(r) for r in merged if _record_key(r)}

        added = 0
        for r in self.batch:
            key = _record_key(r)
            if not key or key in existing:
                continue
            merged.append(r)
            existing.add(key)
            added += 1

        self.history = merged
        self._save(merged)
        logger.info("黑名单已更新: 新增 %d 条，合计 %d 条 → %s",
                    added, len(merged), self.history_path)

    def _save(self, records: list[dict]) -> None:
        self.history_path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "updated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "count": len(records),
            "records": records,
        }
        with open(self.history_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, ensure_ascii=False, indent=2)

    # ------------------------------------------------------------------ #
    #  查重：对比历史 + 本批已处理
    # ------------------------------------------------------------------ #

    def check(self, data) -> list[str]:
        """
        对比历史 + 本批。返回异常文案列表（空=无问题）。
        注意：调用方应在 check 之后再 register，保证「先比后登」。
        """
        if not self.loaded:
            return []

        reasons: list[str] = []
        current = _from_person_data(data)

        # 没有可识别指纹时无法查重（证号 / 信用代码 / 公司名）
        if (
            not current.get("id_number")
            and not current.get("credit_code")
            and not _norm_company(current.get("company_name"))
        ):
            return []

        for scope, pool in (("历史", self.history), ("本批", self.batch)):
            for old in pool:
                hit = _compare(current, old, scope)
                if hit and hit not in reasons:
                    reasons.append(hit)

        return reasons

    def register(self, data) -> None:
        """本批处理完一个人后登记，供后续本批对比；跑完再 save 进历史。"""
        rec = _from_person_data(data)
        if not rec.get("id_number") and not rec.get("credit_code"):
            return
        rec["added_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.batch.append(rec)

    def merge_records(self, records: list[dict], added_at: str | None = None) -> int:
        """把外部历史（OCR 总表 / 火箭池）并进 history，按 _record_key 去重。"""
        if not self.loaded:
            self.load()
        existing = {_record_key(r) for r in self.history if _record_key(r)}
        ts = added_at or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        added = 0
        for rec in records:
            key = _record_key(rec)
            if not key or key in existing:
                continue
            item = dict(rec)
            item.setdefault("added_at", ts)
            self.history.append(item)
            existing.add(key)
            added += 1
        return added

    # 兼容旧调用名
    def check_and_register(self, data) -> list[str]:
        reasons = self.check(data)
        self.register(data)
        return reasons


# ------------------------------------------------------------------ #
#  比对规则
# ------------------------------------------------------------------ #

def _from_person_data(data) -> dict[str, Any]:
    return {
        "name": (getattr(data, "name", None) or "").strip(),
        "id_number": (getattr(data, "id_number", None) or "").strip().upper(),
        "address": (getattr(data, "address", None) or "").strip(),
        "credit_code": (getattr(data, "credit_code", None) or "").strip().upper(),
        "company_name": (getattr(data, "company_name", None) or "").strip(),
        "legal_person": (getattr(data, "legal_person", None) or "").strip(),
        "folder_name": (getattr(data, "folder_name", None) or "").strip(),
        "source_dir": (getattr(data, "source_dir", None) or "").strip(),
    }


def _record_key(rec: dict) -> str:
    """历史去重键：身份证号|信用代码；都没有时退回公司名（早期 GG-T 池）。"""
    idn = (rec.get("id_number") or "").strip().upper()
    cc = (rec.get("credit_code") or "").strip().upper()
    if idn or cc:
        return f"{idn}|{cc}"
    co = _norm_company(rec.get("company_name"))
    if co:
        return f"CO|{co}"
    return ""


def _same_person(a: dict, b: dict) -> bool:
    """是否同一人：优先身份证号；没有证号时不靠纯同名判断。"""
    id_a = (a.get("id_number") or "").strip().upper()
    id_b = (b.get("id_number") or "").strip().upper()
    if id_a and id_b:
        return id_a == id_b
    # 无身份证号时：不把「同名」当同一人（张伟正常）
    return False


def _same_license(a: dict, b: dict) -> bool:
    ca = (a.get("credit_code") or "").strip().upper()
    cb = (b.get("credit_code") or "").strip().upper()
    return bool(ca and cb and ca == cb)


_GG_CODE = re.compile(r"^GG[-–]?[A-Z]?\d+$", re.I)


def _norm_company(name: str | None) -> str:
    """去空白、统一中英文括号。GG-T150 这种账号编号不当公司名。"""
    s = re.sub(r"\s+", "", str(name or ""))
    s = s.replace("（", "(").replace("）", ")")
    s = s.replace("【", "[").replace("】", "]")
    if not s or _GG_CODE.match(s):
        return ""
    return s


def _same_company(a: dict, b: dict) -> bool:
    ca = _norm_company(a.get("company_name"))
    cb = _norm_company(b.get("company_name"))
    return bool(ca and cb and ca == cb)


def _ref(old: dict) -> str:
    folder = old.get("folder_name") or ""
    src = old.get("source_dir") or ""
    if src and folder:
        return f"{src}/{folder}"
    return folder or src or "未知来源"


def _same_legal_person(a: dict, b: dict) -> bool:
    """法人是否一致（去空白后比较；缺一侧则用身份证姓名兜底）"""
    def lp(rec: dict) -> str:
        v = (rec.get("legal_person") or "").strip()
        if not v:
            v = (rec.get("name") or "").strip()
        return re.sub(r"\s+", "", v)

    la, lb = lp(a), lp(b)
    return bool(la and lb and la == lb)


def _compare(current: dict, old: dict, scope: str) -> Optional[str]:
    """
    返回命中说明，或 None。
    - 严重：执照相同，或（同一人且执照相同）
    - 一人多公司：同一人、公司信息不同、法人一样 → 可用，不报错
    - 仅同名：忽略
    """
    same_person = _same_person(current, old)
    same_license = _same_license(current, old)
    ref = _ref(old)

    # 严重：个人 + 执照都一样
    if same_person and same_license:
        return (
            f"严重重复({scope}): 个人资料与营业执照完全相同"
            f" [身份证 {current.get('id_number')} / 信用代码 {current.get('credit_code')}]"
            f" ← {_ref(old)}"
        )

    # 严重：同一营业执照（即使姓名不同也视为料子执照重复）
    if same_license and not same_person:
        return (
            f"严重重复({scope}): 营业执照(统一社会信用代码)相同"
            f" [{current.get('credit_code')}] ← {ref}"
        )

    # 严重：公司名相同（早期 GG-T 池没有证号/信用代码时用这一条）
    if _same_company(current, old):
        return (
            f"严重重复({scope}): 公司名称相同"
            f" [{current.get('company_name')}] ← {ref}"
        )

    # 同一人 + 不同公司：法人一致 → 可用（仅日志）；否则提示异常
    if same_person and not same_license:
        cur_cc = current.get("credit_code") or ""
        old_cc = old.get("credit_code") or ""
        if cur_cc or old_cc:
            if _same_legal_person(current, old):
                logger.info(
                    "一人多公司(%s，可用): 同一人不同执照且法人一致"
                    " [身份证 %s] 本条=%s / 已有=%s ← %s",
                    scope,
                    current.get("id_number"),
                    cur_cc or "无",
                    old_cc or "无",
                    ref,
                )
                return None
            return (
                f"一人多公司异常({scope}): 同一人不同执照且法人不一致"
                f" [身份证 {current.get('id_number')}]"
                f" 本条法人={current.get('legal_person') or current.get('name') or '无'}"
                f" / 已有法人={old.get('legal_person') or old.get('name') or '无'}"
                f" ← {ref}"
            )

    # 仅同名、证号不同或都无证号 → 正常，不报
    return None


_NAME_FROM_DUMP = re.compile(r"姓名[:：\s]*([^\s\n性别]+)")


def _person_name_from_text(text: str) -> str:
    t = str(text or "").strip()
    if not t:
        return ""
    m = _NAME_FROM_DUMP.search(t)
    if m:
        return re.sub(r"\s+", "", m.group(1))
    compact = re.sub(r"\s+", "", t)
    if "\n" not in t and 1 < len(compact) <= 8:
        return compact
    first = t.split("\n")[0].strip()
    first = re.sub(r"^姓名[:：\s]*", "", first)
    first = re.sub(r"\s+", "", first)
    if 1 < len(first) <= 8:
        return first
    return ""


def records_from_rocket_rows(rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    从安卓火箭「新安卓料子池」行生成黑名单记录。
    公司名称列若是 GG-T150 这种账号，改用「公司中文名称」。
    """
    out: list[dict[str, Any]] = []
    for rec in rows:
        raw_co = str(rec.get("公司名称") or "").strip()
        zh_co = str(rec.get("公司中文名称") or "").strip()
        raw_compact = re.sub(r"\s+", "", raw_co)
        if _GG_CODE.match(raw_compact) or not _norm_company(raw_co):
            company = zh_co
        else:
            company = raw_co
        if not _norm_company(company):
            continue
        gacc = str(rec.get("映射谷歌账号") or "").strip()
        folder = gacc or (raw_co if _GG_CODE.match(raw_compact) else "")
        batch = str(rec.get("料子批次") or "").strip() or "早期料子池"
        out.append(
            {
                "name": _person_name_from_text(str(rec.get("人员信息") or "")),
                "id_number": "",
                "address": str(rec.get("家庭住址") or "").strip(),
                "credit_code": "",
                "company_name": company,
                "legal_person": "",
                "folder_name": folder,
                "source_dir": batch,
            }
        )
    return out
