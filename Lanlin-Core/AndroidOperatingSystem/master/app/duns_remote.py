"""局域网远程提交邓白氏申请 → 本机 Chrome 执行。"""

from __future__ import annotations

import json
import os
import subprocess
import time
import uuid
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from app import batch_store
from app.duns_board import (
    DUNS_DIR,
    PROJECT_ROOT,
    _free_profile_chrome,
    _pick_excel,
    DEFAULT_PROFILE,
    duns_autofill_alive,
    login_keepopen_alive,
    sync_duns_prep,
)

QUEUE_DIR = PROJECT_ROOT / "data" / "duns_remote_queue"
WORKER = PROJECT_ROOT / "scripts" / "run_remote_duns_one.py"

REGION_OPTIONS = (
    "China mainland",
    "Hong Kong",
    "Macao",
    "Taiwan",
)

PROVINCE_OPTIONS = (
    "Anhui",
    "Beijing",
    "Chongqing",
    "Fujian",
    "Gansu",
    "Guangdong",
    "Guangxi",
    "Guizhou",
    "Hainan",
    "Hebei",
    "Heilongjiang",
    "Henan",
    "Hong Kong",
    "Hubei",
    "Hunan",
    "Inner Mongolia",
    "Jiangsu",
    "Jiangxi",
    "Jilin",
    "Liaoning",
    "Macao",
    "Ningxia",
    "Qinghai",
    "Shaanxi",
    "Shandong",
    "Shanghai",
    "Shanxi",
    "Sichuan",
    "Taiwan",
    "Tianjin",
    "Tibet",
    "Xinjiang",
    "Yunnan",
    "Zhejiang",
)

# 中文省名 → Apple 下拉
_CN_PROVINCE = {
    "北京": "Beijing",
    "北京市": "Beijing",
    "天津": "Tianjin",
    "天津市": "Tianjin",
    "上海": "Shanghai",
    "上海市": "Shanghai",
    "重庆": "Chongqing",
    "重庆市": "Chongqing",
    "河北": "Hebei",
    "河北省": "Hebei",
    "山西": "Shanxi",
    "山西省": "Shanxi",
    "辽宁": "Liaoning",
    "辽宁省": "Liaoning",
    "吉林": "Jilin",
    "吉林省": "Jilin",
    "黑龙江": "Heilongjiang",
    "黑龙江省": "Heilongjiang",
    "江苏": "Jiangsu",
    "江苏省": "Jiangsu",
    "浙江": "Zhejiang",
    "浙江省": "Zhejiang",
    "安徽": "Anhui",
    "安徽省": "Anhui",
    "福建": "Fujian",
    "福建省": "Fujian",
    "江西": "Jiangxi",
    "江西省": "Jiangxi",
    "山东": "Shandong",
    "山东省": "Shandong",
    "河南": "Henan",
    "河南省": "Henan",
    "湖北": "Hubei",
    "湖北省": "Hubei",
    "湖南": "Hunan",
    "湖南省": "Hunan",
    "广东": "Guangdong",
    "广东省": "Guangdong",
    "海南": "Hainan",
    "海南省": "Hainan",
    "四川": "Sichuan",
    "四川省": "Sichuan",
    "贵州": "Guizhou",
    "贵州省": "Guizhou",
    "云南": "Yunnan",
    "云南省": "Yunnan",
    "陕西": "Shaanxi",
    "陕西省": "Shaanxi",
    "甘肃": "Gansu",
    "甘肃省": "Gansu",
    "青海": "Qinghai",
    "青海省": "Qinghai",
    "台湾": "Taiwan",
    "台湾省": "Taiwan",
    "内蒙古": "Inner Mongolia",
    "内蒙古自治区": "Inner Mongolia",
    "广西": "Guangxi",
    "广西壮族自治区": "Guangxi",
    "西藏": "Tibet",
    "西藏自治区": "Tibet",
    "宁夏": "Ningxia",
    "宁夏回族自治区": "Ningxia",
    "新疆": "Xinjiang",
    "新疆维吾尔自治区": "Xinjiang",
    "香港": "Hong Kong",
    "澳门": "Macao",
}


def form_meta() -> dict:
    return {
        "regions": list(REGION_OPTIONS),
        "provinces": list(PROVINCE_OPTIONS),
        "default_region": "China mainland",
    }


def _cell(row, idx: dict, *names: str) -> str:
    for name in names:
        i = idx.get(name)
        if i is not None and i < len(row) and row[i] is not None:
            s = str(row[i]).strip()
            if s:
                return s
    return ""


def _norm_province(raw: str) -> str:
    s = (raw or "").strip()
    if not s:
        return ""
    if s in PROVINCE_OPTIONS:
        return s
    if s in _CN_PROVINCE:
        return _CN_PROVINCE[s]
    # "Hubei Province" → Hubei
    for opt in PROVINCE_OPTIONS:
        if s.lower().startswith(opt.lower()):
            return opt
    return s


