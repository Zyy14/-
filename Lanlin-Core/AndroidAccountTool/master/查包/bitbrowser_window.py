#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
比特浏览器：按窗口名查找 / 打开 / 关闭（全量不漏页）。

其它脚本直接复用本文件，不要各自再写 /browser/list 分页：

    from bitbrowser_window import get_profile_list, ensure_window_port, close_window

    profiles = get_profile_list()                 # 全量 {窗口名: profile_id}
    port, pid = ensure_window_port("GG-T140", profiles=profiles)
    # ... Playwright: connect_over_cdp(f"http://127.0.0.1:{port}")
    close_window(pid)

要点（踩坑记录，勿改坏）：
1. /browser/list 分页从 page=0 开始；从 1 开始会漏掉第 0 页（约 50 个）
2. pageSize 不要用 100（会截断/乱序漏窗）；固定 50
3. 不要用 totalNum 提前截断；一直翻到空页，再与 totalNum 对账
4. 全量未命中时，用 name=窗口名 精确查询兜底（不依赖分页）
"""

from __future__ import annotations

import argparse
import json
import os
import re
import socket
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Callable

BIT_API_PORT = 54345
BIT_API_BASE = f"http://127.0.0.1:{BIT_API_PORT}"

# pageSize=50：实测 100 会漏最新窗口；50 稳定
_LIST_PAGE_SIZE = 50
# 200 页 × 50 ≈ 1 万窗口；超过时仍靠「空页停止」+ 按名查询兜底
_LIST_MAX_PAGES = 200
# /browser/list 在近千个窗口时单页实测 1~2s，比特刚启动/同步时更慢；8s 默认会超时
_LIST_TIMEOUT = 30
_LIST_RETRIES = 2

LogFn = Callable[[str], None]


class BitBrowserApiError(RuntimeError):
    """比特本地 API 通了，但返回 success=false（如云端证书过期、未登录），不是窗口不存在。"""


def _api_failure(res: dict) -> BitBrowserApiError:
    return BitBrowserApiError(f"比特接口返回失败：{res.get('msg') or res}")


def _default_log(msg: str) -> None:
    print(msg, flush=True)


_log: LogFn = _default_log


def set_logger(fn: LogFn | None) -> None:
    """可选：接入调用方日志（如 tax_info_apply.log）。"""
    global _log
    _log = fn or _default_log


def _api_key() -> str:
    """比特 Local API Token：环境变量优先，其次项目内 .bitbrowser_api_key。"""
    env = (os.environ.get("BITBROWSER_API_KEY") or "").strip()
    if env:
        return env
    p = Path(__file__).resolve().parent / ".bitbrowser_api_key"
    if p.exists():
        return p.read_text(encoding="utf-8").strip()
    return ""


def post_json(url: str, data: dict, timeout: int = 8, retries: int = 0) -> dict:
    """POST 比特 Local API。retries>0 时对超时/连接错误重试（指数退避）。"""
    body = json.dumps(data).encode("utf-8")
    headers = {"Content-Type": "application/json"}
    key = _api_key()
    if key:
        headers["x-api-key"] = key
    last_err: Exception | None = None
    for attempt in range(retries + 1):
        req = urllib.request.Request(
            url,
            data=body,
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except (socket.timeout, TimeoutError, urllib.error.URLError, ConnectionError) as e:
            last_err = e
            if attempt >= retries:
                break
            wait = 2.0 * (attempt + 1)
            _log(f"  比特 API 超时/连接失败（{e}），{wait:.0f}s 后重试 {attempt + 1}/{retries}")
            time.sleep(wait)
    assert last_err is not None
    raise last_err


def find_profile_id_by_name(window_name: str) -> str:
    """按窗口名精确查询（不依赖全量分页）。找不到返回空串。"""
    name = (window_name or "").strip()
    if not name:
        return ""
    try:
        res = post_json(
            f"{BIT_API_BASE}/browser/list",
            {"page": 0, "pageSize": _LIST_PAGE_SIZE, "name": name},
            timeout=_LIST_TIMEOUT,
            retries=_LIST_RETRIES,
        )
    except Exception as e:
        _log(f"  按名称查窗口失败: {e}")
        return ""
    if not res.get("success"):
        raise _api_failure(res)
    lst = (res.get("data") or {}).get("list") or []
    for item in lst:
        n = str(item.get("name") or "").strip()
        pid = str(item.get("id") or "").strip()
        if n == name and pid:
            return pid
    want = name.replace(" ", "")
    for item in lst:
        n = str(item.get("name") or "").strip()
        pid = str(item.get("id") or "").strip()
        if n.replace(" ", "") == want and pid:
            return pid
    return ""


def get_profile_list() -> dict[str, str]:
    """拉取全部比特配置：{窗口名: profile_id}。

    几百 / 上千个窗口也不会因分页漏掉（page 从 0 起，翻到空页）。
    """
    name_to_id: dict[str, str] = {}
    reported_total = 0
    max_pages = _LIST_MAX_PAGES
    page = 0
    while page < max_pages:
        res = post_json(
            f"{BIT_API_BASE}/browser/list",
            {"page": page, "pageSize": _LIST_PAGE_SIZE},
            timeout=_LIST_TIMEOUT,
            retries=_LIST_RETRIES,
        )
        if not res.get("success"):
            if page == 0:
                raise _api_failure(res)
            break
        data = res.get("data") or {}
        lst = data.get("list") or []
        if not lst:
            break
        reported_total = max(reported_total, int(data.get("totalNum") or 0))
        if reported_total > 0:
            # 按总量收紧上限，再多翻 2 页容错
            need = (reported_total + _LIST_PAGE_SIZE - 1) // _LIST_PAGE_SIZE + 2
            max_pages = min(_LIST_MAX_PAGES, need)
        for item in lst:
            name = str(item.get("name") or "").strip()
            pid = str(item.get("id") or "").strip()
            if name and pid:
                name_to_id[name] = pid
        page += 1

    got = len(name_to_id)
    if reported_total and got < reported_total:
        _log(
            f"警告: 比特配置库拉到 {got} 个，接口 totalNum={reported_total}，"
            f"可能仍有遗漏（重名也会导致 unique < total）；"
            f"单窗口将改用按名称精确查询兜底"
        )
    else:
        extra = f"（totalNum={reported_total}）" if reported_total else ""
        _log(f"比特配置库: {got} 个窗口{extra}")
    return name_to_id


def resolve_profile_id(
    window_name: str,
    profiles: dict[str, str] | None = None,
) -> str:
    """解析窗口名 → profile_id。

    顺序：全量 dict → 去空白宽松匹配 → 按名 API 精确查询。
    找到后会写回 profiles（若传入）。
    """
    name = (window_name or "").strip()
    if not name:
        return ""
    profiles = profiles if profiles is not None else {}

    pid = profiles.get(name) or ""
    if not pid:
        for n, i in profiles.items():
            if n.strip() == name:
                pid = i
                break
    if not pid:
        pid = find_profile_id_by_name(name)
        if pid:
            profiles[name] = pid
            _log(f"  全量列表未命中，按名称查到窗口: {name}")
    return pid


def get_running_windows(required: bool = False) -> dict[str, tuple[int, str]]:
    """已打开窗口：{窗口名: (cdp_port, profile_id)}。"""
    try:
        res = post_json(f"{BIT_API_BASE}/browser/ports", {})
    except Exception as e:
        if required:
            raise RuntimeError(f"比特 API 不可用: {e}") from e
        _log(f"  ⚠️ 比特 ports 接口失败: {e}")
        return {}
    if not res.get("success"):
        if required:
            raise RuntimeError(f"比特 API 失败: {res}")
        _log(f"  ⚠️ 比特 ports 失败: {res}")
        return {}
    data = res.get("data") or {}
    if not data:
        if required:
            raise RuntimeError("没有已打开的比特窗口")
        return {}

    windows: dict[str, tuple[int, str]] = {}
    for profile_id, port in data.items():
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/json")
            with urllib.request.urlopen(req, timeout=5) as resp:
                pages = json.loads(resp.read().decode("utf-8"))
            for p in pages:
                title = p.get("title", "")
                if "bitbrowser" not in (p.get("url") or ""):
                    continue
                m = re.match(r"\d+-(.+)-工作台", title)
                wname = m.group(1) if m else (
                    title.split("-")[1] if len(title.split("-")) >= 2 else None
                )
                if wname:
                    windows[wname] = (int(port), str(profile_id))
                    _log(f"发现窗口: {wname} (端口 {port})")
        except Exception as e:
            _log(f"警告: 端口 {port} 连接失败: {e}")
    return windows


def open_window(profile_id: str) -> int:
    """打开比特窗口，返回 CDP HTTP 端口。"""
    res = post_json(
        f"{BIT_API_BASE}/browser/open",
        {"id": profile_id},
        timeout=60,
    )
    if not res.get("success"):
        raise RuntimeError(f"打开窗口失败: {res}")
    http = (res.get("data") or {}).get("http") or ""
    if not http:
        raise RuntimeError(f"打开窗口无 http 端口: {res}")
    return int(str(http).split(":")[-1])


def close_window(profile_id: str) -> bool:
    """关闭比特窗口。"""
    try:
        res = post_json(
            f"{BIT_API_BASE}/browser/close",
            {"id": profile_id},
            timeout=30,
        )
        ok = bool(res.get("success"))
        short = (profile_id or "")[:8]
        _log(
            f"  {'✅' if ok else '⚠️'} 关闭窗口 profile={short}… → "
            f"{res.get('msg') or res.get('success')}"
        )
        return ok
    except Exception as e:
        _log(f"  ⚠️ 关闭窗口失败: {e}")
        return False


def ensure_window_port(
    window_name: str,
    *,
    profiles: dict[str, str] | None = None,
    running: dict[str, tuple[int, str]] | None = None,
    open_wait_s: float = 6.0,
) -> tuple[int, str]:
    """确保窗口已开，返回 (cdp_port, profile_id)。失败抛 RuntimeError。

    profiles 可为 None：则只走「按名精确查询」打开（适合单窗口场景）。
    """
    name = (window_name or "").strip()
    if not name:
        raise RuntimeError("窗口名为空")

    if profiles is None:
        profiles = {}

    running = running if running is not None else get_running_windows()
    if name in running:
        port, pid = running[name]
        _log(f"  窗口已打开: {name} @ {port}")
        return port, pid

    pid = resolve_profile_id(name, profiles)
    if not pid:
        hint = []
        key = "".join(ch for ch in name if ch.isalnum()).lower()
        for n in profiles:
            nk = "".join(ch for ch in n if ch.isalnum()).lower()
            if key and (key in nk or nk in key):
                hint.append(n)
        hint = sorted(hint)[:8]
        extra = f"；相近配置: {', '.join(hint)}" if hint else "；请确认比特里已创建同名窗口"
        raise RuntimeError(f"比特配置中未找到窗口「{name}」{extra}")

    _log(f"  正在打开比特窗口: {name}")
    port = open_window(pid)
    time.sleep(max(2.0, open_wait_s))

    deadline = time.time() + 20
    last_err = ""
    while time.time() < deadline:
        try:
            req = urllib.request.Request(f"http://127.0.0.1:{port}/json/version")
            with urllib.request.urlopen(req, timeout=3) as resp:
                resp.read()
            _log(f"  ✅ 已打开: {name} @ {port}")
            return port, pid
        except Exception as e:
            last_err = str(e)
            time.sleep(0.8)
    raise RuntimeError(f"窗口已调 open 但 CDP 未就绪: {name} @ {port} ({last_err})")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="比特浏览器：按窗口名查找/打开")
    parser.add_argument("--list", action="store_true", help="拉取全量配置并打印数量")
    parser.add_argument("--check", metavar="NAME", help="检查某窗口名是否存在")
    parser.add_argument("--open", metavar="NAME", help="打开指定窗口名")
    parser.add_argument("--close", metavar="NAME", help="关闭指定窗口名（需已在配置中）")
    args = parser.parse_args(argv)

    if args.list:
        m = get_profile_list()
        print(f"unique={len(m)}")
        return 0
    if args.check:
        pid = find_profile_id_by_name(args.check)
        if pid:
            print(f"OK {args.check} → {pid}")
            return 0
        print(f"MISSING {args.check}")
        return 1
    if args.open:
        port, pid = ensure_window_port(args.open, profiles={})
        print(f"opened {args.open} port={port} id={pid}")
        return 0
    if args.close:
        pid = find_profile_id_by_name(args.close)
        if not pid:
            print(f"MISSING {args.close}")
            return 1
        ok = close_window(pid)
        return 0 if ok else 1

    parser.print_help()
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
