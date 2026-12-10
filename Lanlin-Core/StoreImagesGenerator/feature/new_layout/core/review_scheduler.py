"""过审状态飞书同步的「按时自动触发」外壳（纯 threading 守护线程）。

与 core/review_sync 平级：review_sync 负责「拉飞书 → 写回本地 selection.review」的
纯逻辑 + 薄 IO，本模块只在其之上加一层定点调度——每天 env REVIEW_SYNC_TIME
（缺省 "23:00"）调用一次 review_sync.sync_all()。

放独立模块而非塞进 review_sync，是为保住后者「纯逻辑 + 薄 IO」的定位，不被后台
线程与计时逻辑污染。默认开启、随 Flask 本地起、不引第三方调度依赖。

调度骨架（时间解析 / 秒数计算 / 循环 / 线程去重启动）已下沉到 core/scheduler_base，
本模块只保留业务 job `_safe_sync` + 一行委托。reloader 双进程守卫归 app.py 一处
（见 docs/定时任务规范.md）。
"""
from __future__ import annotations

import datetime
import logging

from core import feishu_notify, review_sync, scheduler_base

logger = logging.getLogger(__name__)


def _safe_sync() -> None:
    """调 review_sync.sync_all() 并打日志；捕获所有异常，绝不外抛。

    单次失败（飞书网络抖动 / 凭证过期）不能杀掉调度循环。
    起止各发一条飞书播报（旁路，发送失败不影响同步）。
    """
    start_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    feishu_notify.send(f"🔄 过审状态同步开始　{start_ts}")
    try:
        stats = review_sync.sync_all()
        logger.info(
            "过审状态定时同步完成：updated=%s matched=%s skipped=%s unknown_raw=%s",
            stats.get("updated"), stats.get("matched"),
            stats.get("skipped"), stats.get("unknown_raw"),
        )
        end_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        unknown = stats.get("unknown_raw") or []
        feishu_notify.send(
            f"✅ 过审状态同步完成　{end_ts}\n"
            f"更新 {stats.get('updated')}　匹配 {stats.get('matched')}　"
            f"跳过 {stats.get('skipped')}　未知状态 {len(unknown)}"
        )
    except Exception:
        logger.error("过审状态定时同步失败（已忽略，等待下一轮）", exc_info=True)
        end_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        feishu_notify.send(f"❌ 过审状态同步失败　{end_ts}（详见服务日志）")


def start_scheduler() -> bool:
    """启动过审状态定时同步守护线程（委托 scheduler_base，线程名去重、每天定点跑一次）。"""
    return scheduler_base.start_daily_scheduler(
        thread_name="review-sync-scheduler",
        env_name="REVIEW_SYNC_TIME",
        default_time="23:00",
        task_label="过审状态定时同步",
        job=_safe_sync,
    )
