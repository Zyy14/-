#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""白包查包（最小可运行版，飞书为可选增强）。

开窗方式与「获取官网文件/bitbrowser_window.py」相同，不要另写一套分页：

    python3 check_play_console.py --window GG-T208
    python3 check_play_console.py --window GG-T208 --account "公司全名" --keep

流程：按窗口名打开指纹窗口 → Playwright 连接 CDP → 只读管理中心首页（/home）。
暂不打开政策页，也不扫 Gmail 收件箱（相关函数保留，inspect 里不再调用）。
批量结果由 batch_white_package.py 写入台帐.xlsx。

判定只覆盖文档里写明的两类，其余轨道保留原文，记为「待人工判定」：
  · 轨道是 Production / 正式版 → 已过审
  · 首页出现 Account removed / 账号已移除 → 封号，并记下 Removed 时间

不登录、不改密码、不处理验证码。遇到登录墙或人机验证就停，并截图。
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
import urllib.request
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from PIL import Image
from playwright.sync_api import TimeoutError as PlaywrightTimeout
from playwright.sync_api import sync_playwright

from bitbrowser_window import (
    close_window,
    ensure_window_port,
    get_profile_list,
    get_running_windows,
    set_logger,
)

CN_TZ = timezone(timedelta(hours=8))
BASE_DIR = Path(__file__).resolve().parent
LOGS_DIR = BASE_DIR / "logs"
SHOT_DIR = BASE_DIR / "异常截图"
EVIDENCE_LABELS = {"已下架": "下架", "被拒": "被拒"}
# 终止通知里列出要核实的开发者资料（法定名称、邓氏编码、支付方式等），封号原因记「虚假资料」
FALSE_INFO_RE = re.compile(r"法定名称|邓氏编码|鄧白氏|Legal name|D-U-N-S|DUNS", re.I)
FALSE_INFO_REASON = "虚假资料"

# 窗口里可能登了几个谷歌账号，开发者账号不一定是第一个（u/0），依次试到 u/4
MAX_ACCOUNT_INDEX = 4
CONSOLE_INDEX_FILE = BASE_DIR / "output" / "管理中心账号序号.json"
INBOX_URL = "https://mail.google.com/mail/u/0/#inbox"
MAIL_SHOTS = 4

# 选择器不依赖英文文案：这几句是同一页标题的常见语言
PICKER_RE = re.compile(
    r"选择开发者账号|選擇開發人員帳戶|選擇開發者帳戶|"
    r"Select a developer account|Select developer account",
    re.I,
)
PKG_RE = re.compile(r"\b[a-zA-Z][a-zA-Z0-9_]*(?:\.[a-zA-Z0-9_]+){2,}\b")
DEV_ID_RE = re.compile(r"/developers/(\d+)")
# Removed 这一行的标签。下一行才是时间，避免把 “Account removed” 当成时间
REMOVED_LABELS = {
    "removed",
    "移除",
    "移除时间",
    "移除日期",
    "已移除",
    "下架时间",
}
BAN_RE = re.compile(
    r"account removed|all apps removed|"
    r"账号已移除|帳戶已移除|账号已被移除|帐户已被移除|"
    r"开发者账号已移除|開發人員帳戶已移除|"
    r"所有应用均已|所有應用程式均已",
    re.I,
)
DATE_RE = re.compile(
    r"("
    r"[A-Z][a-z]{2,8}\s+\d{1,2},\s+\d{4}(?:,\s*\d{1,2}:\d{2}\s*(?:AM|PM)?)?"
    r"|\d{4}\s*[-/年]\s*\d{1,2}\s*[-/月]\s*\d{1,2}\s*日?(?:\s+\d{1,2}:\d{2})?"
    r"|\d{1,2}/\d{1,2}/\d{4}(?:,?\s*\d{1,2}:\d{2}\s*(?:AM|PM)?)?"
    r")",
    re.I,
)
# 先匹配更长的句子，避免 “Changes in review” 被收成 “in review”
TRACK_RULES: list[tuple[re.Pattern[str], str]] = [
    (re.compile(r"changes in review|审核中的更改|審查中的變更", re.I), "审核中"),
    (re.compile(r"\bin review\b|审核中|審查中|待审核|待審核", re.I), "审核中"),
    (re.compile(r"pending publication|待发布|待發佈", re.I), "待发布"),
    (re.compile(r"production|正式版|正式轨道|正式軌道|正式发行|正式發行", re.I), "已过审"),
    (re.compile(r"\bdraft\b|草稿", re.I), "草稿"),
    (re.compile(r"suspended|已暂停|已暫停|已下架|已移除", re.I), "已下架"),
]

_log_fp = None


class LoginRequired(RuntimeError):
    """窗口里的谷歌账号未登录，或被打到登录页。脚本不代填账号。"""


class ChallengePage(RuntimeError):
    """出现人机验证 / 异常流量页。脚本不绕过，留给人工。"""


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
    if _log_fp and not getattr(_log_fp, "closed", True):
        return
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    _log_fp = open(LOGS_DIR / "check.log", "a", encoding="utf-8")


def shot_path(window_name: str, label: str) -> Path:
    """异常截图按查询日期分文件夹：异常截图/2026-11-20/GG-T619_封号_103959.png"""
    now = datetime.now(CN_TZ)
    folder = SHOT_DIR / now.strftime("%Y-%m-%d")
    folder.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", label)[:40]
    return folder / f"{window_name}_{safe}_{now.strftime('%H%M%S')}.png"


def shot(page, window_name: str, reason: str) -> None:
    path = shot_path(window_name, reason)
    try:
        page.screenshot(path=str(path), full_page=True)
        log(f"  截图: {path.name}")
    except Exception as e:
        log(f"  截图失败: {e}")


def evidence_shot(page, window_name: str, label: str) -> str:
    """下架、被拒、封号留证截图，返回相对查包目录的路径；截图失败返回空串，不影响查询结果。"""
    path = shot_path(window_name, label)
    try:
        page.screenshot(path=str(path), full_page=True)
    except Exception as e:
        log(f"  {label}截图失败: {e}")
        return ""
    trim_blank(path)
    log(f"  {label}截图: {path.name}")
    return str(path.relative_to(BASE_DIR))


def trim_blank(path: Path, pad: int = 8) -> None:
    """裁掉四周白边，只留邮件或页面内容，不缩放。"""
    try:
        with Image.open(path) as img:
            box = img.convert("L").point(lambda v: 255 if v < 245 else 0).getbbox()
            if not box:
                return
            left, top, right, bottom = box
            box = (max(0, left - pad), max(0, top - pad), min(img.width, right + pad), min(img.height, bottom + pad))
            cropped = img.crop(box)
        cropped.save(path)
    except Exception as e:
        log(f"  裁白边失败 {path.name}: {e}")


def console_prefix(url: str) -> str:
    """保留当前账号的 /u/0/、/u/1/，后面的开发者路径都从这里拼。"""
    m = re.search(r"(https://play\.google\.com/console/u/\d+/developers)", url or "")
    if m:
        return m.group(1)
    return "https://play.google.com/console/u/0/developers"


def looks_like_challenge(page) -> bool:
    url = (page.url or "").lower()
    if "recaptcha" in url or "/sorry/" in url:
        return True
    try:
        text = page.inner_text("body")[:2000]
    except Exception:
        return False
    return bool(re.search(r"unusual traffic|人机验证|我不是机器人|verify you are human", text, re.I))


