#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查包结果汇总成一张飞书卡片，由应用机器人发到群里。

卡片只有三块：查询结果（汇总数量）、今日变化（新增过审 / 下架 / 被拒）、异常账号
（查询失败和白包下架分开列，只写窗口编号和简短原因）。不列每个包的状态，不发邮箱、密码、包名。
群 ID 和应用凭证读 查包/.env（见 feishu_bot.py），机器人要先在群里。

用法：
  python3 feishu_report.py --dry-run   用本地台帐每个包的最新状态生成卡片，只打印不发送
  python3 feishu_report.py --test      同上，发到群里，标题注明测试
"""

from __future__ import annotations

import argparse
import json
import re
from collections import Counter
from datetime import datetime
from pathlib import Path

import pandas as pd

import feishu_bot

LEDGER_XLSX = Path(__file__).resolve().parent / "台帐.xlsx"
STATE_FILE = Path(__file__).resolve().parent / "output" / "群卡片.json"
CATEGORY = {
    "已过审": "过审", "审核中": "审核中", "草稿": "待提审", "待发布": "待提审",
    "已下架": "下架", "被拒": "被拒",
}
CHANGE_LABELS = {"已过审": "新增过审", "已下架": "新增下架", "被拒": "新增被拒"}
BAN_LABEL = "新增封号"
REASONS: list[tuple[str, str]] = [
    (r"比特接口返回失败.*certificate has expired", "比特客户端连不上云端（证书过期），重启或升级比特浏览器后重跑"),
    (r"比特接口返回失败", "比特接口返回失败，检查比特浏览器是否登录正常后重跑"),
    (r"ERR_SOCKS_CONNECTION_FAILED|ERR_PROXY_CONNECTION_FAILED|ERR_TUNNEL_CONNECTION_FAILED", "窗口代理连接失败"),
    (r"ERR_CONNECTION_|ERR_TIMED_OUT|ERR_NAME_NOT_RESOLVED|ERR_INTERNET_DISCONNECTED", "网络打不开管理中心"),
    (r"等待超时|等待地址超时|Timeout", "页面加载超时"),
    (r"配置中未找到|未找到", "比特里找不到窗口"),
    (r"未登录|LoginRequired|accounts\.google\.com|ServiceLogin", "谷歌账号未登录"),
    (r"人机验证|ChallengePage|recaptcha", "人机验证"),
    (r"都没有进到 Play 管理中心", "已登录账号都进不了管理中心"),
    (r"多家", "多家开发者未指定"),
    (r"轨道文字对不上", "状态无法识别"),
    (r"未查到白包|首页也没有包名|没有包名", "首页没有应用"),
    (r"窗口名字为空", "窗口名字为空"),
]
MAX_LIST = 30


def friendly_reason(raw: str) -> str:
    text = str(raw or "").strip()
    if not text:
        return ""
    for pattern, label in REASONS:
        if re.search(pattern, text, re.I):
            return label
    first = text.splitlines()[0]
    return first if len(first) <= 30 else first[:30] + "…"


def latest_ledger_rows(path: Path = LEDGER_XLSX) -> list[dict]:
    frame = pd.read_excel(path, sheet_name=0, dtype=str).fillna("")
    return frame.groupby(["窗口名字", "白包编号"], sort=False).tail(1).to_dict("records")


def _name(row: dict) -> str:
    return row.get("窗口名字") or f"序号{row.get('序号', '')}"


def summarize(rows: list[dict], before: list[dict]) -> dict:
    apps = [r for r in rows if r.get("白包编号")]
    counts = Counter(CATEGORY.get(r.get("白包状态", ""), "其他") for r in apps)

    previous: dict[tuple[str, str], str] = {}
    previous_account: dict[str, str] = {}
    for row in before:
        previous[(row.get("窗口名字", ""), row.get("白包编号", ""))] = row.get("白包状态", "")
        if row.get("当前状态") not in {"失败", "需要人工处理", ""}:
            previous_account[row.get("窗口名字", "")] = row.get("当前状态", "")
    changes = Counter()
    for name in {r.get("窗口名字", "") for r in rows if r.get("当前状态") == "封号"}:
        old = previous_account.get(name)
        if old is not None and old != "封号":
            changes[BAN_LABEL] += 1
    for row in apps:
        status = row.get("白包状态", "")
        old = previous.get((row.get("窗口名字", ""), row.get("白包编号", "")))
        if old is not None and old != status and status in CHANGE_LABELS:
            changes[CHANGE_LABELS[status]] += 1

    failed: dict[str, str] = {}
    banned: dict[str, tuple[str, str]] = {}
    removed: list[str] = []
    for row in rows:
        name = _name(row)
        state = row.get("当前状态", "")
        if state in {"失败", "需要人工处理"} and name not in failed:
            failed[name] = friendly_reason(row.get("失败原因", "")) or "查询失败"
        elif state == "封号" and name not in banned:
            reason = re.sub(r"^账号封号[:：]?", "", str(row.get("失败原因", ""))).strip()
            reason = reason if reason and "没读到" not in reason else "原因未读到"
            banned[name] = (reason, str(row.get("下架时间", ""))[5:16])
        if row.get("白包状态") == "已下架" and name not in removed:
            removed.append(name)
    return {
        "accounts": len({_name(r) for r in rows}),
        "apps": len(apps),
        "counts": counts,
        "changes": changes,
        "failed": failed,
        "banned": banned,
        "removed": removed,
    }


def _names(items: list[str]) -> str:
    shown = "、".join(items[:MAX_LIST])
    return shown + (f" 等 {len(items)} 个" if len(items) > MAX_LIST else "")


def ban_groups(banned: dict[str, tuple[str, str]]) -> list[str]:
    """封号按原因分组，每个窗口后面写下架时间。"""
    groups: dict[str, list[str]] = {}
    for name, (reason, when) in banned.items():
        groups.setdefault(reason, []).append(f"{name}：{when}" if when else name)
    lines = []
    for reason, names in groups.items():
        lines.append(f"**{reason} {len(names)} 个**")
        lines += names[:MAX_LIST]
        if len(names) > MAX_LIST:
            lines.append(f"其余 {len(names) - MAX_LIST} 个见台帐")
    return lines


def build_card(rows: list[dict], before: list[dict], title: str, footer: str) -> dict:
    s = summarize(rows, before)
    c, ch = s["counts"], s["changes"]
    status = f"过审 {c['过审']} | 审核中 {c['审核中']} | 下架 {c['下架']} | 被拒 {c['被拒']}"
    if c["待提审"]:
        status += f" | 待提审 {c['待提审']}"
    if any(ch.values()):
        labels = [*CHANGE_LABELS.values(), BAN_LABEL]
        change = " | ".join(f"{label} {ch[label]}" for label in labels)
    else:
        change = "无变化"
    summary = "\n".join([
        f"**查询：** 账号 {s['accounts']} 个 | 应用 {s['apps']} 个",
        f"**状态：** {status}",
        f"**今日变化：** {change}",
    ])

    failed, banned, removed = s["failed"], s["banned"], s["removed"]
    if not (failed or banned or removed):
        abnormal = "**异常：** 无"
    else:
        parts = [f"⚠️ **查询失败 {len(failed)} 个**"]
        parts += [f"{name}：{reason}" for name, reason in list(failed.items())[:MAX_LIST]]
        if len(failed) > MAX_LIST:
            parts.append(f"其余 {len(failed) - MAX_LIST} 个见台帐")
        parts.append(f"⚠️ **白包下架 {len(removed)} 个**")
        if removed:
            parts.append(_names(removed))
        if banned:
            parts.append(f"⚠️ **封号 {len(banned)} 个**")
            parts += ban_groups(banned)
        abnormal = "\n".join(parts)

    color = "red" if (failed or banned or removed) else "green"
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": color, "title": {"tag": "plain_text", "content": title}},
        "elements": [
            {"tag": "div", "text": {"tag": "lark_md", "content": summary}},
            {"tag": "hr"},
            {"tag": "div", "text": {"tag": "lark_md", "content": abnormal}},
            {"tag": "note", "elements": [{"tag": "plain_text", "content": footer}]},
        ],
    }


def simple_card(title: str, text: str, color: str) -> dict:
    return {
        "config": {"wide_screen_mode": True, "update_multi": True},
        "header": {"template": color, "title": {"tag": "plain_text", "content": title}},
        "elements": [{"tag": "div", "text": {"tag": "lark_md", "content": text}}],
    }


def run_card(record: dict, rows: list[dict], before: list[dict] | None = None, error: str = "") -> dict:
    """一次批量查包结束后的群卡片。rows 是本次查询结果，before 是本次查询前的台帐流水。"""
    start = record.get("开始时间", "")
    title = f"【查包日报】{start[5:16]}"
    if error:
        reason = friendly_reason(error)
        if "lark-cli" in error:
            detail = error.split("读表失败:", 1)[-1].strip()[:80]
            reason = f"lark-cli 读表失败（已重试 3 次）：{detail}。详细见 output/lark-cli-error.log"
            if re.search(r"auth|token|login|授权|登录", detail, re.I):
                reason += "；执行 lark-cli auth login 后重跑"
        return simple_card(f"{title} 运行失败", f"**查包任务异常退出：** {reason}", "red")
    if not rows:
        total = record.get("清单账号数", "")
        text = f"今天没有待查账号（已提审 {total} 个，今天都已查过）" if total else "火箭表里没有已提审账号"
        return simple_card(title, text, "grey")
    end = record.get("结束时间", "")
    footer = f"{start[11:16]}–{end[11:16]} · 明细见本地台帐"
    return build_card(rows, before or [], title, footer)


def load_state() -> dict:
    if not STATE_FILE.exists():
        return {}
    try:
        return json.loads(STATE_FILE.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        return {}


def save_state(state: dict) -> None:
    STATE_FILE.parent.mkdir(parents=True, exist_ok=True)
    keep = dict(sorted(state.items())[-30:])
    STATE_FILE.write_text(json.dumps(keep, ensure_ascii=False, indent=2), encoding="utf-8")


def day_rows(day: str, path: Path = LEDGER_XLSX) -> tuple[list[dict], list[dict], int]:
    """当天「每日查询」里已查询的行、当天之前的流水、当天还未查询的窗口数。"""
    if not path.exists():
        return [], [], 0
    history = pd.read_excel(path, sheet_name=0, dtype=str).fillna("").to_dict("records")
    try:
        daily = pd.read_excel(path, sheet_name="每日查询", dtype=str).fillna("").to_dict("records")
    except ValueError:
        daily = []
    today_rows = [r for r in daily if r.get("查询日期") == day]
    rows = [r for r in today_rows if r.get("查询标记") == "已查询"]
    pending = len({r.get("窗口名字") for r in today_rows if r.get("查询标记") == "未查询"})
    before = [r for r in history if str(r.get("查询时间", ""))[:10] < day]
    return rows, before, pending


def first_run_start(day: str) -> str:
    path = STATE_FILE.parent / "运行记录.csv"
    if not path.exists():
        return ""
    starts = [
        str(r.get("开始时间", "")) for r in pd.read_csv(path, dtype=str, encoding="utf-8-sig").fillna("").to_dict("records")
        if str(r.get("开始时间", "")).startswith(day) and r.get("清单账号数")
    ]
    return min(starts) if starts else ""


def day_card(day: str, first_start: str, updated: str) -> dict:
    rows, before, pending = day_rows(day)
    title = f"【查包日报】{day[5:]} {first_start[11:16]}"
    footer = f"{first_start[11:16]} 开始 · {updated[11:16]} 更新"
    if pending:
        footer += f" · 未查询 {pending} 个"
    return build_card(rows, before, title, footer + " · 明细见本地台帐")


def publish(record: dict, error: str = "", notify: bool = True) -> str:
    """当天第一次发卡片并记下 message_id；当天之后再跑（补查、重跑）就更新这张卡片。
    notify=False 时只更新已有卡片，不新发。读表失败、异常退出另发一条提醒。"""
    day = str(record.get("开始时间", ""))[:10]
    state = load_state()
    entry = state.get(day)
    if error:
        if not notify:
            return "未开启"
        send_card(run_card(record, [], [], error))
        return "已发送失败提醒"
    rows, _, _ = day_rows(day)
    if not rows:
        if entry or not notify:
            return "无需推送"
        send_card(run_card(record, []))
        return "已发送"
    updated = record.get("结束时间") or record.get("开始时间", "")
    start = entry["start"] if entry else record.get("开始时间", "")
    card = day_card(day, start, updated)
    if entry:
        feishu_bot.make_bot().update_chat_card(entry["message_id"], card)
        entry["updated"] = updated
        save_state(state)
        return "已更新"
    if not notify:
        return "未开启"
    message_id = send_card(card)
    state[day] = {"message_id": message_id, "start": start, "updated": updated}
    save_state(state)
    return "已发送"


def card_text(card: dict) -> str:
    parts = [card["header"]["title"]["content"]]
    for el in card["elements"]:
        if el["tag"] == "div":
            parts.append(el["text"]["content"])
        elif el["tag"] == "hr":
            parts.append("────")
        elif el["tag"] == "note":
            parts.append(el["elements"][0]["content"])
    return "\n".join(parts)


def send_card(card: dict) -> str:
    bot = feishu_bot.make_bot()
    return bot.send_chat_card(feishu_bot.chat_id(), card)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="用本地台帐生成查包卡片")
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--dry-run", action="store_true", help="只打印卡片内容")
    mode.add_argument("--test", action="store_true", help="发一张测试卡片到群里")
    mode.add_argument("--today", action="store_true", help="按今天的每日查询发卡片；今天已发过就更新")
    args = parser.parse_args(argv)
    if args.today:
        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        day = now[:10]
        start = first_run_start(day) or now
        entry = load_state().get(day)
        print(card_text(day_card(day, entry["start"] if entry else start, now)))
        print(publish({"开始时间": start, "结束时间": now}))
        return 0
    rows = latest_ledger_rows()
    times = [r.get("查询时间", "") for r in rows if r.get("查询时间")]
    card = build_card(
        rows, [], "【查包日报】机器人测试消息",
        f"数据截至 {max(times)[5:16] if times else '-'} · 测试消息，明细见本地台帐",
    )
    print(card_text(card))
    if args.test:
        message_id = send_card(card)
        print(f"已发送 {message_id[:12]}…")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
