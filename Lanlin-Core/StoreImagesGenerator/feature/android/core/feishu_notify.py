"""飞书群自定义机器人「文本消息」通知的共享薄封装。

两个定时调度器（core/review_scheduler 过审同步、core/feishu_import_scheduler 飞书导入）
都要往同一个群机器人发播报，逻辑一模一样，故抽到这里一处，避免各写一份。
与 scripts/plan_runner.py 的 feishu_send 同款协议（urllib + text 消息体），只是改成
从 env 读 webhook、吞异常打日志——通知是旁路，任何失败都不应中断主流程。
"""
from __future__ import annotations

import json
import logging
import os
import urllib.request

logger = logging.getLogger(__name__)


def send(text: str) -> bool:
    """把文本推送到飞书群自定义机器人（env FEISHU_WEBHOOK_URL）。

    未配 webhook → 记 INFO 跳过、返回 False；发送异常 → 记 WARNING 吞掉、返回 False。
    成功返回 True。绝不外抛。
    """
    webhook_url = os.environ.get("FEISHU_WEBHOOK_URL")
    if not webhook_url:
        logger.info("未配置 FEISHU_WEBHOOK_URL，跳过飞书播报")
        return False
    payload = json.dumps(
        {"msg_type": "text", "content": {"text": text}}
    ).encode("utf-8")
    req = urllib.request.Request(
        webhook_url, data=payload, headers={"Content-Type": "application/json"}
    )
    try:
        with urllib.request.urlopen(req, timeout=10) as resp:
            resp.read()
        return True
    except Exception as exc:  # noqa: BLE001 — 通知是旁路，任何失败都不应中断主流程
        logger.warning("飞书播报发送失败（已忽略）：%s", exc)
        return False
