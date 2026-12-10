#!/usr/bin/env python3
"""邮箱补货提醒：盯 gmailbuy.com 库存，命中关键词就弹本机通知并可选发飞书。"""

from __future__ import annotations

import atexit
import json
import logging
import os
import random
import re
import signal
import subprocess
import sys
import tempfile
import threading
import time
import urllib.error
import urllib.request
import webbrowser
from datetime import datetime, timezone, timedelta
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from logging.handlers import RotatingFileHandler
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

ROOT = Path(__file__).resolve().parent
STATE_PATH = ROOT / "state.json"
PID_PATH = ROOT / "monitor.pid"
LOG_DIR = ROOT / "logs"
LOG_PATH = LOG_DIR / "monitor.log"
LAST_FETCH_PATH = LOG_DIR / "last_fetch.html"
PROMPT_PATH = ROOT / "排障提示词.md"
MENUBAR_SRC = ROOT / "menubar.swift"
MENUBAR_BIN = ROOT / "gmailbuy-menubar"
TARGET_URL = "https://gmailbuy.com/"
TZ = timezone(timedelta(hours=8))

# 60 秒一轮：补货仍能在一分钟内发现，又不会把官网打得太勤。
# 看板最短可改到 30 秒；失败会自动拉长间隔，成功后回到设定值。
MIN_INTERVAL_SECONDS = 30
MAX_INTERVAL_SECONDS = 3600
DEFAULT_INTERVAL_SECONDS = 60
MAX_BACKOFF_SECONDS = 300
LAUNCH_LABEL = "com.gmailbuy.restock"
DASHBOARD_PATH = ROOT / "dashboard.html"

# 交付时一般只改这一块。看板里改的关键词/间隔会记在 state.json，下次启动仍有效。
SETTINGS: dict[str, Any] = {
    "keywords": ["香港"],
    "interval_seconds": DEFAULT_INTERVAL_SECONDS,
    "min_stock": 1,
    "port": 8765,
    "notify_macos": True,
    "macos_dialog": True,
    "macos_notify_count": 10,
    "open_buy_page": True,
    "notify_feishu": True,
    "notify_feishu_phone": True,
    "feishu_target_mode": "self",
    "feishu_user_id": "",
    "feishu_user_name": "",
    "feishu_chat_id": "",
    "feishu_chat_name": "",
    "feishu_mentions": [],
    "watch_mode": "all",
    "watch_ids": [],
    "paused": False,
    "disturbance": "heavy",
    "dnd_enabled": False,
    "dnd_start": "22:00",
    "dnd_end": "08:00",
    "quiet_when_unlocked": False,
    "launch_at_login": False,
    "open_browser": True,
}
FEISHU_GROUP_MODES = frozenset({"group", "bot_group", "user_group"})
DEFAULT_KEYWORDS = list(SETTINGS["keywords"]) or ["香港"]

USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/131.0.0.0 Safari/537.36"
)

GOODS_RE = re.compile(
    r"<td[^>]*>\s*<img[^>]*>\s*(?P<name>[^<]+?)\s*</td>\s*"
    r"<td[^>]*>\s*¥\s*(?P<price>[\d.]+)\s*</td>\s*"
    r"<td[^>]*>\s*<span[^>]*>\s*(?P<stock>\d+)\s*</span>\s*</td>\s*"
    r'<td[^>]*>\s*<a href="(?P<href>/home/goods\.html\?id=(?P<id>\d+)&sid=\d+)"',
    re.IGNORECASE | re.DOTALL,
)

lock = threading.RLock()
config: dict[str, Any] = {}
status: dict[str, Any] = {}
stop_event = threading.Event()
file_logger = logging.getLogger("gmailbuy.monitor")


