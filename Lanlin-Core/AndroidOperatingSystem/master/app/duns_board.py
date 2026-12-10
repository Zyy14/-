from __future__ import annotations

import os
import re
import subprocess
import time
from collections import Counter
from datetime import datetime
from pathlib import Path

from openpyxl import load_workbook

from app import batch_store
from app.batch_store import list_batches

PROJECT_ROOT = Path(__file__).resolve().parents[1]
OUTPUT_DIR = PROJECT_ROOT / "output"
DUNS_DIR = Path("/Users/yangyuxin/Desktop/邓白氏查询")
DUNS_URL = "https://developer.apple.com/enroll/duns-lookup/#!/search"
ICLOUD_MAIL_URL = "https://www.icloud.com/mail/"
CHROME_BIN = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
DEFAULT_PROFILE = DUNS_DIR / "chrome_profile_jorvani82"

_STATUS_ACTIVE = (
    "已获编码",
    "已提交",
    "失败",
    "相似异常",
    "未找到组织",
    "填写中",
    "名称不匹配",
    "提交未跳转",
    "地址不匹配",
    "待人工审查",
    "待人工检查",
)
# 脚本自动判出的异常（可重跑 / 看截图）
_ANOMALY_STATUS = frozenset(
    {
        "失败",
        "相似异常",
        "未找到组织",
        "名称不匹配",
        "提交未跳转",
        "地址不匹配",
    }
)
# 需人手填 DUNS / 人工审查
_MANUAL_STATUS = frozenset(
    {
        "待人工审查",
        "待人工检查",
    }
)
ERROR_SCREENSHOT_DIR = DUNS_DIR / "错误截图"


def _pgrep(pattern: str) -> bool:
    try:
        out = subprocess.check_output(["pgrep", "-f", pattern], text=True)
        return bool(out.strip())
    except Exception:
        return False


def duns_autofill_alive() -> bool:
    return (
        _pgrep("duns_auto_apply.py")
        or _pgrep("resume_fetch_then_continue")
        or _pgrep("run_duns_resume.py")
    )


def login_keepopen_alive() -> bool:
    return _pgrep("login_keepopen.py")


def profile_chrome_alive(profile: Path | None = None) -> bool:
    """邓白氏专用 profile 的 Chrome 是否还在（窗口被关则 False）。"""
    p = profile or DEFAULT_PROFILE
    return _pgrep(f"user-data-dir={p}")


def duns_alive() -> bool:
    """自动填表或手动自动登录任一在跑，都视为占着邓白氏 Chrome。"""
    return duns_autofill_alive() or login_keepopen_alive()


def _clear_profile_locks(profile: Path) -> None:
    for name in ("SingletonLock", "SingletonCookie", "SingletonSocket"):
        p = profile / name
        try:
            if p.exists() or p.is_symlink():
                p.unlink()
        except OSError:
            pass


