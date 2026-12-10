"""Domain helpers for the Google mailbox forwarding checks.

This module deliberately has no database or network dependencies.  The web
routes and the task runner can use these small value objects while SMTP/IMAP
adapters remain replaceable and straightforward to test.
"""

from __future__ import annotations

import re
import secrets
from collections import Counter
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.utils import format_datetime
from typing import Any, Iterable, Mapping, Protocol


TOKEN_PATTERN = re.compile(r"\{\{\s*([A-Za-z_][A-Za-z0-9_]*)\s*\}\}")
EMAIL_PATTERN = re.compile(r"^[^\s@]+@[^\s@]+\.[^\s@]+$")

SENDER_STATUSES = frozenset(
    {"healthy", "sending", "degraded", "paused", "auth_failed", "rate_limited"}
)

# A check that already got its forwarded reply back should not be resent
# from the task-detail page. Everything else — timeout, send failure,
# waiting, pending, manual review — can be retried.
MATCHED_FORWARD_STATUSES = frozenset({"success", "delayed"})

HIGH_RETENTION_SCHEDULE_NAME = "高留存邮箱转发检测"
PLACEMENT_STAGE = "投放阶段"
PLACEMENT_MODULE_COUNT = 4
PLACEMENT_MODULE_FILTERS = tuple(
    f"{PLACEMENT_STAGE} · {index}组" for index in range(1, PLACEMENT_MODULE_COUNT + 1)
)


def assign_placement_modules(
    targets: list[dict[str, Any]],
    exclude_ids: Iterable[str] | None = None,
) -> list[dict[str, Any]]:
    """Assign 投放阶段 accounts into four forwarding-config groups.

    Accounts already covered by the high-retention scheduled task are left
    ungrouped so operators can configure the remaining 投放阶段 pool in
    four batches. Non-投放阶段 rows also stay ungrouped.
    """
    excluded = {str(item) for item in (exclude_ids or [])}
    pool = [
        item
        for item in targets
        if str(item.get("lifecycle") or "") == PLACEMENT_STAGE
        and str(item.get("account_id") or "") not in excluded
    ]
    pool.sort(
        key=lambda item: (
            str(item.get("google_account") or ""),
            str(item.get("account_id") or ""),
        )
    )
    module_by_id: dict[str, int] = {}
    if pool:
        base, extra = divmod(len(pool), PLACEMENT_MODULE_COUNT)
        offset = 0
        for module in range(1, PLACEMENT_MODULE_COUNT + 1):
            size = base + (1 if module <= extra else 0)
            for item in pool[offset : offset + size]:
                module_by_id[str(item.get("account_id") or "")] = module
            offset += size
    for item in targets:
        item["placement_module"] = module_by_id.get(str(item.get("account_id") or ""))
    return targets


def high_retention_account_ids(schedules: Iterable[Mapping[str, Any]]) -> set[str]:
    """Return account ids scoped to the high-retention forwarding schedule."""
    for schedule in schedules:
        if str(schedule.get("name") or "").strip() != HIGH_RETENTION_SCHEDULE_NAME:
            continue
        scope = schedule.get("scope") or {}
        ids = scope.get("account_ids") if isinstance(scope, Mapping) else []
        return {str(item) for item in (ids or [])}
    return set()


def can_recheck_item(item: Mapping[str, Any]) -> bool:
    """True when a task-detail item may be resent.

    Operators asked to retry anything that is not already a match
    (``success`` or ``delayed``). Send-status ``failed`` is included
    automatically because those rows keep ``forward_status`` as
    ``pending`` rather than ``success``/``delayed``.
    """
    return str(item.get("forward_status") or "") not in MATCHED_FORWARD_STATUSES


class SenderPoolError(ValueError):
    """Raised when a sender pool cannot satisfy a target."""


class MailSender(Protocol):
    """Provider interface; Outlook, Gmail and generic SMTP can implement it."""

    def send(self, *, sender: str, password: str, recipient: str, message: EmailMessage) -> None:
        ...


