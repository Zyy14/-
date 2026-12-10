#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
Google Search Console：按账号表批量下载官网 HTML 验证文件。

流程（SOP）：
  打开比特窗口 → Search Console → Add a website
  → URL prefix 填官网 → CONTINUE → 下载 HTML → 改名为 窗口名.html

默认只处理「状态」为空的行；串行开窗→做完→关窗。
下载必须等文件落盘且内容非空后，才关闭比特窗口。
验证文件保存到当天日期目录（如 2026.9.7/窗口名.html），并追加清单「日期官网链接.txt」。
失败截图保存到 异常截图/。
本脚本不点 VERIFY。官网已经放好验证文件后，到旁边的「验证官网」目录运行 gsc_verify_site.py。
"""

from __future__ import annotations

import argparse
import re
import time
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

from bitbrowser_window import (
    close_window,
    ensure_window_port,
    get_profile_list,
    set_logger as set_bit_logger,
)

CN_TZ = timezone(timedelta(hours=8))

BASE_DIR = Path(__file__).resolve().parent
XLSX_PATH = BASE_DIR / "官网验证账号表.xlsx"
LOGS_DIR = BASE_DIR / "logs"
LOG_FILE = LOGS_DIR / "run.log"
TMP_DOWNLOAD_DIR = BASE_DIR / ".tmp_downloads"
SCREENSHOTS_DIR = BASE_DIR / "异常截图"

GSC_ABOUT_URL = "https://search.google.com/search-console/about"
GSC_WELCOME_URL = "https://search.google.com/search-console/welcome?utm_source=about-page"

SKIP_STATUSES = {"成功", "已有", "已验证", "success", "done"}
GOOGLE_HTML_RE = re.compile(r"(google[0-9a-f]+\.html)", re.I)

_log_fp = None


def now() -> str:
    return datetime.now(CN_TZ).strftime("%Y-%m-%d %H:%M:%S")


def day_folder_name(dt: datetime | None = None) -> str:
    """当天目录名：2026.9.7（月日不补零，与现有 2026.9.3 一致）。"""
    d = dt or datetime.now(CN_TZ)
    return f"{d.year}.{d.month}.{d.day}"


_DAY_DIR_OVERRIDE: str | None = None


def ensure_day_dir() -> Path:
    p = BASE_DIR / (_DAY_DIR_OVERRIDE or day_folder_name())
    p.mkdir(parents=True, exist_ok=True)
    return p


def listing_path(day_dir: Path) -> Path:
    return day_dir / f"{day_dir.name}官网链接.txt"


def append_listing(day_dir: Path, window_name: str, site_url: str) -> None:
    """清单格式与 2026.9.3 示例一致：窗口名一行、官网一行。已有该窗口则不重复写。"""
    path = listing_path(day_dir)
    existing = path.read_text(encoding="utf-8") if path.exists() else ""
    windows = [
        ln.strip()
        for ln in existing.splitlines()
        if ln.strip() and not ln.strip().lower().startswith("http")
    ]
    if window_name in windows:
        return
    with path.open("a", encoding="utf-8") as f:
        if existing and not existing.endswith("\n"):
            f.write("\n")
        f.write(f"{window_name}\n{site_url}\n")
    log(f"  已写入清单: {path.name} ← {window_name}")


def save_error_screenshot(page, window_name: str, status: str) -> None:
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w\u4e00-\u9fff.-]+", "_", status or "error")[:40]
    name = f"{window_name}_{safe}_{datetime.now(CN_TZ).strftime('%H%M%S')}.png"
    path = SCREENSHOTS_DIR / name
    try:
        page.screenshot(path=str(path), full_page=True)
        log(f"  异常截图: {path.relative_to(BASE_DIR)}")
    except Exception as e:
        log(f"  截图失败: {e}")


def setup_file_logging() -> None:
    global _log_fp
    LOGS_DIR.mkdir(parents=True, exist_ok=True)
    if _log_fp is None or getattr(_log_fp, "closed", True):
        _log_fp = open(LOG_FILE, "a", encoding="utf-8")


def log(msg: str) -> None:
    line = f"[{now()}] {msg}"
    print(line, flush=True)
    if _log_fp and not getattr(_log_fp, "closed", True):
        _log_fp.write(line + "\n")
        _log_fp.flush()


def _norm_header(v: object) -> str:
    return str(v or "").strip().lower().replace(" ", "").replace("_", "")


def normalize_site_url(url: str) -> str:
    """保证 URL prefix 形态：带协议、以 / 结尾。"""
    s = (url or "").strip()
    if not s:
        return ""
    if not re.match(r"^https?://", s, re.I):
        s = "https://" + s
    s = s.strip()
    parsed = urlparse(s)
    path = parsed.path or "/"
    name = Path(path).name
    if not path.endswith("/") and "." not in name:
        path = path + "/"
    if path == "":
        path = "/"
    return parsed._replace(path=path).geturl()


@dataclass
class RowItem:
    row: int
    window_name: str
    site_url: str
    status: str = ""


def load_rows(path: Path, *, force: bool = False, only: str | list[str] | None = None):
    if not path.exists():
        raise FileNotFoundError(f"找不到账号表: {path}")

    wb = load_workbook(path)
    ws = wb[wb.sheetnames[0]]
    headers: dict[str, int] = {}
    for c in range(1, ws.max_column + 1):
        headers[_norm_header(ws.cell(1, c).value)] = c

    def col(cands: list[str], default: int | None = None) -> int | None:
        for cand in cands:
            k = _norm_header(cand)
            if k in headers:
                return headers[k]
        return default

    cols = {
        "w": col(["窗口", "窗口名称", "windowname"], 1),
        "u": col(["官网连接", "官网", "url", "网站", "site", "siteurl"], 2),
        "s": col(["状态", "status"], 3),
    }
    if not cols["w"] or not cols["u"]:
        raise RuntimeError("账号表缺少「窗口」或「官网连接」列")

    if isinstance(only, str):
        only_set = {only.strip()} if only.strip() else set()
    else:
        only_set = {str(x).strip() for x in (only or []) if str(x).strip()}
    skip_norm = {x.lower() for x in SKIP_STATUSES}
    items: list[RowItem] = []
    for r in range(2, ws.max_row + 1):
        wn = str(ws.cell(r, cols["w"]).value or "").strip()
        if not wn or wn.startswith("示例"):
            continue
        site = str(ws.cell(r, cols["u"]).value or "").strip()
        st = str(ws.cell(r, cols["s"]).value or "").strip() if cols["s"] else ""
        if only_set and wn not in only_set:
            continue
        # 成功:googlexxx.html 也视为成功
        st_base = st.split(":", 1)[0].strip().lower() if st else ""
        if not force and (st.lower() in skip_norm or st_base in skip_norm):
            log(f"行{r}: {wn} 状态={st}，跳过")
            continue
        if not site:
            log(f"行{r}: {wn} 缺少官网连接，跳过")
            continue
        items.append(
            RowItem(
                row=r,
                window_name=wn,
                site_url=normalize_site_url(site),
                status=st,
            )
        )
    return wb, ws, cols, items


def write_status(wb, ws, path: Path, cols: dict, row: int, status: str) -> None:
    if cols.get("s"):
        ws.cell(row, cols["s"]).value = status
    wb.save(path)
    log(f"  回写状态: 行{row} → {status}")


def page_text(page, limit: int = 4000) -> str:
    try:
        return (page.inner_text("body") or "")[:limit]
    except Exception:
        try:
            return (page.content() or "")[:limit]
        except Exception:
            return ""


def is_login_wall(page) -> bool:
    """只看当前工作页，不扫其它标签（其它页的 sessionexpired 会误判）。"""
    url = (page.url or "").lower()
    keys = (
        "accounts.google.com/signin",
        "accounts.google.com/v3/signin",
        "accounts.google.com/servicelogin",
        "accounts.google.com/accountchooser",
        "accounts.google.com/addsession",
        "accounts.google.com/v3/signin/identifier",
        "/identifier",
        "chrome://signin",
    )
    # Search Console 页面本身不算登录墙
    if "search.google.com/search-console" in url and "accounts.google.com" not in url:
        return False
    if any(k in url for k in keys):
        return True
    if "accounts.google.com" in url and "search-console" not in url:
        return True
    blob = page_text(page, 1200).lower()
    # about/welcome 中/英「立即使用」不是登录墙（含繁体「新增網站」）
    if any(
        k in blob
        for k in (
            "添加网站",
            "新增網站",
            "ウェブサイトを追加",
            "add a website",
            "start now",
            "立即使用",
            "立即開始",
            "网址前缀",
            "網址前置",
            "url prefix",
            "url プレフィックス",
        )
    ):
        return False
    if any(k in blob for k in ("choose an account", "选择账号", "選擇帳號", "選擇帳戶", "アカウントを選択", "use your google account")):
        return True
    return False


def clear_tmp_downloads() -> None:
    TMP_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    for f in TMP_DOWNLOAD_DIR.glob("*"):
        try:
            if f.is_file():
                f.unlink()
        except Exception:
            pass


def enable_cdp_download(page) -> None:
    """把浏览器下载目录指到项目临时目录，避免落到系统 Downloads 且便于等待落盘。"""
    TMP_DOWNLOAD_DIR.mkdir(parents=True, exist_ok=True)
    path = str(TMP_DOWNLOAD_DIR.resolve())
    client = page.context.new_cdp_session(page)
    try:
        client.send(
            "Browser.setDownloadBehavior",
            {"behavior": "allow", "downloadPath": path, "eventsEnabled": True},
        )
        log(f"  CDP 下载目录: {path}")
        return
    except Exception as e:
        log(f"  Browser.setDownloadBehavior 不可用: {e}")
    try:
        client.send("Page.setDownloadBehavior", {"behavior": "allow", "downloadPath": path})
        log(f"  Page 下载目录: {path}")
    except Exception as e:
        log(f"  设置下载目录失败: {e}")


def wait_for_downloaded_file(
    *,
    prefer_name: str | None = None,
    timeout_s: float = 45.0,
    min_bytes: int = 1,
) -> Path | None:
    """轮询临时目录，直到出现体积达标的 google*.html（跳过 .crdownload / .tmp）。"""
    deadline = time.time() + timeout_s
    last_log = 0.0
    while time.time() < deadline:
        candidates: list[Path] = []
        for f in TMP_DOWNLOAD_DIR.glob("*"):
            if not f.is_file():
                continue
            name = f.name.lower()
            if name.endswith(".crdownload") or name.endswith(".tmp") or name.startswith("."):
                continue
            if not GOOGLE_HTML_RE.search(f.name) and not name.endswith(".html"):
                continue
            try:
                size = f.stat().st_size
            except OSError:
                continue
            if size < min_bytes:
                continue
            candidates.append(f)

        if candidates:
            if prefer_name:
                for f in candidates:
                    if f.name.lower() == prefer_name.lower():
                        return f
            # 取最新修改的
            candidates.sort(key=lambda p: p.stat().st_mtime, reverse=True)
            return candidates[0]

        now_t = time.time()
        if now_t - last_log >= 3:
            log(f"  …等待下载落盘（已等 {now_t - (deadline - timeout_s):.0f}s）")
            last_log = now_t
        time.sleep(0.4)
    return None


def _on_verify_page(blob: str) -> bool:
    low = (blob or "").lower()
    return (
        "verify ownership" in low
        or "验证所有权" in (blob or "")
        or "驗證擁有權" in (blob or "")
        or "驗證所有權" in (blob or "")
        or "正在验证" in (blob or "")
        or "正在驗證" in (blob or "")
        or "download the file" in low
        or "下载该文件" in (blob or "")
        or "下载文件" in (blob or "")
        or "下載檔案" in (blob or "")
        or "下載這個檔案" in (blob or "")
        or "所有権を確認" in (blob or "")
        or "ファイルをダウンロード" in (blob or "")
    )


def _on_property_dialog(blob: str) -> bool:
    return (
        "Select property type" in (blob or "")
        or "请选择资源类型" in (blob or "")
        or "請選取資源類型" in (blob or "")
        or "選取資源類型" in (blob or "")
        or ("URL prefix" in (blob or "") and "CONTINUE" in (blob or ""))
        or ("网址前缀" in (blob or "") and "继续" in (blob or ""))
        or ("網址前置" in (blob or "") and "繼續" in (blob or ""))
        or ("URL プレフィックス" in (blob or "") and "続行" in (blob or ""))
        or ("プロパティの種類" in (blob or ""))
    )


def goto_welcome(page) -> None:
    """进入 Search Console welcome（直接导航，避免 about 上 Start now 点不到）。"""
    try:
        page.goto(GSC_WELCOME_URL, wait_until="domcontentloaded", timeout=60000)
        page.wait_for_timeout(1500)
    except Exception as e:
        log(f"  打开 welcome 失败: {e}")
        try:
            page.goto(GSC_ABOUT_URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(800)
            page.evaluate(
                """() => {
                  const a = [...document.querySelectorAll('a')]
                    .find(x => /start now|立即使用|立即开始|立即開始|开始使用|開始使用/i.test(x.textContent || ''));
                  if (a) a.click();
                }"""
            )
            page.wait_for_timeout(1500)
        except Exception as e2:
            log(f"  about 兜底也失败: {e2}")

    # 仍停在 about 则再进 welcome
    if "welcome" not in (page.url or "").lower() and not is_login_wall(page):
        try:
            page.goto(GSC_WELCOME_URL, wait_until="domcontentloaded", timeout=60000)
            page.wait_for_timeout(1200)
        except Exception:
            pass


def _dismiss_select_property_picker(page) -> bool:
    """关掉已有资源的 Select property 选择器（不是添加资源的 Select property type）。"""
    blob = page_text(page, 2500)
    if _on_property_dialog(blob):
        return False
    if not re.search(r"Select property|選擇資源|选择资源", blob, re.I):
        return False
    log("  关掉已有资源选择器，改为新增网站")
    try:
        page.get_by_text(re.compile(r"^(CANCEL|取消)$", re.I)).click(timeout=2500)
    except Exception:
        page.evaluate(
            """() => {
              const b = [...document.querySelectorAll('button,[role=button],span,div')]
                .find(e => /^(CANCEL|取消)$/i.test((e.innerText || '').trim()));
              if (b) b.click();
            }"""
        )
    page.wait_for_timeout(700)
    return True


def _click_add_website(page) -> bool:
    try:
        return bool(
            page.evaluate(
                """() => {
                  const ok = /^(Add a website|添加网站|新增網站|ウェブサイトを追加)$/i;
                  const nodes = [...document.querySelectorAll('button,[role=button],a,div,span')];
                  const b = nodes.find(x => ok.test((x.innerText || '').replace(/\\s+/g,' ').trim()));
                  if (!b) return false;
                  b.click();
                  return true;
                }"""
            )
        )
    except Exception:
        return False


def open_add_website_dialog(page) -> bool:
    blob0 = page_text(page, 3000)
    if _on_property_dialog(blob0):
        return True
    if _on_verify_page(blob0):
        return True

    _dismiss_select_property_picker(page)

    # 未完成验证入口（中/英/繁）
    try:
        fin = page.get_by_text(re.compile(r"finish verification|完成验证|完成驗證", re.I))
        if fin.count():
            fin.first.click(force=True, timeout=5000)
            page.wait_for_timeout(2000)
            if _on_verify_page(page_text(page, 3000)):
                return True
    except Exception:
        pass

    deadline = time.time() + 35
    last_click = 0.0
    while time.time() < deadline:
        blob = page_text(page, 3500)
        if _on_property_dialog(blob) or _on_verify_page(blob):
            page.wait_for_timeout(400)
            return True
        _dismiss_select_property_picker(page)
        now_t = time.time()
        if now_t - last_click >= 2.5:
            if _click_add_website(page):
                log("  已点 Add a website / 添加网站 / 新增網站 / ウェブサイトを追加")
            last_click = now_t
        page.wait_for_timeout(400)
    log("  未出现添加资源弹窗（中/英/繁）")
    return _on_verify_page(page_text(page, 3000))


def _dismiss_invalid_domain_dialog(page) -> bool:
    """关掉误点网域框弹出的 Invalid domain / 无效网域 对话框。"""
    blob = page_text(page, 2500)
    if not re.search(r"Invalid domain|无效网域|無效網域|Failed to add domain", blob, re.I):
        return False
    log("  检测到网域错误弹窗，点 OK 关掉")
    try:
        page.get_by_role("button", name=re.compile(r"^(OK|确定|確定)$", re.I)).click(timeout=3000)
    except Exception:
        page.evaluate(
            """() => {
              const b = [...document.querySelectorAll('button,[role=button]')]
                .find(e => /^(OK|确定|確定)$/i.test((e.innerText || '').trim()));
              if (b) b.click();
            }"""
        )
    page.wait_for_timeout(800)
    return True


def _visible_inputs(page) -> dict:
    """可见输入框：prefix=网址前缀，domain=左侧网域。"""
    return page.evaluate(
        """() => {
          const vis = [...document.querySelectorAll('input')].filter(i => {
            const r = i.getBoundingClientRect();
            return r.width > 40 && r.height > 10 && r.x >= 0;
          });
          vis.sort((a, b) => a.getBoundingClientRect().x - b.getBoundingClientRect().x);
          const prefix = vis.find(i => (i.getAttribute('aria-label') || '')
            .includes('https://www.example.com'));
          const domain = vis.find(i => (i.getAttribute('aria-label') || '') === 'example.com');
          const toInfo = (el) => {
            if (!el) return null;
            const r = el.getBoundingClientRect();
            return {value: el.value || '', x: r.x + r.width / 2, y: r.y + r.height / 2};
          };
          return {prefix: toInfo(prefix), domain: toInfo(domain)};
        }"""
    )


def _set_input_js(page, which: str, value: str) -> str:
    """which: prefix | domain。只改对应框，不用全局键盘，避免填到隔壁。"""
    return page.evaluate(
        """({which, value}) => {
          const vis = [...document.querySelectorAll('input')].filter(i => {
            const r = i.getBoundingClientRect();
            return r.width > 40 && r.height > 10 && r.x >= 0;
          });
          const el = which === 'prefix'
            ? vis.find(i => (i.getAttribute('aria-label') || '').includes('https://www.example.com'))
            : vis.find(i => (i.getAttribute('aria-label') || '') === 'example.com');
          if (!el) return '';
          el.focus();
          const setter = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, 'value').set;
          setter.call(el, value);
          el.dispatchEvent(new Event('input', {bubbles: true}));
          el.dispatchEvent(new Event('change', {bubbles: true}));
          return el.value || '';
        }""",
        {"which": which, "value": value},
    )


def fill_url_prefix_and_continue(page, site_url: str, _retry: int = 0) -> bool:
    blob = page_text(page, 2500)
    if _on_verify_page(blob) and GOOGLE_HTML_RE.search(blob):
        log("  已在验证页，跳过填写")
        return True

    _dismiss_invalid_domain_dialog(page)

    # 先点右侧「网址前缀 / URL prefix」卡片，避免焦点落在左侧网域
    try:
        page.get_by_text(re.compile(r"^\s*(URL prefix|网址前缀|網址前置字元|網址前置詞|URL プレフィックス|URLプレフィックス)\s*$"), exact=False).first.click(
            timeout=4000
        )
    except Exception:
        page.evaluate(
            """() => {
              const el = [...document.querySelectorAll('div,span,h2,h3')]
                .find(e => /^(URL prefix|网址前缀|網址前置字元|網址前置詞|URL プレフィックス|URLプレフィックス)$/i.test((e.innerText || '').trim()));
              if (el) el.click();
            }"""
        )
    page.wait_for_timeout(600)

    # 等右侧输入框出现
    deadline = time.time() + 12
    info = {}
    while time.time() < deadline:
        info = _visible_inputs(page) or {}
        if info.get("prefix"):
            break
        page.wait_for_timeout(300)
    if not info.get("prefix"):
        log("  ❌ 找不到 URL prefix 输入框 (aria-label=https://www.example.com)")
        return False

    # 鼠标点进右侧框，再 JS 赋值（不用 Meta+A / 全局 type）
    px, py = info["prefix"]["x"], info["prefix"]["y"]
    page.mouse.click(px, py)
    page.wait_for_timeout(350)
    got = _set_input_js(page, "prefix", site_url)
    page.wait_for_timeout(400)

    # 左侧网域框若被误填，立刻清空
    info = _visible_inputs(page) or {}
    domain_val = ((info.get("domain") or {}).get("value") or "").strip()
    if domain_val:
        log(f"  左侧网域框被误填 {domain_val!r}，已清空")
        _set_input_js(page, "domain", "")
        page.wait_for_timeout(300)

    got = ((info.get("prefix") or {}).get("value") or got or "").strip()
    if site_url.rstrip("/") not in got and got.rstrip("/") not in site_url:
        page.mouse.click(px, py)
        page.wait_for_timeout(250)
        got = _set_input_js(page, "prefix", site_url)
        log(f"  重填 URL prefix: {got}")
        _set_input_js(page, "domain", "")
        page.wait_for_timeout(400)
        info = _visible_inputs(page) or {}
        got = ((info.get("prefix") or {}).get("value") or got or "").strip()

    log(f"  已填 URL prefix: {got}")
    if len(got) < 12 or "://" not in got:
        log(f"  ❌ URL 填写不完整: {got!r}")
        return False

    # 提交前再确认：前缀正确、网域为空
    info = _visible_inputs(page) or {}
    domain_val = ((info.get("domain") or {}).get("value") or "").strip()
    if domain_val:
        log(f"  提交前再次清空网域框 {domain_val!r}")
        _set_input_js(page, "domain", "")
        page.wait_for_timeout(300)

    page.wait_for_timeout(500)

    clicked = False
    for _ in range(25):
        clicked = page.evaluate(
            """() => {
              const labels = ['CONTINUE','继续','繼續','続行'];
              const buttons = [...document.querySelectorAll('[role=button],button')]
                .filter(b => {
                  const t = (b.innerText || '').trim();
                  const r = b.getBoundingClientRect();
                  const dis = b.getAttribute('aria-disabled');
                  return labels.includes(t)
                    && dis !== 'true'
                    && r.width > 0 && r.height > 0;
                });
              if (!buttons.length) return false;
              buttons.sort((a, b) => b.getBoundingClientRect().x - a.getBoundingClientRect().x);
              buttons[0].click();
              return true;
            }"""
        )
        if clicked:
            break
        page.wait_for_timeout(400)
    if not clicked:
        try:
            box_info = page.evaluate(
                """() => {
                  const labels = ['CONTINUE','继续','繼續','続行'];
                  const buttons = [...document.querySelectorAll('[role=button],button')]
                    .filter(b => {
                      const t = (b.innerText || '').trim();
                      const r = b.getBoundingClientRect();
                      return labels.includes(t)
                        && b.getAttribute('aria-disabled') !== 'true'
                        && r.width > 0 && r.height > 0;
                    });
                  buttons.sort((a, b) => b.getBoundingClientRect().x - a.getBoundingClientRect().x);
                  if (!buttons.length) return null;
                  const r = buttons[0].getBoundingClientRect();
                  return {x: r.x + r.width/2, y: r.y + r.height/2, disabled: buttons[0].getAttribute('aria-disabled')};
                }"""
            )
            if box_info:
                page.mouse.click(box_info["x"], box_info["y"])
                clicked = True
                log(f"  鼠标点击右侧继续 (aria-disabled={box_info.get('disabled')})")
        except Exception as e:
            log(f"  鼠标点继续失败: {e}")
    if not clicked:
        log("  ❌ 未点到右侧 CONTINUE/继续/繼續")
        return False

    page.wait_for_timeout(1200)
    if _dismiss_invalid_domain_dialog(page):
        if _retry >= 1:
            log("  网域错误弹窗仍出现，停止重试")
            return False
        log("  关错弹窗后重试填写 URL prefix")
        return fill_url_prefix_and_continue(page, site_url, _retry=_retry + 1)
    return True


def detect_existing_status(page) -> str | None:
    blob = page_text(page, 5000)
    low = blob.lower()
    if GOOGLE_HTML_RE.search(blob) and _on_verify_page(blob):
        return None
    if re.search(
        r"ownership\s+(auto\s+)?verified|已验证|已驗證|verified owner|"
        r"所有权已验证|擁有權已驗證|所有權已驗證|已自动完成所有权验证|所有権が確認されました",
        low,
    ):
        if not GOOGLE_HTML_RE.search(blob):
            return "已验证"
    if re.search(
        r"already\s+(been\s+)?added|property\s+already|已经添加|已添加该资源|已經新增|已新增該資源|already owns",
        low,
    ):
        return "已有"
    return None


def wait_verify_ownership(page, timeout_s: float = 70.0) -> bool:
    """等到验证页；『正在验证…』不算就绪，必须等到出现 google*.html 或明确已有/已验证。"""
    deadline = time.time() + timeout_s
    last_log = 0.0
    while time.time() < deadline:
        if is_login_wall(page):
            return False
        blob = page_text(page, 5000)
        if GOOGLE_HTML_RE.search(blob):
            return True
        existing = detect_existing_status(page)
        if existing:
            return True
        now_t = time.time()
        if ("正在验证" in blob or "正在驗證" in blob) and now_t - last_log >= 3:
            log("  …页面显示「正在验证」，继续等待下载区出现")
            last_log = now_t
        # 展开 HTML 文件验证方式（中/英/繁）
        try:
            page.evaluate(
                """() => {
                  const labels = [...document.querySelectorAll('*')].filter(e => {
                    const t = (e.innerText || '').trim();
                    return t === 'HTML file' || t === 'HTML 文件' || t === 'HTML檔案' || t === 'HTML 檔案' || t === 'HTML ファイル';
                  });
                  for (const el of labels.slice(0, 3)) el.click();
                }"""
            )
        except Exception:
            pass
        page.wait_for_timeout(500)
    return bool(GOOGLE_HTML_RE.search(page_text(page, 5000)))


def _find_download_btn(page):
    btn = page.locator("[role=button]").filter(has_text=GOOGLE_HTML_RE)
    if btn.count() > 0:
        return btn
    btn = page.locator("div.pfTYkc, div.U26fgb, a").filter(has_text=GOOGLE_HTML_RE)
    if btn.count() > 0:
        return btn
    return None


def download_verification_html(page, dest: Path) -> tuple[bool, str]:
    """点击下载并等待文件真正落盘，再改名为 dest。

    关键：点完下载后必须等到临时目录出现非空文件，才允许关窗。
    返回 (成功?, 原始文件名或错误说明)。
    """
    clear_tmp_downloads()
    enable_cdp_download(page)

    # 1) 先等到页面上出现 google*.html 下载芯片（验证页可能还在「正在验证…」）
    prefer = None
    btn = None
    log("  等待验证页出现下载按钮…")
    deadline = time.time() + 50
    while time.time() < deadline:
        blob = page_text(page, 8000)
        m = GOOGLE_HTML_RE.search(blob)
        if m:
            prefer = m.group(1)
        btn = _find_download_btn(page)
        if btn is not None and prefer:
            log(f"  页面验证文件名: {prefer}")
            break
        # 尝试点开 HTML 文件折叠区
        try:
            page.evaluate(
                """() => {
                  const hit = [...document.querySelectorAll('[role=button],button,div,span')]
                    .find(e => /HTML\\s*(file|文件|檔案)/i.test((e.innerText||'').trim())
                      && (e.innerText||'').trim().length < 40);
                  if (hit) hit.click();
                }"""
            )
        except Exception:
            pass
        page.wait_for_timeout(500)
    else:
        return False, "找不到下载按钮（验证页未出现 google*.html）"

    # 2) 连点下载，每轮点完都认真等落盘；未落盘就再点，绝不提前返回去关窗
    def _click_download(n: int) -> bool:
        try:
            box = btn.first.bounding_box()
            if box:
                page.mouse.click(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            else:
                btn.first.click(force=True, timeout=8000)
            log(f"  点击下载 #{n}")
            return True
        except Exception as e:
            log(f"  点击下载 #{n} 失败: {e}")
            try:
                ok = page.evaluate(
                    """() => {
                      const el = [...document.querySelectorAll('[role=button],a,div')]
                        .find(e => /google[0-9a-f]+\\.html/i.test((e.innerText || '').trim())
                          && (e.innerText || '').trim().length < 80);
                      if (!el) return false;
                      el.click();
                      return true;
                    }"""
                )
                log(f"  点击下载 #{n}（JS 兜底）→ {ok}")
                return bool(ok)
            except Exception as e2:
                log(f"  JS 点击下载 #{n} 失败: {e2}")
                return False

    found = None
    for i in range(1, 6):
        if not _click_download(i):
            time.sleep(0.8)
            continue
        # 点完后至少等几秒让浏览器真正开始写文件
        log(f"  等待下载落盘中（第 {i} 次点击后）…")
        found = wait_for_downloaded_file(
            prefer_name=prefer, timeout_s=12.0, min_bytes=1
        )
        if found:
            break
        time.sleep(1.0)

    if not found:
        log("  仍未落盘，最后再等 60s（窗口保持打开）…")
        # 再点两次并长等
        _click_download(98)
        time.sleep(1.0)
        _click_download(99)
        found = wait_for_downloaded_file(prefer_name=prefer, timeout_s=60.0, min_bytes=1)

    if not found:
        return False, "下载超时未落盘"

    # 3) 内容稳定后再拷贝；拷贝成功前绝不关窗
    data = found.read_bytes()
    stable_deadline = time.time() + 5
    while time.time() < stable_deadline:
        time.sleep(0.4)
        try:
            data2 = found.read_bytes()
        except OSError:
            continue
        if len(data2) >= len(data) and len(data2) >= 1:
            if data2 == data:
                break
            data = data2

    if len(data) < 1:
        return False, "下载文件为空"

    dest.write_bytes(data)
    # 确认目标文件可读
    if not dest.exists() or dest.stat().st_size < 1:
        return False, "保存到项目目录失败"

    log(f"  ✅ 已保存: {dest.name} ← {found.name} ({len(data)} bytes)")
    preview = data.decode("utf-8", errors="replace").strip()[:120]
    log(f"  内容预览: {preview}")
    # 多留 1s，确保磁盘写完再让外层关窗
    time.sleep(1.0)
    return True, found.name


def process_one(page, item: RowItem) -> str:
    log(f"▶ {item.window_name} | {item.site_url}")

    goto_welcome(page)
    if is_login_wall(page):
        return "未登录"

    if not open_add_website_dialog(page):
        existing = detect_existing_status(page)
        if existing:
            return existing
        if wait_verify_ownership(page, timeout_s=8):
            pass
        else:
            return "失败:找不到 Add a website"

    # 若已在验证页且已有下载名，不必再填 URL
    blob0 = page_text(page, 3000)
    on_verify = _on_verify_page(blob0) and bool(GOOGLE_HTML_RE.search(blob0))
    if not on_verify:
        if not fill_url_prefix_and_continue(page, item.site_url):
            if is_login_wall(page):
                return "未登录"
            existing = detect_existing_status(page)
            if existing:
                return existing
            return "失败:填写URL或CONTINUE失败"

    if is_login_wall(page):
        return "未登录"

    if not wait_verify_ownership(page, timeout_s=70):
        existing = detect_existing_status(page)
        if existing:
            return existing
        if is_login_wall(page):
            return "未登录"
        return "失败:未出现验证下载页"

    existing = detect_existing_status(page)
    has_file = bool(GOOGLE_HTML_RE.search(page_text(page, 5000)))
    if existing and not has_file:
        return existing

    day_dir = ensure_day_dir()
    dest = day_dir / f"{item.window_name}.html"
    ok, info = download_verification_html(page, dest)
    if ok:
        append_listing(day_dir, item.window_name, item.site_url)
        return f"成功:{info}" if info else "成功"

    if existing:
        return existing
    return f"失败:下载验证文件失败:{info}"


def run_batch(
    *,
    only: str | list[str] | None = None,
    force: bool = False,
    limit: int | None = None,
) -> int:
    setup_file_logging()
    set_bit_logger(log)
    log("=" * 60)
    log("GSC 官网验证文件下载 — 开始")

    wb, ws, cols, items = load_rows(XLSX_PATH, force=force, only=only)
    if limit is not None:
        items = items[: max(0, limit)]
    if not items:
        log("没有待处理账号")
        return 0

    day_dir = ensure_day_dir()
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    log(f"待处理 {len(items)} 个账号")
    log(f"验证文件目录: {day_dir}")
    log(f"异常截图目录: {SCREENSHOTS_DIR}")
    profiles = get_profile_list()

    ok_n = fail_n = 0
    with sync_playwright() as p:
        for idx, item in enumerate(items, 1):
            log("-" * 40)
            log(f"[{idx}/{len(items)}] {item.window_name}")
            pid = None
            browser = None
            page = None
            status = "失败:未知"
            try:
                _port, pid = ensure_window_port(item.window_name, profiles=profiles)
                browser = p.chromium.connect_over_cdp(f"http://127.0.0.1:{_port}")
                # 新开标签，避免落到其它业务页
                context = browser.contexts[0] if browser.contexts else browser.new_context()
                page = context.new_page()
                status = process_one(page, item)
            except Exception as e:
                status = f"失败:{e}"
                log(f"  ❌ 异常: {e}")
            finally:
                # 只有 process_one 返回后才关窗；成功时再确认本地文件存在
                dest = day_dir / f"{item.window_name}.html"
                if status.startswith("成功"):
                    if not dest.exists() or dest.stat().st_size < 1:
                        status = "失败:状态成功但本地文件缺失"
                        log(f"  ❌ {status}")
                        if page is not None:
                            save_error_screenshot(page, item.window_name, status)
                    else:
                        log(
                            f"  本地文件已确认: {dest.relative_to(BASE_DIR)} "
                            f"({dest.stat().st_size} bytes)，准备关窗"
                        )
                        time.sleep(0.8)
                elif page is not None and not status.startswith(("已有", "已验证")):
                    save_error_screenshot(page, item.window_name, status)
                if browser is not None:
                    try:
                        browser.close()
                    except Exception:
                        pass
                if pid:
                    close_window(pid)

            write_status(wb, ws, XLSX_PATH, cols, item.row, status)
            if status.startswith("成功"):
                ok_n += 1
            else:
                fail_n += 1
                log(f"  结果: {status}")

    log("=" * 60)
    log(f"结束: 成功 {ok_n}，其它 {fail_n}")
    return 0 if fail_n == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GSC 官网验证 HTML 文件批量下载")
    parser.add_argument("--only", nargs="+", metavar="WINDOW", help="只跑指定窗口名（可多个）")
    parser.add_argument("--force", action="store_true", help="忽略已有状态，强制重跑")
    parser.add_argument("--limit", type=int, default=None, help="最多处理 N 个")
    parser.add_argument("--day", metavar="DIR", help="输出目录名，如 2026.9.17（默认当天）")
    args = parser.parse_args(argv)
    global _DAY_DIR_OVERRIDE
    if args.day:
        _DAY_DIR_OVERRIDE = args.day.strip()
    try:
        return run_batch(only=args.only, force=args.force, limit=args.limit)
    finally:
        global _log_fp
        if _log_fp and not getattr(_log_fp, "closed", True):
            _log_fp.close()


if __name__ == "__main__":
    raise SystemExit(main())
