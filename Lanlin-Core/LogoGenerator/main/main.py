"""
飞书图片生成机器人

通过可配置供应商（见 ``IMAGE_PROVIDER``）生成图片，飞书长连接收发消息。

启动方式:
    cp .env.example .env
    python main.py
"""
from __future__ import annotations

import os
import sys

# 确保项目根目录在 sys.path 中
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from dotenv import load_dotenv

# 加载 .env（必须在 import settings 之前）
load_dotenv()

from config.settings import settings
from core.feishu_bot import FeishuBot
from utils.logger import logger, setup_logger


def main() -> None:
    """入口：启动飞书机器人长连接。"""
    setup_logger()

    # 校验关键配置
    if not settings.IMAGE_API_KEY:
        logger.warning("IMAGE_API_KEY 未设置，请在 .env 中配置")
    if not settings.FEISHU_APP_ID or not settings.FEISHU_APP_SECRET:
        logger.error("FEISHU_APP_ID 或 FEISHU_APP_SECRET 未设置")
        sys.exit(1)

    logger.info("=" * 60)
    logger.info("飞书图片机器人启动")
    logger.info(f"供应商: {settings.IMAGE_PROVIDER}")
    logger.info(f"API 地址: {settings.IMAGE_API_BASE}")
    logger.info(f"默认模型: {settings.IMAGE_MODEL}（默认尺寸 {settings.image_size}）")
    logger.info("=" * 60)

    bot = FeishuBot()
    bot.start()


if __name__ == "__main__":
    main()
