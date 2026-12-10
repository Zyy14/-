"""HTTP 日志等共用小工具。"""
from __future__ import annotations


def mask_bearer_token(token: str, *, prefix_len: int = 8) -> str:
    """Authorization Bearer 中 token 的脱敏显示。"""
    t = token.replace("Bearer ", "", 1).strip()
    if len(t) <= prefix_len:
        return t[:2] + "****"
    return t[:prefix_len] + "****"
