#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
官网验证（按《官网验证文件下载.docx》完整流程）。

每个窗口的验证链路：
  ① 验证前把关：本地 googleXXXX.html 有效 + https://官网/googleXXXX.html 在线内容一致；
  ② Search Console：打开比特窗口回到验证页点 VERIFY，注册/确认官网所有权（Play Console 前置条件）；
  ③ Play Console（文档 image5~image9）：developers → 选开发者账号 → 账号详情页
     Organization website → Send verification request → 等待出现 Website verified。
最终以 Play Console 的「Website verified」为准，结果写回账号表「验证」列。

结果写在账号表的「验证」列，不改「状态」里的下载结果。
「验证」列：空 = 待验证，已验证 = 完成，失败:原因 = 没通过。

账号表和已下载的验证文件在旁边的「获取官网文件」目录。
本目录只写自己的日志和失败截图。

用法（在本目录）：
  python3 gsc_verify_site.py --check          # 只检查文件是否已在官网
  python3 gsc_verify_site.py                  # 检查通过后点验证
  python3 gsc_verify_site.py --only GG-T443
  python3 gsc_verify_site.py --force --only GG-T443
"""

from __future__ import annotations

import argparse
import re
import ssl
import sys
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from openpyxl import load_workbook
from playwright.sync_api import sync_playwright

HERE = Path(__file__).resolve().parent
DOWNLOAD_DIR = HERE.parent / "获取官网文件"
if str(DOWNLOAD_DIR) not in sys.path:
    sys.path.insert(0, str(DOWNLOAD_DIR))

from bitbrowser_window import (  # noqa: E402
    close_window,
    ensure_window_port,
    get_profile_list,
    set_logger as set_bit_logger,
)
import gsc_verify_download as download  # noqa: E402
from gsc_verify_download import (  # noqa: E402
    GOOGLE_HTML_RE,
    XLSX_PATH,
    _norm_header,
    _on_verify_page,
    detect_existing_status,
    ensure_workbook_writable,
    fill_url_prefix_and_continue,
    goto_welcome,
    is_login_wall,
    log,
    log_exc,
    needs_url_fill,
    normalize_site_url,
    visible_google_html,
    open_add_website_dialog,
    page_text,
    save_error_screenshot,
    save_workbook,
    setup_file_logging,
    wait_verify_ownership,
)

# 日志和失败截图留在本目录，不写进「获取官网文件」。
download.LOGS_DIR = HERE / "logs"
download.LOG_FILE = download.LOGS_DIR / "run.log"
download.SCREENSHOTS_DIR = HERE / "异常截图"
download.BASE_DIR = HERE
SCREENSHOTS_DIR = download.SCREENSHOTS_DIR

OK_RE = re.compile(
    r"ownership\s+(auto\s+)?verified|"
    r"you(?:'re| are) a verified owner|"
    r"verified owner|"
    r"所有权已验证|擁有權已驗證|所有權已驗證|"
    r"已自动完成所有权验证|所有権が確認されました|"
    r"验证成功|驗證成功",
    re.I,
)
FAIL_RE = re.compile(
    r"verification failed|couldn.?t find your verification file|"
    r"could not find the verification file|"
    r"verification method (?:failed|not completed)|"
    r"验证失败|驗證失敗|找不到您的验证|找不到驗證|"
    r"无法完成验证|無法完成驗證",
    re.I,
)


@dataclass
class VerifyItem:
    row: int
    window_name: str
    site_url: str
    download_status: str
    verify_status: str
    google_name: str
    local_file: Path | None


def find_saved_html(window_name: str) -> Path | None:
    matches = [
        p
        for p in DOWNLOAD_DIR.glob(f"**/{window_name}.html")
        if p.is_file() and ".tmp_downloads" not in p.parts
    ]
    if not matches:
        return None
    matches.sort(key=lambda p: p.stat().st_mtime, reverse=True)
    return matches[0]


def google_name_from_text(text: str) -> str:
    match = GOOGLE_HTML_RE.search(text or "")
    return match.group(1) if match else ""


def resolve_google_name(window_name: str, download_status: str) -> tuple[str, Path | None]:
    name = google_name_from_text(download_status)
    local = find_saved_html(window_name)
    if name:
        return name, local
    if local is None:
        return "", None
    try:
        name = google_name_from_text(local.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        name = ""
    return name, local


def read_local_token(local_file: Path | None, google_name: str) -> tuple[bool, str]:
    """校验本地验证文件：存在、可读、内容是对应 google_name 的验证令牌。

    返回 (ok, token或原因)。token 形如 'google-site-verification: googleXXXX.html'。
    """
    if local_file is None:
        return False, "本地验证文件缺失（账号表对应窗口名下找不到 .html）"
    if not local_file.exists():
        return False, f"本地验证文件不存在: {local_file}"
    try:
        body = local_file.read_text(encoding="utf-8-sig", errors="replace")
    except OSError as exc:
        return False, f"本地文件读取失败({exc})"
    compact = " ".join(body.split())
    token = f"google-site-verification: {google_name}"
    if token in body or token in compact:
        return True, token
    other = google_name_from_text(body)
    if other and other.lower() != google_name.lower():
        return False, f"本地文件内容是 {other}，与账号表登记的 {google_name} 不一致"
    return False, "本地文件不是有效的 google-site-verification 验证文件"


def verification_url(site_url: str, google_name: str) -> str:
    base = site_url if site_url.endswith("/") else site_url + "/"
    return base + google_name


def _http_get_text(url: str, timeout: int = 20) -> tuple[str, str]:
    """GET 文本，返回 (body, final_url)。失败抛异常。自动跟随重定向、带去 BOM。"""
    req = urllib.request.Request(
        url,
        headers={
            "User-Agent": (
                "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
                "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/128.0.0.0 Safari/537.36"
            ),
            "Cache-Control": "no-cache",
            "Pragma": "no-cache",
        },
    )
    ctx = ssl.create_default_context()
    with urllib.request.urlopen(req, timeout=timeout, context=ctx) as resp:
        raw = resp.read(65536)
        final = resp.geturl()
    return raw.decode("utf-8-sig", errors="replace"), final


def fetch_online_verification(
    site_url: str, google_name: str
) -> tuple[bool, str, str]:
    """抓官网根目录的验证文件，返回 (ok, detail, body)。

    依次尝试原始 URL、以及（http↔https）回退，跟随重定向并校验正文；
    若官网上挂的是「另一个」google 文件，会明确指出文件名/内容不一致。
    """
    primary = verification_url(site_url, google_name)
    tried: list[str] = [primary]
    if primary.lower().startswith("https://"):
        tried.append("http://" + primary[len("https://"):])
    elif primary.lower().startswith("http://"):
        tried.append("https://" + primary[len("http://"):])

    token = f"google-site-verification: {google_name}"
    last_err = ""
    for url in tried:
        try:
            body, final = _http_get_text(url)
        except urllib.error.HTTPError as exc:
            last_err = f"{url} 返回 {exc.code}"
            continue
        except Exception as exc:
            last_err = f"{url} 打不开 ({exc})"
            continue
        compact = " ".join(body.split())
        if token in body or token in compact:
            return True, final, body
        other = google_name_from_text(body)
        if other and other.lower() != google_name.lower():
            last_err = (
                f"{final} 上挂的是 {other}，与账号表登记的 {google_name} "
                f"文件名/内容不一致"
            )
        else:
            last_err = f"{final} 已打开，但内容不是验证文件"
    site_err = _site_down_reason(site_url)
    if site_err:
        return False, site_err, ""
    return False, last_err or f"{primary} 无法访问", ""


def _site_down_reason(site_url: str) -> str:
    """官网首页本身打不开时返回原因（网站故障/未部署，与验证文件无关），否则返回空串。"""
    home = site_url if site_url.endswith("/") else site_url + "/"
    try:
        _http_get_text(home)
    except urllib.error.HTTPError as exc:
        if exc.code >= 500:
            return f"官网首页也返回 {exc.code}，网站本身故障或未部署好: {home}"
    except Exception as exc:
        return f"官网首页也打不开，网站本身故障或未部署好: {home} ({exc})"
    return ""


def check_live(site_url: str, google_name: str) -> tuple[bool, str]:
    """官网根目录上的验证文件必须能被 Google 抓到。"""
    ok, detail, _ = fetch_online_verification(site_url, google_name)
    return ok, detail


def validate_before_verify(item: "VerifyItem") -> tuple[bool, str]:
    """点 VERIFY 之前的把关：本地文件有效 + 官网在线文件与本地一致（文件名、内容）。

    返回 (ok, detail)。任何一步不通过都返回 False 并给出原因，
    避免打开浏览器点了也必然失败。
    """
    # ① 本地验证文件：存在、可读、内容是对应 google_name 的令牌
    ok_local, local_info = read_local_token(item.local_file, item.google_name)
    if not ok_local:
        return False, f"本地文件校验未过: {local_info}"

    # ② 官网在线文件：可访问、内容是对应 google_name 的令牌
    ok_live, live_detail, online_body = fetch_online_verification(
        item.site_url, item.google_name
    )
    if not ok_live:
        return False, live_detail

    # ③ 文件名/内容一致性：本地与官网必须是同一个 googleXXXX 令牌
    try:
        local_body = item.local_file.read_text(encoding="utf-8-sig", errors="replace")
    except Exception:
        local_body = ""
    local_name = google_name_from_text(local_body)
    online_name = google_name_from_text(online_body)
    if local_name and online_name and local_name.lower() != online_name.lower():
        return False, (
            f"本地文件({local_name})与官网文件({online_name})不一致，"
            f"请按 {item.google_name} 重新上传"
        )
    # 归一化内容也比对一下（令牌文件很短，应完全一致）
    if local_body and online_body:
        if " ".join(local_body.split()) not in " ".join(online_body.split()):
            log(f"  ⚠️ {item.window_name} 本地与官网正文不完全一致（已含正确令牌，继续）")

    return True, live_detail


def _col(headers: dict[str, int], names: list[str], default: int | None = None) -> int | None:
    for name in names:
        key = _norm_header(name)
        if key in headers:
            return headers[key]
    return default


def load_verify_rows(
    path: Path,
    *,
    force: bool = False,
    only: list[str] | None = None,
):
    if not path.exists():
        raise FileNotFoundError(f"找不到账号表: {path}")

    wb = load_workbook(path)
    ws = wb[wb.sheetnames[0]]
    headers: dict[str, int] = {}
    for col in range(1, ws.max_column + 1):
        headers[_norm_header(ws.cell(1, col).value)] = col

    cols = {
        "w": _col(headers, ["窗口", "窗口名称", "windowname"], 1),
        "u": _col(headers, ["官网连接", "官网", "url", "网站", "site", "siteurl"], 2),
        "s": _col(headers, ["状态", "status"], 3),
        "v": _col(headers, ["验证", "verify", "verification"]),
    }
    if not cols["w"] or not cols["u"] or not cols["s"]:
        raise RuntimeError("账号表缺少「窗口」「官网连接」或「状态」列")
    if not cols["v"]:
        cols["v"] = ws.max_column + 1
        ws.cell(1, cols["v"]).value = "验证"

    only_set = {str(x).strip() for x in (only or []) if str(x).strip()}
    items: list[VerifyItem] = []
    for row in range(2, ws.max_row + 1):
        window_name = str(ws.cell(row, cols["w"]).value or "").strip()
        if not window_name or window_name.startswith("示例"):
            continue
        if only_set and window_name not in only_set:
            continue
        site = str(ws.cell(row, cols["u"]).value or "").strip()
        download_status = str(ws.cell(row, cols["s"]).value or "").strip()
        verify_status = str(ws.cell(row, cols["v"]).value or "").strip()
        if not download_status.startswith("成功"):
            if only_set:
                log(f"行{row}: {window_name} 状态={download_status or '空'}，还没有验证文件，跳过")
            continue
        pending = (
            not verify_status
            or verify_status.startswith("失败")
            or (force and verify_status.startswith("已验证"))
        )
        if not pending:
            log(f"行{row}: {window_name} 验证={verify_status}，跳过")
            continue
        if not site:
            log(f"行{row}: {window_name} 缺少官网连接，跳过")
            continue
        google_name, local = resolve_google_name(window_name, download_status)
        if not google_name:
            log(f"行{row}: {window_name} 找不到 google*.html 文件名，跳过")
            continue
        items.append(
            VerifyItem(
                row=row,
                window_name=window_name,
                site_url=normalize_site_url(site),
                download_status=download_status,
                verify_status=verify_status,
                google_name=google_name,
                local_file=local,
            )
        )
    return wb, ws, cols, items


def write_verify(wb, ws, path: Path, col: int, row: int, status: str) -> None:
    ws.cell(row, col).value = status
    if save_workbook(wb, path):
        log(f"  回写验证: 行{row} → {status}")


def reach_verify_page(page, site_url: str) -> str | None:
    """打开验证页。返回 None 表示可以点 VERIFY，否则返回失败或「已验证」。"""
    goto_welcome(page)
    if is_login_wall(page):
        return "失败:未登录"

    if not open_add_website_dialog(page, site_url):
        if detect_existing_status(page) == "已验证":
            return "已验证"
        if not wait_verify_ownership(page, timeout_s=8):
            return "失败:找不到验证页"

    if detect_existing_status(page) == "已验证":
        log("  所有权已确认，不再点验证")
        return "已验证"

    if needs_url_fill(page):
        if not fill_url_prefix_and_continue(page, site_url):
            if is_login_wall(page):
                return "失败:未登录"
            if detect_existing_status(page) == "已验证":
                return "已验证"
            return "失败:填写URL或CONTINUE失败"

    if is_login_wall(page):
        return "失败:未登录"
    if not wait_verify_ownership(page, timeout_s=70):
        if detect_existing_status(page) == "已验证":
            return "已验证"
        if is_login_wall(page):
            return "失败:未登录"
        return "失败:未出现验证页"

    existing = detect_existing_status(page)
    has_file = bool(visible_google_html(page))
    if existing == "已验证":
        log("  所有权已确认，不再点验证")
        return "已验证"
    if existing == "已有" and not has_file:
        return "失败:资源已存在但未进入验证页"
    return None


def _expand_html_method(page) -> None:
    try:
        page.evaluate(
            """() => {
              const labels = [...document.querySelectorAll('*')].filter(e => {
                const t = (e.innerText || '').trim();
                return t === 'HTML file' || t === 'HTML 文件' || t === 'HTML 档案' || t === 'HTML檔案'
                  || t === 'HTML 檔案' || t === 'HTML ファイル';
              });
              for (const el of labels.slice(0, 3)) el.click();
            }"""
        )
    except Exception:
        pass


def click_verify_button(page, google_name: str) -> str:
    _expand_html_method(page)
    page.wait_for_timeout(600)
    try:
        clicked = page.evaluate(
            """(googleName) => {
              const wanted = String(googleName || '').toLowerCase();
              const buttons = [...document.querySelectorAll('button,[role=button]')]
                .filter(b => {
                  const t = (b.innerText || '').replace(/\\s+/g, ' ').trim();
                  const compact = t.replace(/[^\\u4e00-\\u9fffa-z]/gi, '');
                  const ok = /^(verify|验证|驗證|确认|確認)$/i.test(compact);
                  const r = b.getBoundingClientRect();
                  return ok
                    && b.getAttribute('aria-disabled') !== 'true'
                    && r.width > 20 && r.height > 10;
                });
              if (!buttons.length) return '';
              const chip = [...document.querySelectorAll('button,[role=button],a,div,span')]
                .find(e => (e.innerText || '').toLowerCase().includes(wanted));
              let chosen = buttons[0];
              if (chip) {
                const top = chip.getBoundingClientRect().top;
                const below = buttons.filter(b => b.getBoundingClientRect().top >= top - 30);
                const pool = below.length ? below : buttons;
                pool.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
                chosen = pool[0];
              } else {
                buttons.sort((a, b) => b.getBoundingClientRect().top - a.getBoundingClientRect().top);
                chosen = buttons[0];
              }
              chosen.scrollIntoView({block: 'center'});
              chosen.click();
              return (chosen.innerText || '').replace(/\\s+/g, ' ').trim();
            }""",
            google_name,
        )
    except Exception as exc:
        log(f"  点击验证按钮失败: {exc}")
        return ""
    if not clicked:
        log("  页面上没有可点的「验证」按钮")
    return clicked or ""


def _failure_reason(blob: str) -> str:
    for line in (blob or "").splitlines():
        text = " ".join(line.split())
        if FAIL_RE.search(text) and 4 < len(text) <= 80:
            return text
    match = FAIL_RE.search(blob or "")
    if not match:
        return "验证未通过"
    start = max(0, match.start() - 8)
    snippet = " ".join((blob or "")[start:match.end() + 36].split())
    return snippet[:40] or "验证未通过"


def wait_verify_result(page, before: str, timeout_s: float = 45.0) -> str:
    deadline = time.time() + timeout_s
    last_log = 0.0
    while time.time() < deadline:
        blob = page_text(page, 10000)
        if OK_RE.search(blob) and not OK_RE.search(before):
            return "已验证"
        if FAIL_RE.search(blob) and not FAIL_RE.search(before):
            return f"失败:{_failure_reason(blob)}"
        now = time.time()
        low = blob.lower()
        if ("正在验证" in blob or "正在驗證" in blob or "verifying" in low) and now - last_log >= 3:
            log("  …Google 正在验证")
            last_log = now
        page.wait_for_timeout(700)
    return "失败:等待验证结果超时"


VERIFY_MAX_ROUNDS = 3  # 已经在验证页、但点 VERIFY 没成功时，才重进页面再试


def _retry_verify_round(status: str) -> bool:
    """进不了验证页、未登录、填写失败时不再刷新重试，交给下一个账号。"""
    if not (status or "").startswith("失败"):
        return False
    hard = ("找不到验证页", "未出现验证页", "未登录", "填写URL")
    return not any(key in status for key in hard)


def _click_verify_by_mouse(page, google_name: str) -> str:
    """鼠标坐标兜底点击 VERIFY（JS click 不生效/被遮挡时用）。"""
    try:
        box = page.evaluate(
            """(googleName) => {
              const wanted = String(googleName || '').toLowerCase();
              const buttons = [...document.querySelectorAll('button,[role=button]')]
                .filter(b => {
                  const t = (b.innerText || '').replace(/\\s+/g, ' ').trim();
                  const compact = t.replace(/[^\\u4e00-\\u9fffa-z]/gi, '');
                  const ok = /^(verify|验证|驗證|确认|確認)$/i.test(compact);
                  const r = b.getBoundingClientRect();
                  return ok && b.getAttribute('aria-disabled') !== 'true'
                    && r.width > 20 && r.height > 10;
                });
              if (!buttons.length) return null;
              const chip = [...document.querySelectorAll('button,[role=button],a,div,span')]
                .find(e => (e.innerText || '').toLowerCase().includes(wanted));
              let chosen = buttons[0];
              if (chip) {
                const top = chip.getBoundingClientRect().top;
                const below = buttons.filter(b => b.getBoundingClientRect().top >= top - 30);
                const pool = below.length ? below : buttons;
                pool.sort((a, b) => a.getBoundingClientRect().top - b.getBoundingClientRect().top);
                chosen = pool[0];
              }
              chosen.scrollIntoView({block: 'center'});
              const r = chosen.getBoundingClientRect();
              return {x: r.x + r.width / 2, y: r.y + r.height / 2,
                      label: (chosen.innerText || '').replace(/\\s+/g, ' ').trim()};
            }""",
            google_name,
        )
    except Exception as exc:
        log(f"  鼠标定位验证按钮失败: {exc}")
        return ""
    if not box:
        return ""
    try:
        page.wait_for_timeout(200)
        page.mouse.click(box["x"], box["y"])
        return box.get("label") or "VERIFY"
    except Exception as exc:
        log(f"  鼠标点击验证按钮失败: {exc}")
        return ""


def _click_verify_with_fallbacks(page, google_name: str, attempts: int = 3) -> str:
    """多种方式点 VERIFY：JS click → 鼠标坐标兜底，重试若干次。"""
    for i in range(1, attempts + 1):
        label = click_verify_button(page, google_name)
        if label:
            return label
        label = _click_verify_by_mouse(page, google_name)
        if label:
            log(f"  鼠标兜底点到验证按钮: {label}")
            return label
        log(f"  第 {i}/{attempts} 次未点到 VERIFY，重试…")
        page.wait_for_timeout(900)
    return ""


def verify_in_console(page, item: VerifyItem) -> str:
    """Search Console 注册/确认官网所有权：多轮重试 + 重进验证页 + 多种点击兜底。"""
    log(f"▶ {item.window_name} | {item.site_url} | {item.google_name}")
    last = "失败:未知"
    for rnd in range(1, VERIFY_MAX_ROUNDS + 1):
        if rnd > 1:
            log(f"  Search Console 第 {rnd}/{VERIFY_MAX_ROUNDS} 轮：重进验证页重试")

        early = reach_verify_page(page, item.site_url)
        if early:
            if early.startswith("已验证"):
                return early
            last = early
            if not _retry_verify_round(early):
                log(f"  {early}，不再刷新，继续下一个账号")
                return last
            page.wait_for_timeout(1500)
            continue

        blob = page_text(page, 50000)
        shown = visible_google_html(page)
        wanted = (item.google_name or "").lower()
        name_ok = bool(wanted) and (wanted in blob.lower() or wanted == (shown or "").lower())
        if not name_ok:
            if detect_existing_status(page) == "已验证":
                return "已验证"
            if not _on_verify_page(blob):
                last = f"失败:页面上不是{item.google_name}"
                log(f"  {last}（页面文件 {shown or '无'}）")
                if not _retry_verify_round(last):
                    return last
                page.wait_for_timeout(1500)
                continue
            log(f"  已在验证页，正文未截到 {item.google_name}，直接点验证")

        before = blob
        label = _click_verify_with_fallbacks(page, item.google_name, attempts=3)
        if not label:
            last = "失败:找不到VERIFY按钮"
            page.wait_for_timeout(1500)
            continue
        log(f"  已点验证按钮: {label}")

        result = wait_verify_result(page, before, timeout_s=60)
        if result.startswith("已验证"):
            return result
        last = result

        # 超时：本轮内再点一次长等；仍不行则进入下一轮重进页面
        if result == "失败:等待验证结果超时":
            if _click_verify_with_fallbacks(page, item.google_name, attempts=2):
                log("  本轮再次点击验证按钮")
                result = wait_verify_result(page, before, timeout_s=30)
                if result.startswith("已验证"):
                    return result
                last = result
        page.wait_for_timeout(1500)

    return last


# ──────────────────────────────────────────────────────────────────────────
# 第二步：Google Play Console 官网验证（按文档截图 image5~image9）
#   developers → 选开发者账号 → 账号详情页 Organization website
#   → Send verification request → 等待出现 Website verified
# ──────────────────────────────────────────────────────────────────────────

PLAY_DEVELOPERS_URL = "https://play.google.com/console/u/0/developers"
_PC_ACCOUNT_ID_RE = re.compile(r"/developers/(\d+)")

PC_VERIFIED_RE = re.compile(
    r"Website verified|网站已验证|網站已驗證|官网已验证|官網已驗證|已验证该网站|已驗證該網站|"
    r"网站已通过验证|網站已通過驗證",
    re.I,
)
PC_FAIL_RE = re.compile(
    r"verification failed|couldn.?t verify|could not verify|failed to verify|"
    r"not verified|unable to verify|验证失败|驗證失敗|无法验证|無法驗證|未能验证|未能驗證",
    re.I,
)
PC_SEND_LABELS = [
    "Send verification request",
    "发送验证请求",
    "發送驗證請求",
    "傳送驗證要求",
    "重新发送验证请求",
]
PC_VERIFY_WEBSITE_LABELS = ["Verify website", "验证网站", "驗證網站"]
PC_VIEW_DETAILS_LABELS = ["View details", "查看详情", "查看詳情"]


def _pc_account_id_from_url(url: str) -> str:
    m = _PC_ACCOUNT_ID_RE.search(url or "")
    return m.group(1) if m else ""


def pc_pick_google_account(page) -> bool:
    """accounts.google.com「Choose an account」：点第一个带邮箱的账号（非 Use another account）。"""
    try:
        return bool(
            page.evaluate(
                """() => {
                  const bad = /Use another account|使用其他帐户|使用其他帳戶|添加账号|新增帳戶|Add account/i;
                  const items = [...document.querySelectorAll('[data-identifier],[role=link],li,div,a')]
                    .filter(e => {
                      const t = (e.innerText || '').replace(/\\s+/g, ' ').trim();
                      const r = e.getBoundingClientRect();
                      return r.width > 120 && r.height > 20 && /@/.test(t) && !bad.test(t);
                    });
                  const byId = items.find(e => e.getAttribute && e.getAttribute('data-identifier'));
                  const target = byId || items[0];
                  if (!target) return false;
                  target.click();
                  return true;
                }"""
            )
        )
    except Exception as exc:
        log(f"  选 Google 账号失败: {exc}")
        return False


def pc_click_developer_account(page) -> bool:
    """Play Console「Choose developer account」页点开发者账号（按文档：取唯一/第一个）。

    用鼠标坐标点击（模拟真实点击），因为 el.click() 不一定触发框架的导航。
    """
    try:
        box = page.evaluate(
            """() => {
              // 优先找 href 指向 /developers/<id> 的链接
              const links = [...document.querySelectorAll('a[href*="/developers/"]')]
                .filter(a => /\\/developers\\/\\d+/.test(a.getAttribute('href') || ''));
              if (links.length) {
                const r = links[0].getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2,
                        label: (links[0].innerText || '').replace(/\\s+/g, ' ').trim()};
              }
              // 兜底：在页面里找公司名元素（排除标题、邮箱等）
              const bad = /Choose developer account|选择开发者账号|選擇開發人員帳戶|Google Play|@|Sign in|登录|登入/i;
              const all = [...document.querySelectorAll('*')].filter(e => {
                const t = (e.innerText || '').replace(/\\s+/g, ' ').trim();
                const own = (e.childNodes.length <= 2 && [...e.childNodes].some(n => n.nodeType === 3 && n.textContent.trim().length > 3))
                  || e.children.length === 0;
                if (!own) return false;
                const r = e.getBoundingClientRect();
                return t.length > 3 && t.length < 80
                  && !bad.test(t)
                  && r.width > 50 && r.height > 10;
              });
              if (!all.length) return null;
              const el = all[0];
              const r = el.getBoundingClientRect();
              return {x: r.x + r.width / 2, y: r.y + r.height / 2,
                      label: (el.innerText || '').replace(/\\s+/g, ' ').trim()};
            }"""
        )
    except Exception as exc:
        log(f"  定位开发者账号失败: {exc}")
        return False
    if not box:
        return False
    try:
        page.mouse.click(box["x"], box["y"])
        log(f"  鼠标点击: {box.get('label', '')[:50]}")
        return True
    except Exception as exc:
        log(f"  鼠标点击开发者账号失败: {exc}")
        return False


def _pc_wait_settled(page, timeout_s: float = 8.0) -> str:
    """点完账号后等页面落定：出现账号ID就返回ID，否则返回稳定后的 url。"""
    deadline = time.time() + timeout_s
    last_url = page.url or ""
    stable_since = time.time()
    while time.time() < deadline:
        aid = _pc_account_id_from_url(page.url)
        if aid:
            return aid
        cur = page.url or ""
        if cur != last_url:
            last_url = cur
            stable_since = time.time()
        elif time.time() - stable_since >= 1.5:
            # URL 已稳定 1.5s，认为导航落定
            return ""
        page.wait_for_timeout(300)
    return _pc_account_id_from_url(page.url)


def _pc_extract_account_id_from_page(page) -> str:
    """从页面 DOM 中提取开发者账号 ID：搜索链接 href、data 属性和页面 HTML。"""
    try:
        return page.evaluate(
            """() => {
              // 1) <a href> 里找
              const links = [...document.querySelectorAll('a[href*="/developers/"]')]
                .filter(a => /\\/developers\\/(\\d{10,})/.test(a.getAttribute('href') || ''));
              if (links.length) {
                const m = links[0].getAttribute('href').match(/\\/developers\\/(\\d{10,})/);
                if (m) return m[1];
              }
              // 2) 整个页面 HTML 里找（data 属性、隐藏 input、script 等）
              const html = document.documentElement.innerHTML || '';
              const m2 = html.match(/\\/developers\\/(\\d{10,})/);
              if (m2) return m2[1];
              return '';
            }"""
        ) or ""
    except Exception:
        return ""


def pc_resolve_account_id(page) -> str:
    """从 developers 页解析开发者账号ID。

    依次处理 Google 账号选择和开发者账号选择。Google 多账号浏览器可能
    需要在两个选择页之间反复数轮才能稳定 session，因此允许最多 8 轮。
    每轮先尝试从 DOM 提取账号 ID（快捷路径），失败则点击并等导航。
    """
    deadline = time.time() + 60
    last_action = ""
    rounds = 0
    max_rounds = 8
    while time.time() < deadline and rounds < max_rounds:
        aid = _pc_account_id_from_url(page.url)
        if aid:
            return aid

        # 快捷路径：从 DOM 提取
        href_id = _pc_extract_account_id_from_page(page)
        if href_id:
            log(f"  从页面提取到开发者账号ID: {href_id}")
            return href_id

        url = (page.url or "").lower()
        blob = page_text(page, 3000)
        low = blob.lower()

        on_google_chooser = (
            "accounts.google.com" in url
            and any(
                k in blob
                for k in ("Choose an account", "选择帐户", "選擇帳戶", "选择账号", "選擇帳號")
            )
            and "@" in blob
        )
        on_password = "accounts.google.com" in url and re.search(
            r"enter your password|输入您的密码|輸入您的密碼|forgot email|忘记了电子邮件", low
        )
        on_dev_chooser = bool(
            re.search(r"Choose developer account|选择开发者账号|選擇開發人員帳戶", blob, re.I)
        )

        if on_password:
            return ""

        acted = False
        if on_google_chooser and last_action != "google":
            if pc_pick_google_account(page):
                log("  已选 Google 账号")
                last_action = "google"
                acted = True
                rounds += 1
        elif on_dev_chooser and last_action != "dev":
            if pc_click_developer_account(page):
                log("  已选开发者账号")
                last_action = "dev"
                acted = True
                rounds += 1
            else:
                log("  ⚠️ 检测到开发者选择页但未能点击公司名")
                rounds += 1

        if acted:
            aid = _pc_wait_settled(page, timeout_s=10.0)
            if aid:
                return aid
            continue

        last_action = ""
        page.wait_for_timeout(1200)
    return _pc_account_id_from_url(page.url)


def pc_dismiss_banners(page) -> None:
    """关闭 Play Console 首次打开时可能出现的推广横幅/弹窗。

    已知横幅：
    - "Discover a new home for your apps …" → Dismiss
    - "Got it" / "知道了" 类确认弹窗
    """
    try:
        page.evaluate(
            """() => {
              const dismissLabels = /^(Dismiss|dismiss|关闭|取消|知道了|Got it|OK|No thanks|不了|暂不|稍后再说|Later|Skip|跳过)$/i;
              const candidates = [...document.querySelectorAll('button,[role=button],a,span')]
                .filter(e => {
                  const t = (e.innerText || '').replace(/\\s+/g, ' ').trim();
                  const r = e.getBoundingClientRect();
                  return dismissLabels.test(t) && r.width > 10 && r.height > 10;
                });
              for (const el of candidates) el.click();
            }"""
        )
    except Exception:
        pass
    page.wait_for_timeout(500)


def pc_scroll_to_org_website(page) -> None:
    try:
        page.evaluate(
            """() => {
              const el = [...document.querySelectorAll('*')].find(e =>
                /Organi[sz]ation website|组织网站|機構網站|机构网站|单位网站|單位網站/i.test((e.innerText || '').trim())
                && (e.innerText || '').length < 80);
              if (el) el.scrollIntoView({block: 'center'});
            }"""
        )
    except Exception:
        pass
    page.wait_for_timeout(800)


def pc_open_developer_details(page, account_id: str) -> bool:
    url = (
        f"https://play.google.com/console/u/0/developers/{account_id}"
        f"/account/developer-details"
    )
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except Exception as exc:
        log(f"  打开 Play 账号详情失败: {exc}")
        return False
    page.wait_for_timeout(2500)
    pc_dismiss_banners(page)
    pc_scroll_to_org_website(page)
    return True


def pc_is_verified(page) -> bool:
    return bool(PC_VERIFIED_RE.search(page_text(page, 8000)))


def _pc_click_by_labels(page, labels: list[str], *, exact: bool = True) -> bool:
    try:
        return bool(
            page.evaluate(
                """({labels, exact}) => {
                  const norm = s => (s || '').replace(/\\s+/g, ' ').trim();
                  const low = labels.map(l => l.toLowerCase());
                  const el = [...document.querySelectorAll('a,button,[role=button],span,div')]
                    .find(e => {
                      const t = norm(e.innerText).toLowerCase();
                      if (!t || t.length > 60) return false;
                      return exact ? low.includes(t) : low.some(l => t.includes(l));
                    });
                  if (!el) return false;
                  el.scrollIntoView({block: 'center'});
                  el.click();
                  return true;
                }""",
                {"labels": labels, "exact": exact},
            )
        )
    except Exception as exc:
        log(f"  点击 {labels[0]} 失败: {exc}")
        return False


def _pc_click_org_website_details(page) -> bool:
    """点击「Verify your organization's website」行旁边的 View details 按钮。

    页面上有多个 View details（官网、电话等），需要定位到包含
    organization/website 关键词的卡片/行，再点击其中的 View details。
    """
    try:
        return bool(
            page.evaluate(
                """() => {
                  const orgRe = /organi[sz]ation.?s? website|组织的?网站|機構的?網站|机构的?网站|单位网站|單位網站|官网/i;
                  const detailRe = /view details|查看详情|查看詳情/i;
                  // 找包含「organization website」的容器
                  const containers = [...document.querySelectorAll('div,section,li,tr')]
                    .filter(e => {
                      const t = (e.innerText || '').replace(/\\s+/g, ' ');
                      return orgRe.test(t) && t.length < 500;
                    })
                    .sort((a, b) => (a.innerText || '').length - (b.innerText || '').length);
                  for (const c of containers) {
                    const btn = [...c.querySelectorAll('a,button,[role=button],span')]
                      .find(e => {
                        const t = (e.innerText || '').replace(/\\s+/g, ' ').trim();
                        const r = e.getBoundingClientRect();
                        return detailRe.test(t) && r.width > 20 && r.height > 10;
                      });
                    if (btn) {
                      btn.scrollIntoView({block: 'center'});
                      btn.click();
                      return true;
                    }
                  }
                  return false;
                }"""
            )
        )
    except Exception as exc:
        log(f"  点击官网验证行 View details 失败: {exc}")
        return False


def pc_click_send_request(page) -> bool:
    for _ in range(3):
        if _pc_click_by_labels(page, PC_SEND_LABELS, exact=True):
            log("  已点 Send verification request / 发送验证请求")
            return True
        page.wait_for_timeout(700)
    return False


def pc_route_via_home(page, account_id: str) -> bool:
    """兜底：按文档从 home → View details → Verify website 进到验证流程。"""
    url = f"https://play.google.com/console/u/0/developers/{account_id}/home"
    try:
        page.goto(url, wait_until="domcontentloaded", timeout=60000)
    except Exception as exc:
        log(f"  打开 Play home 失败: {exc}")
        return False
    page.wait_for_timeout(2500)
    pc_dismiss_banners(page)
    # "View details →" 按钮文本带箭头，用包含匹配；
    # 页面上有多个 View details，优先点「官网验证」行旁边的那个。
    if _pc_click_org_website_details(page):
        log("  已点 View details（官网验证行）")
        page.wait_for_timeout(2500)
    if _pc_click_by_labels(page, PC_VERIFY_WEBSITE_LABELS, exact=False):
        log("  已点 Verify website")
        page.wait_for_timeout(2500)
    pc_scroll_to_org_website(page)
    return True


def pc_go_home(page, account_id: str) -> None:
    """验证完成后按文档回到 Home 页面（点左侧 Home，失败则直接导航）。"""
    if _pc_click_by_labels(page, ["Home", "主页", "首页", "主頁"], exact=True):
        log("  已点左侧 Home")
        page.wait_for_timeout(1500)
    url = (page.url or "").lower()
    if "/home" not in url:
        try:
            page.goto(
                f"https://play.google.com/console/u/0/developers/{account_id}/home",
                wait_until="domcontentloaded",
                timeout=60000,
            )
            page.wait_for_timeout(1200)
            log("  已回到 Home 页面")
        except Exception as exc:
            log(f"  回 Home 失败: {exc}")
    else:
        log("  已回到 Home 页面")


def pc_wait_verified(page, timeout_s: float = 90.0) -> str:
    deadline = time.time() + timeout_s
    last_log = 0.0
    while time.time() < deadline:
        blob = page_text(page, 8000)
        if PC_VERIFIED_RE.search(blob):
            return "已验证"
        if PC_FAIL_RE.search(blob):
            return "失败:PlayConsole验证未通过"
        now = time.time()
        if now - last_log >= 4:
            log("  …Play Console 正在验证官网")
            last_log = now
        page.wait_for_timeout(1500)
    return "失败:PlayConsole等待WebsiteVerified超时"


PC_VERIFY_WEBSITE_BTN_LABELS = ["Verify website", "验证网站", "驗證網站"]


def pc_click_verify_website_btn(page) -> bool:
    """点击 website-verification/details 页的蓝色「Verify website」按钮。"""
    for _ in range(3):
        if _pc_click_by_labels(page, PC_VERIFY_WEBSITE_BTN_LABELS, exact=False):
            log("  已点 Verify website 按钮")
            return True
        page.wait_for_timeout(700)
    return False


def verify_in_play_console(page, item: VerifyItem) -> str:
    """文档第二步：在 Play Console 发起官网验证请求并等待 Website verified。

    完整流程（对应文档 image5~image9）：
      developers → 点公司名 → home 页
      → 点 View details（官网验证行）→ website-verification/details 页
      → 点 Verify website → developer-details 页
      → 点 Send verification request → 等待 Website verified → 回到 home
    """
    log(f"  ▶ Play Console 官网验证: {item.window_name}")
    try:
        page.goto(PLAY_DEVELOPERS_URL, wait_until="domcontentloaded", timeout=60000)
    except Exception as exc:
        return f"失败:打开PlayConsole失败({exc})"
    page.wait_for_timeout(2500)
    pc_dismiss_banners(page)

    account_id = pc_resolve_account_id(page)
    if not account_id:
        if is_login_wall(page):
            return "失败:PlayConsole未登录"
        return "失败:PlayConsole未选到开发者账号"
    log(f"  Play 开发者账号ID: {account_id}")

    # ── 按文档流程：先走 home → View details → Verify website ──
    home_url = f"https://play.google.com/console/u/0/developers/{account_id}/home"
    try:
        page.goto(home_url, wait_until="domcontentloaded", timeout=60000)
    except Exception as exc:
        log(f"  打开 Play home 失败: {exc}")
        return "失败:打不开PlayConsole首页"
    page.wait_for_timeout(2500)
    pc_dismiss_banners(page)

    if pc_is_verified(page):
        return "已验证"

    # image6: 点「Verify your organization's website」行的 View details
    # 不能退回到「第一个 View details」：那可能是电话号码等其它任务行。
    if _pc_click_org_website_details(page):
        log("  已点 View details（官网验证行）")
        page.wait_for_timeout(2500)
    else:
        log("  home 页没有官网验证任务（可能已验证），直接检查 developer-details")

    if pc_is_verified(page):
        pc_go_home(page, account_id)
        return "已验证"

    # image7: website-verification/details 页，点蓝色「Verify website」按钮
    cur_url = (page.url or "").lower()
    if "website-verification" in cur_url or "verify" in page_text(page, 3000).lower():
        if pc_click_verify_website_btn(page):
            page.wait_for_timeout(2500)

    if pc_is_verified(page):
        pc_go_home(page, account_id)
        return "已验证"

    # image8: developer-details 页，点「Send verification request」
    # 如果前面的 Verify website 已经导航到 developer-details，直接找按钮
    if not pc_click_send_request(page):
        # 兜底：直接打开 developer-details
        log("  当前页未找到 Send verification request，直接打开账号详情页")
        if not pc_open_developer_details(page, account_id):
            return "失败:打不开PlayConsole账号详情页"
        if pc_is_verified(page):
            pc_go_home(page, account_id)
            return "已验证"
        if not pc_click_send_request(page):
            return "失败:找不到SendVerificationRequest按钮"

    # image9: 等待 Website verified
    result = pc_wait_verified(page, timeout_s=90)
    if result.startswith("已验证"):
        pc_go_home(page, account_id)
    return result


def run_check(items: list[VerifyItem]) -> int:
    log(f"只检查官网文件，共 {len(items)} 个")
    missing = 0
    for item in items:
        ok_local, local_info = read_local_token(item.local_file, item.google_name)
        if not ok_local:
            log(f"  {item.window_name}  本地文件异常  {local_info}")
        ok, detail = check_live(item.site_url, item.google_name)
        mark = "已在线上" if ok else "未放置"
        log(f"  {item.window_name}  {mark}  {detail}")
        if not ok:
            missing += 1
            if item.local_file:
                log(f"    本地文件: {item.local_file.relative_to(DOWNLOAD_DIR)}，上传时改名为 {item.google_name}")
    log(f"检查结束: 线上 {len(items) - missing}，未放置 {missing}")
    return 0 if missing == 0 else 1


def run_batch(
    *,
    only: list[str] | None = None,
    force: bool = False,
    limit: int | None = None,
    check_only: bool = False,
) -> int:
    setup_file_logging()
    set_bit_logger(log)
    log("=" * 60)
    log("GSC 官网验证 — 开始")

    wb, ws, cols, items = load_verify_rows(XLSX_PATH, force=force, only=only)
    if limit is not None:
        items = items[: max(0, limit)]
    if not items:
        log("没有待验证账号。需要「状态」以「成功」开头，且「验证」列为空或失败。")
        return 0
    if check_only:
        return run_check(items)
    if not ensure_workbook_writable(XLSX_PATH):
        log("账号表无法写入，退出。请关闭 WPS/Excel 中的账号表后重跑")
        return 1

    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    log(f"待验证 {len(items)} 个账号")
    profiles = get_profile_list()
    ok_n = fail_n = 0

    with sync_playwright() as playwright:
        for index, item in enumerate(items, 1):
            log("-" * 40)
            log(f"[{index}/{len(items)}] {item.window_name}")
            # ① 验证前把关：本地文件有效 + 官网在线文件一致（不开浏览器）
            ok_pre, detail = validate_before_verify(item)
            if not ok_pre:
                status = f"失败:{detail}"
                log(f"  {detail}")
                if detail.startswith("官网首页"):
                    log("  请先让建站方修复网站，首页能正常打开后再上传验证文件并重跑")
                elif item.local_file:
                    log(
                        f"  请把 {item.local_file.relative_to(DOWNLOAD_DIR)} "
                        f"按 {item.google_name} 上传到网站根目录后再跑"
                    )
                write_verify(wb, ws, XLSX_PATH, cols["v"], item.row, status)
                fail_n += 1
                continue

            log(f"  验证文件已在线上: {detail}")
            pid = None
            browser = None
            page = None
            status = "失败:未知"
            try:
                port, pid = ensure_window_port(item.window_name, profiles=profiles)
                browser = playwright.chromium.connect_over_cdp(f"http://127.0.0.1:{port}")
                context = browser.contexts[0] if browser.contexts else browser.new_context()
                page = context.new_page()
                # ② Search Console：注册/确认官网所有权（Play Console 的前置条件）
                sc_status = verify_in_console(page, item)
                log(f"  Search Console 结果: {sc_status}")
                if sc_status.startswith("失败") and not _retry_verify_round(sc_status):
                    log("  未进入验证页，跳过 Play Console，继续下一个账号")
                    status = sc_status
                else:
                    pc_status = verify_in_play_console(page, item)
                    if pc_status.startswith("已验证"):
                        status = pc_status
                    else:
                        status = f"{pc_status}｜SC:{sc_status}"
            except Exception as exc:
                status = f"失败:{exc}"
                log_exc(f"  ❌ 异常: {exc}")
            finally:
                if page is not None and not status.startswith("已验证"):
                    save_error_screenshot(page, item.window_name, status)
                if browser is not None:
                    try:
                        browser.close()
                    except Exception:
                        pass
                if pid:
                    close_window(pid)

            try:
                write_verify(wb, ws, XLSX_PATH, cols["v"], item.row, status)
            except Exception:
                log_exc(f"  {item.window_name} 回写验证异常，继续下一个")
                status = status if status.startswith("失败") else f"失败:{status}"
            if status.startswith("已验证"):
                ok_n += 1
                log(f"  ✅ {status}")
            else:
                fail_n += 1
                log(f"  结果: {status}")
            log(f"  本账号结束: {status}（{index}/{len(items)}），继续下一个")

    log("=" * 60)
    log(f"结束: 已验证 {ok_n}，其它 {fail_n}")
    return 0 if fail_n == 0 else 1


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="GSC 官网验证：检查验证文件并点击 VERIFY")
    parser.add_argument("--only", nargs="+", metavar="WINDOW", help="只跑指定窗口名（可多个）")
    parser.add_argument("--force", action="store_true", help="「验证」列已经是已验证时也重跑")
    parser.add_argument("--limit", type=int, default=None, help="最多处理 N 个")
    parser.add_argument("--check", action="store_true", help="只检查验证文件是否已在官网，不打开浏览器")
    args = parser.parse_args(argv)
    return run_batch(
        only=args.only,
        force=args.force,
        limit=args.limit,
        check_only=args.check,
    )


if __name__ == "__main__":
    raise SystemExit(main())
