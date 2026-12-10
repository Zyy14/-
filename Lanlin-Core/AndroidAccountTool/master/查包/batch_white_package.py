#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""按窗口名字批量查询白包，结果记成流水账。

输入：input/window_names.csv，列至少有「序号,窗口名字」。
输出：台帐.xlsx。同一个窗口名字或包，每次查到的状态和上次不同，就追加一行。
旧行不覆盖、不删除。查不到或报错也追加一行，查询状态为「失败」，并写上原因。

当前状态：已过审；草稿、审核中、待发布、已下架记为未过审；另有封号、失败、需要人工处理。
白包状态保留页面上的具体判定，例如「审核中」。

同一窗口、同一包、当前状态和白包状态都没变时，不再追加重复行。
--force 即使状态没变也追加一行，并忽略「当天已查」标记。

输入表会多一列「查询日期」。查完后写入当天日期。同一天再跑会跳过已标记的窗口。
第二天日期不同，会重新查询。

一次最多同时查 2 个窗口，默认 1 个。查完关闭指纹。
未登录、人机验证不代填，窗口留下，状态记为「需要人工处理」。

--from-feishu 不读 input/window_names.csv，改为用 lark-cli（用户身份）从飞书「安卓火箭」表
取审核状态为已提审的窗口，清单写到 output/已提审窗口.csv（沿用上次的查询日期）。只读飞书，结果只落本地。
--notify 跑完把结果卡片发到飞书群；没有待查账号、读表失败、异常退出也各发一条。
群卡片按当天「每日查询」汇总。当天已经发过卡片时，之后任何一次运行（含不带 --notify 的补查）
都更新那张卡片，不另发新消息。

台帐.xlsx 第二个工作表「每日查询」：每天每个清单窗口一组行，查过的标「已查询」并带当天结果，
还没查的标「未查询」。同一天重查同一窗口，以最后一次为准。

每跑一次在 output/运行记录.csv 追加一行：时间、账号数、成功、失败、需人工。
同一时间只允许一份在跑，后启动的直接退出。

用法：
  python3 batch_white_package.py
  python3 batch_white_package.py --concurrency 2 --retries 2
  python3 batch_white_package.py --force
  python3 batch_white_package.py --from-feishu --notify --trigger 定时
  python3 batch_white_package.py --from-feishu --notify --limit 1   只查 1 个，测试整条链路
