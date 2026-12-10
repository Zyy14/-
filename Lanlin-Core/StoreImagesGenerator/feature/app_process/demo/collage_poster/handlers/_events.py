"""Optional structured fallback events shared by standalone-safe handlers."""

from __future__ import annotations

import json
from typing import Any


def emit_fallback(ctx, step_id: str, code: str, fallback: str, detail: Any = "") -> None:
    options = getattr(ctx, "options", None)
    sink = options.get("event_sink") if isinstance(options, dict) else None
    if not callable(sink):
        return
    payload = {
        "stage": str(step_id), "code": str(code), "retryable": False,
        "message": str(detail), "fallback": str(fallback),
    }
    sink(json.loads(json.dumps(payload, ensure_ascii=False, allow_nan=False)))