@dataclass(frozen=True)
class MailTemplate:
    """A business-shaped notification template used for a check email."""

    name: str
    category: str
    subject_template: str
    body_template: str
    enabled: bool = True
    selection_order: int = 0


@dataclass(frozen=True)
class RenderedMessage:
    subject: str
    body: str
    token: str
    headers: Mapping[str, str]

    def as_email_message(
        self, *, sender: str, recipient: str, sent_at: datetime | None = None
    ) -> EmailMessage:
        """Build a standards-compliant message for an SMTP/Graph adapter."""

        message = EmailMessage()
        message["From"] = sender
        message["To"] = recipient
        message["Subject"] = self.subject
        if sent_at is not None:
            message["Date"] = format_datetime(sent_at)
        for key, value in self.headers.items():
            message[key] = value
        message.set_content(self.body)
        return message


def default_templates() -> tuple[MailTemplate, ...]:
    """Return the enabled, low-sensitivity notification presets.

    The copy describes ordinary operations and does not imply a Google,
    advertising, security or payment notice.  The token is presented as a
    normal reference number so a forwarded message remains easy to identify.
    """

    return (
        MailTemplate(
            name="日常安排",
            category="daily_notice",
            subject_template="日常安排｜请查阅",
            body_template=(
                "您好：\n\n"
                "今天的日常安排已经整理好，请您在方便时查看。\n\n"
                "记录号：{{check_token}}\n"
                "整理时间：{{sent_at_local}}\n\n"
                "谢谢。"
            ),
            selection_order=1,
        ),
    )


def generate_check_token(
    task_id: str | int | None = None, *, now: datetime | None = None
) -> str:
    """Generate a short, globally unique reference suitable for mail text."""

    # Keep the visible reference short and neutral.  The full task context is
    # carried by the private headers, so the body does not need a long
    # machine-generated identifier.
    del task_id, now
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    # Include letters so ``str.isupper()`` remains true even for short tokens.
    return "".join(secrets.choice(alphabet) for _ in range(6))


def _template_value(template: MailTemplate | Mapping[str, Any]) -> tuple[str, str]:
    if isinstance(template, MailTemplate):
        return template.subject_template, template.body_template
    # Database-backed templates are frozen records rather than mappings.
    # Keep the renderer independent from the repository implementation while
    # accepting both representations.
    if hasattr(template, "subject_template") and hasattr(template, "body_template"):
        return str(template.subject_template), str(template.body_template)
    try:
        return str(template["subject_template"]), str(template["body_template"])
    except (KeyError, TypeError) as exc:
        raise ValueError(f"邮件模板缺少字段: {exc.args[0]}") from exc


def _render(text: str, context: Mapping[str, Any]) -> str:
    missing = sorted({name for name in TOKEN_PATTERN.findall(text) if name not in context})
    if missing:
        raise ValueError(f"邮件模板变量未提供: {', '.join(missing)}")
    return TOKEN_PATTERN.sub(lambda match: str(context[match.group(1)]), text)


def render_template(
    template: MailTemplate | Mapping[str, Any],
    *,
    token: str,
    task_id: str | int | None = None,
    sent_at: datetime | None = None,
    context: Mapping[str, Any] | None = None,
) -> RenderedMessage:
    """Render a template and add matching token headers for mail matching."""

    if not token or not token.strip():
        raise ValueError("检测编号不能为空")
    timestamp = sent_at or datetime.now(timezone.utc)
    values: dict[str, Any] = {
        "check_token": token,
        "task_id": "" if task_id is None else task_id,
        "sent_at": timestamp.astimezone(timezone.utc).isoformat(timespec="seconds"),
        "sent_at_local": timestamp.astimezone().strftime("%Y-%m-%d %H:%M"),
    }
    if context:
        values.update(context)
    subject_template, body_template = _template_value(template)
    subject = _render(subject_template, values).strip()
    body = _render(body_template, values).strip()
    if not subject:
        raise ValueError("邮件主题不能为空")
    if not body:
        raise ValueError("邮件正文不能为空")
    if token not in body:
        raise ValueError("检测编号必须出现在邮件正文中")
    return RenderedMessage(
        subject=subject,
        body=body,
        token=token,
        headers={
            "X-Forward-Check-Token": token,
            "X-Forward-Check-Task": "" if task_id is None else str(task_id),
        },
    )