def setup_logging() -> None:
    if file_logger.handlers:
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    file_logger.setLevel(logging.DEBUG)
    file_logger.propagate = False
    handler = RotatingFileHandler(
        LOG_PATH,
        maxBytes=2 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setFormatter(logging.Formatter(
        "%(asctime)s %(levelname)-5s [%(threadName)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    ))
    file_logger.addHandler(handler)


def save_fetch_sample(raw: str | bytes, reason: str) -> None:
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)
        text = raw.decode("utf-8", errors="replace") if isinstance(raw, (bytes, bytearray)) else str(raw)
        clipped = text[:80000]
        LAST_FETCH_PATH.write_text(clipped, encoding="utf-8")
        file_logger.error(
            "saved fetch sample reason=%s chars=%s path=%s",
            reason,
            len(clipped),
            LAST_FETCH_PATH,
        )
    except OSError:
        file_logger.exception("save fetch sample failed")


def tail_text(path: Path, max_bytes: int = 120000) -> str:
    if not path.exists():
        return f"（还没有 {path.name}）"
    size = path.stat().st_size
    with path.open("rb") as fh:
        if size > max_bytes:
            fh.seek(size - max_bytes)
            fh.readline()
        data = fh.read()
    return data.decode("utf-8", errors="replace")


def build_diagnostics() -> str:
    snap = public_status()
    feishu = snap.get("feishu") or {}
    last_feishu = feishu.get("last") or {}
    prompt = ""
    if PROMPT_PATH.exists():
        prompt = PROMPT_PATH.read_text(encoding="utf-8")
    fetch_note = "无"
    if LAST_FETCH_PATH.exists():
        sample = LAST_FETCH_PATH.read_text(encoding="utf-8", errors="replace")
        fetch_note = f"有，{LAST_FETCH_PATH}，{len(sample)} 字。下面是开头：\n\n{sample[:1500]}"
    rotated = []
    for idx in range(1, 6):
        backup = LOG_DIR / f"monitor.log.{idx}"
        if backup.exists():
            rotated.append(f"{backup.name} {backup.stat().st_size} bytes")
    lines = [
        "# 邮箱补货提醒 · 排障包",
        f"生成时间：{iso(now())}",
        "把本文件全文交给 AI。不要猜测，结论必须能被下面的日志和快照原文支撑。",
        "",
        "## 用户现象",
        "（若从看板一键复制且未改字：请先问用户具体现象和时间，例如看板打不开、有货没提醒、飞书没消息。）",
        "",
        "## 运行快照",
        f"- 进程 pid={os.getpid()} python={sys.version.split()[0]} cwd={ROOT}",
        f"- 看板=http://127.0.0.1:{config.get('port')}/ 官网={TARGET_URL}",
        f"- 日志={LOG_PATH}" + (f"；轮转={', '.join(rotated)}" if rotated else "；无轮转备份"),
        f"- 关键词={','.join(snap.get('keywords') or [])} 间隔={snap.get('interval_seconds')}s 暂停={snap.get('paused')}",
        f"- 盯法={snap.get('watch_mode')} ids={','.join(str(i) for i in (snap.get('watch_ids') or [])) or '全部'}",
        f"- 上次成功={snap.get('last_ok_at') or '无'} 下次轮询={snap.get('next_poll_at') or '无'} 已轮询={snap.get('poll_count')} 连续失败={snap.get('consecutive_fails')}",
        f"- 最近错误={snap.get('last_error') or '无'}",
        f"- 本机通知={snap.get('notify_macos')} 对话框={snap.get('macos_dialog')} 开页={snap.get('open_buy_page')} 打扰档={snap.get('disturbance')} 实际={snap.get('effective_disturbance')}",
        f"- 飞书消息={snap.get('notify_feishu')} 电话={snap.get('notify_feishu_phone')} 模式={snap.get('feishu_target_mode')} 接收人={snap.get('feishu_user_name') or snap.get('feishu_chat_name') or '自己'}",
        f"- 群 @={','.join((m.get('name') or m.get('id') or '') for m in (snap.get('feishu_mentions') or [])[:12]) or '无'}",
        f"- 飞书最近：message={last_feishu.get('message')} phone={last_feishu.get('phone')} error={last_feishu.get('error') or '无'}",
        f"- 开机自启={snap.get('launch_at_login')} 勿扰={snap.get('dnd_enabled')} {snap.get('dnd_start')}-{snap.get('dnd_end')}",
        f"- 关注摘要={snap.get('watch_summary') or '无'}",
        f"- 本轮解析商品数={len(snap.get('goods') or [])}",
        "",
        "## 最近库存（命中项）",
        json.dumps(snap.get("matched") or [], ensure_ascii=False, indent=2),
        "",
        "## 最近补货记录",
        json.dumps((snap.get("alerts") or [])[-10:], ensure_ascii=False, indent=2),
        "",
        "## 最近看板记录",
        json.dumps((snap.get("logs") or [])[-20:], ensure_ascii=False, indent=2),
        "",
        "## 失败页面样本 last_fetch.html",
        fetch_note,
        "",
        "## 文件日志 logs/monitor.log（尾部）",
        tail_text(LOG_PATH),
        "",
        "## 排障提示词",
        prompt.strip() or "（缺少 排障提示词.md）",
        "",
    ]
    return "\n".join(lines)


def is_group_mode(mode: Any = None) -> bool:
    if mode is None:
        mode = (config or {}).get("feishu_target_mode") if isinstance(config, dict) else ""
    return str(mode or "") in FEISHU_GROUP_MODES


def normalize_feishu_mode(mode: Any) -> str:
    text = str(mode or "self").strip()
    if text == "bot_group":
        return "group"
    if text not in ("self", "custom", "group", "user_group"):
        return "self"
    return text


def is_bot_group_mode(mode: Any = None) -> bool:
    if mode is None:
        mode = (config or {}).get("feishu_target_mode") if isinstance(config, dict) else ""
    return normalize_feishu_mode(mode) == "group"


def clamp_interval(value: Any) -> int:
    try:
        interval = int(value)
    except (TypeError, ValueError):
        return DEFAULT_INTERVAL_SECONDS
    return max(MIN_INTERVAL_SECONDS, min(interval, MAX_INTERVAL_SECONDS))


def normalize_hhmm(value: Any, fallback: str) -> str:
    text = str(value or "").strip()
    try:
        hour_s, minute_s = text.split(":", 1)
        hour = max(0, min(23, int(hour_s)))
        minute = max(0, min(59, int(minute_s[:2])))
        return f"{hour:02d}:{minute:02d}"
    except (TypeError, ValueError):
        return fallback


def hhmm_minutes(value: str) -> int:
    hour, minute = normalize_hhmm(value, "00:00").split(":")
    return int(hour) * 60 + int(minute)


def normalize_feishu_mentions(raw: Any) -> list[dict[str, str]]:
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    source = raw if isinstance(raw, list) else []
    for item in source:
        if isinstance(item, str):
            mid = item.strip()
            name = ""
        elif isinstance(item, dict):
            mid = str(item.get("id") or item.get("open_id") or item.get("user_id") or "").strip()
            name = str(item.get("name") or "").strip()
        else:
            continue
        if not mid or mid in seen:
            continue
        if mid != "all" and not re.fullmatch(r"ou_[A-Za-z0-9]+", mid):
            continue
        name = re.sub(r'[<>"&]', "", name)[:32]
        if mid == "all":
            name = "所有人"
        seen.add(mid)
        items.append({"id": mid, "name": name or mid})
        if len(items) >= 80:
            break
    if any(item["id"] == "all" for item in items):
        return [{"id": "all", "name": "所有人"}]
    return items


def feishu_mention_text(mentions: list[dict[str, str]]) -> str:
    if any(item.get("id") == "all" for item in mentions):
        return '<at user_id="all">所有人</at>'
    parts = []
    for item in mentions:
        mid = str(item.get("id") or "").strip()
        if not mid:
            continue
        name = str(item.get("name") or " ").strip() or " "
        parts.append(f'<at user_id="{mid}">{name}</at>')
    return " ".join(parts)


def feishu_mention_md(mentions: list[dict[str, str]]) -> str:
    if any(item.get("id") == "all" for item in mentions):
        return "<at id=all></at>"
    return " ".join(
        f"<at id={item['id']}></at>"
        for item in mentions
        if str(item.get("id") or "").strip()
    )


def compute_wait_seconds() -> int:
    base = clamp_interval(config.get("interval_seconds") or DEFAULT_INTERVAL_SECONDS)
    fails = int((status or {}).get("consecutive_fails") or 0)
    if fails:
        base = min(MAX_BACKOFF_SECONDS, base * min(fails + 1, 5))
    wait = int(base * random.uniform(0.85, 1.15))
    ceiling = MAX_BACKOFF_SECONDS if fails else MAX_INTERVAL_SECONDS
    return max(MIN_INTERVAL_SECONDS, min(wait, ceiling))


def now() -> datetime:
    return datetime.now(TZ)


def iso(dt: datetime | None) -> str | None:
    return dt.isoformat(timespec="seconds") if dt else None


def load_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    with path.open(encoding="utf-8") as f:
        return json.load(f)


def save_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    last_exc: OSError | None = None
    for attempt in range(4):
        fd, tmp_name = tempfile.mkstemp(prefix=path.name + ".", suffix=".tmp", dir=str(path.parent))
        tmp = Path(tmp_name)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(payload)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, path)
            return
        except OSError as exc:
            last_exc = exc
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
            file_logger.warning("save %s failed attempt=%s err=%s", path.name, attempt + 1, exc)
            time.sleep(0.05 * (attempt + 1))
    raise last_exc or OSError(f"无法写入 {path}")


def load_config() -> dict[str, Any]:
    data = dict(SETTINGS)
    leftover = ROOT / "config.json"
    if leftover.exists():
        data.update(load_json(leftover, {}))
    state = load_json(STATE_PATH, {})
    data.update(state.get("settings") or {})
    keywords = data.get("keywords") or list(DEFAULT_KEYWORDS)
    if isinstance(keywords, str):
        keywords = [keywords]
    cleaned = []
    for item in keywords:
        text = str(item).strip()
        if text and text not in cleaned:
            cleaned.append(text)
    if not cleaned:
        cleaned = list(DEFAULT_KEYWORDS)
    raw_interval = data.get("interval_seconds")
    if raw_interval is None:
        interval = DEFAULT_INTERVAL_SECONDS
    else:
        try:
            parsed = int(raw_interval)
        except (TypeError, ValueError):
            parsed = DEFAULT_INTERVAL_SECONDS
        interval = DEFAULT_INTERVAL_SECONDS if parsed < MIN_INTERVAL_SECONDS else clamp_interval(parsed)
    notify_count = int(data.get("macos_notify_count") or SETTINGS["macos_notify_count"])
    notify_count = max(1, min(notify_count, 30))
    mode = normalize_feishu_mode(data.get("feishu_target_mode") or "self")
    disturbance = str(data.get("disturbance") or "heavy")
    if disturbance not in ("light", "medium", "heavy"):
        disturbance = "heavy"
    watch_mode = "selected" if str(data.get("watch_mode") or "") == "selected" else "all"
    watch_ids = []
    for item in data.get("watch_ids") or []:
        text = str(item).strip()
        if text and text not in watch_ids:
            watch_ids.append(text)
    mentions = normalize_feishu_mentions(data.get("feishu_mentions")) if is_group_mode(mode) else []
    return {
        "keywords": cleaned,
        "interval_seconds": interval,
        "min_stock": max(1, int(data.get("min_stock") or 1)),
        "port": int(data.get("port") or 8765),
        "notify_macos": bool(data.get("notify_macos", True)),
        "macos_dialog": bool(data.get("macos_dialog", True)),
        "macos_notify_count": notify_count,
        "open_buy_page": bool(data.get("open_buy_page", True)),
        "notify_feishu": bool(data.get("notify_feishu", True)),
        "notify_feishu_phone": bool(data.get("notify_feishu_phone", True)),
        "feishu_target_mode": mode,
        "feishu_user_id": str(data.get("feishu_user_id") or "").strip() if mode == "custom" else "",
        "feishu_user_name": str(data.get("feishu_user_name") or "").strip() if mode == "custom" else "",
        "feishu_chat_id": str(data.get("feishu_chat_id") or "").strip() if is_group_mode(mode) else "",
        "feishu_chat_name": str(data.get("feishu_chat_name") or "").strip() if is_group_mode(mode) else "",
        "feishu_mentions": mentions,
        "watch_mode": watch_mode,
        "watch_ids": watch_ids,
        "paused": bool(data.get("paused", False)),
        "disturbance": disturbance,
        "dnd_enabled": bool(data.get("dnd_enabled", False)),
        "dnd_start": normalize_hhmm(data.get("dnd_start") or "22:00", "22:00"),
        "dnd_end": normalize_hhmm(data.get("dnd_end") or "08:00", "08:00"),
        "quiet_when_unlocked": bool(data.get("quiet_when_unlocked", False)),
        "launch_at_login": bool(data.get("launch_at_login", False)),
        "open_browser": bool(data.get("open_browser", True)),
    }


def persist_runtime() -> None:
    with lock:
        save_json(STATE_PATH, {
        "settings": {
            "keywords": config["keywords"],
            "interval_seconds": config["interval_seconds"],
            "min_stock": config["min_stock"],
            "port": config["port"],
            "notify_macos": config["notify_macos"],
            "macos_dialog": config["macos_dialog"],
            "macos_notify_count": config["macos_notify_count"],
            "open_buy_page": config["open_buy_page"],
            "notify_feishu": config["notify_feishu"],
            "notify_feishu_phone": config["notify_feishu_phone"],
            "feishu_target_mode": config.get("feishu_target_mode") or "self",
            "feishu_user_id": config.get("feishu_user_id") or "",
            "feishu_user_name": config.get("feishu_user_name") or "",
            "feishu_chat_id": config.get("feishu_chat_id") or "",
            "feishu_chat_name": config.get("feishu_chat_name") or "",
            "feishu_mentions": list(config.get("feishu_mentions") or []) if is_group_mode(config.get("feishu_target_mode")) else [],
            "watch_mode": config.get("watch_mode") or "all",
            "watch_ids": list(config.get("watch_ids") or []),
            "paused": bool(config.get("paused")),
            "disturbance": config.get("disturbance") or "heavy",
            "dnd_enabled": bool(config.get("dnd_enabled")),
            "dnd_start": config.get("dnd_start") or "22:00",
            "dnd_end": config.get("dnd_end") or "08:00",
            "quiet_when_unlocked": bool(config.get("quiet_when_unlocked")),
            "launch_at_login": bool(config.get("launch_at_login")),
            "open_browser": config["open_browser"],
        },
        "last_stock": status.get("last_stock", {}),
        "alerts": status.get("alerts", [])[-50:],
        "feishu_phone_status": (status.get("feishu") or {}).get("phone_status") or "pending_scope",
    })


def in_dnd() -> bool:
    if not config.get("dnd_enabled"):
        return False
    start = hhmm_minutes(str(config.get("dnd_start") or "22:00"))
    end = hhmm_minutes(str(config.get("dnd_end") or "08:00"))
    now_m = now().hour * 60 + now().minute
    if start == end:
        return False
    if start < end:
        return start <= now_m < end
    return now_m >= start or now_m < end


_lock_cache = {"at": 0.0, "locked": False}


def is_screen_locked() -> bool:
    now_t = time.monotonic()
    if now_t - float(_lock_cache["at"]) < 5:
        return bool(_lock_cache["locked"])
    locked = False
    try:
        out = subprocess.check_output(
            ["ioreg", "-n", "Root", "-d1"],
            text=True,
            timeout=3,
        )
        for line in out.splitlines():
            if "CGSSessionScreenIsLocked" in line:
                locked = "Yes" in line or "true" in line.lower()
                break
    except Exception:
        file_logger.debug("screen lock check failed", exc_info=True)
    _lock_cache["at"] = now_t
    _lock_cache["locked"] = locked
    return locked


def effective_disturbance() -> str:
    level = str(config.get("disturbance") or "heavy")
    if level not in ("light", "medium", "heavy"):
        level = "heavy"
    if in_dnd():
        return "light"
    if config.get("quiet_when_unlocked") and not is_screen_locked():
        return "light"
    return level


def is_watched(item_id: str) -> bool:
    if str(config.get("watch_mode") or "all") != "selected":
        return True
    ids = {str(x) for x in (config.get("watch_ids") or [])}
    return str(item_id) in ids


def load_dashboard_html() -> str:
    if not DASHBOARD_PATH.exists():
        return (
            "<!DOCTYPE html><meta charset='utf-8'>"
            "<title>缺少 dashboard.html</title>"
            "<p>请把 dashboard.html 放在 monitor.py 旁边。</p>"
        )
    return DASHBOARD_PATH.read_text(encoding="utf-8")


def launch_agent_path() -> Path:
    return Path.home() / "Library" / "LaunchAgents" / f"{LAUNCH_LABEL}.plist"


def write_launch_agent_plist() -> None:
    path = launch_agent_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    python = sys.executable
    script = str(ROOT / "monitor.py")
    logs = str(LOG_DIR)
    plist = f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
  <key>Label</key>
  <string>{LAUNCH_LABEL}</string>
  <key>ProgramArguments</key>
  <array>
    <string>{python}</string>
    <string>{script}</string>
  </array>
  <key>WorkingDirectory</key>
  <string>{ROOT}</string>
  <key>RunAtLoad</key>
  <true/>
  <key>KeepAlive</key>
  <false/>
  <key>StandardOutPath</key>
  <string>{logs}/launchd.out.log</string>
  <key>StandardErrorPath</key>
  <string>{logs}/launchd.err.log</string>
  <key>EnvironmentVariables</key>
  <dict>
    <key>GMAILBUY_LAUNCHD</key>
    <string>1</string>
    <key>PATH</key>
    <string>/usr/local/bin:/opt/homebrew/bin:/usr/bin:/bin</string>
  </dict>
</dict>
</plist>
"""
    path.write_text(plist, encoding="utf-8")


def set_launch_at_login(enabled: bool) -> None:
    path = launch_agent_path()
    uid = os.getuid()
    domain = f"gui/{uid}/{LAUNCH_LABEL}"
    subprocess.run(["launchctl", "bootout", domain], capture_output=True, check=False)
    subprocess.run(["launchctl", "unload", str(path)], capture_output=True, check=False)
    if not enabled:
        if path.exists():
            path.unlink()
        return
    LOG_DIR.mkdir(parents=True, exist_ok=True)
    write_launch_agent_plist()
    loaded = subprocess.run(
        ["launchctl", "bootstrap", f"gui/{uid}", str(path)],
        capture_output=True,
        text=True,
        check=False,
    )
    if loaded.returncode != 0:
        subprocess.run(["launchctl", "load", "-w", str(path)], capture_output=True, check=False)


def init_status() -> dict[str, Any]:
    state = load_json(STATE_PATH, {})
    return {
        "running": True,
        "polling": False,
        "last_ok_at": None,
        "last_error": None,
        "next_poll_at": None,
        "poll_count": 0,
        "fail_count": 0,
        "consecutive_fails": 0,
        "matched": [],
        "goods": [],
        "alerts": [
            {**item, "uid": item.get("uid") or f"alert-old-{i}-{item.get('time', '')}-{item.get('id', '')}"}
            for i, item in enumerate(state.get("alerts", [])[-50:])
        ],
        "logs": [],
        "last_stock": state.get("last_stock", {}),
        "started_at": iso(now()),
        "watch_summary": "",
        "feishu": {
            "user_id": None,
            "self_id": None,
            "self_name": None,
            "last": None,
            "phone_status": state.get("feishu_phone_status") or "pending_scope",
        },
        "local": {
            "last": None,
        },
    }


def push_log(level: str, message: str) -> None:
    stamp_dt = now()
    with lock:
        seq = int(status.get("_log_seq") or 0) + 1
        status["_log_seq"] = seq
        entry = {
            "uid": f"log-{seq}",
            "time": iso(stamp_dt),
            "level": level,
            "message": message,
        }
        logs = status.setdefault("logs", [])
        logs.append(entry)
        del logs[:-80]
    stamp = stamp_dt.strftime("%H:%M:%S")
    stream = sys.stderr if level == "error" else sys.stdout
    print(f"[{stamp}] {message}", file=stream, flush=True)
    if level == "error":
        file_logger.error("%s", message)
    else:
        file_logger.info("%s", message)


def applescript_escape(text: str) -> str:
    return (
        str(text)
        .replace("\\", "\\\\")
        .replace('"', '\\"')
        .replace("\n", " ")
        .replace("\r", " ")
    )


def play_alert_sound() -> None:
    for name in ("Sosumi.aiff", "Glass.aiff", "Ping.aiff"):
        path = Path("/System/Library/Sounds") / name
        if path.exists():
            subprocess.Popen(
                ["afplay", str(path)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            return


def notify_macos_banner(title: str, body: str, subtitle: str = "") -> None:
    extra = f' subtitle "{applescript_escape(subtitle)}"' if subtitle else ""
    script = (
        f'display notification "{applescript_escape(body)}" with title '
        f'"{applescript_escape(title)}"{extra}'
    )
    subprocess.run(["osascript", "-e", script], check=False)


def notify_macos_banner_burst(title: str, body: str, count: int) -> None:
    def worker() -> None:
        total = max(1, count)
        for index in range(1, total + 1):
            notify_macos_banner(title, body, subtitle=f"{index}/{total}")
            play_alert_sound()
            if index < total:
                time.sleep(0.55)

    threading.Thread(target=worker, daemon=True, name="macos-banners").start()


def notify_macos_dialog(title: str, body: str, url: str | None) -> None:
    def worker() -> None:
        script = (
            f'set dlg to display dialog "{applescript_escape(body)}" '
            f'with title "{applescript_escape(title)}" buttons {{"稍后", "去购买"}} '
            'default button "去购买" giving up after 90\n'
            'if gave up of dlg then return "later"\n'
            'return button returned of dlg'
        )
        proc = subprocess.run(
            ["osascript", "-e", script],
            capture_output=True,
            text=True,
            check=False,
        )
        if proc.stdout.strip() == "去购买" and url:
            webbrowser.open(url)

    threading.Thread(target=worker, daemon=True, name="macos-dialog").start()


def notify_local(
    title: str,
    body: str,
    url: str | None = None,
    *,
    open_page: bool | None = None,
) -> dict[str, Any]:
    result = {
        "time": iso(now()),
        "banner": False,
        "banner_count": 0,
        "dialog": False,
        "opened": False,
        "sound": False,
    }
    if not config.get("notify_macos"):
        return result
    level = effective_disturbance()
    count = int(config.get("macos_notify_count") or 10)
    count = max(1, min(count, 30))
    want_dialog = bool(config.get("macos_dialog", True))
    should_open = config.get("open_buy_page", True) if open_page is None else open_page
    if level == "light":
        count = 1
        want_dialog = False
        should_open = False
    elif level == "medium":
        count = min(count, 3)
        should_open = False
    notify_macos_banner_burst(title, body, count)
    result["sound"] = True
    result["banner"] = True
    result["banner_count"] = count
    result["disturbance"] = level
    if want_dialog:
        notify_macos_dialog(title, body, url)
        result["dialog"] = True
    if should_open and url:
        webbrowser.open(url)
        result["opened"] = True
    with lock:
        status.setdefault("local", {})["last"] = result
    push_log("ok", f"本机已提醒 {count} 次（{level}）：{title}")
    return result


def parse_lark_json(raw: str) -> dict[str, Any]:
    text = (raw or "").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        start, end = text.find("{"), text.rfind("}")
        if start >= 0 and end > start:
            return json.loads(text[start:end + 1])
        raise RuntimeError(text or "lark-cli 没有返回内容")


def run_lark(args: list[str], timeout: int = 40) -> dict[str, Any]:
    file_logger.debug("lark-cli %s", " ".join(args))
    proc = subprocess.run(
        ["lark-cli", *args],
        capture_output=True,
        text=True,
        timeout=timeout,
        cwd=str(ROOT),
    )
    if proc.returncode != 0:
        file_logger.error(
            "lark-cli failed rc=%s stderr=%s stdout=%s",
            proc.returncode,
            (proc.stderr or "")[:2000],
            (proc.stdout or "")[:2000],
        )
    payload = parse_lark_json(proc.stdout or proc.stderr)
    if payload.get("ok") is False:
        err = payload.get("error") or {}
        raise RuntimeError(err.get("message") or str(err) or "飞书调用失败")
    return payload


def resolve_self_user() -> dict[str, str]:
    payload = run_lark(["contact", "+get-user", "--as", "user"])
    user = (payload.get("data") or {}).get("user") or {}
    user_id = str(user.get("open_id") or "").strip()
    name = str(
        user.get("name") or user.get("localized_name") or user.get("en_name") or ""
    ).strip() or "我自己"
    if not user_id:
        raise RuntimeError("无法获取当前飞书用户 open_id")
    with lock:
        feishu = status.setdefault("feishu", {})
        feishu["self_id"] = user_id
        feishu["self_name"] = name
        if (config.get("feishu_target_mode") or "self") != "custom":
            feishu["user_id"] = user_id
    return {"id": user_id, "name": name}


def current_feishu_target() -> dict[str, str]:
    self_info = {
        "id": str((status.get("feishu") or {}).get("self_id") or "").strip(),
        "name": str((status.get("feishu") or {}).get("self_name") or "").strip() or "我自己",
    }
    if not self_info["id"]:
        self_info = resolve_self_user()
    mode = str(config.get("feishu_target_mode") or "self")
    custom_id = str(config.get("feishu_user_id") or "").strip()
    custom_name = str(config.get("feishu_user_name") or "").strip()
    chat_id = str(config.get("feishu_chat_id") or "").strip()
    chat_name = str(config.get("feishu_chat_name") or "").strip()
    if is_group_mode(mode):
        return {
            "identity": "user" if normalize_feishu_mode(mode) == "user_group" else "bot",
            "kind": "group",
            "user_id": "",
            "chat_id": chat_id,
            "name": chat_name or chat_id or "未选群",
            "self": "false",
        }
    if mode == "custom" and custom_id and custom_id != self_info["id"]:
        return {
            "identity": "user",
            "kind": "user",
            "user_id": custom_id,
            "chat_id": "",
            "name": custom_name or custom_id,
            "self": "false",
        }
    return {
        "identity": "bot",
        "kind": "self",
        "user_id": self_info["id"],
        "chat_id": "",
        "name": self_info["name"],
        "self": "true",
    }


def list_feishu_users(query: str = "") -> dict[str, Any]:
    self_info = {
        "id": str((status.get("feishu") or {}).get("self_id") or "").strip(),
        "name": str((status.get("feishu") or {}).get("self_name") or "").strip() or "我自己",
    }
    if not self_info["id"]:
        try:
            self_info = resolve_self_user()
        except Exception as exc:
            file_logger.exception("resolve self feishu user failed")
            return {"users": [], "error": str(exc), "self_id": "", "self_name": ""}
    args = [
        "contact", "+search-user",
        "--as", "user",
        "--page-size", "30",
        "--exclude-external-users",
    ]
    if query.strip():
        args += ["--query", query.strip()]
    else:
        args.append("--has-chatted")
    error = None
    raw: list[dict[str, Any]] = []
    try:
        payload = run_lark(args)
        raw = list((payload.get("data") or {}).get("users") or [])
    except Exception as exc:
        file_logger.exception("feishu user search failed")
        error = str(exc)
    users = [{
        "id": self_info["id"],
        "name": self_info["name"],
        "label": f"{self_info['name']}（我自己 · 机器人发送）",
        "self": True,
    }]
    seen = {self_info["id"]}
    for item in raw:
        oid = str(item.get("open_id") or "").strip()
        if not oid or oid in seen:
            continue
        seen.add(oid)
        name = str(item.get("localized_name") or item.get("name") or oid).strip()
        dept = str(item.get("department") or "").strip()
        extra = f" · {dept}" if dept else ""
        users.append({
            "id": oid,
            "name": name,
            "label": f"{name}（用户身份发送）{extra}",
            "self": False,
            "department": dept,
        })
    target = current_feishu_target()
    selected = "self" if target.get("kind") == "self" else (target.get("user_id") or "")
    if target.get("kind") == "user" and target.get("user_id") and target["user_id"] not in seen:
        users.insert(1, {
            "id": target["user_id"],
            "name": target["name"],
            "label": f"{target['name']}（用户身份发送 · 已保存）",
            "self": False,
        })
        seen.add(target["user_id"])
    return {
        "users": users,
        "self_id": self_info["id"],
        "self_name": self_info["name"],
        "selected": selected,
        "error": error,
    }


def list_feishu_chats(query: str = "", as_bot: bool = False) -> dict[str, Any]:
    error = None
    raw: list[dict[str, Any]] = []
    identity = "bot" if as_bot else "user"
    try:
        if query.strip():
            payload = run_lark([
                "im", "+chat-search",
                "--as", identity,
                "--query", query.strip(),
                "--page-size", "20",
            ])
        else:
            payload = run_lark([
                "im", "+chat-list",
                "--as", identity,
                "--sort-type", "ByActiveTimeDesc",
                "--page-size", "20",
            ])
        data = payload.get("data") or payload
        raw = list(data.get("items") or data.get("chats") or payload.get("chats") or payload.get("items") or [])
    except Exception as exc:
        file_logger.exception("feishu chat search failed as=%s", identity)
        error = str(exc)
    chats = []
    seen: set[str] = set()
    saved_id = str(config.get("feishu_chat_id") or "").strip()
    saved_name = str(config.get("feishu_chat_name") or "").strip()
    for item in raw:
        cid = str(item.get("chat_id") or item.get("id") or "").strip()
        if not cid or cid in seen:
            continue
        seen.add(cid)
        name = str(item.get("name") or cid).strip()
        chats.append({
            "id": cid,
            "name": name,
            "label": name,
        })
    if saved_id and saved_id not in seen:
        chats.insert(0, {
            "id": saved_id,
            "name": saved_name or saved_id,
            "label": f"{saved_name or saved_id}（已保存）",
        })
    return {
        "chats": chats,
        "selected": saved_id,
        "error": error,
    }


def list_feishu_members(chat_id: str = "") -> dict[str, Any]:
    chat_id = str(chat_id or config.get("feishu_chat_id") or "").strip()
    chat_name = str(config.get("feishu_chat_name") or "").strip()
    selected = normalize_feishu_mentions(config.get("feishu_mentions"))
    if not chat_id:
        return {
            "members": [],
            "selected": selected,
            "chat_id": "",
            "chat_name": chat_name,
            "error": "还没选飞书群",
        }
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    page_token = ""
    error = None
    try:
        for _ in range(5):
            params: dict[str, Any] = {
                "chat_id": chat_id,
                "member_id_type": "open_id",
                "page_size": 100,
            }
            if page_token:
                params["page_token"] = page_token
            payload = run_lark([
                "im", "chat.members", "get",
                "--as", "bot" if is_bot_group_mode() else "user",
                "--params", json.dumps(params),
            ], timeout=60)
            data = payload.get("data") or payload
            for member in data.get("items") or []:
                member_type = str(member.get("member_type") or member.get("type") or "user").strip().lower()
                if member_type and member_type not in ("user", "unknown", ""):
                    continue
                mid = str(
                    member.get("member_id")
                    or member.get("open_id")
                    or member.get("user_id")
                    or ""
                ).strip()
                if not mid or mid in seen or not re.fullmatch(r"ou_[A-Za-z0-9]+", mid):
                    continue
                seen.add(mid)
                name = str(member.get("name") or mid).strip()
                items.append({"id": mid, "name": name or mid})
            if not data.get("has_more"):
                break
            page_token = str(data.get("page_token") or "").strip()
            if not page_token:
                break
    except Exception as exc:
        file_logger.exception("feishu members failed")
        error = str(exc)
    return {
        "members": items,
        "selected": selected,
        "chat_id": chat_id,
        "chat_name": chat_name,
        "error": error,
    }


def feishu_urgent(kind: str, message_id: str, user_id: str) -> None:
    run_lark([
        "im", "messages", kind,
        "--as", "bot",
        "--params", json.dumps({"message_id": message_id, "user_id_type": "open_id"}),
        "--data", json.dumps({"user_id_list": [user_id]}),
    ])


def notify_feishu(
    title: str,
    body: str,
    *,
    try_phone: bool | None = None,
    items: list[dict[str, Any]] | None = None,
) -> dict[str, Any]:
    result: dict[str, Any] = {
        "time": iso(now()),
        "message": False,
        "phone": False,
        "phone_status": (status.get("feishu") or {}).get("phone_status") or "pending_scope",
        "error": None,
    }
    if not config.get("notify_feishu"):
        result["error"] = "已关闭飞书通知"
        return result
    want_phone = config.get("notify_feishu_phone") if try_phone is None else try_phone
    try:
        target = current_feishu_target()
        user_id = target.get("user_id") or ""
        identity = target["identity"]
        kind = target.get("kind") or "self"
        result["target_name"] = target["name"]
        result["identity"] = identity
        result["kind"] = kind
        if identity != "bot" or kind != "self":
            want_phone = False
        if kind == "group":
            chat_id = target.get("chat_id") or ""
            if not chat_id:
                raise RuntimeError("还没选飞书群")
            send_base = [
                "im", "+messages-send",
                "--as", identity,
                "--chat-id", chat_id,
            ]
            mentions = normalize_feishu_mentions(config.get("feishu_mentions"))
        else:
            if not user_id:
                raise RuntimeError("还没确定飞书接收人")
            send_base = [
                "im", "+messages-send",
                "--as", identity,
                "--user-id", user_id,
            ]
            mentions = []
        mention_text = feishu_mention_text(mentions)
        mention_md = feishu_mention_md(mentions)
        card_items = list(items or [])
        sent = None
        if card_items:
            card = build_feishu_card(
                title,
                card_items,
                footnote="看板仅供参考，下单前请再打开官网核对。",
                mention_md=mention_md,
            )
            try:
                sent = run_lark(send_base + [
                    "--msg-type", "interactive",
                    "--content", json.dumps(card, ensure_ascii=False),
                ])
            except Exception as card_exc:
                file_logger.warning("feishu card failed, fallback text: %s", card_exc)
        if sent is None:
            text = f"{title}\n{body}"
            if mention_text:
                text = f"{mention_text}\n{text}"
            sent = run_lark(send_base + ["--text", text])
        message_id = (sent.get("data") or {}).get("message_id")
        if not message_id:
            raise RuntimeError("飞书消息已发但没有 message_id")
        result["message"] = True
        result["message_id"] = message_id
        file_logger.info(
            "feishu sent as=%s to=%s name=%s message_id=%s",
            identity,
            user_id,
            target["name"],
            message_id,
        )

        if want_phone:
            try:
                feishu_urgent("urgent_phone", message_id, user_id)
                result["phone"] = True
                result["phone_status"] = "ready"
            except Exception as phone_exc:
                text = str(phone_exc)
                pending = "has not applied" in text or "99991672" in text or "scope" in text.lower()
                result["phone_status"] = "pending_scope" if pending else "error"
                result["error"] = None if pending else f"电话加急失败：{phone_exc}"
                if pending:
                    file_logger.info("feishu phone urgent skipped, scope pending")
                else:
                    file_logger.exception("feishu phone urgent failed")
        else:
            result["phone_status"] = (status.get("feishu") or {}).get("phone_status") or "pending_scope"
    except Exception as exc:
        file_logger.exception("feishu notify failed")
        result["error"] = str(exc)

    with lock:
        feishu = status.setdefault("feishu", {})
        feishu["last"] = result
        if result.get("phone_status"):
            feishu["phone_status"] = result["phone_status"]
        persist_runtime()
        target_name = result.get("target_name") or "接收人"
        if result["phone"]:
            push_log("ok", f"飞书已发给 {target_name} 并电话加急：{title}")
        elif result["message"]:
            via = "机器人" if result.get("identity") == "bot" else "你的飞书账号"
            if want_phone and result["phone_status"] == "pending_scope":
                push_log("ok", f"飞书已发给 {target_name}（{via}）。电话加急还在走申请流程，已跳过。")
            elif result["error"]:
                push_log("error", f"飞书已发给 {target_name}，电话加急异常：{result['error']}")
            else:
                push_log("ok", f"飞书已发给 {target_name}（{via}）：{title}")
        else:
            push_log("error", f"飞书通知失败：{result.get('error')}")
    return result


def first_buy_url(alerts: list[dict[str, Any]]) -> str:
    if len(alerts) == 1:
        return alerts[0]["url"]
    return TARGET_URL


def build_feishu_card(
    title: str,
    items: list[dict[str, Any]],
    footnote: str = "",
    mention_md: str = "",
) -> dict[str, Any]:
    rows: list[dict[str, Any]] = []
    if mention_md:
        rows.append({
            "tag": "div",
            "text": {"tag": "lark_md", "content": mention_md + " 补货了"},
        })
    for item in items[:6]:
        stock = item.get("stock")
        price = item.get("price")
        price_text = f"¥{float(price):.2f}" if price is not None else ""
        kw = "/".join(item.get("keywords") or [])
        extra = " · ".join(part for part in (kw, price_text) if part)
        rows.append({
            "tag": "div",
            "text": {
                "tag": "lark_md",
                "content": f"**{item.get('name') or '商品'}**\n库存 **{stock}**" + (f"  · {extra}" if extra else ""),
            },
        })
    if not rows:
        rows.append({
            "tag": "div",
            "text": {"tag": "lark_md", "content": footnote or "这是飞书卡片测试。补货时会带库存、价格和购买按钮。"},
        })
    actions = []
    for item in items[:3]:
        url = str(item.get("url") or TARGET_URL)
        label = "去官网核实" if len(items) == 1 else (str(item.get("name") or "核实")[:10])
        actions.append({
            "tag": "button",
            "text": {"tag": "plain_text", "content": label},
            "type": "primary",
            "url": url,
        })
    if not any(str(a.get("url")) == TARGET_URL for a in actions):
        actions.append({
            "tag": "button",
            "text": {"tag": "plain_text", "content": "打开首页"},
            "url": TARGET_URL,
        })
    elements: list[dict[str, Any]] = rows + [{"tag": "hr"}]
    if actions:
        elements.append({"tag": "action", "actions": actions})
    elements.append({
        "tag": "note",
        "elements": [{
            "tag": "plain_text",
            "content": footnote or "看板仅供参考，下单前请再打开官网核对。",
        }],
    })
    return {
        "config": {"wide_screen_mode": True},
        "header": {
            "title": {"tag": "plain_text", "content": (title or "邮箱补货")[:36]},
            "template": "green",
        },
        "elements": elements,
    }


_menubar_proc: subprocess.Popen[Any] | None = None


def stop_menubar() -> None:
    global _menubar_proc
    proc = _menubar_proc
    _menubar_proc = None
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=2)
        except subprocess.TimeoutExpired:
            proc.kill()
    subprocess.run(["pkill", "-x", "gmailbuy-menubar"], capture_output=True, check=False)


def start_menubar(port: int) -> None:
    if sys.platform != "darwin" or not MENUBAR_SRC.exists():
        return

    def worker() -> None:
        global _menubar_proc
        try:
            need_build = (
                not MENUBAR_BIN.exists()
                or MENUBAR_SRC.stat().st_mtime > MENUBAR_BIN.stat().st_mtime
            )
            if need_build:
                subprocess.run(["pkill", "-x", "gmailbuy-menubar"], capture_output=True, check=False)
                compiled = subprocess.run(
                    ["swiftc", "-O", "-o", str(MENUBAR_BIN), str(MENUBAR_SRC)],
                    capture_output=True,
                    text=True,
                    timeout=90,
                )
                if compiled.returncode != 0:
                    file_logger.error("menubar build failed: %s", (compiled.stderr or compiled.stdout)[:2000])
                    return
            else:
                subprocess.run(["pkill", "-x", "gmailbuy-menubar"], capture_output=True, check=False)
            _menubar_proc = subprocess.Popen(
                [str(MENUBAR_BIN), str(port)],
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
            file_logger.info("menubar started pid=%s", _menubar_proc.pid)
        except Exception:
            file_logger.exception("menubar failed")

    threading.Thread(target=worker, name="menubar-boot", daemon=True).start()


def dispatch_alerts(alerts: list[dict[str, Any]]) -> None:
    if not alerts:
        return
    title = "邮箱补货" if len(alerts) > 1 else f"{'/'.join(alerts[0]['keywords'])} {alerts[0]['reason']}"
    lines = [format_goods_line(item) + f" · {item['url']}" for item in alerts]
    body = "\n".join(lines)
    url = first_buy_url(alerts)
    notify_local(title, body, url)
    threading.Thread(
        target=notify_feishu,
        kwargs={"title": title, "body": body, "items": alerts},
        daemon=True,
        name="feishu-notify",
    ).start()
    print(f"[提醒] {title} · {body}", flush=True)


def run_test_notify(channel: str) -> dict[str, Any]:
    matched = list(status.get("matched") or [])
    url = matched[0]["url"] if matched else TARGET_URL
    if channel == "feishu":
        sample = matched[:1] or [{
            "name": "测试商品",
            "stock": 12,
            "price": 9.8,
            "url": url,
            "keywords": ["测试"],
        }]
        threading.Thread(
            target=notify_feishu,
            args=("飞书卡片测试", "补货时会发带按钮的卡片。现在还不会打电话。"),
            kwargs={"try_phone": False, "items": sample},
            daemon=True,
            name="feishu-test",
        ).start()
        push_log("ok", "已在后台发送飞书测试卡片，结果稍后显示在这里。")
        return {"channel": channel, "async": True}
    if channel == "phone":
        threading.Thread(
            target=notify_feishu,
            args=("电话加急测试", "如果手机响了，说明申请已经生效，补货时也会打进来。"),
            kwargs={"try_phone": True},
            daemon=True,
            name="phone-test",
        ).start()
        push_log("ok", "已在后台发送电话加急测试，结果稍后显示在这里。")
        return {"channel": channel, "async": True}
    local = notify_local(
        "邮箱补货测试",
        "这是本机弹窗测试。补货时会出现同样的窗口，并可点「去购买」。",
        url,
        open_page=False,
    )
    return {"channel": "local", "local": local}


def fetch_html() -> str:
    started = time.monotonic()
    req = urllib.request.Request(
        TARGET_URL,
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "text/html,application/xhtml+xml",
            "Accept-Language": "zh-CN,zh;q=0.9,en;q=0.8",
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as resp:
            code = resp.getcode()
            raw = resp.read()
            encoding = resp.headers.get_content_charset() or "utf-8"
    except urllib.error.HTTPError as exc:
        snippet = b""
        try:
            snippet = exc.read(80000) or b""
        except Exception:
            pass
        file_logger.error(
            "fetch HTTPError status=%s url=%s body=%s",
            exc.code,
            TARGET_URL,
            snippet[:500].decode("utf-8", errors="replace"),
        )
        if snippet:
            save_fetch_sample(snippet, f"HTTP {exc.code}")
        raise
    except urllib.error.URLError as exc:
        file_logger.error("fetch URLError reason=%s url=%s", exc.reason, TARGET_URL)
        raise
    elapsed = time.monotonic() - started
    file_logger.debug(
        "fetch ok status=%s bytes=%s elapsed=%.2fs encoding=%s",
        code,
        len(raw),
        elapsed,
        encoding,
    )
    return raw.decode(encoding, errors="replace")


def parse_goods(html: str) -> list[dict[str, Any]]:
    goods = []
    seen = set()
    for match in GOODS_RE.finditer(html):
        item_id = match.group("id")
        if item_id in seen:
            continue
        seen.add(item_id)
        goods.append({
            "id": item_id,
            "name": re.sub(r"\s+", " ", match.group("name")).strip(),
            "price": float(match.group("price")),
            "stock": int(match.group("stock")),
            "url": "https://gmailbuy.com" + match.group("href"),
        })
    return goods


def match_keywords(name: str, keywords: list[str]) -> list[str]:
    hits = []
    lower = name.lower()
    for word in keywords:
        if word.lower() in lower:
            hits.append(word)
    return hits


def matched_from_goods(goods: list[dict[str, Any]], keywords: list[str]) -> list[dict[str, Any]]:
    last_stock = status.get("last_stock") or {}
    matched = []
    for item in goods:
        hits = match_keywords(item["name"], keywords)
        if not hits:
            continue
        matched.append({
            **item,
            "keywords": hits,
            "prev_stock": last_stock.get(item["id"]),
            "watched": is_watched(item["id"]),
        })
    return matched


def format_goods_line(item: dict[str, Any]) -> str:
    return f"{item['name']} 库存{item['stock']} ¥{item['price']:.2f}"


def format_watch_log(matched: list[dict[str, Any]], keywords: list[str]) -> str:
    if not matched:
        return f"盯着「{'、'.join(keywords)}」：首页还没有对应商品"
    parts = [f"{item['name']} 库存{item['stock']}" for item in matched]
    in_stock = sum(1 for item in matched if int(item["stock"]) > 0)
    joined = " · ".join(parts)
    if in_stock:
        return f"关注 {len(matched)} 件，{in_stock} 件有货：{joined}"
    if len(matched) == 1:
        return f"关注：{joined}，还没货"
    return f"关注 {len(matched)} 件，都还没货：{joined}"


def poll_once(*, manual: bool = False) -> None:
    keywords = list(config["keywords"])
    min_stock = config["min_stock"]
    with lock:
        status["polling"] = True
        status["last_error"] = None
    try:
        html = fetch_html()
        goods = parse_goods(html)
        file_logger.debug(
            "parsed goods=%s ids=%s",
            len(goods),
            ",".join(item["id"] for item in goods),
        )
        if not goods:
            save_fetch_sample(html, "parsed=0")
            raise RuntimeError("页面解析到 0 个商品，可能被拦截或改版了")

        alerts = []
        with lock:
            last_stock: dict[str, int] = dict(status.get("last_stock") or {})

        matched = matched_from_goods(goods, keywords)
        for watched in matched:
            item_id = watched["id"]
            prev = last_stock.get(item_id)
            stock = watched["stock"]
            became_available = stock >= min_stock and (prev is None or prev < min_stock)
            restocked_more = (
                prev is not None
                and prev >= min_stock
                and stock >= min_stock
                and stock > prev
            )
            last_stock[item_id] = stock
            if not watched.get("watched", True):
                continue
            if became_available:
                reason = "首次发现有货" if prev is None else "补货"
                alerts.append({**watched, "reason": reason})
            elif restocked_more:
                alerts.append({**watched, "reason": f"库存增加 {prev}→{stock}"})

        with lock:
            status["goods"] = goods
            status["matched"] = matched
            status["last_stock"] = last_stock
            status["poll_count"] = int(status.get("poll_count") or 0) + 1
            status["consecutive_fails"] = 0
            status["last_ok_at"] = iso(now())
            status["last_error"] = None
            if alerts:
                bucket = status.setdefault("alerts", [])
                for alert in alerts:
                    record = {
                        "uid": f"alert-{iso(now())}-{alert['id']}-{len(bucket)}",
                        "time": iso(now()),
                        "reason": alert["reason"],
                        "id": alert["id"],
                        "name": alert["name"],
                        "stock": alert["stock"],
                        "price": alert["price"],
                        "url": alert["url"],
                        "keywords": alert["keywords"],
                    }
                    bucket.append(record)
                del bucket[:-50]

            hit_desc = format_watch_log(matched, keywords)
            status["watch_summary"] = hit_desc
            file_logger.info(
                "poll ok count=%s parsed=%s matched=%s keywords=%s items=%s",
                status["poll_count"],
                len(goods),
                len(matched),
                ",".join(keywords),
                json.dumps(
                    [
                        {
                            "id": item["id"],
                            "name": item["name"],
                            "stock": item["stock"],
                            "price": item["price"],
                            "keywords": item["keywords"],
                            "prev_stock": item.get("prev_stock"),
                            "watched": item.get("watched", True),
                        }
                        for item in matched
                    ],
                    ensure_ascii=False,
                ),
            )
            if alerts:
                file_logger.info(
                    "alerts %s",
                    json.dumps(
                        [
                            {
                                "id": item["id"],
                                "name": item["name"],
                                "reason": item["reason"],
                                "stock": item["stock"],
                                "prev_stock": item.get("prev_stock"),
                            }
                            for item in alerts
                        ],
                        ensure_ascii=False,
                    ),
                )
            persist_runtime()

        stamp = now().strftime("%H:%M:%S")
        print(f"[{stamp}] {hit_desc}", flush=True)
        if alerts or manual:
            push_log("ok", ("立即看一次 · " if manual else "") + hit_desc)

        dispatch_alerts(alerts)

    except Exception as exc:
        with lock:
            status["fail_count"] = int(status.get("fail_count") or 0) + 1
            status["consecutive_fails"] = int(status.get("consecutive_fails") or 0) + 1
            status["last_error"] = str(exc)
            file_logger.exception("poll failed consecutive=%s", status["consecutive_fails"])
            push_log("error", f"这一轮没盯到：{exc}")
    finally:
        with lock:
            status["polling"] = False


def poller_loop() -> None:
    if not config.get("paused"):
        poll_once()
    while True:
        if config.get("paused"):
            with lock:
                status["wait_seconds"] = 0
                status["next_poll_at"] = None
            if stop_event.wait(1):
                break
            continue
        wait = compute_wait_seconds()
        with lock:
            status["wait_seconds"] = wait
            status["next_poll_at"] = iso(datetime.fromtimestamp(now().timestamp() + wait, TZ))
        file_logger.debug(
            "sleep %ss interval=%s consecutive_fails=%s paused=%s",
            wait,
            config.get("interval_seconds"),
            status.get("consecutive_fails"),
            config.get("paused"),
        )
        if stop_event.wait(wait):
            break
        if config.get("paused"):
            continue
        poll_once()


def public_status() -> dict[str, Any]:
    level = effective_disturbance()
    with lock:
        snapshot = {
            "keywords": list(config["keywords"]),
            "interval_seconds": config["interval_seconds"],
            "wait_seconds": status.get("wait_seconds") or config["interval_seconds"],
            "log_path": str(LOG_PATH),
            "min_stock": config["min_stock"],
            "notify_macos": config["notify_macos"],
            "macos_dialog": config["macos_dialog"],
            "macos_notify_count": config["macos_notify_count"],
            "open_buy_page": config["open_buy_page"],
            "notify_feishu": config["notify_feishu"],
            "notify_feishu_phone": config["notify_feishu_phone"],
            "feishu_target_mode": config.get("feishu_target_mode") or "self",
            "feishu_user_id": config.get("feishu_user_id"),
            "feishu_user_name": config.get("feishu_user_name") or "",
            "feishu_chat_id": config.get("feishu_chat_id") or "",
            "feishu_chat_name": config.get("feishu_chat_name") or "",
            "feishu_mentions": list(config.get("feishu_mentions") or []) if is_group_mode(config.get("feishu_target_mode")) else [],
            "watch_mode": config.get("watch_mode") or "all",
            "watch_ids": list(config.get("watch_ids") or []),
            "paused": bool(config.get("paused")),
            "disturbance": config.get("disturbance") or "heavy",
            "effective_disturbance": effective_disturbance(),
            "dnd_enabled": bool(config.get("dnd_enabled")),
            "dnd_start": config.get("dnd_start") or "22:00",
            "dnd_end": config.get("dnd_end") or "08:00",
            "quiet_when_unlocked": bool(config.get("quiet_when_unlocked")),
            "launch_at_login": bool(config.get("launch_at_login")),
            "watch_summary": status.get("watch_summary") or "",
            "feishu": dict(status.get("feishu") or {}),
            "local": dict(status.get("local") or {}),
            "target": TARGET_URL,
            "running": status.get("running"),
            "polling": status.get("polling"),
            "last_ok_at": status.get("last_ok_at"),
            "last_error": status.get("last_error"),
            "next_poll_at": status.get("next_poll_at"),
            "poll_count": status.get("poll_count"),
            "fail_count": status.get("fail_count"),
            "consecutive_fails": status.get("consecutive_fails"),
            "started_at": status.get("started_at"),
            "server_now": iso(now()),
            "matched": list(status.get("matched") or []),
            "goods": list(status.get("goods") or []),
            "alerts": list(status.get("alerts") or [])[-30:],
            "logs": list(status.get("logs") or [])[-40:],
        }
    return snapshot


def apply_record_action(body: dict[str, Any]) -> None:
    kind = str(body.get("kind") or "").strip()
    uid = str(body.get("uid") or "").strip()
    clear = bool(body.get("clear"))
    if kind not in ("alerts", "logs"):
        raise ValueError("kind 必须是 alerts 或 logs")
    with lock:
        items = list(status.get(kind) or [])
        if clear:
            status[kind] = []
            file_logger.info("ui cleared %s count=%s", kind, len(items))
        elif uid:
            kept = [item for item in items if str(item.get("uid") or "") != uid]
            status[kind] = kept
            file_logger.info("ui deleted %s uid=%s removed=%s", kind, uid, len(items) - len(kept))
        else:
            raise ValueError("需要 clear 或 uid")
        if kind == "alerts":
            persist_runtime()


def apply_config(body: dict[str, Any]) -> str:
    notes: list[str] = []
    launch_changed = False
    with lock:
        if "keywords" in body:
            keywords = body["keywords"]
            if isinstance(keywords, str):
                keywords = [keywords]
            cleaned = []
            for item in keywords or []:
                text = str(item).strip()
                if text and text not in cleaned:
                    cleaned.append(text)
            if cleaned:
                config["keywords"] = cleaned
                status["matched"] = matched_from_goods(list(status.get("goods") or []), cleaned)
                notes.append("关键词：" + "、".join(cleaned))
        if "interval_seconds" in body:
            config["interval_seconds"] = clamp_interval(body["interval_seconds"])
            notes.append(f"间隔 {config['interval_seconds']} 秒")
        if "macos_notify_count" in body:
            config["macos_notify_count"] = max(1, min(int(body["macos_notify_count"]), 30))
            notes.append(f"连弹 {config['macos_notify_count']} 次")
        for key, label in (
            ("notify_macos", "本机通知"),
            ("macos_dialog", "对话框"),
            ("open_buy_page", "自动开页"),
            ("notify_feishu", "飞书消息"),
            ("notify_feishu_phone", "电话加急"),
            ("quiet_when_unlocked", "未锁屏减弱"),
            ("dnd_enabled", "勿扰时段"),
        ):
            if key in body:
                config[key] = bool(body[key])
                notes.append(f"{label}{'开' if config[key] else '关'}")
        if "paused" in body:
            config["paused"] = bool(body["paused"])
            notes.append("已暂停" if config["paused"] else "已继续")
            if config["paused"]:
                status["next_poll_at"] = None
                status["wait_seconds"] = 0
        if "disturbance" in body:
            level = str(body["disturbance"] or "heavy")
            if level in ("light", "medium", "heavy"):
                config["disturbance"] = level
                notes.append("打扰档：" + {"light": "轻", "medium": "中", "heavy": "狠"}[level])
        if "dnd_start" in body:
            config["dnd_start"] = normalize_hhmm(body.get("dnd_start"), "22:00")
        if "dnd_end" in body:
            config["dnd_end"] = normalize_hhmm(body.get("dnd_end"), "08:00")
        if "dnd_start" in body or "dnd_end" in body:
            notes.append(f"勿扰 {config['dnd_start']}–{config['dnd_end']}")
        if "watch_mode" in body or "watch_ids" in body:
            mode = str(body.get("watch_mode") or config.get("watch_mode") or "all")
            ids = []
            for item in body.get("watch_ids") if "watch_ids" in body else (config.get("watch_ids") or []):
                text = str(item).strip()
                if text and text not in ids:
                    ids.append(text)
            if mode != "selected":
                config["watch_mode"] = "all"
                config["watch_ids"] = []
                notes.append("盯全部命中商品")
            else:
                config["watch_mode"] = "selected"
                config["watch_ids"] = ids
                notes.append("只盯勾选的商品" if ids else "勾选为空，不会提醒")
            status["matched"] = matched_from_goods(
                list(status.get("goods") or []),
                list(config["keywords"]),
            )
        if "feishu_target_mode" in body or "feishu_user_id" in body or "feishu_chat_id" in body:
            mode = normalize_feishu_mode(body.get("feishu_target_mode") or config.get("feishu_target_mode") or "self")
            if mode == "custom":
                user_id = str(body.get("feishu_user_id") or config.get("feishu_user_id") or "").strip()
                if user_id:
                    config["feishu_target_mode"] = "custom"
                    config["feishu_user_id"] = user_id
                    config["feishu_user_name"] = str(body.get("feishu_user_name") or "").strip()
                    config["feishu_chat_id"] = ""
                    config["feishu_chat_name"] = ""
                    config["feishu_mentions"] = []
                    notes.append("飞书发给 " + (config["feishu_user_name"] or "同事"))
                else:
                    config["feishu_target_mode"] = "self"
                    config["feishu_mentions"] = []
                    notes.append("飞书改回发给自己")
            elif is_group_mode(mode):
                old_chat = str(config.get("feishu_chat_id") or "").strip()
                chat_id = str(body.get("feishu_chat_id") or config.get("feishu_chat_id") or "").strip()
                config["feishu_target_mode"] = "user_group" if normalize_feishu_mode(mode) == "user_group" else "group"
                config["feishu_chat_id"] = chat_id
                config["feishu_chat_name"] = str(body.get("feishu_chat_name") or config.get("feishu_chat_name") or "").strip()
                config["feishu_user_id"] = ""
                config["feishu_user_name"] = ""
                if "feishu_mentions" not in body and chat_id != old_chat:
                    config["feishu_mentions"] = []
                who = "用你的账号发到群" if config["feishu_target_mode"] == "user_group" else "机器人发到群"
                notes.append(who + " " + (config["feishu_chat_name"] or chat_id or "（待选）"))
            else:
                config["feishu_target_mode"] = "self"
                config["feishu_user_id"] = ""
                config["feishu_user_name"] = ""
                config["feishu_chat_id"] = ""
                config["feishu_chat_name"] = ""
                config["feishu_mentions"] = []
                notes.append("飞书：机器人发给我自己")
        if "feishu_mentions" in body:
            if is_group_mode(config.get("feishu_target_mode")):
                config["feishu_mentions"] = normalize_feishu_mentions(body.get("feishu_mentions"))
                names = "、".join(item["name"] for item in config["feishu_mentions"][:8]) or "不 @ 人"
                notes.append("群里 @ " + names)
            else:
                config["feishu_mentions"] = []
        launch_changed = False
        if "launch_at_login" in body:
            enabled = bool(body["launch_at_login"])
            launch_changed = enabled != bool(config.get("launch_at_login"))
            config["launch_at_login"] = enabled
            notes.append("开机自启开" if enabled else "开机自启关")
        persist_runtime()
    if launch_changed:
        try:
            set_launch_at_login(bool(config.get("launch_at_login")))
        except Exception as exc:
            file_logger.exception("launch at login failed")
            notes.append(f"开机自启设置异常：{exc}")
    return "；".join(notes) or "已保存"


class Handler(BaseHTTPRequestHandler):
    def log_message(self, fmt: str, *args: Any) -> None:
        path = str(getattr(self, "path", "") or "")
        if path.startswith("/api/status"):
            return
        file_logger.debug("http " + fmt, *args)

    def log_error(self, fmt: str, *args: Any) -> None:
        text = fmt % args if args else str(fmt)
        if "Broken pipe" in text or "32" in text:
            file_logger.debug("http " + text)
            return
        file_logger.error("http " + text)

    def _send(self, code: int, body: bytes, content_type: str, filename: str | None = None) -> None:
        try:
            self.send_response(code)
            self.send_header("Content-Type", content_type)
            self.send_header("Cache-Control", "no-store")
            if filename:
                self.send_header("Content-Disposition", f'attachment; filename="{filename}"')
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            file_logger.debug("http client closed early path=%s", getattr(self, "path", ""))

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path
        if path in ("/", "/index.html"):
            self._send(200, load_dashboard_html().encode("utf-8"), "text/html; charset=utf-8")
            return
        if path == "/api/status":
            payload = json.dumps(public_status(), ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return
        if path == "/api/diagnostics":
            want_download = (parse_qs(parsed.query).get("download") or [""])[0] in ("1", "true", "yes")
            body = build_diagnostics().encode("utf-8")
            stamp = now().strftime("%Y%m%d-%H%M%S")
            filename = f"gmailbuy-diagnostics-{stamp}.txt" if want_download else None
            file_logger.info("diagnostics exported download=%s bytes=%s", want_download, len(body))
            self._send(200, body, "text/plain; charset=utf-8", filename=filename)
            return
        if path == "/api/feishu-users":
            query = (parse_qs(parsed.query).get("q") or [""])[0]
            payload = json.dumps(list_feishu_users(query), ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return
        if path == "/api/feishu-chats":
            query = (parse_qs(parsed.query).get("q") or [""])[0]
            as_bot = (parse_qs(parsed.query).get("as") or [""])[0] == "bot"
            payload = json.dumps(list_feishu_chats(query, as_bot=as_bot), ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return
        if path == "/api/feishu-members":
            chat_id = (parse_qs(parsed.query).get("chat_id") or [""])[0]
            payload = json.dumps(list_feishu_members(chat_id), ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return
        self._send(404, b"not found", "text/plain; charset=utf-8")

    def do_POST(self) -> None:
        if self.path == "/api/test-notify":
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                req = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                req = {}
            channel = str(req.get("channel") or "local")
            result = run_test_notify(channel)
            payload = json.dumps({"ok": True, **public_status(), "test": result}, ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return
        if self.path == "/api/records":
            length = int(self.headers.get("Content-Length") or 0)
            raw = self.rfile.read(length) if length else b"{}"
            try:
                req = json.loads(raw.decode("utf-8") or "{}")
            except json.JSONDecodeError:
                self._send(400, b'{"ok":false}', "application/json; charset=utf-8")
                return
            try:
                apply_record_action(req)
            except ValueError:
                self._send(400, b'{"ok":false}', "application/json; charset=utf-8")
                return
            payload = json.dumps({"ok": True, **public_status()}, ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return
        if self.path == "/api/poll-now":
            if status.get("polling"):
                payload = json.dumps({"ok": False, "error": "正在看这一轮", **public_status()}, ensure_ascii=False).encode("utf-8")
                self._send(200, payload, "application/json; charset=utf-8")
                return
            poll_once(manual=True)
            payload = json.dumps({"ok": True, **public_status()}, ensure_ascii=False).encode("utf-8")
            self._send(200, payload, "application/json; charset=utf-8")
            return
        if self.path != "/api/config":
            self._send(404, b"not found", "text/plain; charset=utf-8")
            return
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length)
        try:
            body = json.loads(raw.decode("utf-8") or "{}")
        except json.JSONDecodeError:
            self._send(400, b'{"ok":false}', "application/json; charset=utf-8")
            return
        note = apply_config(body)
        if note:
            push_log("ok", note)
        payload = json.dumps({"ok": True, **public_status()}, ensure_ascii=False).encode("utf-8")
        self._send(200, payload, "application/json; charset=utf-8")


class ReusableServer(ThreadingHTTPServer):
    allow_reuse_address = True


def process_command(pid: int) -> str:
    proc = subprocess.run(
        ["ps", "-p", str(pid), "-o", "command="],
        capture_output=True,
        text=True,
        check=False,
    )
    return (proc.stdout or "").strip()


def is_our_monitor(pid: int) -> bool:
    if pid <= 0 or pid == os.getpid():
        return False
    cmd = process_command(pid)
    return "monitor.py" in cmd


def terminate_pid(pid: int) -> None:
    try:
        os.kill(pid, signal.SIGTERM)
    except ProcessLookupError:
        return
    for _ in range(30):
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return
        time.sleep(0.1)
    try:
        os.kill(pid, signal.SIGKILL)
    except ProcessLookupError:
        return


def listener_pids(port: int) -> list[int]:
    proc = subprocess.run(
        ["lsof", "-nP", f"-iTCP:{port}", "-sTCP:LISTEN", "-t"],
        capture_output=True,
        text=True,
        check=False,
    )
    pids: list[int] = []
    for line in (proc.stdout or "").split():
        try:
            pid = int(line)
        except ValueError:
            continue
        if pid not in pids:
            pids.append(pid)
    return pids


def stop_previous_instance(port: int) -> None:
    seen: set[int] = set()
    if PID_PATH.exists():
        try:
            old = int(PID_PATH.read_text(encoding="utf-8").strip())
        except ValueError:
            old = 0
        if is_our_monitor(old):
            print(f"发现上一份监控（PID {old}），正在关闭…", flush=True)
            terminate_pid(old)
            seen.add(old)
    for pid in listener_pids(port):
        if pid in seen or not is_our_monitor(pid):
            continue
        print(f"端口 {port} 被上一份监控占用（PID {pid}），正在关闭…", flush=True)
        terminate_pid(pid)
    for _ in range(20):
        if not listener_pids(port):
            break
        time.sleep(0.1)


def write_pid() -> None:
    PID_PATH.write_text(str(os.getpid()) + "\n", encoding="utf-8")


def cleanup_pid() -> None:
    try:
        if PID_PATH.exists() and PID_PATH.read_text(encoding="utf-8").strip() == str(os.getpid()):
            PID_PATH.unlink()
    except OSError:
        pass


def main() -> None:
    global config, status
    setup_logging()
    threading.excepthook = lambda args: file_logger.error(
        "thread crashed name=%s",
        args.thread.name if args.thread else "?",
        exc_info=(args.exc_type, args.exc_value, args.exc_traceback),
    )
    sys.excepthook = lambda typ, val, tb: file_logger.error(
        "process crashed",
        exc_info=(typ, val, tb),
    )
    config = load_config()
    port = int(config["port"])
    if os.environ.get("GMAILBUY_LAUNCHD") == "1":
        others = [pid for pid in listener_pids(port) if is_our_monitor(pid)]
        if others:
            print("监控已在运行，开机启动器退出。", flush=True)
            sys.exit(0)
    file_logger.info(
        "start pid=%s python=%s cwd=%s interval=%s keywords=%s log=%s",
        os.getpid(),
        sys.version.split()[0],
        ROOT,
        config["interval_seconds"],
        ",".join(config["keywords"]),
        LOG_PATH,
    )
    stop_previous_instance(port)
    status = init_status()
    persist_runtime()
    try:
        me = resolve_self_user()
        target = current_feishu_target()
        if target.get("kind") == "self":
            via = "机器人发给我自己"
        elif target.get("kind") == "group" and target.get("identity") == "bot":
            via = f"机器人发到群 {target['name']}"
        elif target.get("kind") == "group":
            via = f"你的飞书账号发到群 {target['name']}"
        else:
            via = f"你的飞书账号发给 {target['name']}"
        push_log("ok", f"飞书：{via}。电话加急仅在机器人发给自己时尝试。")
        file_logger.info("feishu self=%s target=%s as=%s", me["id"], target["user_id"], target["identity"])
    except Exception as exc:
        status["feishu"]["last"] = {"error": str(exc), "message": False, "phone": False}
        push_log("error", f"飞书用户未就绪：{exc}")

    try:
        server = ReusableServer(("127.0.0.1", config["port"]), Handler)
    except OSError as exc:
        url = f"http://127.0.0.1:{config['port']}/"
        if getattr(exc, "errno", None) == 48:
            print(f"端口 {config['port']} 仍被其他程序占用，不是本监控。", flush=True)
            print(f"请换一个端口，或关掉占用 {config['port']} 的程序后再试。看板地址本应是 {url}", flush=True)
            sys.exit(1)
        raise
    write_pid()
    atexit.register(cleanup_pid)
    atexit.register(stop_menubar)
    worker = threading.Thread(target=poller_loop, name="poller", daemon=True)
    worker.start()
    threading.Timer(1.2, lambda: start_menubar(port)).start()

    url = f"http://127.0.0.1:{config['port']}/"
    print(f"看板：{url}", flush=True)
    print(
        f"盯：「{'、'.join(config['keywords'])}」· 约 {config['interval_seconds']} 秒看一次",
        flush=True,
    )
    print(f"详细日志：{LOG_PATH}", flush=True)
    print("补货时：本机弹窗 + 声音 + 打开购买页 + 飞书卡片。电话加急等权限批下来再生效。Ctrl+C 结束。", flush=True)
    print("菜单栏会出现雷达图标；有货变绿。看板快捷键 G 官网 / P 暂停 / F 特效 / R 立即看。", flush=True)
    file_logger.info("dashboard %s", url)
    if config.get("open_browser"):
        threading.Timer(0.8, lambda: webbrowser.open(url)).start()

    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止", flush=True)
        file_logger.info("stopped by user")
    finally:
        stop_event.set()
        stop_menubar()
        server.shutdown()


if __name__ == "__main__":
    os.chdir(ROOT)
    main()