def looks_logged_out(page) -> bool:
    url = page.url or ""
    if "accounts.google.com" in url or "ServiceLogin" in url:
        return True
    for frame in page.frames:
        fu = frame.url or ""
        if "accounts.google.com" in fu and "signin" in fu:
            return True
    return False


def console_url(index: int) -> str:
    return f"https://play.google.com/console/u/{index}/developers/"


def off_console(url: str) -> bool:
    """被 Google 带离管理中心（如 google.play/business 宣传页、/console/about），说明这个账号序号不对。"""
    if not url or url == "about:blank":
        return False
    if "accounts.google.com" in url:
        return False
    return not url.startswith("https://play.google.com/console/") or "/console/about" in url


def load_console_index() -> dict:
    try:
        return json.loads(CONSOLE_INDEX_FILE.read_text(encoding="utf-8"))
    except Exception:
        return {}


def save_console_index(window_name: str, index: int) -> None:
    data = load_console_index()
    if data.get(window_name) == index:
        return
    data[window_name] = index
    CONSOLE_INDEX_FILE.parent.mkdir(parents=True, exist_ok=True)
    CONSOLE_INDEX_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def open_console(page, window_name: str, timeout_ms: int = 60000) -> None:
    """按账号序号 u/0、u/1… 打开管理中心，先试这个窗口上次成功的序号。
    被带到别的页面就立刻换下一个序号，不在错误页面上等。"""
    remembered = load_console_index().get(window_name)
    order = list(range(MAX_ACCOUNT_INDEX + 1))
    if isinstance(remembered, int) and remembered in order:
        order.remove(remembered)
        order.insert(0, remembered)
    for index in order:
        url = console_url(index)
        log(f"  打开管理中心 {url}")
        page.goto(url, wait_until="commit", timeout=timeout_ms)
        deadline = time.monotonic() + timeout_ms / 1000
        login_since = None
        while True:
            current = page.url or ""
            if looks_like_challenge(page):
                raise ChallengePage(current)
            if looks_logged_out(page):
                # 跳转途中可能短暂经过登录域名，停留 3 秒才算没登录；这个序号没登录，更大的也不会有
                login_since = login_since or time.monotonic()
                if time.monotonic() - login_since >= 3:
                    raise LoginRequired(f"u/{index} 没有已登录的谷歌账号: {current}")
                time.sleep(0.4)
                continue
            login_since = None
            if off_console(current):
                log(f"  u/{index} 不是开发者账号（被带到 {current.split('?')[0][:60]}），换下一个序号")
                break
            if current.startswith("https://play.google.com/console/") and page_ready(page, ENTRY_JS):
                save_console_index(window_name, index)
                return
            if time.monotonic() >= deadline:
                raise PlaywrightTimeout(f"等待超时 {timeout_ms}ms（u/{index}）")
            time.sleep(0.4)
    raise RuntimeError(f"u/0~u/{MAX_ACCOUNT_INDEX} 都没有进到 Play 管理中心")


def wait_entry(page, scanner=None) -> None:
    """等到「选开发者」或已经进了某个开发者 id。Play 管理中心是慢 SPA，不使用 networkidle。"""
    wait_js(page, ENTRY_JS, 50000, scanner)
    if looks_like_challenge(page):
        raise ChallengePage(page.url)
    if looks_logged_out(page):
        raise LoginRequired(page.url)


def list_account_names(page) -> list[str]:
    # 公司名是 material-select-item（role=option），不是 button / 链接
    loc = page.locator("[role='option'], material-select-item, button, [role='button'], a")
    names: list[str] = []
    count = min(loc.count(), 40)
    for i in range(count):
        raw = loc.nth(i).inner_text() or ""
        text = " ".join(raw.split())
        if not text or "@" in text or len(text) < 4 or len(text) > 120:
            continue
        if PICKER_RE.search(text):
            continue
        if text not in names:
            names.append(text)
    return names


def click_developer(page, account: str | None, scanner=None) -> str:
    """点公司名。已经在 /developers/数字 里就不再点。多个账号且未指定时拒绝猜测。"""
    if DEV_ID_RE.search(page.url or ""):
        log("  已在开发者主页，跳过选择账号")
        return account or ""

    wait_js(page, PICKER_JS, 20000, scanner)
    names = list_account_names(page)
    log(f"  开发者账号: {names or '（没解析到名字）'}")

    if account:
        target = page.locator("[role='option']").filter(has_text=account).first
        target.click(timeout=15000)
        chosen = account
    elif len(names) == 1:
        page.locator("[role='option']").filter(has_text=names[0]).first.click(timeout=15000)
        chosen = names[0]
    elif len(names) == 0:
        raise RuntimeError("开发者选择页上没有可点的公司名")
    else:
        raise RuntimeError("有多个开发者账号，请加 --account 指定全名: " + " | ".join(names))

    wait_url(page, DEV_ID_RE, 45000, scanner)
    return chosen


def normalize_removed_time(raw: str) -> str:
    """「Nov 19, 2026, 5:42 PM」写成「2026-11-19 17:42」；认不出的格式原样返回。"""
    text = re.sub(r"\s+", " ", (raw or "").replace("\u202f", " ")).strip()
    for fmt in ("%b %d, %Y, %I:%M %p", "%b %d, %Y, %I:%M:%S %p", "%b %d, %Y %I:%M %p"):
        try:
            return datetime.strptime(text, fmt).strftime("%Y-%m-%d %H:%M")
        except ValueError:
            pass
    m = re.search(r"(\d{4})年(\d{1,2})月(\d{1,2})日\D*?(上午|下午)?\s*(\d{1,2}):(\d{2})", text)
    if m:
        year, month, day, half, hour, minute = m.groups()
        hour = int(hour) % 12 + (12 if half == "下午" else 0) if half else int(hour)
        return f"{year}-{int(month):02d}-{int(day):02d} {hour:02d}:{minute}"
    return text


