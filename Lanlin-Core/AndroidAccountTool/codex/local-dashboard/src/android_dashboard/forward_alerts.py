"""Feishu notification adapter for forwarding-check alerts."""
from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Callable, Mapping

from feishu import FeishuBot, FeishuBotError, FeishuBotChannel, load_bot_channels

from .forward_repository import ForwardAlertRepository


# ---------------------------------------------------------------------------
# Notable-account classifier interface
# ---------------------------------------------------------------------------

def classify_notable_labels(
    item: dict[str, Any],
    *,
    extra_classifiers: list[Callable[[dict[str, Any]], str | None]] | None = None,
) -> list[str]:
    """Return business labels for a single check item.

    Built-in labels:
    * ``投放中`` – lifecycle field equals "投放中".

    ``extra_classifiers`` is a hook list: each callable receives an item
    dict and returns a label string or ``None``.  This is the reserved
    interface for future labels such as *高流水* (high-traffic).
    """
    labels: list[str] = []
    lifecycle = str(item.get("lifecycle") or "").strip()
    if lifecycle == "投放中":
        labels.append("投放中")
    if extra_classifiers:
        for classifier in extra_classifiers:
            label = classifier(item)
            if label:
                labels.append(label)
    return labels


def _high_traffic_classifier(item: dict[str, Any]) -> str | None:
    """Placeholder for high-traffic account detection.

    When the upstream data source provides revenue/transaction metrics,
    implement the threshold check here and return ``"高流水"`` when met.

    How to enable
    -------------
    1. Ensure check items carry the needed metric.  The simplest way is to
       add a ``revenue`` or ``daily_transactions`` field to the item dict
       when building the run (see ``execute_schedule`` in ``app.py`` and
       the ``rows.append(...)`` call that assembles each check item).
    2. Replace the ``return None`` below with a threshold check, e.g.::

           revenue = item.get("revenue")
           if revenue is not None and float(revenue) >= 10000:
               return "高流水"
           return None

    3. Add a test in ``tests/dashboard/test_forward_service.py``::

           def test_high_traffic_classifier():
               from android_dashboard.forward_alerts import _high_traffic_classifier
               assert _high_traffic_classifier({"revenue": 15000}) == "高流水"
               assert _high_traffic_classifier({"revenue": 500}) is None
    """
    return None


def _new_classifier_template(item: dict[str, Any]) -> str | None:  # noqa: ARG001
    """Template for adding a new classifier.

    Copy this function, give it a meaningful name, add your detection
    logic, then append it to ``DEFAULT_EXTRA_CLASSIFIERS``.
    """
    # Example:
    # if item.get("some_field") == "some_value":
    #     return "标签名"
    return None


DEFAULT_EXTRA_CLASSIFIERS: list[Callable[[dict[str, Any]], str | None]] = [
    _high_traffic_classifier,
    # Add new classifiers here, e.g.:
    # _new_classifier_template,
]


# ---------------------------------------------------------------------------
# Summary builder
# ---------------------------------------------------------------------------

_STATUS_LABELS: dict[str, str] = {
    "success": "成功",
    "delayed": "延迟",
    "timeout": "超时",
    "waiting": "等待中",
    "pending": "待发送",
    "manual_review": "待人工确认",
}

PROBLEM_FORWARD_STATUSES = frozenset({"timeout", "delayed", "manual_review"})
PROBLEM_SEND_STATUSES = frozenset({"failed"})


def build_run_summary(
    run: dict[str, Any],
    items: list[dict[str, Any]],
    stats: dict[str, Any],
    *,
    extra_classifiers: list[Callable[[dict[str, Any]], str | None]] | None = None,
) -> str:
    """Build a human-readable completion summary for a finished run.

    All emails with problems (send failed / forward timeout / delayed) are
    listed.  Among those, notable accounts (投放中, 高流水 etc.) are marked
    with a 🔴 prefix so they stand out.

    The summary never contains passwords, tokens, or other secrets – only
    aggregate counts and per-email forwarding status.
    """
    classifiers = extra_classifiers if extra_classifiers is not None else DEFAULT_EXTRA_CLASSIFIERS

    run_id = run.get("id", "?")
    status = run.get("status", "unknown")
    status_label = {"completed": "已完成", "failed": "失败"}.get(str(status), str(status))
    lines: list[str] = [
        f"📋 转发检查任务 #{run_id} {status_label}",
        "",
        f"目标数：{stats.get('target_count', 0)}",
        f"发送成功：{stats.get('sent_count', 0)}　发送失败：{stats.get('send_failed_count', 0)}",
        f"转发成功：{stats.get('success_count', 0)}　延迟：{stats.get('delayed_count', 0)}　超时：{stats.get('timeout_count', 0)}",
    ]
    rate = stats.get("success_rate", 0)
    if isinstance(rate, (int, float)):
        lines.append(f"成功率：{rate:.0%}")

    # Collect all problematic items
    problem_items: list[dict[str, Any]] = []
    for item in items:
        send_status = str(item.get("send_status", ""))
        forward_status = str(item.get("forward_status", ""))
        if send_status in PROBLEM_SEND_STATUSES or forward_status in PROBLEM_FORWARD_STATUSES:
            problem_items.append(item)

    if problem_items:
        lines.append("")
        lines.append("❌ 异常邮箱明细：")
        shown = problem_items[:50]
        for entry in shown:
            email = entry.get("target_email", "?")
            send_st = str(entry.get("send_status", ""))
            fwd_st = str(entry.get("forward_status", ""))
            if send_st == "failed":
                reason = entry.get("send_error") or "发送失败"
                status_text = f"发送失败（{reason[:30]}）"
            else:
                status_text = _STATUS_LABELS.get(fwd_st, fwd_st)

            labels = classify_notable_labels(entry, extra_classifiers=classifiers)
            if labels:
                label_str = "、".join(labels)
                lines.append(f"  🔴 {email} → {status_text}【{label_str}】")
            else:
                lines.append(f"  · {email} → {status_text}")
        if len(problem_items) > 50:
            lines.append(f"  …及另外 {len(problem_items) - 50} 个")

    error = run.get("error_summary")
    if error:
        lines.append("")
        lines.append(f"错误摘要：{error}")

    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Notifier