render_mail_template = render_template
generate_token = generate_check_token


@dataclass
class SenderMailbox:
    """An Outlook sender and its fixed target allow-list."""

    email: str
    password: str
    targets: tuple[str, ...] = ()
    enabled: bool = True
    status: str = "healthy"
    per_minute_limit: int = 20
    per_hour_limit: int = 100
    per_day_limit: int = 500
    consecutive_failures: int = 0
    last_sent_at: datetime | None = None
    paused_reason: str | None = None
    sent_timestamps: list[datetime] = field(default_factory=list, repr=False)

    def __post_init__(self) -> None:
        self.email = self.email.strip()
        self.targets = tuple(_normalize_email(item) for item in self.targets)

    def can_send(self, target_email: str, *, now: datetime | None = None) -> bool:
        if not self.enabled or self.status not in {"healthy", "degraded"}:
            return False
        target = _normalize_email(target_email)
        if target not in self.targets:
            return False
        current = _as_utc(now or datetime.now(timezone.utc))
        self._prune(current)
        return (
            len(self.sent_timestamps) < self.per_day_limit
            and sum(item >= current - timedelta(hours=1) for item in self.sent_timestamps)
            < self.per_hour_limit
            and sum(item >= current - timedelta(minutes=1) for item in self.sent_timestamps)
            < self.per_minute_limit
        )

    def record_sent(self, *, at: datetime | None = None) -> None:
        current = _as_utc(at or datetime.now(timezone.utc))
        self._prune(current)
        self.sent_timestamps.append(current)
        self.last_sent_at = current
        self.consecutive_failures = 0
        self.status = "healthy"

    def record_failure(self, *, authentication: bool = False, rate_limited: bool = False) -> None:
        self.consecutive_failures += 1
        if authentication:
            self.status = "auth_failed"
        elif rate_limited:
            self.status = "rate_limited"
        else:
            self.status = "degraded"

    def pause(self, reason: str) -> None:
        self.status = "paused"
        self.enabled = False
        self.paused_reason = reason.strip() or "手动暂停"

    def _prune(self, now: datetime) -> None:
        cutoff = now - timedelta(days=1)
        self.sent_timestamps[:] = [item for item in self.sent_timestamps if _as_utc(item) >= cutoff]


def _as_utc(value: datetime) -> datetime:
    if value.tzinfo is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def _normalize_email(value: str) -> str:
    return str(value).strip().casefold()