def extract_removed_time(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    for i, line in enumerate(lines):
        if line.lower() in REMOVED_LABELS or line in REMOVED_LABELS:
            for nxt in lines[i + 1:i + 4]:
                if DATE_RE.search(nxt) and not BAN_RE.search(nxt):
                    return nxt
    # 标签和日期写在同一行时
    for line in lines:
        if line.lower().startswith("removed") or line.startswith("移除"):
            m = DATE_RE.search(line)
            if m:
                return m.group(1)
    return ""


def find_console_page(context, kind: str):
    """在已经打开的标签里找符合的 Play 页面。找不到返回 None，调用方再决定要不要新开。"""
    pages = []
    for page in context.pages:
        url = page.url or ""
        # 登录页的 continue 参数里也带管理中心地址，只认真正在 play.google.com 上的页面
        if not url.startswith("https://play.google.com/console/") or "/developers" not in url:
            continue
        pages.append(page)
    if kind == "home":
        for page in pages:
            if re.search(r"/developers/\d+/home(?:$|[?#])", page.url or ""):
                return page
    elif kind == "policy":
        for page in pages:
            if "policy-center" in (page.url or ""):
                return page
    elif kind == "developer":
        for page in pages:
            if DEV_ID_RE.search(page.url or ""):
                return page
    elif kind == "picker":
        for page in pages:
            bare = (page.url or "").split("?")[0].rstrip("/")
            if bare.endswith("/developers"):
                return page
    return None


def read_developer_name(page) -> str:
    try:
        name = page.evaluate(
            """() => {
              const t = document.body ? document.body.innerText : '';
              const m = t.match(/了解的最新动态\\s*\\n\\s*([^\\n]+)/)
                || t.match(/Here's the latest for\\s*\\n\\s*([^\\n]+)/)
                || t.match(/最新動態\\s*\\n\\s*([^\\n]+)/);
              return m ? m[1].trim() : '';
            }"""
        )
    except Exception:
        return ""
    return name or ""


def read_policy(page, developer_id: str, prefix: str, scanner=None) -> dict:
    dev_id = developer_id
    already = "policy-center" in (page.url or "") and dev_id in (page.url or "")
    if already:
        log(f"  已有政策页，不新开: {page.url}")
    else:
        url = f"{prefix}/{dev_id}/policy-center"
        log(f"  没有政策页，打开: {url}")
        goto_ready(page, url, POLICY_JS, 60000, scanner)
    # 标题文案会随语言变化，只等政策页本身有正文
    wait_js(page, POLICY_JS, 40000, scanner)
    if looks_logged_out(page):
        raise LoginRequired(page.url)
    text = page.inner_text("body")
    banned = bool(BAN_RE.search(text))
    removed_at = extract_removed_time(text) if banned else ""
    return {
        "developer_id": dev_id,
        "banned": banned,
        "removed_at": removed_at,
        "policy_url": page.url,
    }


VIEW_EMAIL_JS = """() => {
  const re = /view email|查看电子邮件|查看邮件|查看電子郵件|查看郵件/i;
  const a = [...document.querySelectorAll('a[href]')].find(e => re.test(e.innerText || ''));
  return a ? a.getAttribute('href') : '';
}"""
EMAIL_JS = """() => /发现了问题|發現了問題|發現問題|Issue found|状态|狀態|Status/i.test(
  document.body ? document.body.innerText : '')"""
BAN_ISSUE_RE = re.compile(r"(?:发现了问题|發現了問題|發現問題|Issue found|Issue)\s*[:：]\s*([^\n]+)", re.I)
BAN_STATUS_RE = re.compile(r"(?:状态|狀態|Status)\s*[:：]\s*([^\n]+)", re.I)


def read_ban_reason(page, developer_id: str) -> tuple[str, str, bool]:
    """封号账号：开政策页取 Removed 时间，再打开「View email」那封通知，读「发现了问题」后的原因。
    返回 (原因, Removed 时间, 是否要求核实开发者资料即虚假资料)，读不到时原因为空。"""
    prefix = console_prefix(page.url)
    url = f"{prefix}/{developer_id}/policy-center"
    log(f"  封号，打开政策页: {url}")
    goto_ready(page, url, POLICY_JS, 60000)
    removed_at = extract_removed_time(page.inner_text("body"))
    href = ""
    deadline = time.monotonic() + 15
    while not href and time.monotonic() < deadline:
        href = page.evaluate(VIEW_EMAIL_JS) or ""
        if not href:
            time.sleep(0.5)
    if not href:
        log("  政策页没找到 View email")
        return "", removed_at, False
    target = href if href.startswith("http") else "https://play.google.com" + href
    log("  打开封号通知邮件")
    goto_ready(page, target, EMAIL_JS, 40000)
    text = page.inner_text("body")
    issue = BAN_ISSUE_RE.search(text)
    status = BAN_STATUS_RE.search(text)
    reason = (issue or status).group(1).strip() if (issue or status) else ""
    false_info = bool(FALSE_INFO_RE.search(text))
    log(f"  封号原因: {reason or '（邮件里没读到）'}{'（虚假资料）' if false_info else ''}")
    return reason, removed_at, false_info


def judge_track(row_text: str) -> tuple[str, str]:
    """返回 (判定, 命中的原文片段)。匹配不到就保留待人工，不猜。"""
    for pattern, verdict in TRACK_RULES:
        m = pattern.search(row_text)
        if m:
            return verdict, m.group(0)
    return "待人工判定", ""


ENTRY_JS = """() => {
  const u = location.href || '';
  if (/accounts\\.google\\.com|ServiceLogin/.test(u)) return true;
  if (/\\/developers\\/\\d+/.test(u)) return true;
  const t = document.body ? document.body.innerText : '';
  return /选择开发者账号|選擇開發人員帳戶|選擇開發者帳戶|Select a developer account|Select developer account/i.test(t);
}"""
POLICY_JS = """() => location.href.includes('policy-center')
    && (document.body && document.body.innerText || '').length > 80"""
HOME_JS = """() => {
  const t = document.body ? document.body.innerText : '';
  if (/[a-zA-Z][a-zA-Z0-9_]*(?:\\.[a-zA-Z0-9_]+){2,}/.test(t)) return true;
  if (/Create app|创建应用|建立應用程式|No apps|没有应用|沒有應用程式/i.test(t)) return true;
  return /account removed|all apps removed|账号已移除|帳戶已移除|账号已被移除|帐户已被移除|所有应用均已|所有應用程式均已/i.test(t);
}"""
PICKER_JS = """() => {
  const t = document.body ? document.body.innerText : '';
  return /选择开发者账号|選擇開發人員帳戶|選擇開發者帳戶|Select a developer account|Select developer account/i.test(t);
}"""
MAIL_SCROLL_JS = """() => {
  const candidates = [
    document.querySelector('div.Tm.aeJ'),
    document.querySelector('div.aeJ'),
    document.querySelector('div.aeF'),
    document.querySelector('div[role="main"]'),
  ];
  const row = document.querySelector('tr.zA');
  let el = row ? row.parentElement : null;
  while (el && el !== document.body) {
    candidates.push(el);
    el = el.parentElement;
  }
  for (const node of candidates) {
    if (!node || node.scrollHeight <= node.clientHeight + 40) continue;
    const before = node.scrollTop;
    const step = Math.max((node.clientHeight || 600) - 20, 200);
    node.scrollTop = Math.min(node.scrollHeight, before + step);
    if (node.scrollTop > before + 8) return true;
  }
  return false;
}"""

_MONTH_NUM = {
    "jan": 1, "january": 1, "feb": 2, "february": 2, "mar": 3, "march": 3,
    "apr": 4, "april": 4, "may": 5, "jun": 6, "june": 6, "jul": 7, "july": 7,
    "aug": 8, "august": 8, "sep": 9, "sept": 9, "september": 9,
    "oct": 10, "october": 10, "nov": 11, "november": 11, "dec": 12, "december": 12,
}
_MONTH_RE = (
    "January|February|March|April|May|June|July|August|September|Sept|"
    "October|November|December|Jan|Feb|Mar|Apr|Jun|Jul|Aug|Sep|Oct|Nov|Dec"
)
_OCR_SWIFT = r'''
import Foundation
import Vision
import AppKit

let path = CommandLine.arguments[1]
let url = URL(fileURLWithPath: path)
guard let img = NSImage(contentsOf: url),
      let tiff = img.tiffRepresentation,
      let bitmap = NSBitmapImageRep(data: tiff),
      let cg = bitmap.cgImage else {
    fputs("unreadable image\n", stderr)
    exit(1)
}
let req = VNRecognizeTextRequest()
req.recognitionLevel = .accurate
req.usesLanguageCorrection = false
req.recognitionLanguages = ["zh-Hans", "zh-Hant", "en-US"]
let handler = VNImageRequestHandler(cgImage: cg, options: [:])
do {
    try handler.perform([req])
} catch {
    req.recognitionLanguages = ["en-US"]
    try handler.perform([req])
}
let lines = (req.results ?? []).compactMap { obs -> String? in
    obs.topCandidates(1).first?.string
}
print(lines.joined(separator: "\n"))
'''
_PKG_SKIP = re.compile(
    r"google|gmail|gstatic|youtube|schema\.org|googleapis|googleusercontent",
    re.I,
)


def page_ready(page, expression: str) -> bool:
    try:
        return bool(page.evaluate(expression))
    except Exception:
        return False


def wait_js(page, expression: str, timeout_ms: int, scanner=None) -> None:
    """管理中心等待时，用空档去截下一屏邮箱。截图耗时不占等待预算。"""
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        if page_ready(page, expression):
            return
        if looks_logged_out(page):
            raise LoginRequired(page.url)
        if time.monotonic() >= deadline:
            raise PlaywrightTimeout(f"等待超时 {timeout_ms}ms")
        took_shot = False
        if scanner is not None and not scanner.done:
            started = time.monotonic()
            took_shot = scanner.tick()
            deadline += time.monotonic() - started
        if not took_shot:
            time.sleep(min(0.4, max(0.05, deadline - time.monotonic())))


def wait_url(page, pattern: re.Pattern[str], timeout_ms: int, scanner=None) -> None:
    deadline = time.monotonic() + timeout_ms / 1000
    while True:
        if pattern.search(page.url or ""):
            return
        if looks_logged_out(page):
            raise LoginRequired(page.url)
        if time.monotonic() >= deadline:
            raise PlaywrightTimeout(f"等待地址超时 {timeout_ms}ms")
        took_shot = False
        if scanner is not None and not scanner.done:
            started = time.monotonic()
            took_shot = scanner.tick()
            deadline += time.monotonic() - started
        if not took_shot:
            time.sleep(min(0.4, max(0.05, deadline - time.monotonic())))


def goto_ready(page, url: str, expression: str, timeout_ms: int, scanner=None) -> None:
    page.goto(url, wait_until="commit", timeout=timeout_ms)
    wait_js(page, expression, timeout_ms, scanner)


# 浏览器若把 Play Console 机翻成中文，会把包名（如 click.x.y → 点击.x.y）和轨道
# （Production → 生产）译坏，导致读不到应用。注入 notranslate 后重载，读英文原文。
NOTRANSLATE_INIT = """(() => {
  const mark = () => {
    const root = document.documentElement;
    if (root) root.setAttribute('translate', 'no');
    const head = document.head || document.documentElement;
    if (head && !head.querySelector('meta[name=\\"google\\"][content=\\"notranslate\\"]')) {
      const m = document.createElement('meta');
      m.name = 'google';
      m.content = 'notranslate';
      head.appendChild(m);
    }
  };
  mark();
  document.addEventListener('DOMContentLoaded', mark, { once: true });
})()"""


def is_translated(page) -> bool:
    try:
        return bool(page.evaluate(
            "() => /translated/.test(document.documentElement.className || '')"
        ))
    except Exception:
        return False


def untranslate(page, ready_expr: str, timeout_ms: int, scanner=None) -> None:
    """发现页面被浏览器自动翻译时，禁用翻译并重载，确保后续按英文原文解析。"""
    if not is_translated(page):
        return
    log("  页面被浏览器自动翻译，禁用翻译并重新加载以读取原文")
    try:
        page.add_init_script(NOTRANSLATE_INIT)
    except Exception as e:
        log(f"  注入 notranslate 失败: {e}")
    try:
        page.reload(wait_until="commit", timeout=timeout_ms)
        wait_js(page, ready_expr, timeout_ms, scanner)
    except Exception as e:
        log(f"  重载读原文失败，按当前页面继续: {e}")
    if is_translated(page):
        log("  警告：重载后页面仍被翻译，读数可能仍受影响")


def save_viewport(page, window_name: str, reason: str) -> Path:
    """只留当前视口。异常图文件名带窗口名和原因。"""
    path = shot_path(window_name, reason)
    page.screenshot(path=str(path), full_page=False)
    log(f"  截图: {path.name}")
    return path


def _ocr_bin() -> Path:
    digest = hashlib.sha256(_OCR_SWIFT.encode("utf-8")).hexdigest()[:12]
    binary = Path(tempfile.gettempdir()) / f"chabao-local-ocr-{digest}"
    if binary.exists():
        return binary
    src = Path(tempfile.gettempdir()) / f"chabao-local-ocr-{digest}.swift"
    src.write_text(_OCR_SWIFT, encoding="utf-8")
    subprocess.run(
        ["swiftc", "-O", "-o", str(binary), str(src)],
        check=True,
        capture_output=True,
        text=True,
        timeout=180,
    )
    return binary


def ocr_image(path: Path) -> str:
    """用 macOS Vision 在本机识别，图片不离开这台机器。"""
    proc = subprocess.run(
        [str(_ocr_bin()), str(path)],
        check=False,
        capture_output=True,
        text=True,
        timeout=40,
    )
    if proc.returncode != 0:
        err = (proc.stderr or "").strip().splitlines()
        raise RuntimeError(err[-1][:120] if err else "ocr failed")
    return proc.stdout or ""


def _safe_date(year: int, month: int, day: int) -> date | None:
    try:
        return date(year, month, day)
    except ValueError:
        return None


def extract_screen_date(text: str) -> tuple[date | None, str]:
    """返回 (可比较的日期, 画面上的日期原文)。读不出就 (None, '')。"""
    rating_match = re.search(
        rf"Rating\s+Date:\s*((?:[A-Za-z]+,\s*)?({_MONTH_RE})\s+(\d{{1,2}}),\s*(\d{{4}}))",
        text,
        re.I,
    )
    if rating_match:
        when = _safe_date(
            int(rating_match.group(4)),
            _MONTH_NUM[rating_match.group(2).lower()],
            int(rating_match.group(3)),
        )
        return when, rating_match.group(1)
    year_match = re.search(
        rf"\b({_MONTH_RE})\s+(\d{{1,2}}),\s*(\d{{4}})\b",
        text,
        re.I,
    )
    if year_match:
        when = _safe_date(
            int(year_match.group(3)),
            _MONTH_NUM[year_match.group(1).lower()],
            int(year_match.group(2)),
        )
        return when, year_match.group(0)
    num_match = re.search(r"(\d{4})\s*[-/年]\s*(\d{1,2})\s*[-/月]\s*(\d{1,2})", text)
    if num_match:
        when = _safe_date(int(num_match.group(1)), int(num_match.group(2)), int(num_match.group(3)))
        return when, num_match.group(0)
    short_match = re.search(rf"\b({_MONTH_RE})\s+(\d{{1,2}})\b", text, re.I)
    if short_match:
        month = _MONTH_NUM[short_match.group(1).lower()]
        day = int(short_match.group(2))
        year = datetime.now(CN_TZ).year
        when = _safe_date(year, month, day)
        today = datetime.now(CN_TZ).date()
        if when and when > today + timedelta(days=2):
            when = _safe_date(year - 1, month, day)
        return when, short_match.group(0)
    cn_match = re.search(r"(\d{1,2})\s*月\s*(\d{1,2})\s*日?", text)
    if cn_match:
        month = int(cn_match.group(1))
        day = int(cn_match.group(2))
        year = datetime.now(CN_TZ).year
        when = _safe_date(year, month, day)
        today = datetime.now(CN_TZ).date()
        if when and when > today + timedelta(days=2):
            when = _safe_date(year - 1, month, day)
        return when, cn_match.group(0)
    return None, ""


def extract_reason(text: str) -> str:
    """只取画面上的具体政策句。标题里的「不符合 Google Play 政策」不算原因。"""
    quoted = re.compile(
        r"违反了?\s*[「“”\"『](?![一壹])[^」“”\"』]{1,30}[」“”\"』]\s*政策"
    )
    matched = quoted.search(text)
    if matched:
        raw = " ".join(matched.group(0).split())
        if "不符合GooglePlay政策" not in raw.replace(" ", ""):
            return raw[:80]
    patterns = (
        re.compile(r"发现了问题\s*[:：]\s*(?!违反了一项)\S[^。\n]{1,40}"),
        re.compile(r"發現了問題\s*[:：]\s*\S[^。\n]{1,40}"),
        re.compile(r"违反了?\s*(?!一项|一項)[^。\n]{2,24}政策"),
    )
    for pattern in patterns:
        matched = pattern.search(text)
        if not matched:
            continue
        raw = " ".join(matched.group(0).split())
        compact = raw.replace(" ", "")
        if "不符合GooglePlay政策" in compact or "一项或多项" in compact:
            continue
        return raw[:80]
    return ""


def _clean_app_name(raw: str) -> str:
    name = " ".join(raw.split()).strip(" \t\"'“”「」『』()（）:|-")
    name = re.split(r"\s+(?:不符合|Live\b|Product\b|Company\b|Rating\b)", name)[0]
    name = name.strip(" \t:-|")
    if len(name) < 2 or len(name) > 40:
        return ""
    if name.lower() in {"the", "your", "app"}:
        return ""
    if any(mark in name for mark in ("|", "×", "Play Console", "Inbox", "http")):
        return ""
    if re.search(r"违反|政策|开发者|审核|应用", name):
        return ""
    return name


def extract_app_name(text: str) -> str:
    patterns = (
        re.compile(r"您的应用\s*[“\"「『]([^”\"」』]{1,40})"),
        re.compile(r"您的應用\s*[“\"「『]([^”\"」』]{1,40})"),
        re.compile(r"IARC\s+Live\s+Rating\s+Notice:\s*([A-Za-z][A-Za-z0-9]{1,30})", re.I),
        re.compile(r"Product\s+Title:\s*([A-Za-z][A-Za-z0-9]{1,30})", re.I),
        re.compile(r"您的应用\s+([A-Za-z0-9][\w .'-]{0,40}?)(?:\s+不符合|\s*\(|$)"),
    )
    found = []
    for pattern in patterns:
        for matched in pattern.finditer(text):
            name = _clean_app_name(matched.group(1))
            if name:
                found.append(name)
    if not found:
        return ""
    return max(found, key=len)


def extract_package(text: str) -> str:
    for matched in PKG_RE.finditer(text):
        package = matched.group(0)
        parts = package.split(".")
        if any(len(part) < 2 or not re.search(r"[A-Za-z]", part) for part in parts):
            continue
        if _PKG_SKIP.search(package):
            continue
        tail = text[matched.end():matched.end() + 3]
        if tail.startswith("...") or tail.startswith("…"):
            continue
        return package
    return ""


def _slices(text: str, pattern: re.Pattern[str]) -> list[str]:
    found = []
    for matched in pattern.finditer(text):
        start = max(0, matched.start() - 180)
        end = min(len(text), matched.end() + 420)
        found.append(text[start:end])
    return found


def _make_hit(kind: str, window: str) -> dict:
    when, when_text = extract_screen_date(window)
    return {
        "kind": kind,
        "name": extract_app_name(window),
        "package": extract_package(window),
        "reason": "" if kind == "iarc" else extract_reason(window),
        "when": when,
        "when_text": when_text,
    }


_CHROME_LINE = re.compile(
    r"^(?:gmail|inbox|starred|snoozed|sent|drafts|purchases|important|scheduled|"
    r"all mail|spam|trash|search mail|primary|promotions|social|updates|compose|"
    r"labels|upgrade|manage labels|manage subscriptions|create new label|no thanks)$",
    re.I,
)
_DATE_LINE = re.compile(
    r"^(?:\d{1,2}:\d{2}\s*(?:AM|PM)?|"
    r"(?:Jan|Feb|Mar|Apr|May|Jun|Jul|Aug|Sep|Sept|Oct|Nov|Dec)[a-z]*\s*\d{1,2}(?:,\s*\d{4})?|"
    r"\d{1,2}\s*月\s*\d{1,2}\s*日?)$",
    re.I,
)


def _mail_lines(text: str) -> list[str]:
    lines = []
    for raw in text.splitlines():
        line = " ".join(raw.split())
        line = re.sub(r"^[众口☑☐•|\s]+", "", line).strip(" |")
        if len(line) < 3 or _CHROME_LINE.match(line):
            continue
        if re.fullmatch(r"[\d\W_]+", line):
            continue
        lines.append(line)
    return lines


def _line_kind(line: str) -> str:
    if _DATE_LINE.match(line):
        return "date"
    if len(line) >= 40 or re.search(
        r"建议采取行动|不符合\s*Google\s*Play\s*政策|IARC\s+Live\s+Rating\s+Notice|已下架",
        line,
        re.I,
    ):
        return "subject"
    if len(line) <= 42:
        return "sender"
    return "subject"


def _date_run(lines: list[str]) -> tuple[int, int]:
    """收件箱右侧日期列：最后一段连续的短日期。"""
    kinds = [_line_kind(line) for line in lines]
    best = (-1, -1)
    index = 0
    while index < len(kinds):
        if kinds[index] != "date":
            index += 1
            continue
        end = index
        while end < len(kinds) and kinds[end] == "date":
            end += 1
        if end - index >= 3 and end - index >= best[1] - best[0]:
            best = (index, end)
        index = end
    return best


def _paired_rows(lines: list[str]) -> list[str]:
    """日期列和它前面同样行数的标题按顺序对齐，避免把下一封的日期算进来。"""
    start, end = _date_run(lines)
    count = end - start
    if count < 3 or start < count:
        return []
    subjects = lines[start - count:start]
    dates = lines[start:end]
    return [f"{subject} {when}" for subject, when in zip(subjects, dates)]


def _hits_in_window(window: str, screen_has_play_support: bool) -> list[dict]:
    hits = []
    if re.search(r"建议采取行动|不符合\s*Google\s*Play\s*政策", window):
        own_sender = re.search(r"google\s*play\s*support", window, re.I)
        if own_sender or screen_has_play_support:
            hits.append(_make_hit("rejected", window))
    if re.search(r"IARC\s+Live\s+Rating\s+Notice", window, re.I):
        hits.append(_make_hit("iarc", window))
    if re.search(r"应用状态\s*[:：]\s*已下架|已被下架|(?<![未不])已下架", window) and not re.search(
        r"建议采取行动|不符合\s*Google\s*Play\s*政策", window
    ):
        if re.search(r"您的应用|应用状态|Google\s*Play|发现了问题", window, re.I):
            hits.append(_make_hit("removed", window))
    return hits


def parse_mail_screen(text: str) -> list[dict]:
    """从一屏 OCR 文字里只收被拒、IARC、已下架。不猜画面上没有的原因。"""
    lines = _mail_lines(text or "")
    if not lines:
        return []
    screen = "\n".join(lines)
    screen_has_play_support = bool(re.search(r"google\s*play\s*support", screen, re.I))
    rows = _paired_rows(lines)
    keyword_re = re.compile(
        r"建议采取行动|不符合\s*Google\s*Play\s*政策|"
        r"IARC\s+Live\s+Rating\s+Notice|应用状态\s*[:：]\s*已下架|已被下架",
        re.I,
    )
    windows = list(rows)
    for index, line in enumerate(lines):
        if not keyword_re.search(line) or any(line in row for row in windows):
            continue
        if len(line) >= 40:
            if index + 1 < len(lines) and _line_kind(lines[index + 1]) == "date":
                line = f"{line} {lines[index + 1]}"
            windows.append(line)
            continue
        start = max(0, index - 4)
        end = min(len(lines), index + 8)
        windows.append(" ".join(lines[start:end]))
    if not windows:
        windows = [screen]
    hits = []
    seen = set()
    for window in windows:
        for hit in _hits_in_window(window, screen_has_play_support):
            if not hit["name"] and not hit["package"]:
                continue
            key = (hit["kind"], _norm_name(hit["name"]), hit["package"].lower(), hit["reason"])
            if key in seen:
                continue
            seen.add(key)
            hits.append(hit)
    return hits


def _norm_name(value: str) -> str:
    return re.sub(r"\s+", "", value or "").casefold()


def _hit_note(hit: dict, *, allow_resubmit: bool) -> str:
    if hit["kind"] == "rejected":
        return hit["reason"] or "当前画面未看到被拒原因"
    if hit["kind"] == "iarc":
        if hit["when_text"]:
            return f"评级日期 {hit['when_text']}"
        return "评级日期未出现在当前画面"
    if hit["reason"] and allow_resubmit:
        return f"可重新提审；{hit['reason']}"
    if allow_resubmit:
        return "可重新提审"
    return hit["reason"] or "画面未写原因"


def _hit_label(hit: dict) -> str:
    return {"rejected": "被拒", "iarc": "通过审核", "removed": "已下架"}[hit["kind"]]


def _result_status(hit: dict) -> str:
    return {"rejected": "被拒", "iarc": "已过审", "removed": "已下架"}[hit["kind"]]


def _pick_hit(hits: list[dict]) -> tuple[dict | None, bool]:
    """多种状态同时出现时，日期较新的一条胜出。日期读不出或打平，就保持原结论。"""
    kinds = {hit["kind"] for hit in hits}
    if len(kinds) == 1:
        ranked = sorted(
            hits,
            key=lambda hit: (
                bool(hit["reason"]),
                hit["when"] is not None,
                hit["when"] or date.min,
            ),
        )
        return ranked[-1], False
    if any(hit["when"] is None for hit in hits):
        return None, True
    newest = max(hit["when"] for hit in hits)
    top = [hit for hit in hits if hit["when"] == newest]
    if len({hit["kind"] for hit in top}) > 1:
        return None, True
    return top[0], False


def _describe_hits(hits: list[dict], *, allow_resubmit: bool) -> str:
    parts = []
    for hit in hits:
        parts.append(f"{_hit_label(hit)}，{_hit_note(hit, allow_resubmit=allow_resubmit)}")
    return "；".join(parts)


def _apply_hit(app: dict, hit: dict) -> None:
    if hit["kind"] == "rejected":
        app["verdict"] = "被拒"
    elif hit["kind"] == "iarc":
        app["verdict"] = "已过审"
    else:
        app["verdict"] = "已下架"
    app["note"] = _hit_note(hit, allow_resubmit=True)
    if hit["name"] and not app.get("name"):
        app["name"] = hit["name"]
    if hit["package"] and not app.get("package"):
        app["package"] = hit["package"]


def _match_app(apps: list[dict], hit: dict):
    if hit["package"]:
        found = [
            app for app in apps
            if (app.get("package") or "").lower() == hit["package"].lower()
        ]
        if len(found) == 1:
            return found[0]
    if hit["name"]:
        found = [app for app in apps if _norm_name(app.get("name") or "") == _norm_name(hit["name"])]
        if len(found) == 1:
            return found[0]
        if len(found) > 1:
            return "ambiguous"
    return None


def merge_mail(apps: list[dict], hits: list[dict], banned: bool) -> tuple[list[dict], str, list[tuple]]:
    """按包名对齐，对不上再用应用名。封号时不改应用状态。返回 (应用, 账号备注, 日志行)。"""
    groups: dict = {}
    ambiguous: list[dict] = []
    for hit in hits:
        if not hit["name"] and not hit["package"]:
            ambiguous.append(hit)
            continue
        target = _match_app(apps, hit)
        if target == "ambiguous":
            ambiguous.append(hit)
            continue
        if target is None:
            key = ("new", (hit["package"] or "").lower() or _norm_name(hit["name"]))
        else:
            key = ("old", id(target))
        bucket = groups.setdefault(key, {"app": None if target is None else target, "hits": []})
        bucket["hits"].append(hit)

    extra_notes = []
    logs = []

    def remember(name: str, status: str, hit: dict) -> None:
        logs.append((name or "未命名", status, bool(hit.get("reason"))))

    for bucket in groups.values():
        chosen, conflict = _pick_hit(bucket["hits"])
        app = bucket["app"]
        if banned:
            who = ""
            if app is not None:
                who = app.get("name") or app.get("package") or ""
            elif bucket["hits"]:
                sample = bucket["hits"][0]
                who = sample["name"] or sample["package"]
            text = _describe_hits(bucket["hits"], allow_resubmit=False)
            extra_notes.append(f"{who}：{text}" if who else text)
            for hit in bucket["hits"]:
                remember(hit["name"] or who, _result_status(hit), hit)
            continue
        if conflict or chosen is None:
            text = _describe_hits(bucket["hits"], allow_resubmit=True)
            if app is None:
                sample = bucket["hits"][0]
                apps.append({
                    "name": sample["name"],
                    "package": sample["package"],
                    "track_raw": "",
                    "verdict": "邮件可见",
                    "note": f"管理中心当前页未见；{text}",
                })
                remember(sample["name"] or sample["package"], "邮件可见", sample)
            else:
                app["note"] = text
                for hit in bucket["hits"]:
                    remember(app.get("name") or hit["name"], _result_status(hit), hit)
            continue
        if app is None:
            apps.append({
                "name": chosen["name"],
                "package": chosen["package"],
                "track_raw": "",
                "verdict": "邮件可见",
                "note": "管理中心当前页未见；" + _hit_note(chosen, allow_resubmit=True),
            })
            remember(chosen["name"] or chosen["package"], "邮件可见", chosen)
            continue
        _apply_hit(app, chosen)
        remember(app.get("name") or chosen["name"], app["verdict"], chosen)

    for hit in ambiguous:
        prefix = hit["name"] or hit["package"] or "未命名"
        extra_notes.append(f"{prefix}：{_describe_hits([hit], allow_resubmit=not banned)}")
        remember(prefix, _result_status(hit), hit)
    return apps, "；".join(part for part in extra_notes if part), logs


class InboxScanner:
    """同一个指纹窗口里的收件箱标签。一次只截当前视口，不点进邮件。"""

    def __init__(self, context, window_name: str):
        self.context = context
        self.window_name = window_name
        self.page = None
        self.shots = 0
        self.done = False
        self.notice = ""
        self.hits: list[dict] = []
        self._prepared = False
        self._root = Path(tempfile.mkdtemp(prefix="chabao-mail-"))

    def close(self) -> None:
        shutil.rmtree(self._root, ignore_errors=True)

    def tick(self) -> bool:
        if self.done or self.shots >= MAIL_SHOTS:
            self.done = True
            return False
        try:
            self._prepare()
        except Exception:
            self.notice = self.notice or "邮箱未识别"
            self.done = True
            log(f"  邮箱 {self.window_name} - 未识别 未读到原因")
            return False
        if self.page is None or self._blocked():
            return False
        if not self._list_ready():
            return False
        return self._shoot()

    def finish(self) -> None:
        idle = 0
        while not self.done and self.shots < MAIL_SHOTS and idle < 30:
            if self.tick():
                idle = 0
            else:
                idle += 1
                if not self.done:
                    time.sleep(0.4)
        self.close()

    def _prepare(self) -> None:
        if self._prepared:
            return
        self._prepared = True
        self.page = find_gmail_page(self.context)
        if self.page is None:
            self.page = self.context.new_page()
            self.page.goto(INBOX_URL, wait_until="commit", timeout=45000)
            return
        url = self.page.url or ""
        if "mail.google.com" in url and not re.search(r"#inbox/?($|[?])", url):
            match = re.search(r"(https://mail\.google\.com/mail/u/\d+/)", url)
            target = (match.group(1) if match else "https://mail.google.com/mail/u/0/") + "#inbox"
            self.page.goto(target, wait_until="commit", timeout=45000)

    def _blocked(self) -> bool:
        try:
            challenge = looks_like_challenge(self.page)
            logged_out = looks_logged_out(self.page)
        except Exception:
            return False
        if not challenge and not logged_out:
            return False
        reason = "人机验证" if challenge else "邮箱未登录"
        try:
            save_viewport(self.page, self.window_name, reason)
        except Exception:
            pass
        self.notice = reason
        self.done = True
        log(f"  邮箱 {self.window_name} - {reason} 未读到原因")
        return True

    def _list_ready(self) -> bool:
        try:
            return bool(self.page.evaluate("() => !!document.querySelector('tr.zA')"))
        except Exception:
            return False

    def _remember(self, hit: dict) -> None:
        key = (hit["kind"], _norm_name(hit["name"]), hit["package"].lower())
        for old in self.hits:
            if (old["kind"], _norm_name(old["name"]), old["package"].lower()) != key:
                continue
            if hit["reason"] and not old["reason"]:
                old["reason"] = hit["reason"]
            if hit["when"] and not old["when"]:
                old["when"] = hit["when"]
                old["when_text"] = hit["when_text"]
            if hit["name"] and not old["name"]:
                old["name"] = hit["name"]
            if hit["package"] and not old["package"]:
                old["package"] = hit["package"]
            return
        self.hits.append(hit)

    def _shoot(self) -> bool:
        path = self._root / f"{self.shots}.png"
        self.page.screenshot(path=str(path), full_page=False)
        try:
            text = ocr_image(path)
        except Exception:
            self._keep_unreadable(path)
            return True
        if not text.strip():
            self._keep_unreadable(path)
            return True
        for hit in parse_mail_screen(text):
            self._remember(hit)
        path.unlink(missing_ok=True)
        self.shots += 1
        moved = False
        try:
            moved = bool(self.page.evaluate(MAIL_SCROLL_JS))
        except Exception:
            moved = False
        if self.shots >= MAIL_SHOTS or not moved:
            self.done = True
        else:
            time.sleep(0.45)
        return True

    def _keep_unreadable(self, path: Path) -> None:
        dest = shot_path(self.window_name, "邮箱未识别")
        shutil.move(str(path), dest)
        log(f"  截图: {dest.name}")
        self.notice = self.notice or "邮箱未识别"
        self.done = True
        self.shots += 1
        log(f"  邮箱 {self.window_name} - 未识别 未读到原因")


def find_gmail_page(context):
    for page in context.pages:
        url = page.url or ""
        if "mail.google.com" in url:
            return page
    return None


def open_home(page, developer_id: str, scanner=None) -> None:
    prefix = console_prefix(page.url)
    home = f"{prefix}/{developer_id}/home"
    if re.search(rf"/developers/{developer_id}/home(?:$|[?#])", page.url or ""):
        log(f"  已有首页，不重新打开: {page.url}")
    else:
        log(f"  没有首页，打开: {home}")
        goto_ready(page, home, HOME_JS, 60000, scanner)
    # 列表、空状态、创建按钮、封号提示，任一出现即可
    wait_js(page, HOME_JS, 40000, scanner)
    untranslate(page, HOME_JS, 60000, scanner)


def read_apps(page, developer_id: str, scanner=None) -> list[dict]:
    open_home(page, developer_id, scanner)
    # 取同时含包名和状态、且最短的一块。这样能读到「正在审核中的更改」，
    # 又不会把上面的「正式版 / 政策任务」汇总卡片收进来。
    rows = page.evaluate(
        """() => {
          const pkgRe = /\\b[a-zA-Z][a-zA-Z0-9_]*(?:\\.[a-zA-Z0-9_]+){2,}\\b/;
          const statusRe = /正在审核|审核中的更改|Changes in review|\\bProduction\\b|正式版|\\bDraft\\b|草稿|已下架|政策问题/;
          const best = new Map();
          const nodes = document.querySelectorAll('div, li, tr, a');
          for (const el of nodes) {
            const raw = (el.innerText || '').trim();
            if (!raw || raw.length > 500 || raw.length < 20) continue;
            const m = raw.match(pkgRe);
            if (!m || !statusRe.test(raw)) continue;
            const pkg = m[0];
            const prev = best.get(pkg);
            if (!prev || raw.length < prev.length) best.set(pkg, raw);
          }
          return [...best.entries()].map(([package, text]) => ({ package, text }));
        }"""
    )
    apps = []
    for row in rows or []:
        text = row.get("text") or ""
        pkg = row.get("package") or ""
        lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
        name = ""
        for ln in lines:
            if ln == pkg:
                continue
            # 图标字体名，例如 info / draft / play_prism，不是应用名
            if re.fullmatch(r"[a-z0-9_]{2,24}", ln):
                continue
            name = ln
            break
        if not name:
            name = lines[0] if lines else ""
        verdict, hit = judge_track(text)
        apps.append({
            "name": name,
            "package": pkg,
            "track_raw": hit or text.replace("\n", " ")[:180],
            "verdict": verdict,
        })
    return apps


def account_verdict(policy: dict, apps: list[dict]) -> str:
    if policy.get("banned"):
        return "封号"
    if not apps:
        return "数据为空"
    return "正常"


def notify_feishu(summary: str) -> None:
    """增强：设置了 FEISHU_BOT_WEBHOOK 才发自定义机器人文本。没设置就跳过。"""
    url = (os.environ.get("FEISHU_BOT_WEBHOOK") or "").strip()
    if not url:
        log("  未配置 FEISHU_BOT_WEBHOOK，跳过飞书通知")
        return
    if not url.startswith("https://"):
        log("  飞书 webhook 不是 https，已跳过")
        return
    body = json.dumps(
        {"msg_type": "text", "content": {"text": summary}},
        ensure_ascii=False,
    ).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=15) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
        log(f"  飞书通知已发送: {raw[:160]}")
    except Exception as e:
        log(f"  飞书通知失败: {e}")


