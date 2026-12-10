"""中转站额度不足时的飞书通知。

只负责组消息、冷却和发送。判定「是不是额度不足」在 relay_pool.is_quota_exhausted。
通知是旁路：发送失败不向外抛。
"""
from __future__ import annotations

import logging
import threading
import time

logger = logging.getLogger(__name__)

COOLDOWN_SECONDS = 60 * 60

_lock = threading.Lock()
_last_sent: dict[tuple[str, str, str], float] = {}
_sender = None


def reset_for_tests() -> None:
    """清空冷却和测试用发送回调。"""
    global _sender
    with _lock:
        _last_sent.clear()
        _sender = None


def set_sender_for_tests(fn) -> None:
    """注入同步发送回调。注入后不走守护线程、不访问网络。"""
    global _sender
    _sender = fn


def _key_hint(api_key: str) -> str:
    key = api_key or ""
    if len(key) >= 4:
        return key[-4:]
    return ""


def _summary(err: object, api_key: str) -> str:
    text = str(err).replace("\n", " ")
    if api_key and api_key in text:
        text = text.replace(api_key, "…")
    if len(text) > 200:
        text = text[:200]
    return text


def _format(pool_label: str, cred, err: object) -> str:
    hint = _key_hint(getattr(cred, "api_key", "") or "")
    shown = hint or "已配置"
    label = getattr(cred, "label", "") or ""
    base = getattr(cred, "api_base", "") or ""
    return (
        "中转站额度不足\n"
        f"分组：{pool_label or '未命名'}\n"
        f"站点：{base}\n"
        f"凭据：{label}（{shown}）\n"
        f"摘要：{_summary(err, getattr(cred, 'api_key', '') or '')}"
    )


def _safe_default(text: str) -> None:
    try:
        from core.feishu_notify import send

        send(text)
    except Exception:  # noqa: BLE001 — 通知失败不能影响生成
        logger.warning("额度通知发送失败（已忽略）", exc_info=True)


def notify_quota_exhausted(pool_label: str, cred, err: object) -> None:
    """同一把 Key 在冷却期内只发一次。注入回调时同步调用，否则丢给守护线程。"""
    hint = _key_hint(getattr(cred, "api_key", "") or "")
    key = (pool_label or "", getattr(cred, "api_base", "") or "", hint)
    now = time.monotonic()
    with _lock:
        last = _last_sent.get(key)
        if last is not None and now - last < COOLDOWN_SECONDS:
            return
        _last_sent[key] = now
        sender = _sender
    text = _format(pool_label, cred, err)
    if sender is not None:
        try:
            sender(text)
        except Exception:  # noqa: BLE001 — 测试回调或发送失败都不外抛
            logger.warning("额度通知发送失败（已忽略）", exc_info=True)
        return
    threading.Thread(target=_safe_default, args=(text,), daemon=True).start()
