from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import urllib.error
import urllib.request
from typing import Any, Callable

from .config import FeishuBotChannel


class FeishuBotError(RuntimeError):
    """A custom bot webhook request failed."""


class FeishuBot:
    def __init__(
        self,
        webhook: str,
        secret: str = "",
        *,
        timeout: float = 10.0,
        opener: Callable[..., Any] | None = None,
    ) -> None:
        if not webhook.strip():
            raise ValueError("飞书机器人 webhook 不能为空")
        self.webhook = webhook.strip()
        self.secret = secret.strip()
        self.timeout = timeout
        self._opener = opener or urllib.request.urlopen

    @classmethod
    def from_channel(cls, channel: FeishuBotChannel) -> "FeishuBot":
        return cls(channel.webhook, channel.secret)

    def send_text(self, text: str) -> dict[str, Any]:
        return self.send_payload(
            {"msg_type": "text", "content": {"text": text}}
        )

    def send_card(
        self,
        title: str,
        markdown: str,
        *,
        color: str = "blue",
    ) -> dict[str, Any]:
        return self.send_payload(
            {
                "msg_type": "interactive",
                "card": {
                    "schema": "2.0",
                    "header": {
                        "title": {"tag": "plain_text", "content": title},
                        "template": color,
                    },
                    "body": {
                        "elements": [{"tag": "markdown", "content": markdown}]
                    },
                },
            }
        )

    def send_payload(self, payload: dict[str, Any]) -> dict[str, Any]:
        body = dict(payload)
        if self.secret:
            timestamp = str(int(time.time()))
            body["timestamp"] = timestamp
            body["sign"] = self.generate_sign(timestamp, self.secret)
        request = urllib.request.Request(
            self.webhook,
            method="POST",
            headers={"Content-Type": "application/json; charset=utf-8"},
            data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        )
        try:
            with self._opener(request, timeout=self.timeout) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            raw = exc.read().decode("utf-8", errors="replace")
            raise FeishuBotError(f"飞书机器人 HTTP {exc.code}: {raw[:500]}") from exc
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
            raise FeishuBotError(f"飞书机器人请求失败: {exc}") from exc
        code = result.get("code", result.get("StatusCode", -1))
        if code != 0:
            raise FeishuBotError(f"飞书机器人返回错误: {result}")
        return result

    @staticmethod
    def generate_sign(timestamp: str, secret: str) -> str:
        string_to_sign = f"{timestamp}\n{secret}"
        digest = hmac.new(
            string_to_sign.encode("utf-8"), digestmod=hashlib.sha256
        ).digest()
        return base64.b64encode(digest).decode("utf-8")
