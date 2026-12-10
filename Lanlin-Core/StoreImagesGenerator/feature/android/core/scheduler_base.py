"""定时任务调度公共基座（纯骨架，不含任何业务）。

原先 core/review_scheduler 与 core/feishu_import_scheduler 的调度骨架逐字重复：
_parse_time / _seconds_until_next / _run_loop / start_scheduler 一模一样。本模块把
这套「每天定点跑一次」的骨架抽成通用函数，各业务模块只保留 job() + 一行委托。

设计要点：
  - 每轮重算「到下一个定点的秒数」再睡，而非固定睡 24h，以扛住休眠 / 时钟漂移；
  - 单次 job 失败由 job 自己吞掉（本基座不 try/except 业务），绝不杀循环；
  - 防同一进程内重复起线程：按 **线程名去重**（遍历 threading.enumerate()），
    取代原来各模块的模块级 _started 标志，天然幂等、无 global 状态；
  - **不碰 WERKZEUG_RUN_MAIN**：reloader 双进程守卫只归 app.py 一处。只有 app.py 知道
    debug 开没开；werkzeug 监督进程与非 reloader 单进程的 WERKZEUG_RUN_MAIN 都是 None，
    基座无法可靠区分，硬塞进基座会在未来 debug=False 时误关全部任务。
"""
from __future__ import annotations

import datetime
import logging
import os
import threading
from typing import Callable

logger = logging.getLogger(__name__)


def parse_daily_time(env_name: str, default: str, task_label: str) -> datetime.time | None:
    """读 env（缺省 default）解析成 datetime.time。

    格式 HH:MM（24 小时制）。空 / "off"（大小写不敏感）/ 非法格式 → None（表示关闭）；
    非法格式先打 WARNING（含 env_name 与 task_label）再返回 None。
    """
    raw = os.environ.get(env_name)
    if raw is None:
        raw = default
    raw = raw.strip()
    if not raw or raw.lower() == "off":
        return None
    try:
        parsed = datetime.datetime.strptime(raw, "%H:%M")
    except ValueError:
        logger.warning(
            "%s 格式非法：%s（应为 HH:MM），已关闭%s", env_name, raw, task_label
        )
        return None
    return parsed.time()


def seconds_until_next(target: datetime.time, now: datetime.datetime) -> float:
    """算 now 到下一个 target 时刻的秒数。

    今日 target 仍在 now 之后 → 今天那一刻；否则（含 now 恰等于 target）→ 明天
    那一刻，避免返回 0 秒空转。返回值落在 (0, 86400]。
    """
    today_target = now.replace(
        hour=target.hour, minute=target.minute,
        second=target.second, microsecond=target.microsecond,
    )
    if today_target > now:
        delta = today_target - now
    else:
        delta = (today_target + datetime.timedelta(days=1)) - now
    return delta.total_seconds()


def _run_loop(
    target: datetime.time, job: Callable[[], None], stop_event: threading.Event
) -> None:
    """守护线程主循环：睡到下一个定点 → job() → 重算再睡。

    每轮重算而非固定睡 24h，以扛住休眠 / 时钟漂移；stop_event 被 set 则退出。
    job 需自己吞异常（失败不外抛），否则一次抛出即杀掉本循环。
    """
    while True:
        sleep_sec = seconds_until_next(target, datetime.datetime.now())
        if stop_event.wait(sleep_sec):
            break
        job()


def start_daily_scheduler(
    *,
    thread_name: str,
    env_name: str,
    default_time: str,
    task_label: str,
    job: Callable[[], None],
) -> bool:
    """启动「每天定点跑一次 job」的守护线程。

    parse_daily_time 为 None（未配置 / off / 非法）→ 记 INFO「已关闭」并返回 False 不起线程。
    按线程名去重：若已有同名活线程则返回 False（幂等，防同一进程重复起）。否则起 daemon
    线程跑内部循环，记 INFO「已启用，每天 HH:MM」并返回 True。

    **不碰 WERKZEUG_RUN_MAIN**：reloader 双进程守卫归 app.py 一处。
    """
    target = parse_daily_time(env_name, default_time, task_label)
    if target is None:
        logger.info("%s已关闭（%s 未配置有效值 / off）", task_label, env_name)
        return False

    # 线程名去重：同名活线程已存在则不重复起（天然幂等，无需模块级 _started）。
    for t in threading.enumerate():
        if t.name == thread_name and t.is_alive():
            return False

    stop_event = threading.Event()
    thread = threading.Thread(
        target=_run_loop, args=(target, job, stop_event),
        name=thread_name, daemon=True,
    )
    thread.start()
    logger.info("%s已启用，每天 %02d:%02d", task_label, target.hour, target.minute)
    return True