def validate_sender_pool(senders: Iterable[SenderMailbox | Mapping[str, Any]]) -> tuple[SenderMailbox, ...]:
    """Validate and normalize the sender pool, including the three-target cap."""

    normalized: list[SenderMailbox] = []
    seen: set[str] = set()
    for raw in senders:
        sender = raw if isinstance(raw, SenderMailbox) else SenderMailbox(
            email=str(raw.get("email", "")),
            password=str(raw.get("password", "")),
            targets=tuple(raw.get("targets", ()) or ()),
            enabled=bool(raw.get("enabled", True)),
            status=str(raw.get("status", "healthy")),
            per_minute_limit=int(raw.get("per_minute_limit", 20)),
            per_hour_limit=int(raw.get("per_hour_limit", 100)),
            per_day_limit=int(raw.get("per_day_limit", 500)),
            consecutive_failures=int(raw.get("consecutive_failures", 0)),
            last_sent_at=raw.get("last_sent_at"),
            paused_reason=raw.get("paused_reason"),
            sent_timestamps=list(raw.get("sent_timestamps", ()) or ()),
        )
        address = _normalize_email(sender.email)
        if not EMAIL_PATTERN.match(address):
            raise ValueError(f"发件邮箱格式无效: {sender.email}")
        if address in seen:
            raise ValueError(f"发件邮箱重复: {sender.email}")
        seen.add(address)
        if not sender.password:
            raise ValueError(f"发件邮箱密码不能为空: {sender.email}")
        if sender.status not in SENDER_STATUSES:
            raise ValueError(f"发件邮箱状态无效: {sender.status}")
        if len(sender.targets) > 3:
            raise ValueError(f"每个发件邮箱最多绑定 3 个目标邮箱: {sender.email}")
        if len(set(sender.targets)) != len(sender.targets):
            raise ValueError(f"发件邮箱的目标邮箱不能重复: {sender.email}")
        if any(not EMAIL_PATTERN.match(target) for target in sender.targets):
            raise ValueError(f"目标邮箱格式无效: {sender.email}")
        if min(sender.per_minute_limit, sender.per_hour_limit, sender.per_day_limit) <= 0:
            raise ValueError(f"发件邮箱限额必须大于 0: {sender.email}")
        normalized.append(sender)
    return tuple(normalized)


def allocate_sender(
    senders: Iterable[SenderMailbox | Mapping[str, Any]],
    target_email: str,
    *,
    now: datetime | None = None,
) -> SenderMailbox:
    """Choose the least recently used eligible sender for one target."""

    pool = validate_sender_pool(senders)
    candidates = [sender for sender in pool if sender.can_send(target_email, now=now)]
    if not candidates:
        raise SenderPoolError(f"没有可用发件邮箱发送到: {target_email}")
    candidates.sort(
        key=lambda sender: (
            _as_utc(sender.last_sent_at).timestamp() if sender.last_sent_at else float("-inf"),
            sender.email.casefold(),
        )
    )
    return candidates[0]


choose_sender = allocate_sender


def classify_forward_result(
    sent_at: datetime,
    received_at: datetime | None,
    *,
    now: datetime | None = None,
    success_window_seconds: int = 300,
    observation_window_seconds: int = 2100,
) -> str:
    """Classify a sent item as success, delayed, waiting or timeout."""

    if success_window_seconds <= 0 or observation_window_seconds < success_window_seconds:
        raise ValueError("转发时间窗口配置无效")
    start = _as_utc(sent_at)
    if received_at is not None:
        elapsed = (_as_utc(received_at) - start).total_seconds()
        if elapsed < 0:
            return "manual_review"
        return "success" if elapsed <= success_window_seconds else (
            "delayed" if elapsed <= observation_window_seconds else "timeout"
        )
    elapsed = (_as_utc(now or datetime.now(timezone.utc)) - start).total_seconds()
    return "waiting" if elapsed <= observation_window_seconds else "timeout"


def next_poll_interval(
    elapsed_seconds: float,
    *,
    fast_window_seconds: int = 300,
    observation_window_seconds: int = 2100,
) -> int | None:
    """Return the next unified mailbox poll interval, or ``None`` when done."""

    if elapsed_seconds < 0:
        raise ValueError("已用时间不能为负数")
    if fast_window_seconds <= 0 or observation_window_seconds < fast_window_seconds:
        raise ValueError("轮询时间窗口配置无效")
    if elapsed_seconds < fast_window_seconds:
        return 30
    if elapsed_seconds < observation_window_seconds:
        return 300
    return None


# Lower rank = a "better" outcome. Used to pick the single representative
# status when the same target email appears more than once in a batch (see
# ``_merge_items_by_target_email``). ``manual_review`` outranks ``timeout``
# because it means a reply actually arrived, just needing human
# confirmation — that is closer to a match than never receiving anything.
_FORWARD_STATUS_RANK = {
    "success": 0,
    "delayed": 1,
    "manual_review": 2,
    "timeout": 3,
    "waiting": 4,
    "pending": 5,
}


