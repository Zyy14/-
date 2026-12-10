"""AI provider 通用「多凭据轮换 + 指数退避 + moderation 短路」骨架。

全仓库多处（OpenAI 生图、Gemini 生图、OpenAI/Gemini 文本理解）都需要同一套逻辑：
按凭据列表逐个尝试，每个凭据内部快重试若干次，某个凭据的快重试全部耗尽（技术性失败）
就切下一个凭据；一旦遇到内容安全拦截（moderation），立即向上抛，不重试不换凭据；
全部凭据耗尽才判该 provider 整体失败。本模块把这套骨架抽出来写一次，具体 provider
只需提供「怎么读凭据」的环境变量前缀和「单次怎么调」的回调。
"""
from __future__ import annotations

import logging
import os
import random
import re
import time
from dataclasses import dataclass
from typing import Callable, TypeVar

from core.ai_providers.errors import AIGenerationError, ModerationBlocked
from core.ai_providers.quota_notify import notify_quota_exhausted

T = TypeVar("T")
logger = logging.getLogger(__name__)


def normalize_gemini_base_url(api_base: str) -> str:
    """去掉 Gemini 中转站 base 上误加的 OpenAI 风格 `/v1` 后缀。

    google-genai SDK 会在 `base_url` 后拼接 `/v1beta/models/{model}:generateContent`。
    若把 OpenAI 兼容地址（`https://host/v1`）原样塞进去，实际请求会变成
    `/v1/v1beta/...` 然后 404。
    """
    base = (api_base or "").strip().rstrip("/")
    if base.lower().endswith("/v1"):
        stripped = base[:-3].rstrip("/")
        logger.warning(
            "Gemini api_base 以 /v1 结尾（OpenAI 兼容路径），已自动去掉以免请求打到 /v1/v1beta：%s → %s",
            base,
            stripped,
        )
        return stripped
    return base


@dataclass(frozen=True)
class RelayCredential:
    """一对中转站凭据。"""

    api_key: str
    api_base: str
    label: str = ""


def load_credentials_from_env(prefix: str) -> list[RelayCredential]:
    """按 `{prefix}_API_KEY[_2|_3]` / `{prefix}_API_BASE[_2|_3]` 组装凭据列表。

    - 第 1 对恒为主凭据；未配 key 时返回空列表（上游据此判该 provider 未配置）。
    - 第 2、3 对仅在其 `KEY_N` 非空时纳入；`BASE_N` 为空则沿用第 1 对 base
      （同渠道换 key 场景）。
    - 每次调用都直接读 `os.environ`（不做模块级缓存），便于测试
      `monkeypatch.setenv`/`delenv` 后立即生效、也便于热更新。
    """
    key1 = os.environ.get(f"{prefix}_API_KEY", "").strip()
    base1 = os.environ.get(f"{prefix}_API_BASE", "").strip()
    if not key1:
        return []
    creds: list[RelayCredential] = [RelayCredential(api_key=key1, api_base=base1)]
    for n in (2, 3):
        key_n = os.environ.get(f"{prefix}_API_KEY_{n}", "").strip()
        if not key_n:
            continue
        base_n = os.environ.get(f"{prefix}_API_BASE_{n}", "").strip() or base1
        creds.append(RelayCredential(api_key=key_n, api_base=base_n))
    total = len(creds)
    return [
        RelayCredential(api_key=c.api_key, api_base=c.api_base, label=f"凭据{i}/{total}")
        for i, c in enumerate(creds, start=1)
    ]


_HTTP_400 = re.compile(r"(?<!\d)400(?!\d)")
_HTTP_403 = re.compile(r"(?<!\d)403(?!\d)")


def _exc_text(err: object) -> str:
    if isinstance(err, BaseException):
        return f"{type(err).__name__}: {err}".lower()
    return str(err).lower()


def is_quota_exhausted(err: object) -> bool:
    """账单额度用尽。普通 400 / 鉴权 403 不是这一种。"""
    msg = _exc_text(err)
    return "insufficient_user_quota" in msg or "额度不足" in msg


def is_fatal_relay_error(err: object) -> bool:
    """同凭据重试无意义：协议/参数 400、鉴权或账单额度 403。

    aaai 不认 `HARM_CATEGORY_IMAGE_*` 会直接 400；dmxapi 额度不足是 403。
    睡几秒再打同一 key 既不会改 protobuf，也不会充值。
    """
    msg = _exc_text(err)
    if is_quota_exhausted(err):
        return True
    if "invalid_argument" in msg:
        return True
    return bool(_HTTP_400.search(msg) or _HTTP_403.search(msg))


def is_rate_limit_error(err: object) -> bool:
    """真频率限制（429 / RESOURCE_EXHAUSTED），不含账单额度不足。"""
    if is_fatal_relay_error(err):
        return False
    msg = _exc_text(err)
    return "429" in msg or "resource_exhausted" in msg


class RelayPool:
    """按凭据列表轮换调用，内含指数退避重试与 moderation 短路。"""

    def __init__(
        self,
        credentials: list[RelayCredential],
        *,
        max_retries: int = 2,
        backoff_base: float = 1.5,
        pool_label: str = "",
    ) -> None:
        self._credentials = credentials
        self._max_retries = max_retries
        self._backoff_base = backoff_base
        self.pool_label = pool_label

    def run(self, attempt: Callable[[RelayCredential], T]) -> T:
        """依次尝试每个凭据；`ModerationBlocked` 立即向上抛；全部耗尽抛 `AIGenerationError`。"""
        if not self._credentials:
            raise AIGenerationError("未配置任何中转站凭据")
        last_err = "未知错误"
        for cred in self._credentials:
            for i in range(self._max_retries + 1):
                try:
                    return attempt(cred)
                except ModerationBlocked:
                    raise
                except Exception as exc:  # noqa: BLE001 - 收窄到 last_err 摘要，交给外层判定
                    last_err = f"{type(exc).__name__}: {str(exc)[:200]}"
                    if is_fatal_relay_error(exc):
                        logger.warning(
                            "中转站 %s 确定性失败，跳过同凭据重试：%s",
                            cred.label or cred.api_base,
                            last_err,
                        )
                        if is_quota_exhausted(exc):
                            try:
                                notify_quota_exhausted(self.pool_label, cred, exc)
                            except Exception:  # noqa: BLE001 — 通知不能打断换站
                                logger.warning("额度通知失败（已忽略）", exc_info=True)
                        break
                    if i < self._max_retries:
                        delay = self._backoff_base * (2**i) + random.uniform(0.1, 0.5)
                        time.sleep(delay)
        raise AIGenerationError(f"AI 生成失败：{last_err}")