def _kill_login_keepopen() -> None:
    try:
        subprocess.run(
            ["pkill", "-f", "login_keepopen.py"],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass
    for _ in range(10):
        if not login_keepopen_alive():
            break
        time.sleep(0.2)


def _free_profile_chrome(profile: Path) -> None:
    """关掉占用邓白氏 profile 的 Chrome，避免 Playwright 抢锁失败。"""
    pattern = f"user-data-dir={profile}"
    try:
        subprocess.run(
            ["pkill", "-f", pattern],
            check=False,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
    except OSError:
        pass
    for _ in range(10):
        if not _pgrep(pattern):
            break
        time.sleep(0.2)
    _clear_profile_locks(profile)


def _latest_log(tag: str) -> Path | None:
    files = sorted(
        OUTPUT_DIR.glob(f"duns_run_{tag}_*.log"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    if files:
        return files[0]
    files = sorted(
        OUTPUT_DIR.glob("duns_run_*.log"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return files[0] if files else None


def _pick_excel(batch) -> str:
    paths = batch.artifact_paths or {}
    for key in ("qcc_verified", "id_info"):
        p = paths.get(key)
        if p and Path(p).is_file():
            return str(p)
    cands = sorted(
        OUTPUT_DIR.glob(f"证件信息_外部验证_{batch.tag}_*.xlsx"),
        key=lambda p: p.stat().st_mtime,
        reverse=True,
    )
    return str(cands[0]) if cands else ""


def _get_batch(batch_id: str | None = None):
    batches = list_batches()
    if batch_id:
        return next((b for b in batches if b.id == batch_id), None)
    for b in batches:
        if b.artifact_paths.get("qcc_verified") or b.prep_status.get("qcc_import") == "done":
            return b
    return batches[0] if batches else None


def _read_status_counts(excel: str) -> tuple[Counter[str], list[dict], str, dict]:
    status: Counter[str] = Counter()
    recent: list[dict] = []
    current = ""
    skipped = 0  # 是否有效=否 且邓白氏空
    pending = 0  # 是否有效=是（或空）且邓白氏空
    wb = load_workbook(excel, data_only=True, read_only=True)
    try:
        ws = wb.active
        rows = ws.iter_rows(values_only=True)
        headers = [str(c).strip() if c else "" for c in next(rows)]
        idx = {h: i for i, h in enumerate(headers) if h}
        st_i = idx.get("邓白氏状态")
        cn_i = idx.get("公司名称")
        rem_i = idx.get("邓白氏备注")
        duns_i = idx.get("DUNS编码")
        time_i = idx.get("邓白氏提交时间")
        us_i = idx.get("是否有效") or idx.get("是否可用")
        for rno, row in enumerate(rows, start=2):
            raw_st = row[st_i] if st_i is not None and st_i < len(row) else None
            st = str(raw_st).strip() if raw_st is not None else ""
            if not st or st in ("None", "—", "-"):
                st = "(空)"
            status[st] += 1
            usable_raw = (
                row[us_i] if us_i is not None and us_i < len(row) else None
            )
            usable = str(usable_raw).strip() if usable_raw is not None else ""
            if st == "(空)":
                if usable in ("否", "不可用", "N", "n", "0"):
                    skipped += 1
                else:
                    pending += 1
            cn = str(
                row[cn_i]
                if cn_i is not None and cn_i < len(row) and row[cn_i]
                else ""
            )
            if st == "填写中":
                current = cn
            if st in _STATUS_ACTIVE:
                recent.append(
                    {
                        "row": rno,
                        "status": st,
                        "company": cn[:36],
                        "duns": str(
                            row[duns_i]
                            if duns_i is not None and duns_i < len(row) and row[duns_i]
                            else ""
                        ),
                        "remark": str(
                            row[rem_i]
                            if rem_i is not None and rem_i < len(row) and row[rem_i]
                            else ""
                        )[:80],
                        "submitted_at": str(
                            row[time_i]
                            if time_i is not None and time_i < len(row) and row[time_i]
                            else ""
                        ),
                    }
                )
    finally:
        wb.close()
    meta = {"skipped": skipped, "pending": pending}
    return status, recent, current, meta


def sync_duns_prep(batch_id: str) -> dict:
    """根据 Excel + 进程存活，回写批次 prep_status.duns / duns_progress。"""
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = _pick_excel(batch)
    alive = duns_alive()
    progress = int(batch.prep_status.get("duns_progress") or 0)
    status_name = str(batch.prep_status.get("duns") or "idle")

    if excel and Path(excel).is_file():
        try:
            # 终态口径：有码才有效；结论性无码回写是否有效=否
            try:
                from finalize_usable import finalize_usable_flags

                finalize_usable_flags(excel)
            except Exception:
                pass
            counts, _, _, meta = _read_status_counts(excel)
            got = counts.get("已获编码", 0)
            submitted = counts.get("已提交", 0)
            manual = sum(counts.get(s, 0) for s in _MANUAL_STATUS)
            filling = counts.get("填写中", 0)
            pending = int(meta.get("pending") or 0)
            # 进度：已获编码 + 需人工 = 完成；异常 / 不可用跳过 不计分母
            done_n = got + manual
            work_n = got + manual + submitted + filling + pending
            if work_n > 0:
                progress = min(100, round(100 * done_n / work_n))
            else:
                progress = 0
            complete = work_n > 0 and pending == 0 and filling == 0 and submitted == 0
            if complete:
                # 查询侧已收口：即使 Chrome/登录进程还在，也记 done（不挡「第一阶段完成」）
                status_name = "done"
                progress = 100
            elif alive:
                status_name = "running"
            elif work_n == 0:
                if status_name == "running":
                    status_name = "idle"
            else:
                # 进程已停：有未回填/未跑则仍记 done（本轮结束），进度按公式
                status_name = "done"
        except Exception:
            if not alive and status_name == "running":
                status_name = "idle"
    else:
        if not alive and status_name == "running":
            status_name = "idle"

    batch_store.merge_prep_status(
        batch_id,
        duns=status_name,
        duns_progress=progress,
    )
    return {"duns": status_name, "duns_progress": progress, "alive": alive}


def list_manual_rows(batch_id: str) -> list[dict]:
    batch = _get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = _pick_excel(batch)
    if not excel:
        return []
    _, recent, _, _ = _read_status_counts(excel)
    return [r for r in recent if r["status"] in _MANUAL_STATUS]


def list_anomaly_rows(batch_id: str) -> list[dict]:
    batch = _get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = _pick_excel(batch)
    if not excel:
        return []
    _, recent, _, _ = _read_status_counts(excel)
    rows = [r for r in recent if r["status"] in _ANOMALY_STATUS]
    for r in rows:
        shots = find_screenshots(r.get("company") or "")
        r["screenshots"] = [s["name"] for s in shots]
        r["has_screenshot"] = bool(shots)
    return rows


def _safe_company_stem(company: str) -> str:
    raw = str(company or "").strip() or "unknown"
    safe = re.sub(r'[\\/:*?"<>|\r\n]+', "", raw).strip() or "unknown"
    return safe[:80]


def find_screenshots(company: str) -> list[dict]:
    """按公司名在错误截图目录里找 png（精确名或带后缀）。"""
    if not ERROR_SCREENSHOT_DIR.is_dir():
        return []
    stem = _safe_company_stem(company)
    if not stem or stem == "unknown":
        return []
    exact = ERROR_SCREENSHOT_DIR / f"{stem}.png"
    hits: list[Path] = []
    if exact.is_file():
        hits.append(exact)
    # 同名前缀：公司名_xxx.png
    for p in ERROR_SCREENSHOT_DIR.glob(f"{stem}_*.png"):
        if p.is_file():
            hits.append(p)
    # 去重、按修改时间新→旧
    uniq: dict[str, Path] = {str(p.resolve()): p for p in hits}
    ordered = sorted(uniq.values(), key=lambda p: p.stat().st_mtime, reverse=True)
    return [
        {
            "name": p.name,
            "mtime": datetime.fromtimestamp(p.stat().st_mtime).strftime("%Y-%m-%d %H:%M:%S"),
            "size": p.stat().st_size,
        }
        for p in ordered
    ]


def resolve_screenshot_file(filename: str) -> Path:
    """只允许错误截图目录下的 png，防路径穿越。"""
    name = Path(str(filename or "")).name
    if not name or not name.lower().endswith(".png"):
        raise FileNotFoundError("截图不存在")
    if name != filename or "/" in filename or "\\" in filename or ".." in filename:
        raise FileNotFoundError("非法文件名")
    path = (ERROR_SCREENSHOT_DIR / name).resolve()
    root = ERROR_SCREENSHOT_DIR.resolve()
    if not str(path).startswith(str(root) + os.sep) and path != root:
        raise FileNotFoundError("截图不存在")
    if not path.is_file():
        raise FileNotFoundError(f"找不到截图: {name}")
    return path


def fill_duns(batch_id: str, row: int, duns: str) -> dict:
    digits = re.sub(r"\D", "", str(duns or ""))
    if len(digits) != 9:
        raise ValueError("DUNS 须为 9 位数字")
    batch = _get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = _pick_excel(batch)
    if not excel or not Path(excel).is_file():
        raise FileNotFoundError("缺少外部验证表")

    wb = load_workbook(excel)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    col = {str(h).strip(): i + 1 for i, h in enumerate(headers) if h}
    for need in ("邓白氏状态", "邓白氏备注", "邓白氏提交时间", "DUNS编码"):
        if need not in col:
            raise ValueError(f"表缺少列: {need}")
    if row < 2 or row > ws.max_row:
        raise ValueError(f"行号无效: {row}")

    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ws.cell(row, col["DUNS编码"], digits)
    ws.cell(row, col["邓白氏备注"], digits)
    ws.cell(row, col["邓白氏状态"], "已获编码")
    ws.cell(row, col["邓白氏提交时间"], now)
    us_c = col.get("是否有效") or col.get("是否可用")
    if us_c:
        ws.cell(row, us_c, "是")
    company = ""
    if "公司名称" in col:
        company = str(ws.cell(row, col["公司名称"]).value or "")
    wb.save(excel)
    wb.close()
    try:
        sync_duns_prep(batch_id)
    except Exception:
        pass
    return {"ok": True, "row": row, "duns": digits, "company": company, "excel": excel}


def reset_anomalies_for_retry(batch_id: str) -> dict:
    """把需人工的异常行清成「未处理」，以便重跑；不动已获编码/已提交。"""
    batch = _get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = _pick_excel(batch)
    if not excel or not Path(excel).is_file():
        raise FileNotFoundError("缺少外部验证表")

    wb = load_workbook(excel)
    ws = wb.active
    headers = [ws.cell(1, c).value for c in range(1, ws.max_column + 1)]
    col = {str(h).strip(): i + 1 for i, h in enumerate(headers) if h}
    st_col = col.get("邓白氏状态")
    rem_col = col.get("邓白氏备注")
    time_col = col.get("邓白氏提交时间")
    if not st_col:
        wb.close()
        raise ValueError("表缺少「邓白氏状态」列")

    reset_rows: list[dict] = []
    for r in range(2, ws.max_row + 1):
        st = str(ws.cell(r, st_col).value or "").strip()
        if st not in _ANOMALY_STATUS:
            continue
        company = ""
        if "公司名称" in col:
            company = str(ws.cell(r, col["公司名称"]).value or "")
        ws.cell(r, st_col, "未处理")
        if rem_col:
            ws.cell(r, rem_col, "异常重跑")
        if time_col:
            ws.cell(r, time_col, None)
        us_c = col.get("是否有效") or col.get("是否可用")
        if us_c:
            # 重跑入场：改回是，否则申请脚本会跳过
            ws.cell(r, us_c, "是")
        reset_rows.append({"row": r, "company": company, "was": st})

    wb.save(excel)
    wb.close()
    try:
        sync_duns_prep(batch_id)
    except Exception:
        pass
    return {"ok": True, "reset": len(reset_rows), "rows": reset_rows, "excel": excel}


def prep_summary(batch_id: str) -> dict:
    """首页「现在什么情况」用的轻量摘要。"""
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    try:
        sync_duns_prep(batch_id)
        batch = batch_store.get_batch(batch_id) or batch
    except Exception:
        pass

    excel = _pick_excel(batch)
    got = submitted = failed = filling = empty = manual = skipped = pending = 0
    total_rows = 0
    if excel and Path(excel).is_file():
        try:
            counts, recent, _, meta = _read_status_counts(excel)
            got = counts.get("已获编码", 0)
            submitted = counts.get("已提交", 0)
            failed = sum(counts.get(s, 0) for s in _ANOMALY_STATUS)
            filling = counts.get("填写中", 0)
            empty = counts.get("(空)", 0)
            skipped = int(meta.get("skipped") or 0)
            pending = int(meta.get("pending") or 0)
            manual = sum(counts.get(s, 0) for s in _MANUAL_STATUS)
            total_rows = sum(counts.values())
        except Exception:
            pass

    usable_ratio = round(100 * got / total_rows, 1) if total_rows else 0.0

    ps = batch.prep_status or {}
    return {
        "batch_id": batch.id,
        "batch_name": batch.name,
        "alive": duns_alive(),
        "ocr": ps.get("ocr", "idle"),
        "ocr_progress": int(ps.get("ocr_progress") or 0),
        "qcc_import": ps.get("qcc_import", "idle"),
        "duns": ps.get("duns", "idle"),
        "duns_progress": int(ps.get("duns_progress") or 0),
        "aftersales": ps.get("aftersales", "idle"),
        "got": got,
        "submitted": submitted,
        "failed": failed,
        "filling": filling,
        "empty": empty,
        "skipped": skipped,
        "pending": pending,
        "manual": manual,
        "total_rows": total_rows,
        "usable_ratio": usable_ratio,
        "usable_label": f"{got}/{total_rows}" if total_rows else "0/0",
        "has_id_info": bool((batch.artifact_paths or {}).get("id_info")),
        "has_query": bool((batch.artifact_paths or {}).get("query_list")),
        "has_verified": bool((batch.artifact_paths or {}).get("qcc_verified")),
        "has_aftersales": bool((batch.artifact_paths or {}).get("aftersales")),
        "updated_at": batch.updated_at,
        "stage": batch.stage,
    }


def open_manual_browser() -> dict:
    """后台启动 login_keepopen.py：自动登录 DUNS + iCloud，浏览器保持打开供手填。"""
    if duns_autofill_alive():
        raise RuntimeError("邓白氏自动填表正在跑，请先停掉再开手动窗口，以免抢同一个 Chrome 配置")

    script = DUNS_DIR / "login_keepopen.py"
    py = DUNS_DIR / "venv" / "bin" / "python"
    if not script.is_file():
        raise FileNotFoundError(f"找不到自动登录脚本: {script}")
    if not py.is_file():
        raise FileNotFoundError(f"找不到邓白氏 Python: {py}")

    profile = DEFAULT_PROFILE
    if not profile.is_dir():
        raise FileNotFoundError(f"找不到 Chrome 配置: {profile}")

    # Python 保活还在、但 Chrome 窗口已被关 → 视为僵尸，杀掉后重开
    if login_keepopen_alive() and profile_chrome_alive(profile):
        return {
            "ok": True,
            "started": False,
            "already": True,
            "message": "自动登录已在跑，Chrome 应已打开；若看不到请看 Dock",
            "profile": str(profile),
            "urls": [DUNS_URL, ICLOUD_MAIL_URL],
        }
    if login_keepopen_alive():
        _kill_login_keepopen()
        time.sleep(0.3)

    _free_profile_chrome(profile)

    log_dir = PROJECT_ROOT / "data" / "logs"
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / "duns_manual_login.log"
    log_file = log_path.open("w", encoding="utf-8")
    try:
        proc = subprocess.Popen(
            [str(py), "-u", str(script)],
            cwd=str(DUNS_DIR),
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
            env={**os.environ, "PYTHONUNBUFFERED": "1"},
        )
    except OSError as exc:
        log_file.close()
        raise RuntimeError(f"无法启动自动登录: {exc}") from exc

    # 给一点时间确认进程没立刻崩
    time.sleep(0.8)
    if proc.poll() is not None:
        detail = ""
        try:
            detail = log_path.read_text(encoding="utf-8", errors="ignore")[-500:]
        except OSError:
            pass
        raise RuntimeError(
            "自动登录进程立刻退出了。"
            + (f" 日志：{detail}" if detail.strip() else f" 见 {log_path}")
        )

    return {
        "ok": True,
        "started": True,
        "already": False,
        "pid": proc.pid,
        "log": str(log_path),
        "profile": str(profile),
        "urls": [DUNS_URL, ICLOUD_MAIL_URL],
        "message": "已开始自动登录邓白氏 + iCloud，浏览器保持打开供手填",
    }


def snapshot(batch_id: str | None = None) -> dict:
    batch = _get_batch(batch_id)
    if batch is None:
        return {
            "error": "暂无批次",
            "alive": False,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "batch_id": "",
            "batch_name": "",
            "status": {},
            "got": 0,
            "submitted": 0,
            "failed": 0,
            "filling": 0,
            "empty": 0,
            "skipped": 0,
            "pending": 0,
            "anomaly_count": 0,
            "manual_count": 0,
            "current": "",
            "progress": "",
            "recent": [],
            "anomalies": [],
            "manual": [],
            "log_tail": [],
            "log": "",
            "excel": "",
            "excel_mtime": "",
        }

    try:
        sync_duns_prep(batch.id)
        batch = batch_store.get_batch(batch.id) or batch
    except Exception:
        pass

    excel = _pick_excel(batch)
    status: Counter[str] = Counter()
    current = ""
    recent: list[dict] = []
    meta = {"skipped": 0, "pending": 0}
    err = ""
    if excel:
        try:
            status, recent, current, meta = _read_status_counts(excel)
        except Exception as e:
            err = str(e)
    else:
        err = "未找到外部验证表"

    log_path = _latest_log(batch.tag)
    log_tail: list[str] = []
    progress = ""
    if log_path and log_path.is_file():
        try:
            lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
            log_tail = lines[-30:]
            for line in reversed(lines):
                m = re.search(r"—— \[(\d+)/(\d+)\]\s*(.+?)\s*$", line)
                if m:
                    progress = f"{m.group(1)}/{m.group(2)}  {m.group(3).strip()}"
                    break
        except Exception:
            pass

    recent_all = list(reversed(recent))
    recent_view = recent_all[:40]
    anomalies = []
    for r in recent_all:
        if r["status"] not in _ANOMALY_STATUS:
            continue
        item = dict(r)
        shots = find_screenshots(r.get("company") or "")
        item["screenshots"] = [s["name"] for s in shots]
        item["has_screenshot"] = bool(shots)
        anomalies.append(item)
    manual = [r for r in recent_all if r["status"] in _MANUAL_STATUS]
    failed = sum(status.get(s, 0) for s in _ANOMALY_STATUS)
    # 表里全部异常行数（不只 recent 窗口）
    anomaly_count = failed
    return {
        "error": err,
        "alive": duns_alive(),
        "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "batch_id": batch.id,
        "batch_name": batch.name,
        "batch_tag": batch.tag,
        "excel": excel,
        "excel_mtime": (
            datetime.fromtimestamp(os.path.getmtime(excel)).strftime("%H:%M:%S")
            if excel and os.path.isfile(excel)
            else ""
        ),
        "log": log_path.name if log_path else "",
        "progress": progress,
        "current": current,
        "status": dict(status),
        "got": status.get("已获编码", 0),
        "submitted": status.get("已提交", 0),
        "failed": failed,
        "filling": status.get("填写中", 0),
        "empty": status.get("(空)", 0),
        "skipped": int(meta.get("skipped") or 0),
        "pending": int(meta.get("pending") or 0),
        "anomaly_count": anomaly_count,
        "manual_count": sum(status.get(s, 0) for s in _MANUAL_STATUS),
        "recent": recent_view,
        "anomalies": anomalies,
        "manual": manual,
        "log_tail": log_tail,
        "prep_status": batch.prep_status,
    }