def _fold_note(base: str, scanner: InboxScanner, extra: str, apps: list[dict]) -> str:
    parts = [part for part in (base, scanner.notice, extra) if part]
    for app in apps:
        if not app.get("note"):
            continue
        who = app.get("name") or app.get("package") or "未命名"
        parts.append(f"{who}：{app['note']}")
    return "；".join(parts)


def inspect(context, window_name: str, account: str | None) -> dict:
    """只读管理中心首页：封号和应用状态都以首页为准，不开政策页，不扫邮箱。"""
    page = (
        find_console_page(context, "home")
        or find_console_page(context, "developer")
        or find_console_page(context, "picker")
    )
    if page is None:
        log("  窗口里没有 Play 管理中心页面，新开一个标签")
        page = context.new_page()
        open_console(page, window_name)
    else:
        log(f"  已有管理中心页面，不新开: {page.url}")
    if DEV_ID_RE.search(page.url or ""):
        developer = account or ""
        log("  已在开发者页面，跳过选择账号")
    else:
        wait_entry(page)
        developer = click_developer(page, account)
    dev_m = DEV_ID_RE.search(page.url or "")
    if not dev_m:
        raise RuntimeError(f"进了开发者页但 URL 里没有开发者 id: {page.url}")
    developer_id = dev_m.group(1)

    open_home(page, developer_id)
    try:
        home_text = page.inner_text("body")
    except Exception:
        home_text = ""
    banned = bool(BAN_RE.search(home_text))
    policy = {
        "developer_id": developer_id,
        "banned": banned,
        "removed_at": extract_removed_time(home_text) if banned else "",
        "policy_url": "",
    }
    apps: list[dict] = []
    ban_reason = ""
    false_info = False
    screenshot = ""
    if banned:
        if not developer:
            developer = read_developer_name(page)
        try:
            ban_reason, removed_at, false_info = read_ban_reason(page, developer_id)
            policy["removed_at"] = policy["removed_at"] or removed_at
        except LoginRequired:
            raise
        except Exception as e:
            log(f"  读封号原因失败: {e}")
        log(f"  封号，Removed 时间: {policy['removed_at'] or '（页面上没解析到）'}")
        if false_info:
            ban_reason = FALSE_INFO_REASON
        screenshot = evidence_shot(page, window_name, "封号")
    else:
        apps = read_apps(page, developer_id)
        log(f"  读到 {len(apps)} 个应用")
        flagged = sorted({a["verdict"] for a in apps if a.get("verdict") in EVIDENCE_LABELS})
        if flagged:
            screenshot = evidence_shot(page, window_name, "_".join(EVIDENCE_LABELS[v] for v in flagged))
            for app in apps:
                if app.get("verdict") in EVIDENCE_LABELS:
                    app["screenshot"] = screenshot
    if not developer:
        developer = read_developer_name(page)
    status = account_verdict(policy, apps)
    if status == "数据为空":
        note = "首页不是封号，也没有包名"
        shot(page, window_name, "数据为空")
    elif banned:
        note = f"账号封号：{ban_reason}" if ban_reason else "账号封号：通知邮件里没读到原因"
    else:
        note = ""
    return {
        "window": window_name,
        "developer": developer,
        "developer_id": developer_id,
        "account_status": status,
        "removed_at": normalize_removed_time(policy["removed_at"]),
        "ban_reason": ban_reason,
        "screenshot": screenshot,
        "apps": apps,
        "policy_url": "",
        "url": page.url,
        "checked_at": now_text(),
        "note": note,
    }