def prefill_row(batch_id: str, row: int) -> dict:
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = _pick_excel(batch)
    if not excel or not Path(excel).is_file():
        raise FileNotFoundError("缺少总表")
    wb = load_workbook(excel, data_only=True, read_only=True)
    try:
        ws = wb.active
        rows = ws.iter_rows(values_only=True)
        headers = [str(c).strip() if c else "" for c in next(rows)]
        idx = {h: i for i, h in enumerate(headers) if h}
        target = None
        for rno, r in enumerate(rows, start=2):
            if rno == row:
                target = r
                break
        if target is None:
            raise ValueError(f"行号无效: {row}")
        province = _norm_province(
            _cell(target, idx, "公司住址省份", "企查查省份", "省份")
        )
        return {
            "row": row,
            "batch_id": batch_id,
            "excel": excel,
            "公司中文名": _cell(target, idx, "公司名称", "公司中文名"),
            "公司英文名": _cell(target, idx, "英文名称", "公司英文名"),
            "公司地址": _cell(
                target, idx, "公司住址街道", "公司住所", "企查查企业地址", "公司地址"
            ),
            "城市": _cell(target, idx, "公司住址城市", "企查查城市", "城市"),
            "省份": province,
            "邮政编码": _cell(target, idx, "公司住址邮编", "邮政编码", "邮编"),
            "国家地区": "China mainland",
            "邓白氏状态": _cell(target, idx, "邓白氏状态"),
        }
    finally:
        wb.close()


def _validate_payload(body: dict) -> dict:
    cn = str(body.get("公司中文名") or "").strip()
    en = str(body.get("公司英文名") or "").strip()
    addr = str(body.get("公司地址") or "").strip()
    city = str(body.get("城市") or "").strip()
    province = _norm_province(str(body.get("省份") or "").strip())
    postal = str(body.get("邮政编码") or "").strip()
    region = str(body.get("国家地区") or "China mainland").strip() or "China mainland"
    if not cn:
        raise ValueError("请填写公司中文名")
    if not en:
        raise ValueError("请填写公司英文名")
    if not addr:
        raise ValueError("请填写公司地址（英文街道）")
    if not city:
        raise ValueError("请填写城市")
    if not province:
        raise ValueError("请填写省份/地区")
    if not postal:
        raise ValueError("请填写邮政编码")
    if region not in REGION_OPTIONS and region != "China mainland":
        # 允许自定义，但提醒常见值
        pass
    return {
        "公司中文名": cn,
        "公司英文名": en,
        "公司地址": addr,
        "城市": city,
        "省份": province,
        "邮政编码": postal,
        "国家地区": region,
    }


def submit_remote_apply(batch_id: str, body: dict) -> dict:
    """校验字段、落盘任务、在本机拉起执行进程。"""
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    if duns_autofill_alive():
        raise RuntimeError("本机邓白氏自动填表正在跑，请稍后再提交远程申请")

    company = _validate_payload(body)
    excel = _pick_excel(batch)
    if not excel or not Path(excel).is_file():
        raise FileNotFoundError("缺少总表，无法回写结果")

    row = body.get("row")
    try:
        row_i = int(row) if row is not None and str(row).strip() != "" else 0
    except (TypeError, ValueError) as exc:
        raise ValueError("行号无效") from exc

    QUEUE_DIR.mkdir(parents=True, exist_ok=True)
    job_id = uuid.uuid4().hex[:12]
    job = {
        "job_id": job_id,
        "batch_id": batch_id,
        "row": row_i,
        "excel": excel,
        "company": company,
        "created_at": datetime.now().isoformat(timespec="seconds"),
        "status": "queued",
    }
    job_path = QUEUE_DIR / f"{job_id}.json"
    job_path.write_text(json.dumps(job, ensure_ascii=False, indent=2), encoding="utf-8")

    # 远程执行需独占 Chrome profile：关掉保活/旧窗口
    if login_keepopen_alive():
        _free_profile_chrome(DEFAULT_PROFILE)
        time.sleep(0.5)

    py = DUNS_DIR / "venv" / "bin" / "python"
    if not py.is_file():
        raise FileNotFoundError(f"找不到邓白氏 Python: {py}")
    if not WORKER.is_file():
        raise FileNotFoundError(f"找不到执行脚本: {WORKER}")

    log_dir = PROJECT_ROOT / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"duns_remote_{job_id}.log"
    log_file = log_path.open("w", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            [str(py), "-u", str(WORKER), str(job_path)],
            cwd=str(DUNS_DIR),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
    except OSError as exc:
        log_file.close()
        raise RuntimeError(f"无法启动本机执行: {exc}") from exc

    time.sleep(0.6)
    if proc.poll() is not None:
        detail = ""
        try:
            detail = log_path.read_text(encoding="utf-8", errors="ignore")[-400:]
        except OSError:
            pass
        raise RuntimeError(
            "本机执行进程立刻退出了"
            + (f"：{detail}" if detail.strip() else f"，见 {log_path}")
        )

    try:
        sync_duns_prep(batch_id)
    except Exception:
        pass

    return {
        "ok": True,
        "job_id": job_id,
        "pid": proc.pid,
        "log": str(log_path),
        "job": str(job_path),
        "company": company["公司中文名"],
        "message": (
            f"已传到本机执行：{company['公司中文名']}。"
            "请在主机上看 Chrome；验证码若弹出需在本机处理。"
        ),
    }