def _merge_items_by_target_email(items: list[Mapping[str, Any]]) -> list[dict[str, Any]]:
    """Collapse multiple check items for the same target email into one.

    The same developer email can appear more than once in a single batch
    (e.g. it is the registered developer email for several app packages),
    but "does this email's forwarding work" is really one question per
    email. Counting each package attempt separately inflates ``target_count``
    and ``send_failed_count`` and skews the success rate. Each email keeps
    its single best observed outcome instead.

    Items without a ``target_email`` are never merged with each other —
    they are kept as distinct entries so generic (non-run) callers keep
    counting one entry per item.
    """
    grouped: dict[str, list[Mapping[str, Any]]] = {}
    for item in items:
        raw_email = item.get("target_email")
        key = str(raw_email).casefold() if raw_email else f"__unkeyed_{id(item)}"
        grouped.setdefault(key, []).append(item)

    merged: list[dict[str, Any]] = []
    for group in grouped.values():
        sent_items = [item for item in group if item.get("send_status") in ("sent", "success")]
        if sent_items:
            best = min(sent_items, key=lambda item: _FORWARD_STATUS_RANK.get(str(item.get("forward_status", "pending")), 99))
            merged.append({
                "send_status": "sent",
                "forward_status": best.get("forward_status", "pending"),
                "received_at": best.get("received_at"),
            })
        elif all(item.get("send_status") == "failed" for item in group):
            last = group[-1]
            merged.append({
                "send_status": "failed",
                "forward_status": last.get("forward_status", "pending"),
                "received_at": last.get("received_at"),
            })
        else:
            last = group[-1]
            merged.append({
                "send_status": last.get("send_status", "pending"),
                "forward_status": last.get("forward_status", "pending"),
                "received_at": last.get("received_at"),
            })
    return merged


def summarize_results(items: Iterable[Mapping[str, Any]]) -> dict[str, Any]:
    """Build the counters shown on a forwarding-check task page.

    Items are first merged per target email (see
    ``_merge_items_by_target_email``) so an email tested through several
    app packages in the same batch only counts once toward the totals and
    the success rate, instead of being counted — and possibly flagged as a
    send failure — once per package.
    """

    values = _merge_items_by_target_email(list(items))
    target_count = len(values)
    sent_count = sum(item.get("send_status") in {"sent", "success"} for item in values)
    send_failed_count = sum(item.get("send_status") == "failed" for item in values)
    statuses = Counter(str(item.get("forward_status", "pending")) for item in values)
    received_count = sum(
        str(item.get("forward_status", "pending")) in {"success", "delayed"}
        or bool(item.get("received_at"))
        for item in values
    )
    success_count = statuses["success"]
    delayed_count = statuses["delayed"]
    timeout_count = statuses["timeout"]
    waiting_count = statuses["waiting"]
    return {
        "target_count": target_count,
        "sent_count": sent_count,
        "received_count": received_count,
        "success_count": success_count,
        "delayed_count": delayed_count,
        "timeout_count": timeout_count,
        "send_failed_count": send_failed_count,
        "waiting_count": waiting_count,
        "manual_review_count": statuses["manual_review"],
        "success_rate": (success_count / target_count if target_count else 0.0),
        "status_counts": dict(statuses),
    }


summarize_forward_results = summarize_results


