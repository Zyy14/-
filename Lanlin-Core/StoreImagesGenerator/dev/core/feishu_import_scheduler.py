"""飞书导入的「按时自动触发」外壳（纯 threading 守护线程）。

与 core/review_scheduler 平级、同款结构：review_scheduler 每天定点跑「过审状态同步」，
本模块每天定点跑「飞书表格 → 本地项目导入 + 按级别触发生成」，即 scripts/feishu_import.run()。

放独立模块而非塞进 scripts/feishu_import，是为保住后者「独立短命 CLI」的定位，不被后台
线程与计时逻辑污染。不再随 Flask 启动；需要时显式调 start_scheduler()，不引第三方调度依赖。

导入完成后产出一份「导入报告」：既写本地日志 logs/feishu_import.log 留档，又推送到飞书群
（复用 .env 里已有的 FEISHU_WEBHOOK_URL 自定义机器人）。报告推送是旁路，失败绝不影响导入。

调度骨架（时间解析 / 秒数计算 / 循环 / 线程去重启动）已下沉到 core/scheduler_base，
本模块只保留业务 job `_safe_run` + `_report` / `_format_report` + 一行委托。reloader
双进程守卫归 app.py 一处（见 docs/定时任务规范.md）。
"""
from __future__ import annotations

import datetime
import logging
from pathlib import Path

from core import feishu_notify, scheduler_base
from scripts import feishu_import

logger = logging.getLogger(__name__)

# 导入报告本地留档路径（仓库根 / logs / feishu_import.log）。
_REPORT_LOG = Path(__file__).resolve().parent.parent / "logs" / "feishu_import.log"


def _format_report(stats: dict) -> str:
    """把 run() 返回的汇总 dict 组装成一段中文导入报告文本。"""
    now = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    n_new = stats.get("new", 0)
    skipped = stats.get("skipped", 0)
    n_failed = stats.get("failed", 0)
    new_pids = stats.get("new_pids") or []
    batch_job_id = stats.get("batch_job_id")
    failures = stats.get("failures") or []
    collage_pids = stats.get("collage_pids") or []

    lines = [
        f"📥 飞书导入报告　{now}",
        f"新建 {n_new}　跳过 {skipped}　失败 {n_failed}",
    ]
    if new_pids:
        lines.append(f"新建项目数：{len(new_pids)}")
    if batch_job_id:
        lines.append(f"已触发批量生成：batch_job_id={batch_job_id}")
    # 标准生成的部分才需要这条兜底提示：新建 pid 里减去走模板生成的，若还有剩余
    # 且没拿到 batch_job_id，说明标准生成没触发成功（服务未就绪）。
    elif len(new_pids) > len(collage_pids):
        lines.append("批量生成未触发（服务未就绪），可稍后在 Web 端手动生成。")
    if collage_pids:
        lines.append(f"模板生成 {len(collage_pids)} 个：")
        for r in collage_pids:
            job = r.get("batch_job_id") or "未触发"
            lines.append(
                f"  - pid={r.get('pid')} 模板={r.get('template_id')} batch_job_id={job}"
            )
    if failures:
        lines.append("失败明细：")
        lines.extend(f"  - {f}" for f in failures)
    return "\n".join(lines)


def _report(stats: dict) -> None:
    """产出导入报告：写本地日志 logs/feishu_import.log + 推送飞书。两者均失败静默。"""
    text = _format_report(stats)
    # 写本地日志留档
    try:
        _REPORT_LOG.parent.mkdir(parents=True, exist_ok=True)
        with _REPORT_LOG.open("a", encoding="utf-8") as f:
            f.write(text + "\n" + "=" * 48 + "\n")
    except OSError as e:  # noqa: BLE001 — 留档失败不阻塞报告推送。
        logger.warning("写导入报告日志失败（忽略）：%s", e)
    # 推送飞书（旁路）
    feishu_notify.send(text)


def _safe_run() -> None:
    """调 feishu_import.run() 并产出报告；捕获所有异常，绝不外抛。

    单次失败（飞书网络抖动 / 凭证过期 / run() 级异常）不能杀掉调度循环。
    run() 自身对单行已做错误隔离，这里兜住 run() 整体级别的异常。
    """
    start_ts = datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    feishu_notify.send(f"🚀 飞书定时导入开始　{start_ts}")
    try:
        stats = feishu_import.run(dry_run=False, limit=None)
        logger.info(
            "飞书定时导入完成：new=%s skipped=%s failed=%s batch_job_id=%s",
            stats.get("new"), stats.get("skipped"),
            stats.get("failed"), stats.get("batch_job_id"),
        )
        _report(stats)
    except Exception:
        logger.error("飞书定时导入失败（已忽略，等待下一轮）", exc_info=True)


def start_scheduler() -> bool:
    """启动飞书定时导入守护线程（委托 scheduler_base，线程名去重、每天定点跑一次）。"""
    return scheduler_base.start_daily_scheduler(
        thread_name="feishu-import-scheduler",
        env_name="FEISHU_IMPORT_TIME",
        default_time="23:00",
        task_label="飞书定时导入",
        job=_safe_run,
    )
