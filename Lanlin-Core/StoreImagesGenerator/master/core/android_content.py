"""JSON-safe normalization for Android titles and chat overlays."""

from __future__ import annotations

import re
from typing import Any


_WORD_RE = re.compile(r"[A-Za-z]+(?:'[A-Za-z]+)?")
_TITLE_FALLBACKS = ("Meet New People", "Find Your Match", "Make Real Connections")
_CHAT_FALLBACKS = (
    {"side": "left", "text": "Are you free tonight?", "has_image": False},
    {"side": "right", "text": "Yes, that sounds great.", "has_image": False},
    {"side": "left", "text": "I will send the details.", "has_image": True},
)


def _short_title(value: Any) -> str | None:
    words = _WORD_RE.findall(str(value or ""))
    if len(words) < 2:
        return None
    return " ".join(words[:4])


def normalize_title_candidates(value: Any) -> list[dict[str, Any]]:
    """Normalize title strings into 2-4-word English candidates with emphasis metadata."""
    values = value if isinstance(value, (list, tuple)) else [value]
    result: list[dict[str, Any]] = []
    seen: set[str] = set()
    for item in values:
        raw = item.get("text") if isinstance(item, dict) else item
        text = _short_title(raw)
        if not text or text in seen:
            continue
        seen.add(text)
        emphasis = item.get("emphasis_words", 1) if isinstance(item, dict) else 1
        try:
            emphasis = max(1, min(int(emphasis), len(text.split())))
        except (TypeError, ValueError):
            emphasis = 1
        result.append({"text": text, "emphasis_words": emphasis})
    if not result:
        result = [{"text": text, "emphasis_words": 1} for text in _TITLE_FALLBACKS]
    return result


def normalize_chat_copy(value: Any) -> dict[str, Any]:
    """Return a bounded, readable two-sided chat payload suitable for deterministic rendering."""
    raw_messages = value.get("messages") if isinstance(value, dict) else None
    messages: list[dict[str, Any]] = []
    if isinstance(raw_messages, (list, tuple)):
        for item in raw_messages[:4]:
            if not isinstance(item, dict):
                continue
            side = item.get("side")
            text = str(item.get("text") or "").strip()
            if side not in {"left", "right"} or not text:
                continue
            messages.append({
                "side": side,
                "text": text[:160],
                "has_image": bool(item.get("has_image", False)),
            })
    for fallback in _CHAT_FALLBACKS:
        if len(messages) >= 3:
            break
        messages.append(dict(fallback))
    return {"mode": "two_sided", "messages": messages[:4]}

