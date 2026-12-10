"""飞书群自定义机器人（Webhook）— SOS 单向推送。"""

from __future__ import annotations

import json
import os
import urllib.error
import urllib.request
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[1]
WEBHOOK_FILE = PROJECT_ROOT / "data" / "feishu_sos_webhook.txt"


def webhook_url() -> str:
    env = (os.environ.get("FEISHU_SOS_WEBHOOK") or "").strip()
    if env:
        return env
    if WEBHOOK_FILE.is_file():
        return WEBHOOK_FILE.read_text(encoding="utf-8").strip()
    return ""


def save_webhook(url: str) -> None:
    WEBHOOK_FILE.parent.mkdir(parents=True, exist_ok=True)
    WEBHOOK_FILE.write_text(url.strip() + "\n", encoding="utf-8")


def push_text(text: str, title: str = "SOS 支援") -> dict:
    """推送到飞书群。返回 {ok, detail}。"""
    url = webhook_url()
    if not url:
        return {"ok": False, "detail": "未配置飞书 Webhook"}
    body = {
        "msg_type": "text",
        "content": {
            "text": f"【{title}】\n{text}",
        },
    }
    data = json.dumps(body, ensure_ascii=False).encode("utf-8")
    req = urllib.request.Request(
        url,
        data=data,
        headers={"Content-Type": "application/json; charset=utf-8"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            try:
                parsed = json.loads(raw) if raw else {}
            except json.JSONDecodeError:
                parsed = {"raw": raw}
            code = parsed.get("code", parsed.get("StatusCode"))
            if code not in (None, 0, "0"):
                return {"ok": False, "detail": raw or str(parsed)}
            return {"ok": True, "detail": raw or "ok"}
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace") if exc.fp else str(exc)
        return {"ok": False, "detail": detail or str(exc)}
    except Exception as exc:  # noqa: BLE001 — 推送失败不挡本地记录
        return {"ok": False, "detail": str(exc)}
