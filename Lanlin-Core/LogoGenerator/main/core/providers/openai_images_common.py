"""OpenAI Images API（generations / edits）共用的响应解析与日志脱敏。"""
from __future__ import annotations

import base64
import copy
from typing import Any

import httpx


def sanitize_images_response_for_log(data: dict[str, Any]) -> dict[str, Any]:
    s = copy.deepcopy(data)
    for item in s.get("data") or []:
        if not isinstance(item, dict):
            continue
        b64 = item.get("b64_json")
        if isinstance(b64, str) and len(b64) > 80:
            item["b64_json"] = f"<base64 {len(b64)} chars>"
    return s


def parse_images_response_to_bytes(data: dict[str, Any]) -> list[bytes]:
    """解析 ``{ "data": [ { "b64_json"|"url" }, ... ] }``。"""
    out: list[bytes] = []
    for item in data.get("data") or []:
        if not isinstance(item, dict):
            continue
        b64 = item.get("b64_json")
        if b64:
            out.append(base64.b64decode(b64))
            continue
        image_url = item.get("url")
        if image_url:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=180.0)) as c2:
                r2 = c2.get(image_url)
                r2.raise_for_status()
                out.append(r2.content)
    return out