def pick_least_loaded_sender(capacities: Mapping[int, int], max_targets: Mapping[int, int]) -> int | None:
    """Pick the sender with the most spare *relative* capacity.

    Used when creating a task assigns a brand-new (previously unbound)
    target to a sender: instead of always filling the first sender in the
    pool up to its limit before ever touching the next one, this spreads
    new targets across every currently usable mailbox. Ranking by
    ``capacities[sid] / max_targets[sid]`` (fraction already filled)
    rather than the raw count keeps the split fair even when senders have
    different ``max_targets`` limits. Ties (e.g. all senders empty) break
    on sender id, which makes repeated calls behave like round-robin.

    Returns ``None`` when every sender in ``max_targets`` is already full.
    """
    candidates = [sid for sid, limit in max_targets.items() if capacities.get(sid, 0) < limit]
    if not candidates:
        return None
    return min(candidates, key=lambda sid: (capacities.get(sid, 0) / max_targets[sid], sid))


def summarize_sender_pool(senders: Iterable[SenderMailbox]) -> dict[str, Any]:
    """Summarize sender health without exposing locally stored passwords."""

    values = list(senders)
    statuses = Counter(sender.status for sender in values)
    return {
        "total": len(values),
        "enabled": sum(sender.enabled for sender in values),
        "available": sum(
            sender.enabled and sender.status in {"healthy", "degraded"}
            for sender in values
        ),
        "abnormal": sum(
            sender.status in {"paused", "auth_failed", "rate_limited"}
            for sender in values
        ),
        "status_counts": dict(statuses),
    }


import random as _random


@dataclass(frozen=True)
class ScenarioStage:
    id: int
    scenario_slug: str
    stage: int
    stage_name: str
    system_prompt: str
    user_prompt: str
    constraints: dict = field(default_factory=dict)


@dataclass(frozen=True)
class Scenario:
    slug: str
    name: str
    category: str
    description: str
    enabled: bool = True
    sort_order: int = 0
    stages: tuple[ScenarioStage, ...] = ()


@dataclass(frozen=True)
class AccountProgress:
    target_email: str
    scenario_slug: str
    current_stage: int = 1
    completed: bool = False
    last_sent_at: str | None = None


@dataclass(frozen=True)
class MatchPhraseTemplate:
    id: int
    category: str
    phrase_template: str
    variables: dict[str, list[str]] = field(default_factory=dict)
    enabled: bool = True


def _fill_phrase_template(template: str, variables: dict[str, list[str]]) -> str:
    result = template
    for key, choices in variables.items():
        if not choices:
            continue
        result = result.replace("{" + key + "}", _random.choice(choices))
    return result


def generate_match_phrase(
    category: str,
    templates: list[MatchPhraseTemplate],
    existing_phrases: set[str],
) -> str:
    candidates = [t for t in templates if t.enabled and t.category == category]
    if not candidates:
        candidates = [t for t in templates if t.enabled]
    if not candidates:
        raise ValueError("没有可用的匹配句模板")
    for _ in range(200):
        template = _random.choice(candidates)
        phrase = _fill_phrase_template(template.phrase_template, template.variables)
        if phrase not in existing_phrases:
            return phrase
    raise RuntimeError("无法生成唯一匹配句，请增加匹配句模板或变量池")


_LLM_OUTPUT_RE = re.compile(
    r"(?:Subject|主题)[:：]\s*(.+?)(?:\n|$).*?(?:Body|正文)[:：]\s*(.+)",
    re.DOTALL,
)


def parse_llm_output(raw: str, match_phrase: str) -> RenderedMessage:
    import hashlib

    match = _LLM_OUTPUT_RE.search(raw.strip())
    if match:
        subject = match.group(1).strip()
        body = match.group(2).strip()
    else:
        lines = raw.strip().splitlines()
        subject = lines[0][:50] if lines else "邮件"
        body = raw.strip()

    if match_phrase and match_phrase not in body:
        body = body.rstrip() + "\n\n" + match_phrase

    phrase_hash = hashlib.md5(match_phrase.encode()).hexdigest()[:12] if match_phrase else ""

    return RenderedMessage(
        subject=subject,
        body=body,
        token=match_phrase,
        headers={
            "X-Forward-Check-Hash": phrase_hash,
        },
    )