"""

from __future__ import annotations

import argparse
import csv
import fcntl
import io
import re
import threading
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
from openpyxl.drawing.image import Image as XLImage
from openpyxl.utils import get_column_letter
from PIL import Image as PILImage

import check_play_console as cpc
import feishu_report
from bitbrowser_window import BitBrowserApiError, get_profile_list, set_logger

BASE_DIR = Path(__file__).resolve().parent
INPUT_CSV = BASE_DIR / "input" / "window_names.csv"
LEDGER_XLSX = BASE_DIR / "台帐.xlsx"
# Excel 行高上限约 409 磅（约 545 像素），图再高会盖住下面的行
THUMB_SIZE = (720, 540)
OUT_DIR = BASE_DIR / "output"
RUN_LOG = OUT_DIR / "white_package_run.log"
FEISHU_INPUT_CSV = OUT_DIR / "已提审窗口.csv"
RUN_RECORD_CSV = OUT_DIR / "运行记录.csv"
LOCK_FILE = OUT_DIR / ".run.lock"
RUN_RECORD_COLUMNS = [
    "开始时间", "结束时间", "触发方式", "清单来源", "清单账号数", "本次查询数",
    "今天已查跳过", "成功", "失败", "需人工", "台帐追加行数", "飞书推送", "备注",
]

COLUMNS = [
    "序号", "窗口名字", "查询状态", "白包编号", "白包状态", "当前状态", "下架时间",
    "失败原因", "异常截图", "查询时间", "重试次数",
]
HISTORY_SHEET = "流水"
DAILY_SHEET = "每日查询"
DAILY_COLUMNS = [
    "查询日期", "窗口名字", "查询标记", "查询时间", "查询状态", "白包编号", "白包状态",
    "当前状态", "下架时间", "失败原因", "异常截图",
]
NOT_APPROVED = {"草稿", "审核中", "待发布", "已下架", "待人工判定", "详情未打开"}
CN_TZ = timezone(timedelta(hours=8))
_log_fp = None
_table_lock = threading.Lock()


def now_text() -> str:
    return datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def log(msg: str) -> None:
    line = f"[{now_text()}] {msg}"
    print(line, flush=True)
    if _log_fp and not getattr(_log_fp, "closed", True):
        _log_fp.write(line + "\n")
        _log_fp.flush()


def setup_log() -> None:
    global _log_fp
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    _log_fp = open(RUN_LOG, "a", encoding="utf-8")
    cpc._log_fp = _log_fp
    cpc.log = log
    set_logger(log)


def name_candidates(name: str) -> list[str]:
    """先用原名。只写 T525 这种序号时，再试比特里的 GG-T525。"""
    out = [name]
    if re.fullmatch(r"T\d+", name, re.I):
        alt = "GG-" + name[0].upper() + name[1:]
        if alt not in out:
            out.append(alt)
    return out


def load_input(path: Path) -> pd.DataFrame:
    if not path.exists():
        raise FileNotFoundError(f"找不到输入文件: {path}")
    raw = pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("")
    rename = {}
    for col in raw.columns:
        title = str(col).strip()
        if title in {"窗口名", "窗口"}:
            rename[col] = "窗口名字"
        elif title in {"序号", "窗口名字"}:
            rename[col] = title
    raw = raw.rename(columns=rename)
    if "窗口名字" not in raw.columns:
        raise RuntimeError("输入表缺少「窗口名字」列")
    if "序号" not in raw.columns:
        raw.insert(0, "序号", [str(i) for i in range(1, len(raw) + 1)])
    if "查询日期" not in raw.columns:
        raw["查询日期"] = ""
    table = raw[["序号", "窗口名字", "查询日期"]].copy()
    table["序号"] = table["序号"].astype(str).str.strip()
    table["窗口名字"] = table["窗口名字"].astype(str).str.strip()
    table["查询日期"] = table["查询日期"].map(normalize_day)
    return table.reset_index(drop=True)


def today() -> str:
    return datetime.now(CN_TZ).strftime("%Y-%m-%d")


def normalize_day(value: str) -> str:
    text = str(value or "").strip()
    if not text or text.lower() == "nan":
        return ""
    text = text.replace("/", "-").replace(".", "-").split(" ")[0]
    parts = text.split("-")
    if len(parts) == 3 and all(part.isdigit() for part in parts):
        year, month, day = parts
        return f"{int(year):04d}-{int(month):02d}-{int(day):02d}"
    return text


def save_input(table: pd.DataFrame, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    table.loc[:, ["序号", "窗口名字", "查询日期"]].to_csv(path, index=False, encoding="utf-8-sig")


def mark_queried(table: pd.DataFrame, index: int, path: Path) -> None:
    with _table_lock:
        table.at[index, "查询日期"] = today()
        save_input(table, path)


def load_history(path: Path) -> list[dict]:
    if not path.exists():
        return []
    old = pd.read_excel(path, sheet_name=0, dtype=str).fillna("")
    rows = []
    for item in old.to_dict("records"):
        rows.append({col: str(item.get(col) or "") for col in COLUMNS})
    return rows


def load_daily(path: Path) -> list[dict]:
    if not path.exists():
        return []
    try:
        old = pd.read_excel(path, sheet_name=DAILY_SHEET, dtype=str).fillna("")
    except ValueError:
        return []
    return [{col: str(item.get(col) or "") for col in DAILY_COLUMNS} for item in old.to_dict("records")]


def merge_daily(daily: list[dict], table: pd.DataFrame, fresh: list[dict]) -> list[dict]:
    """当天每个清单窗口一组行：查过的写「已查询」和本次结果，今天还没查的写一行「未查询」。
    同一天再查同一窗口，用新结果替换当天旧行；当天已查、本次跳过的保持原样。"""
    day = today()
    queried = {row["窗口名字"] for row in fresh}
    pending = {
        str(row["窗口名字"]).strip()
        for _, row in table.iterrows()
        if str(row["窗口名字"]).strip() and row["查询日期"] != day
    } - queried
    kept = [
        r for r in daily
        if not (r["查询日期"] == day and (r["窗口名字"] in queried or r["窗口名字"] in pending))
    ]
    for row in fresh:
        kept.append({
            "查询日期": day, "窗口名字": row["窗口名字"], "查询标记": "已查询",
            **{col: row[col] for col in DAILY_COLUMNS if col in row},
        })
    for name in sorted(pending):
        kept.append({"查询日期": day, "窗口名字": name, "查询标记": "未查询"})
    return [{col: r.get(col, "") for col in DAILY_COLUMNS} for r in kept]


def save_ledger(history: list[dict], daily: list[dict]) -> None:
    with pd.ExcelWriter(LEDGER_XLSX, engine="openpyxl") as writer:
        for name, rows, columns in ((HISTORY_SHEET, history, COLUMNS), (DAILY_SHEET, daily, DAILY_COLUMNS)):
            pd.DataFrame(rows, columns=columns).to_excel(writer, sheet_name=name, index=False)
            embed_screenshots(writer.sheets[name], columns.index("异常截图") + 1)


def embed_screenshots(sheet, col: int) -> None:
    """异常截图列插图（超过一行能放下的高度才等比缩小），单元格仍保留相对路径超链接，点开可看原图。"""
    used = False
    for (cell,) in sheet.iter_rows(min_row=2, min_col=col, max_col=col):
        if not cell.value:
            continue
        cell.hyperlink = str(cell.value)
        cell.style = "Hyperlink"
        thumb = thumbnail(BASE_DIR / str(cell.value))
        if thumb is None:
            continue
        thumb.anchor = cell.coordinate
        sheet.add_image(thumb)
        sheet.row_dimensions[cell.row].height = thumb.height * 0.75 + 4
        used = True
    if used:
        sheet.column_dimensions[get_column_letter(col)].width = THUMB_SIZE[0] / 7 + 2


def thumbnail(path: Path):
    if not path.is_file():
        return None
    try:
        with PILImage.open(path) as img:
            img = img.convert("RGB")
            img.thumbnail(THUMB_SIZE)
            buf = io.BytesIO()
            img.save(buf, format="PNG")
    except Exception as e:
        log(f"  台帐插图失败 {path.name}: {e}")
        return None
    buf.seek(0)
    return XLImage(buf)


def latest_row(history: list[dict], window_name: str, package: str) -> dict | None:
    found = None
    for row in history:
        if row.get("窗口名字") == window_name and row.get("白包编号") == package:
            found = row
    return found


def current_status(query_status: str, package_status: str) -> str:
    if query_status == "失败":
        return "失败"
    if query_status == "需要人工处理":
        return "需要人工处理"
    if package_status == "封号":
        return "封号"
    if package_status == "已过审":
        return "已过审"
    if package_status in NOT_APPROVED or package_status:
        return "未过审"
    return "失败"


def changed(history: list[dict], row: dict) -> bool:
    prev = latest_row(history, row["窗口名字"], row["白包编号"])
    if prev is None:
        return True
    return prev.get("当前状态") != row["当前状态"] or prev.get("白包状态") != row["白包状态"]


def observation_rows(task: dict, record: dict | None, retries: int, reason: str = "") -> list[dict]:
    checked = now_text()
    if record is None:
        return [make_row(task, "失败", "", "", feishu_report.friendly_reason(reason) or "查询失败", checked, retries)]
    account = record.get("account_status") or ""
    note = record.get("note") or ""
    checked = record.get("checked_at") or checked
    apps = record.get("apps") or []
    if account in {"未登录", "人机验证"}:
        return [make_row(task, "需要人工处理", "", "", note or account, checked, retries)]
    if "多家" in note:
        return [make_row(task, "需要人工处理", "", "", note, checked, retries)]
    if account == "封号":
        ban = note if note.startswith("账号封号") else "账号封号"
        extra = {"shot": record.get("screenshot") or "", "removed_at": record.get("removed_at") or ""}
        packages = [app.get("package") or "" for app in apps] or [""]
        return [make_row(task, "成功", pkg, "封号", ban, checked, retries, **extra) for pkg in packages]
    if account == "数据为空" or not apps:
        return [make_row(task, "失败", "", "", note or "未查到白包", checked, retries)]
    rows = []
    for app in apps:
        verdict = app.get("verdict") or ""
        query_status = "需要人工处理" if verdict == "待人工判定" else "成功"
        fail = "页面有应用，但轨道文字对不上已知状态" if verdict == "待人工判定" else ""
        rows.append(make_row(
            task, query_status, app.get("package") or "", verdict, fail, checked, retries,
            app.get("screenshot") or "",
        ))
    return rows


def make_row(task, query_status, package, package_status, reason, checked, retries,
             shot="", removed_at="") -> dict:
    return {
        "序号": task["seq"],
        "窗口名字": task["name"],
        "查询状态": query_status,
        "白包编号": package,
        "白包状态": package_status,
        "当前状态": current_status(query_status, package_status),
        "下架时间": removed_at,
        "失败原因": reason,
        "异常截图": shot,
        "查询时间": checked,
        "重试次数": str(retries),
    }


def query_window(task: dict, profiles: dict, retries: int) -> list[dict]:
    last_reason = ""
    attempts = retries + 1
    name = task["name"]
    for attempt in range(attempts):
        record = None
        reason = ""
        for cand in name_candidates(name):
            try:
                log(f"开始查询 {name}（第 {attempt + 1}/{attempts} 次，配置名 {cand}）")
                record = cpc.run_once(cand, None, keep=False, close_existing=False, profiles=profiles)
                break
            except RuntimeError as e:
                reason = str(e)
                log(f"  {cand} 失败: {reason}")
                if "未找到" not in reason and "配置中未找到" not in reason:
                    break
            except Exception as e:
                reason = str(e)
                log(f"  {cand} 异常: {reason}")
                break
        if record is None:
            last_reason = reason or "查询失败"
            if attempt + 1 < attempts:
                continue
            return observation_rows(task, None, attempt, last_reason)
        return observation_rows(task, record, attempt)
    return observation_rows(task, None, retries, last_reason or "查询失败")


def append_new_rows(history: list[dict], fresh: list[dict], force: bool) -> list[dict]:
    """只追加状态有变化的记录。历史行保持原样。"""
    added: list[dict] = []
    for row in fresh:
        if force or changed(history + added, row):
            added.append(row)
            log(f"追加 {row['窗口名字']} {row['白包编号']} 当前状态={row['当前状态']} 白包状态={row['白包状态']}")
        else:
            log(f"状态未变，不重复记 {row['窗口名字']} {row['白包编号']} {row['当前状态']}")
    return added


def write_feishu_input(path: Path) -> int:
    """从飞书取已提审窗口，写成本地清单。同名窗口沿用上次的查询日期，当天重跑仍会跳过。"""
    import feishu_accounts

    windows = feishu_accounts.fetch_submitted_windows()
    days: dict[str, str] = {}
    if path.exists():
        old = load_input(path)
        days = dict(zip(old["窗口名字"], old["查询日期"]))
    table = pd.DataFrame({
        "序号": [str(i) for i in range(1, len(windows) + 1)],
        "窗口名字": windows,
        "查询日期": [days.get(name, "") for name in windows],
    })
    save_input(table, path)
    return len(windows)


def acquire_lock():
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    fp = open(LOCK_FILE, "w")
    try:
        fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fp.close()
        return None
    return fp


def tally_accounts(rows: list[dict]) -> dict[str, int]:
    """按窗口算：有一行失败算失败；否则有需要人工处理算需人工；其余算成功。"""
    by_window: dict[str, set[str]] = {}
    for row in rows:
        by_window.setdefault(row["窗口名字"] or f"#{row['序号']}", set()).add(row["查询状态"])
    counts = {"成功": 0, "失败": 0, "需人工": 0}
    for states in by_window.values():
        if "失败" in states:
            counts["失败"] += 1
        elif "需要人工处理" in states:
            counts["需人工"] += 1
        else:
            counts["成功"] += 1
    return counts


def append_run_record(record: dict) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    new_file = not RUN_RECORD_CSV.exists()
    with open(RUN_RECORD_CSV, "a", newline="", encoding="utf-8-sig") as fp:
        writer = csv.DictWriter(fp, fieldnames=RUN_RECORD_COLUMNS)
        if new_file:
            writer.writeheader()
        writer.writerow({col: record.get(col, "") for col in RUN_RECORD_COLUMNS})
    log(
        f"运行记录：账号 {record.get('清单账号数', '')}，本次查 {record.get('本次查询数', '')}，"
        f"成功 {record.get('成功', '')} 失败 {record.get('失败', '')} 需人工 {record.get('需人工', '')}"
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按窗口名字批量查询白包，流水账写入台帐.xlsx")
    parser.add_argument("--input", default=str(INPUT_CSV), help="窗口名字清单")
    parser.add_argument("--concurrency", type=int, default=1, help="同时查询数，最大 2")
    parser.add_argument("--retries", type=int, default=2, help="失败后的额外重试次数")
    parser.add_argument("--force", action="store_true", help="状态没变也追加一行")
    parser.add_argument("--from-feishu", action="store_true", help="从飞书表取已提审窗口作为清单")
    parser.add_argument("--trigger", default="手动", help="写进运行记录的触发方式，例如 定时")
    parser.add_argument("--notify", action="store_true", help="跑完把结果卡片发到飞书群")
    parser.add_argument("--limit", type=int, default=0, help="本次最多查几个窗口，测试用；0 为不限")
    args = parser.parse_args(argv)

    workers = max(1, min(2, args.concurrency))
    setup_log()
    lock = acquire_lock()
    if lock is None:
        log("已有一份查包在运行，本次退出")
        return 4
    record = {"开始时间": now_text(), "触发方式": args.trigger,
              "清单来源": "飞书已提审" if args.from_feishu else "本地清单"}
    rows: list[dict] = []
    before: list[dict] = []
    error = ""
    try:
        return run_batch(args, workers, record, rows, before)
    except Exception as e:
        error = str(e)
        record["备注"] = f"异常退出: {e}"
        log(record["备注"])
        raise
    finally:
        record["结束时间"] = now_text()
        record["飞书推送"] = push_result(record, error, args.notify)
        append_run_record(record)
        lock.close()


def push_result(record: dict, error: str, notify: bool) -> str:
    """当天卡片已发过就更新它（补查也会更新）；还没发过且开了 --notify 才新发。"""
    import feishu_report

    try:
        result = feishu_report.publish(record, error, notify)
        log(f"飞书群卡片：{result}")
        return result
    except Exception as e:
        log(f"飞书群卡片发送失败: {e}")
        return f"失败: {str(e)[:120]}"


def run_batch(args, workers: int, record: dict, fresh: list[dict], before: list[dict]) -> int:
    input_path = Path(args.input)
    if args.from_feishu:
        input_path = FEISHU_INPUT_CSV
        count = write_feishu_input(input_path)
        log(f"飞书已提审 {count} 个窗口，清单 {input_path}")
    log(f"输入 {input_path}  并发 {workers}  失败重试 {args.retries}  force={args.force}")
    log(f"流水账 {LEDGER_XLSX}")

    table = load_input(input_path)
    record["清单账号数"] = len(table)
    if table.empty:
        log("清单里没有数据行")
        record["备注"] = "清单为空"
        return 1

    history = load_history(LEDGER_XLSX)
    before.extend(history)
    blank = table["窗口名字"].astype(str).str.strip() == ""
    for index, row in table.loc[blank].iterrows():
        fresh.append(make_row(
            {"seq": row["序号"], "name": ""},
            "失败", "", "", "窗口名字为空", now_text(), 0,
        ))
        mark_queried(table, index, input_path)
    named = table.loc[~blank]
    if args.force:
        todo = named
    else:
        todo = named[named["查询日期"] != today()]
        skipped = named[named["查询日期"] == today()]
        for _, row in skipped.iterrows():
            log(f"今天已查，跳过 {row['窗口名字']}")
    record["今天已查跳过"] = len(named) - len(todo)
    if args.limit > 0:
        todo = todo.head(args.limit)
    log(f"清单 {len(table)} 行，今天待查 {len(todo)} 行")
    record["本次查询数"] = len(todo)
    if todo.empty and not fresh:
        log("今天没有待查窗口")
        record.update({"成功": 0, "失败": 0, "需人工": 0, "台帐追加行数": 0, "备注": "今天没有待查窗口"})
        return 0

    if not todo.empty:
        try:
            profiles = get_profile_list()
        except BitBrowserApiError:
            raise
        except Exception as e:
            log(f"全量窗口列表失败（{e}），改为按名称查询")
            profiles = {}

        def run_task(row) -> list[dict]:
            task = {"seq": row["序号"], "name": str(row["窗口名字"]).strip()}
            return query_window(task, profiles, max(0, args.retries))

        if workers == 1:
            for index, row in todo.iterrows():
                fresh.extend(run_task(row))
                mark_queried(table, index, input_path)
        else:
            with ThreadPoolExecutor(max_workers=workers) as pool:
                futures = {pool.submit(run_task, row): index for index, row in todo.iterrows()}
                for fut in as_completed(futures):
                    fresh.extend(fut.result())
                    mark_queried(table, futures[fut], input_path)

    added = append_new_rows(history, fresh, args.force)
    all_rows = history + added
    daily = merge_daily(load_daily(LEDGER_XLSX), table, fresh)
    save_ledger(all_rows, daily)
    today_rows = [r for r in daily if r["查询日期"] == today()]
    done = len({r["窗口名字"] for r in today_rows if r["查询标记"] == "已查询"})
    left = len({r["窗口名字"] for r in today_rows if r["查询标记"] == "未查询"})
    log(f"本次追加 {len(added)} 行，台帐共 {len(all_rows)} 行")
    log(f"每日查询：今天已查询 {done} 个，未查询 {left} 个")
    log(f"台帐 {LEDGER_XLSX}")
    record.update(tally_accounts(fresh))
    record["台帐追加行数"] = len(added)
    failed = sum(1 for row in added if row["查询状态"] == "失败")
    return 0 if failed == 0 else 2


if __name__ == "__main__":
    raise SystemExit(main())