def run_once(window_name: str, account: str | None, keep: bool, close_existing: bool,
             profiles: dict | None = None) -> dict:
    setup_log()
    set_logger(log)
    running = get_running_windows()
    already = window_name in running
    if profiles is None:
        try:
            profiles = get_profile_list()
        except Exception as e:
            log(f"全量窗口列表失败（{e}），改为按名称查询")
            profiles = {}

    port, pid = ensure_window_port(window_name, profiles=profiles, running=running)
    opened_by_us = not already
    # 查出状态后关闭指纹。未登录、人机验证在上面单独留下。--keep 才不关。
    should_close = not keep
    log(f"CDP http://127.0.0.1:{port}")
    record: dict | None = None
    leave_for_human = False
    with sync_playwright() as p:
        browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
        page = None
        try:
            context = browser.contexts[0] if browser.contexts else browser.new_context()
            page = find_console_page(context, "home") or find_console_page(context, "developer")
            record = inspect(context, window_name, account)
        except (LoginRequired, ChallengePage) as e:
            # 这两种不是页面慢，重试也过不了。窗口留下，方便人工登录或过验证。
            leave_for_human = True
            log(f"  停止: {e}")
            if page is not None:
                shot(page, window_name, type(e).__name__)
            record = {
                "window": window_name,
                "developer": account or "",
                "account_status": "未登录" if isinstance(e, LoginRequired) else "人机验证",
                "removed_at": "",
                "apps": [],
                "url": page.url if page is not None else "",
                "checked_at": now_text(),
                "note": str(e),
            }
        except Exception:
            if page is not None:
                shot(page, window_name, "异常")
            raise
        finally:
            try:
                browser.close()  # 只断开 CDP，浏览器进程靠 close_window 关
            except Exception:
                pass
            if leave_for_human:
                log("  需要人工登录或过验证，保留窗口")
            elif should_close:
                close_window(pid)
            elif keep:
                log("  --keep：保留窗口")
            else:
                log("  窗口在本次之前已经开着，不关闭。要关请再加 --close-existing")

    assert record is not None
    lines = [f"[查包] {window_name} {record['account_status']}"]
    if record.get("removed_at"):
        lines.append(f"Removed: {record['removed_at']}")
    for app in record.get("apps") or []:
        lines.append(f"{app.get('name')} {app.get('package')} {app.get('verdict')} {app.get('track_raw')}")
    if record.get("note"):
        lines.append(record["note"])
    notify_feishu("\n".join(lines))
    print(json.dumps(record, ensure_ascii=False, indent=2))
    return record


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="按比特窗口名查 Play 管理中心过审/封号")
    parser.add_argument("--window", required=True, help="比特里的窗口名，例如 GG-T208")
    parser.add_argument("--account", help="开发者公司全名。该谷歌号下只有一个开发者时可省略")
    parser.add_argument("--keep", action="store_true", help="查完不关窗口")
    parser.add_argument(
        "--close-existing",
        action="store_true",
        help="窗口本来就开着时，查完也关闭",
    )
    parser.add_argument("--retries", type=int, default=1, help="页面打不开时的额外重试次数。未登录、人机验证不重试")
    args = parser.parse_args(argv)

    last_err: Exception | None = None
    attempts = max(1, args.retries + 1)
    for i in range(1, attempts + 1):
        try:
            run_once(
                args.window,
                args.account,
                keep=args.keep,
                close_existing=args.close_existing,
            )
            return 0
        except (LoginRequired, ChallengePage):
            return 0
        except Exception as e:
            last_err = e
            log(f"第 {i}/{attempts} 次失败: {e}")
            if i < attempts:
                time.sleep(2 * i)
    log(f"放弃: {last_err}")
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