# ---------------------------------------------------------------------------

def build_monitor_daily_report(
    summary: dict[str, Any],
    problems: list[dict[str, Any]],
) -> str:
    lines = [
        "📊 转发监控日报",
        "",
        f"  监控账号：{summary.get('active', 0)} 个（active）",
        f"  ├ 健康：{summary.get('healthy', 0)}",
        f"  ├ 心跳缺失：{summary.get('heartbeat_missing', 0)}",
        f"  └ 沉默：{summary.get('silent', 0)}",
        "",
        f"  待部署脚本：{summary.get('pending_setup', 0)} 个",
        f"  等待首次心跳：{summary.get('awaiting_heartbeat', 0)} 个",
        f"  排除：{summary.get('excluded', 0)} 个",
    ]
    hb_missing = [p for p in problems if p.get("health_status") == "heartbeat_missing"]
    silent = [p for p in problems if p.get("health_status") == "silent"]
    if hb_missing:
        lines.append("")
        lines.append("⚠️ 心跳缺失：")
        for item in hb_missing[:20]:
            lines.append(f"  · {item['target_email']}（最后心跳：{(item.get('last_heartbeat_at') or '—')[:16]}）")
        if len(hb_missing) > 20:
            lines.append(f"  …及另外 {len(hb_missing) - 20} 个")
    if silent:
        lines.append("")
        lines.append("🔴 完全沉默：")
        for item in silent[:20]:
            lines.append(f"  · {item['target_email']}（最后信号：{(item.get('last_signal_at') or '—')[:16]}）")
        if len(silent) > 20:
            lines.append(f"  …及另外 {len(silent) - 20} 个")
    return "\n".join(lines)


class ForwardAlertNotifier:
    def __init__(self, repository: ForwardAlertRepository, *, channels: list[FeishuBotChannel] | None = None, channel_name: str | None = None):
        self.repository = repository
        all_channels = channels if channels is not None else load_bot_channels()
        if channel_name:
            self.channels = [ch for ch in all_channels if getattr(ch, "name", None) == channel_name]
        else:
            self.channels = all_channels

    # -- single-alert notification (only called once at creation) ----------

    def notify(self, alert_id: int, *, title: str = "邮箱转发检查告警") -> bool:
        if not self.channels:
            return False
        alert = self._load(alert_id)
        if not alert:
            return False
        silent_until = alert.get("silent_until")
        if silent_until:
            try:
                if datetime.fromisoformat(str(silent_until).replace("Z", "+00:00")) > datetime.now(timezone.utc):
                    return False
            except (TypeError, ValueError):
                pass
        text = f"{title}\n等级：{alert['level']}\n类型：{alert['kind']}\n{alert['message']}"
        errors: list[str] = []
        for channel in self.channels:
            if not channel.is_active:
                continue
            try:
                FeishuBot.from_channel(channel).send_text(text)
                self.repository.mark_notified(alert_id)
                return True
            except FeishuBotError as exc:
                errors.append(str(exc))
        if errors:
            time.sleep(2)
            for channel in self.channels:
                if not channel.is_active:
                    continue
                try:
                    FeishuBot.from_channel(channel).send_text(text)
                    self.repository.mark_notified(alert_id)
                    return True
                except FeishuBotError as exc:
                    errors.append(str(exc))
        if errors:
            self.repository.set_last_error(alert_id, errors[-1])
        return False

    # -- task completion summary -------------------------------------------

    def notify_run_summary(self, summary_text: str) -> bool:
        """Send a one-off task-completion summary to the configured channels."""
        if not self.channels:
            return False
        for channel in self.channels:
            if not channel.is_active:
                continue
            try:
                FeishuBot.from_channel(channel).send_text(summary_text)
                return True
            except FeishuBotError:
                continue
        return False

    # -- recovery ----------------------------------------------------------

    def notify_recovery(self, alert_id: int) -> bool:
        if not self.channels:
            return False
        alert = self._load(alert_id)
        if not alert:
            return False
        text = f"✅ 告警已恢复\n类型：{alert['kind']}\n{alert['message']}"
        for channel in self.channels:
            if not channel.is_active:
                continue
            try:
                FeishuBot.from_channel(channel).send_text(text)
                return True
            except FeishuBotError:
                pass
        return False

    def _load(self, alert_id: int) -> dict[str, Any] | None:
        with self.repository.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_alerts WHERE id=?", (alert_id,)).fetchone()
        return {key: row[key] for key in row.keys()} if row else None
