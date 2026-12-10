#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""从飞书「安卓火箭 · 应用研发原料池」读出审核状态为「已提审」的窗口名。只读，不往飞书写任何数据。

读表用 lark-cli 的用户身份（--as user），不依赖应用对这张表的权限。
lark-cli 登录过期时读表会失败，重新执行 `lark-cli auth login` 即可。
发群卡片见 feishu_bot.py。

用法：
  python3 feishu_accounts.py   打印本次会查的窗口名
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
OUT_DIR = BASE_DIR / "output"

BASE_TOKEN = "IfpebbbH1aBXWLslcJNc2jM2nHb"
TABLE_ID = "tblFHsqanOV6jUpI"
WINDOW_FIELD = "账号"
STATUS_FIELD = "审核状态"
STATUS_VALUE = "已提审"
PAGE_LIMIT = 2000
RETRY_WAITS = (0, 15, 45)


def lark_cli() -> str:
    path = os.environ.get("LARK_CLI") or shutil.which("lark-cli")
    if not path:
        raise RuntimeError("找不到 lark-cli，请确认已安装，或设置 LARK_CLI 为它的完整路径")
    return path


def _values(value) -> list[str]:
    if value is None:
        return []
    if isinstance(value, list):
        return [v for item in value for v in _values(item)]
    if isinstance(value, dict):
        for key in ("text", "name", "value"):
            if value.get(key):
                return _values(value[key])
        return []
    return [part for part in re.split(r"[、,，\s]+", str(value).strip()) if part]


def _list_page(cli: str, offset: int, out: Path) -> dict:
    cmd = [
        cli, "base", "+record-list",
        "--base-token", BASE_TOKEN, "--table-id", TABLE_ID,
        "--filter-json", json.dumps(
            {"logic": "and", "conditions": [[STATUS_FIELD, "intersects", [STATUS_VALUE]]]},
            ensure_ascii=False,
        ),
        "--field-id", WINDOW_FIELD, "--field-id", STATUS_FIELD,
        "--limit", str(PAGE_LIMIT), "--offset", str(offset),
        "--format", "ndjson", "--output", str(out), "--as", "user",
    ]
    proc = subprocess.run(cmd, capture_output=True, text=True, timeout=120, cwd=BASE_DIR)
    try:
        summary = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError:
        summary = {}
    if proc.returncode != 0 or summary.get("ok") is False or "records_count" not in summary:
        _save_error(proc)
        raise RuntimeError(f"lark-cli 读表失败: {_error_text(proc, summary)}")
    return summary


def _error_text(proc: subprocess.CompletedProcess, summary: dict) -> str:
    err = summary.get("error")
    if isinstance(err, dict):
        parts = [str(err.get(k)) for k in ("code", "type", "message", "msg", "hint") if err.get(k)]
        if parts:
            return " ".join(parts)[:300]
    if err:
        return str(err)[:300]
    text = " ".join((proc.stderr or proc.stdout or "").split())
    return (text or f"退出码 {proc.returncode}")[:300]


def _save_error(proc: subprocess.CompletedProcess) -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d %H:%M:%S")
    with open(OUT_DIR / "lark-cli-error.log", "a", encoding="utf-8") as fp:
        fp.write(f"===== {stamp} 退出码 {proc.returncode}\n--- stdout\n{proc.stdout}\n--- stderr\n{proc.stderr}\n")


def fetch_submitted_windows() -> list[str]:
    last: Exception | None = None
    for wait in RETRY_WAITS:
        if wait:
            print(f"lark-cli 读表失败，{wait} 秒后重试: {last}", flush=True)
            time.sleep(wait)
        try:
            return _fetch_once()
        except (RuntimeError, subprocess.TimeoutExpired) as e:
            last = e
    raise RuntimeError(str(last))


def _fetch_once() -> list[str]:
    cli = lark_cli()
    windows: list[str] = []
    # lark-cli 只允许 --output 写在工作目录、/tmp 或 ~/files 下，系统 TMPDIR 会被拒
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix=".feishu-", dir=OUT_DIR) as tmp:
        offset = 0
        while True:
            out = Path(tmp) / f"page_{offset}.ndjson"
            summary = _list_page(cli, offset, out)
            for line in out.read_text(encoding="utf-8").splitlines():
                if not line.strip():
                    continue
                record = json.loads(line)
                if STATUS_VALUE not in _values(record.get(STATUS_FIELD)):
                    continue
                for name in _values(record.get(WINDOW_FIELD)):
                    if name not in windows:
                        windows.append(name)
            if not summary.get("has_more"):
                return windows
            offset += int(summary.get("records_count") or 0)


def main(argv: list[str] | None = None) -> int:
    argparse.ArgumentParser(description="读飞书表里已提审的窗口名（只读，lark-cli 用户身份）").parse_args(argv)
    windows = fetch_submitted_windows()
    print(f"已提审 {len(windows)} 个窗口")
    for name in windows:
        print(name)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
