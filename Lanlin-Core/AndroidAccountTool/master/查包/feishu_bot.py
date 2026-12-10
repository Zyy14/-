#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""查包用的飞书应用机器人：往群里发卡片、更新已发的卡片。

在仓库 src/feishu 的 FeishuClient 上扩展，鉴权和请求仍走它，查包专用的方法只放在这里。
凭证和群 ID 读 查包/.env：FEISHU_APP_ID、FEISHU_APP_SECRET、CHABAO_FEISHU_CHAT_ID。
"""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"
sys.path.insert(0, str(BASE_DIR.parent / "src"))

from feishu import FeishuClient  # noqa: E402
from feishu.config import FeishuConfig  # noqa: E402


class ChabaoBot(FeishuClient):
    def send_chat_card(self, chat_id: str, card: dict[str, Any]) -> str:
        """以应用机器人身份往群里发一张卡片，返回 message_id。机器人需已在群里。"""
        payload = self._request(
            "POST",
            "/im/v1/messages",
            params={"receive_id_type": "chat_id"},
            body={
                "receive_id": chat_id,
                "msg_type": "interactive",
                "content": json.dumps(card, ensure_ascii=False),
            },
        )
        return str(payload.get("data", {}).get("message_id", ""))

    def update_chat_card(self, message_id: str, card: dict[str, Any]) -> None:
        """更新机器人发过的卡片。卡片发送时 config 需带 update_multi=true，14 天内可改。"""
        self._request(
            "PATCH",
            f"/im/v1/messages/{message_id}",
            body={"content": json.dumps(card, ensure_ascii=False)},
        )


def make_bot() -> ChabaoBot:
    config = FeishuConfig.from_env(ENV_FILE)
    config.validate()
    return ChabaoBot(config.app_id, config.app_secret)


def chat_id() -> str:
    value = os.environ.get("CHABAO_FEISHU_CHAT_ID", "").strip()
    if not value:
        raise RuntimeError("未配置 CHABAO_FEISHU_CHAT_ID（查包/.env）")
    return value
