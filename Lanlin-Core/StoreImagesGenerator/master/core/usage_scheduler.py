"""用量统计的每天定点同步。

业务只负责调用 usage_stats.sync() 并吞掉异常。几点跑由 USAGE_STATS_TIME
决定，缺省 23:10，置空或 off 则关闭。
"""
from __future__ import annotations

import logging

from core import scheduler_base, usage_stats

logger = logging.getLogger(__name__)


def _safe_sync() -> None:
    """同步一次用量缓存。失败只记日志，不外抛，避免杀掉调度循环。"""
    try:
        report = usage_stats.sync()
        logger.info(
            "用量统计定时同步完成：parsed=%s skipped=%s",
            report.get("parsed"),
            report.get("skipped"),
        )
    except Exception:
        logger.error("用量统计定时同步失败（已忽略，等待下一轮）", exc_info=True)


def start_scheduler() -> bool:
    """启动用量统计定时同步守护线程。"""
    return scheduler_base.start_daily_scheduler(
        thread_name="usage-stats-scheduler",
        env_name="USAGE_STATS_TIME",
        default_time="23:10",
        task_label="用量统计定时同步",
        job=_safe_sync,
    )
