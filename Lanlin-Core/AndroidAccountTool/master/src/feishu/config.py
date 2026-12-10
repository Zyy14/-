from __future__ import annotations

import json
import os
from dataclasses import dataclass
from pathlib import Path

from dotenv import load_dotenv


@dataclass(frozen=True)
class FeishuConfig:
    app_id: str
    app_secret: str

    @classmethod
    def from_env(cls, env_file: str | Path = ".env") -> "FeishuConfig":
        load_dotenv(dotenv_path=env_file, override=False)
        return cls(
            app_id=os.environ.get("FEISHU_APP_ID", "").strip(),
            app_secret=os.environ.get("FEISHU_APP_SECRET", "").strip(),
        )

    def validate(self) -> None:
        if not self.app_id or not self.app_secret:
            raise ValueError("飞书未配置：请设置 FEISHU_APP_ID 和 FEISHU_APP_SECRET")


@dataclass(frozen=True)
class FeishuBotChannel:
    name: str
    webhook: str
    secret: str = ""
    is_active: bool = True


def load_bot_channels(
    config_file: str | Path = "config/feishu_bots.local.json",
    env_file: str | Path = ".env",
) -> list[FeishuBotChannel]:
    """Load the default env bot and additional local JSON channels."""
    load_dotenv(dotenv_path=env_file, override=False)
    channels: list[FeishuBotChannel] = []
    path = Path(config_file)
    if path.exists():
        payload = json.loads(path.read_text(encoding="utf-8"))
        raw_channels = payload.get("channels", [])
        if not isinstance(raw_channels, list):
            raise ValueError(f"{path} 的 channels 必须是数组")
        for item in raw_channels:
            if not isinstance(item, dict) or not str(item.get("webhook", "")).strip():
                raise ValueError(f"{path} 中的飞书机器人渠道必须包含 webhook")
            channels.append(
                FeishuBotChannel(
                    name=str(item.get("name", "unnamed")).strip() or "unnamed",
                    webhook=str(item["webhook"]).strip(),
                    secret=str(item.get("secret", "")).strip(),
                    is_active=bool(item.get("is_active", True)),
                )
            )

    # Named channels take precedence when a legacy env webhook duplicates one.
    default_webhook = (
        os.environ.get("FEISHU_WEBHOOK", "").strip()
        or os.environ.get("FEISHU_WEBHOOK_URL", "").strip()
    )
    if default_webhook:
        channels.append(
            FeishuBotChannel(
                name="default",
                webhook=default_webhook,
                secret=os.environ.get("FEISHU_SECRET", "").strip(),
            )
        )

    unique: list[FeishuBotChannel] = []
    seen: set[str] = set()
    for channel in channels:
        if channel.webhook not in seen:
            unique.append(channel)
            seen.add(channel.webhook)
    return unique
