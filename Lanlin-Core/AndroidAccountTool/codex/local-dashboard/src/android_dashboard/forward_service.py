"""Network adapters and orchestration for forwarding checks."""
from __future__ import annotations

import email
import hashlib
import imaplib
import secrets
import smtplib
import sqlite3
import threading
import time
import json
import os
import base64
import inspect
import re
from html import unescape
from pathlib import Path
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from email.policy import default
from typing import Any, Callable, Iterable

from .forwarding import MailSender, RenderedMessage, can_recheck_item, classify_forward_result, render_template, default_templates, summarize_results
from .forward_repository import ForwardAlertRepository, ForwardCheckRepository, ForwardMessageRepository, SenderMailboxRepository
from .forward_alerts import ForwardAlertNotifier, build_run_summary
from .forward_monitor_repository import (
    ForwardMonitorRepository,
    ForwardMonitorEventRepository,
)


class SmtpMailSender:
    """Generic SMTP sender; Outlook is configured by host/port, not hard-coded."""
    def __init__(self, host: str, port: int = 587, *, use_tls: bool = True, timeout: float = 30):
        self.host, self.port, self.use_tls, self.timeout = host, port, use_tls, timeout

    def send(self, *, sender: str, password: str, recipient: str, message: EmailMessage, username: str | None = None) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as client:
            if self.use_tls:
                client.starttls()
            client.login(username or sender, password)
            client.send_message(message, from_addr=sender, to_addrs=[recipient])

    def test_connection(self, *, sender: str, password: str, username: str | None = None) -> None:
        """Authenticate without sending a message (used by the sender-pool UI)."""
        with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as client:
            if self.use_tls:
                client.starttls()
            client.login(username or sender, password)


class OutlookMailSender(SmtpMailSender):
    """Microsoft Outlook/365 SMTP implementation (STARTTLS on port 587)."""
    def __init__(self, *, host: str = "smtp.office365.com", port: int = 587, timeout: float = 30):
        super().__init__(host, port, use_tls=True, timeout=timeout)


class GmailMailSender(SmtpMailSender):
    def __init__(self, *, timeout: float = 30):
        super().__init__("smtp.gmail.com", 465, use_tls=False, timeout=timeout)

    def send(self, **kwargs: Any) -> None:
        with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout) as client:
            client.login(kwargs.get("username") or kwargs["sender"], kwargs["password"])
            client.send_message(kwargs["message"], from_addr=kwargs["sender"], to_addrs=[kwargs["recipient"]])

    def test_connection(self, *, sender: str, password: str, username: str | None = None) -> None:
        with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout) as client:
            client.login(username or sender, password)


class QQMailSender(SmtpMailSender):
    def __init__(self, *, timeout: float = 30):
        super().__init__("smtp.qq.com", 465, use_tls=False, timeout=timeout)

    def send(self, **kwargs: Any) -> None:
        with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout) as client:
            client.login(kwargs.get("username") or kwargs["sender"], kwargs["password"])
            client.send_message(kwargs["message"], from_addr=kwargs["sender"], to_addrs=[kwargs["recipient"]])

    def test_connection(self, *, sender: str, password: str, username: str | None = None) -> None:
        with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout) as client:
            client.login(username or sender, password)


class Netease163MailSender(SmtpMailSender):
    def __init__(self, *, timeout: float = 30):
        super().__init__("smtp.163.com", 465, use_tls=False, timeout=timeout)

    def send(self, **kwargs: Any) -> None:
        with smtplib.SMTP_SSL(self.host, self.port, timeout=self.timeout) as client:
            client.login(kwargs.get("username") or kwargs["sender"], kwargs["password"])
            client.send_message(kwargs["message"], from_addr=kwargs["sender"], to_addrs=[kwargs["recipient"]])

    test_connection = QQMailSender.test_connection

    def send_oauth2(self, *, sender: str, access_token: str, recipient: str, message: EmailMessage) -> None:
        with smtplib.SMTP(self.host, self.port, timeout=self.timeout) as client:
            client.starttls()
            auth = base64.b64encode(f"user={sender}\x01auth=Bearer {access_token}\x01\x01".encode()).decode()
            code, _ = client.docmd("AUTH", "XOAUTH2 " + auth)
            if code >= 400: raise smtplib.SMTPAuthenticationError(code, "XOAUTH2 authentication failed")
            client.send_message(message, from_addr=sender, to_addrs=[recipient])


def load_sender_config(path: str | Path) -> list[dict[str, Any]]:
    """Load local sender credentials and fixed target allow-lists."""
    payload = json.loads(Path(path).read_text(encoding="utf-8"))
    rows = payload.get("senders", payload) if isinstance(payload, dict) else payload
    if not isinstance(rows, list): raise ValueError("发件邮箱配置必须是 senders 数组")
    for row in rows:
        targets = row.get("targets", [])
        max_allowed = int(row.get("max_targets", 3))
        if len(targets) > max_allowed: raise ValueError(f"每个发件邮箱最多绑定 {max_allowed} 个目标邮箱")
        if len(set(str(x).casefold() for x in targets)) != len(targets): raise ValueError("发件邮箱目标不能重复")
    return [dict(row) for row in rows]


def create_mail_sender(config: dict[str, Any]) -> MailSender:
    provider = str(config.get("provider", "outlook")).lower()
    if provider == "outlook": return OutlookMailSender(host=str(config.get("host", "smtp.office365.com")), port=int(config.get("port", 587)))
    if provider in {"gmail", "google"}: return GmailMailSender()
    if provider in {"qq", "qqmail"}: return QQMailSender()
    if provider in {"163", "netease", "163mail"}: return Netease163MailSender()
    if provider == "smtp": return SmtpMailSender(str(config["host"]), int(config.get("port", 587)), use_tls=bool(config.get("use_tls", True)))
    raise ValueError(f"不支持的发件 provider: {provider}")


class ImapMailbox:
    def __init__(self, host: str, username: str, password: str, *, port: int = 993, folder: str = "INBOX", ssl: bool = True):
        self.host, self.username, self.password, self.port, self.folder, self.ssl = host, username, password, port, folder, ssl

    def fetch_since(self, uid: int = 0, *, limit: int | None = None, batch_size: int = 200) -> list[dict[str, Any]]:
        client = imaplib.IMAP4_SSL(self.host, self.port) if self.ssl else imaplib.IMAP4(self.host, self.port)
        try:
            typ, _ = client.login(self.username, self.password)
            if str(typ).upper() != "OK":
                raise RuntimeError("公共邮箱登录失败")
            typ, _ = client.select(self.folder)
            if str(typ).upper() != "OK":
                raise RuntimeError(f"公共邮箱文件夹不可用：{self.folder}")
            typ, data = client.uid("search", None, "ALL")
            if str(typ).upper() != "OK":
                raise RuntimeError("公共邮箱搜索失败")
            out: list[dict[str, Any]] = []
            candidates = [c for c in (data[0] or b"").split() if int(c) > uid]
            if limit is not None and limit > 0:
                candidates = candidates[:limit]
            effective_batch = min(batch_size, limit) if limit and limit > 0 else batch_size
            for raw_uid in candidates[:effective_batch]:
                value = int(raw_uid)
                typ, parts = client.uid("fetch", raw_uid, "(RFC822)")
                if str(typ).upper() != "OK":
                    raise RuntimeError(f"公共邮箱读取邮件失败：UID {value}")
                raw = next((part[1] for part in parts if isinstance(part, tuple) and len(part) > 1 and isinstance(part[1], (bytes, bytearray))), b"")
                if not raw:
                    continue
                msg = email.message_from_bytes(raw, policy=default)
                body = _extract_message_text(msg)
                out.append({"uid": value, "message_id": msg.get("Message-ID", ""), "sender": msg.get("From", ""), "subject": msg.get("Subject", ""), "date": msg.get("Date", ""), "body": body, "headers": dict(msg.items())})
            return out
        finally:
            try: client.logout()
            except Exception: pass


def _try_decode_payload(part: email.message.Message) -> str:
    """Decode a MIME part payload with multi-charset fallback.

    Tries the declared charset first, then common alternatives, and only
    falls back to ``errors="replace"`` as a last resort so that match
    phrases are not corrupted by replacement characters.
    """
    raw = part.get_payload(decode=True) or b""
    if not raw:
        return ""
    declared = part.get_content_charset()
    candidates = []
    if declared:
        candidates.append(declared)
    for fallback in ("utf-8", "gb18030", "latin-1"):
        if fallback not in candidates:
            candidates.append(fallback)
    for charset in candidates:
        try:
            return raw.decode(charset)
        except (UnicodeDecodeError, LookupError):
            continue
    return raw.decode("utf-8", errors="replace")


_STRIP_INVISIBLE_RE = re.compile(
    r"<(script|style|noscript)\b[^>]*>.*?</\1\s*>",
    re.DOTALL | re.IGNORECASE,
)
_HTML_COMMENT_RE = re.compile(r"<!--.*?-->", re.DOTALL)
_CDATA_RE = re.compile(r"<!\[CDATA\[.*?\]\]>", re.DOTALL)
_TAG_RE = re.compile(r"<[^>]+>")
_MULTI_SPACE_RE = re.compile(r"[ \t]+")
_MULTI_NEWLINE_RE = re.compile(r"\n{3,}")


def _strip_html(html: str) -> str:
    """Convert HTML to searchable plain text."""
    text = _STRIP_INVISIBLE_RE.sub(" ", html)
    text = _HTML_COMMENT_RE.sub(" ", text)
    text = _CDATA_RE.sub(" ", text)
    text = _TAG_RE.sub(" ", text)
    text = unescape(text)
    text = _MULTI_SPACE_RE.sub(" ", text)
    text = _MULTI_NEWLINE_RE.sub("\n\n", text)
    return text.strip()


_EXTRACTABLE_TYPES = {"text/plain", "text/html", "message/rfc822"}


def _extract_message_text(message: email.message.Message) -> str:
    """Decode plain/HTML and nested forwarded parts into searchable text."""
    chunks: list[str] = []
    for part in message.walk():
        if part.is_multipart():
            continue
        content_type = part.get_content_type().lower()
        if content_type not in _EXTRACTABLE_TYPES:
            continue
        try:
            content = part.get_content()
        except (LookupError, UnicodeError, AttributeError):
            content = _try_decode_payload(part)
        if isinstance(content, email.message.Message):
            chunks.append(_extract_message_text(content))
        else:
            text = str(content)
            if content_type == "text/html":
                text = _strip_html(text)
            chunks.append(text)
    return "\n".join(chunks)


def match_token(message: dict[str, Any], token: str) -> bool:
    if not token:
        return False
    headers = message.get("headers") or {}
    header_text = " ".join(f"{key}: {value}" for key, value in headers.items()) if isinstance(headers, dict) else str(headers)
    return token in " ".join(str(message.get(k, "")) for k in ("subject", "body", "message_id")) + " " + header_text


_TOKEN_RE = re.compile(r"\b[A-Z0-9]{6}\b")
_HEARTBEAT_RE = re.compile(r"\bHB-[a-f0-9]{10}\b")


def _message_token(message: dict[str, Any]) -> str | None:
    """Extract a forwarding token from all decoded mail surfaces."""
    headers = message.get("headers") or {}
    if isinstance(headers, dict):
        for key, value in headers.items():
            if str(key).casefold() == "x-forward-check-token":
                candidate = str(value).strip()
                if re.fullmatch(r"[A-Z0-9]{6}", candidate):
                    return candidate
    values = [message.get("subject", ""), message.get("body", ""), message.get("message_id", "")]
    if isinstance(headers, dict):
        values.extend(headers.values())
    match = _TOKEN_RE.search(" ".join(str(value) for value in values))
    return match.group(0) if match else None


def _send_with_optional_username(provider: MailSender, *, sender: Any, recipient: str, message: EmailMessage) -> None:
    """Pass a distinct SMTP login username when the adapter supports it.

    Third-party/fake adapters historically accepted only ``sender``; inspect
    the signature to remain backwards compatible without swallowing genuine
    TypeErrors raised inside an adapter implementation.
    """
    kwargs: dict[str, Any] = {
        "sender": sender.email,
        "password": sender.password,
        "recipient": recipient,
        "message": message,
    }
    parameters = inspect.signature(provider.send).parameters
    if "username" in parameters or any(parameter.kind == inspect.Parameter.VAR_KEYWORD for parameter in parameters.values()):
        kwargs["username"] = getattr(sender, "username", None) or sender.email
    provider.send(**kwargs)


def build_message(template: Any, *, token: str, task_id: int, sender: str, recipient: str, context: dict[str, Any] | None = None) -> EmailMessage:
    rendered = render_template(template, token=token, task_id=task_id, context=context)
    return rendered.as_email_message(sender=sender, recipient=recipient)


class ForwardTaskService:
    """Runs a local task in a daemon thread; network providers are injected."""
    def __init__(self, database: Any, *, sender_provider: MailSender | None = None, sender_factory: Callable[[Any], MailSender] | None = None, mailbox: ImapMailbox | None = None, poll: Callable[[], list[dict[str, Any]]] | None = None, scenario_engine: Any | None = None, send_interval_seconds: float = 0.0):
        self.repo = ForwardCheckRepository(database); self.alerts = ForwardAlertRepository(database)
        self.notifier = ForwardAlertNotifier(self.alerts)
        self.sender_provider, self.sender_factory, self.mailbox, self.poll = sender_provider, sender_factory, mailbox, poll
        self.scenario_engine = scenario_engine
        # Pause between consecutive sends inside run() so a batch is sent
        # with deliberate spacing instead of as one uninterrupted burst.
        # Defaults to 0 (no pacing) so tests and any caller that never sets
        # this stay exactly as fast as before; the running app assigns this
        # from the "运行设置" runtime setting (see app.py/routes/system.py).
        self.send_interval_seconds = max(0.0, float(send_interval_seconds))
        self._poll_lock = threading.Lock()
        self._heartbeat_secret = ""

    _PID_PATH = Path("local_data/forward_service.pid")

    def recover_stale_runs(self) -> None:
        """Mark stale preparing/sending runs as failed; resume waiting runs."""
        now = datetime.now(timezone.utc)
        for status in ("preparing", "sending"):
            for run in self.repo.list_runs(limit=200, status=status):
                self.repo.update_run(run["id"], status="failed",
                                     error_summary="应用重启，任务未完成",
                                     finished_at=now.isoformat())
        for run in self.repo.list_runs(limit=200, status="waiting"):
            started = run.get("poll_started_at") or run.get("send_finished_at")
            if not started:
                continue
            try:
                elapsed = (now - datetime.fromisoformat(
                    str(started).replace("Z", "+00:00")
                )).total_seconds()
            except (TypeError, ValueError):
                continue
            if elapsed < 2100:
                thread = threading.Thread(
                    target=self.poll_until_done, args=(run["id"],),
                    daemon=True, name=f"forward-recover-{run['id']}",
                )
                thread.start()

    def acquire_lock(self) -> bool:
        """Acquire a single-instance PID file lock; return False if already held."""
        if self._PID_PATH.exists():
            try:
                old_pid = int(self._PID_PATH.read_text().strip())
                os.kill(old_pid, 0)
                return False
            except (ValueError, OSError):
                pass
        self._PID_PATH.parent.mkdir(parents=True, exist_ok=True)
        self._PID_PATH.write_text(str(os.getpid()))
        return True

    def _release_lock(self) -> None:
        try:
            if self._PID_PATH.exists():
                self._PID_PATH.unlink()
        except OSError:
            pass

    def shutdown(self) -> None:
        """Stop the mailbox listener and release the PID lock."""
        if hasattr(self, "listener_stop_event"):
            self.listener_stop_event.set()
        self._release_lock()

    def _pick_fallback_sender(self, target_email: str, senders: dict[int, Any], *, exclude_id: int | None = None) -> Any | None:
        """Pick another sendable mailbox bound to the same target email.

        Mirrors the fallback rule already used by ``run()`` for automated
        sends: only mailboxes explicitly bound to this target via
        ``forward_sender_targets`` are eligible, so a one-click resend
        never sends from an unrelated mailbox. ``senders`` is expected to
        already be limited to currently sendable mailboxes (see
        ``SenderMailboxRepository.list(sendable_only=True)`` at the route
        layer), so no additional status check is needed here.
        """
        bound_ids = set(SenderMailboxRepository(self.repo.database).target_sender_ids(target_email))
        return next((candidate for candidate in senders.values() if candidate.id != exclude_id and candidate.id in bound_ids), None)

    def recheck_item(self, run_id: int, item_id: int, *, senders: dict[int, Any]) -> None:
        """Reset one unmatched item and resend it — per-row "重新检测".

        ``senders`` only contains mailboxes that are currently sendable.
        If the mailbox originally bound to this item has since become
        invalid (auth failure, paused, disabled, rate limited — i.e. it is
        "邮箱失效") it will be missing from ``senders``; this method then
        automatically switches to another mailbox already bound to the
        same target email instead of failing outright, so a single click
        can recover without an operator first fixing the original sender.
        """
        item = self.repo.reset_item_for_recheck(item_id)
        if item is None:
            raise ValueError("检测项不存在")
        if item["send_status"] != "pending":
            raise ValueError("该检测项状态不可重新检测")
        run = self.repo.get_run(run_id)
        if run is None:
            raise ValueError("检测任务不存在")
        template_mode = str(run.get("template_mode", "rotate"))
        original_sender_id = item.get("sender_id")
        sender = senders.get(original_sender_id)
        if sender is None:
            sender = self._pick_fallback_sender(item["target_email"], senders, exclude_id=original_sender_id)
            if sender is None:
                reason = "原发件邮箱已失效（认证失败或已暂停），且没有绑定该目标邮箱的其他可用发件邮箱" if original_sender_id else "未找到可用的发件邮箱"
                self.repo.update_item(item_id, send_status="failed", send_error=reason)
                raise ValueError(reason)
            self.repo.update_item(item_id, sender_id=sender.id)
        using_auto = self.scenario_engine is not None and template_mode in ("auto", "scenario_fixed", "scenario_stage_fixed")
        if using_auto:
            try:
                generated = self.scenario_engine.generate_email(item["target_email"], scenario_slug=item.get("scenario_slug"))
            except Exception as exc:
                self.repo.update_item(item_id, send_status="failed", send_error=f"LLM 生成失败: {str(exc)[:400]}")
                raise ValueError(f"LLM 生成失败：{exc}") from exc
            self.repo.update_item(item_id, scenario_slug=generated.scenario_slug, scenario_stage=generated.stage, match_phrase=generated.match_phrase, llm_provider=generated.llm_provider, llm_model=generated.llm_model, generation_prompt=generated.prompt_used[:2000], template_name=f"{generated.scenario_slug}.{generated.stage}", message_subject=generated.subject, message_body=generated.body)
            rendered = RenderedMessage(subject=generated.subject, body=generated.body, token=item.get("token") or generated.match_phrase or "", headers={"X-Forward-Check-Phrase": generated.match_phrase})
        else:
            presets = default_templates()
            template = presets[0] if presets else None
            if template is None:
                raise ValueError("没有可用模板")
            token = item.get("token") or item.get("match_phrase") or ""
            rendered = render_template(template, token=token)
            self.repo.update_item(item_id, template_name=template.name, template_category=template.category, message_subject=rendered.subject, message_body=rendered.body)
        sender_impl = self.sender_factory(sender) if self.sender_factory else self.sender_provider
        try:
            msg = rendered.as_email_message(sender=sender.email, recipient=item["target_email"])
            sender_impl.send(sender=sender.email, password=sender.password, recipient=item["target_email"], message=msg, username=sender.username)
            SenderMailboxRepository(self.repo.database).record_send(sender.id, succeeded=True)
            self.repo.update_item(item_id, send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
            self._reactivate_run_for_polling(run_id)
        except Exception as exc:
            SenderMailboxRepository(self.repo.database).record_send(sender.id, succeeded=False, error=str(exc)[:500])
            self.repo.update_item(item_id, send_status="failed", send_error=str(exc)[:500])
            raise ValueError(f"发送失败：{exc}") from exc

    def _reactivate_run_for_polling(self, run_id: int) -> None:
        """Flip an already-finished run back to 'waiting' and resume polling.

        ``recheck_item`` resets a single item back to ``forward_status=
        'waiting'`` after resending it, but if the parent run had already
        reached a terminal status (``completed``/``failed``/
        ``send_blocked``), nothing would ever poll for its reply again:
        the mailbox listener only scans runs whose own status is
        ``waiting`` (see ``start_listener``), and the run detail page's
        auto-refresh only keeps re-fetching while the run status is
        ``sending``/``waiting``/``preparing``. Without this, a resent
        item's forward status — and therefore whether it ends up matched
        or not — would silently never update again, which is exactly what
        made "重新检测"/"一键重发" look like it wasn't doing anything.
        """
        run = self.repo.get_run(run_id)
        if run is None or run.get("status") in ("sending", "waiting", "preparing"):
            return
        now = datetime.now(timezone.utc).isoformat()
        self.repo.update_run(run_id, status="waiting", poll_started_at=now, error_summary=None)
        if self.poll is not None:
            threading.Thread(
                target=self.poll_until_done, args=(run_id,),
                daemon=True, name=f"forward-recheck-poll-{run_id}",
            ).start()

    def recheck_all_failed_items(self, run_id: int, *, senders: dict[int, Any]) -> dict[str, Any]:
        """Resend every unmatched item in a run at once — bulk "一键重发".

        Same eligibility as the per-row button: anything that is not
        already ``success`` or ``delayed`` (see :func:`can_recheck_item`).
        Each item is retried independently through :meth:`recheck_item`
        (which already applies the invalid-sender fallback), so one item's
        failure never stops the rest from being attempted.
        """
        run = self.repo.get_run(run_id)
        if run is None:
            raise ValueError("检测任务不存在")
        candidates = [item for item in self.repo.list_items(run_id) if can_recheck_item(item)]
        succeeded = 0
        failures: list[dict[str, Any]] = []
        for item in candidates:
            try:
                self.recheck_item(run_id, item["id"], senders=senders)
                succeeded += 1
            except ValueError as exc:
                failures.append({"item_id": item["id"], "target_email": item.get("target_email"), "error": str(exc)})
        return {"total": len(candidates), "succeeded": succeeded, "failed": len(failures), "failures": failures}

    def start(self, run_id: int, *, templates: dict[int, Any] | None = None, senders: dict[int, Any] | None = None, template_override: Any | None = None, rotation_pool_override: list[Any] | None = None) -> threading.Thread:
        def worker() -> None:
            try:
                self.run(run_id, templates=templates or {}, senders=senders or {}, template_override=template_override, rotation_pool_override=rotation_pool_override)
                current = self.repo.get_run(run_id)
                if current and current.get("status") == "waiting":
                    if self.poll is None:
                        self._complete_run(run_id, status="failed", finished_at=datetime.now(timezone.utc).isoformat(), error_summary="公共邮箱监听未配置")
                    else:
                        self.poll_until_done(run_id)
            except Exception as exc:
                self._complete_run(run_id, status="failed", finished_at=datetime.now(timezone.utc).isoformat(), error_summary=str(exc)[:500])

        thread = threading.Thread(target=worker, daemon=True, name=f"forward-check-{run_id}")
        thread.start(); return thread

    def start_listener(self, *, interval: float = 30.0) -> threading.Thread:
        """Keep mailbox consumption alive independently of task worker threads.

        Polls both ``sending`` and ``waiting`` runs (every ``interval``
        seconds, 30s by default) and finalizes expired ``waiting`` ones.
        Polling while a batch is still ``sending`` matters once sends are
        paced (see ``send_interval_seconds``): a large batch can now take
        several minutes to fully send, and a reply to an early item must
        not sit unprocessed in the mailbox until the whole batch finishes
        — that would record an inflated ``received_at`` and misclassify a
        fast forward as delayed/timeout. ``_finalize_expired_run`` itself
        still no-ops for anything that is not ``waiting``, so sending runs
        are only polled, never timed out early. Alert notifications are
        sent **once** at creation time; the listener no longer re-sends
        open alerts periodically.
        """
        stop = threading.Event()
        self.listener_stop_event = stop
        from .forward_repository import ListenerStateRepository
        listener_state = ListenerStateRepository(self.repo.database)
        def loop() -> None:
            monitor_check_counter = 0
            cleanup_counter = 0
            while not stop.is_set():
                try:
                    pollable_runs = (
                        self.repo.list_runs(limit=200, status="sending")
                        + self.repo.list_runs(limit=200, status="waiting")
                    )
                    for run in pollable_runs:
                        run_id = int(run["id"])
                        self.poll_once(run_id)
                        self._finalize_expired_run(run_id)
                    try:
                        listener_state.update_status("running")
                    except Exception:
                        pass
                    monitor_check_counter += 1
                    if monitor_check_counter >= 120:
                        try:
                            self.check_monitor_health()
                        except Exception:
                            pass
                        monitor_check_counter = 0
                    cleanup_counter += 1
                    if cleanup_counter >= 2880:
                        try:
                            self.cleanup_monitor_events()
                        except Exception:
                            pass
                        cleanup_counter = 0
                except Exception as exc:
                    try:
                        listener_state.update_status("error", error=str(exc)[:500])
                    except Exception:
                        pass
                stop.wait(interval)
            try:
                listener_state.update_status("stopped")
            except Exception:
                pass
        thread = threading.Thread(target=loop, daemon=True, name="forward-mailbox-listener")
        thread.start()
        return thread

    def _finalize_expired_run(self, run_id: int, *, total_seconds: int = 2100) -> None:
        run = self.repo.get_run(run_id)
        if not run or run.get("status") != "waiting":
            return
        if not self._has_pending_items(run_id):
            self._refresh_run(run_id)
            self._complete_run(run_id, status="completed", finished_at=datetime.now(timezone.utc).isoformat())
            return
        started = run.get("poll_started_at") or run.get("send_finished_at")
        try:
            elapsed = (datetime.now(timezone.utc) - datetime.fromisoformat(str(started).replace("Z", "+00:00"))).total_seconds()
        except (TypeError, ValueError):
            return
        if elapsed < total_seconds:
            return
        for item in self.repo.list_items(run_id):
            if item.get("send_status") == "sent" and item.get("forward_status") in {"waiting", "pending"}:
                self.repo.update_item(item["id"], forward_status="timeout", failure_reason="超过观察窗口未收到转发")
        self._refresh_run(run_id)
        stats = summarize_results(self.repo.list_items(run_id))
        if stats["target_count"] >= 5 and stats["success_rate"] < 0.5:
            alert_id = self.alerts.create(kind="run_low_forward_rate", level="high", message=f"批次转发成功率偏低：任务 #{run_id}", run_id=run_id, details={"success_rate": stats["success_rate"], "target_count": stats["target_count"]})
            self.notifier.notify(alert_id)
        self._complete_run(run_id, status="completed", finished_at=datetime.now(timezone.utc).isoformat())

    def run(self, run_id: int, *, templates: dict[int, Any], senders: dict[int, Any], template_override: Any | None = None, rotation_pool_override: list[Any] | None = None) -> None:
        items = self.repo.list_items(run_id); self.repo.update_run(run_id, status="sending", send_started_at=datetime.now(timezone.utc).isoformat())
        run = self.repo.get_run(run_id) or {}
        template_mode = str(run.get("template_mode", "rotate"))
        presets = default_templates()
        rotation_pool = list(rotation_pool_override) if rotation_pool_override else list(presets)
        sender_repo = SenderMailboxRepository(self.repo.database)
        retry_queue: list[tuple[dict[str, Any], Any, Any, str]] = []
        for index, item in enumerate(items):
            current = self.repo.get_run(run_id)
            if current is None or current.get("status") == "cancelled":
                return
            if index > 0 and self.send_interval_seconds > 0:
                # Space sends out instead of firing the whole batch as one
                # burst — a burst is what made the per-minute sender limit
                # trip almost immediately for large batches (see the
                # sliding-window fix in SenderMailboxRepository.can_send).
                time.sleep(self.send_interval_seconds)
            sender = senders.get(item.get("sender_id"))
            using_auto = self.scenario_engine is not None and template_mode == "auto"
            template = None
            if not using_auto:
                if template_override:
                    template = template_override
                elif templates.get(item.get("template_id")):
                    template = templates[item.get("template_id")]
                elif template_mode == "random" and rotation_pool:
                    template = secrets.choice(rotation_pool)
                elif template_mode == "rotate" and rotation_pool:
                    template = rotation_pool[index % len(rotation_pool)]
                else:
                    template = rotation_pool[0] if rotation_pool else None
                    if template and hasattr(template, "id") and not item.get("template_id"):
                        self.repo.update_item(item["id"], template_id=int(template.id))
            if not sender or (not using_auto and not template):
                self.repo.update_item(item["id"], send_status="failed", send_error="未配置发件 provider、发件箱或模板")
                continue
            allowed, limit_reason = sender_repo.can_send(sender.id)
            if not allowed:
                fallback = next((candidate for candidate in senders.values()
                                 if candidate.id != sender.id and candidate.enabled
                                 and candidate.id in sender_repo.target_sender_ids(item["target_email"])
                                 and sender_repo.can_send(candidate.id)[0]), None)
                if fallback is not None:
                    sender = fallback
                    self.repo.update_item(item["id"], sender_id=sender.id)
                else:
                    retry_queue.append((item, sender, template, limit_reason or "发件受限"))
                    continue
            if using_auto:
                try:
                    generated = self.scenario_engine.generate_email(
                        item["target_email"],
                        scenario_slug=item.get("scenario_slug"),
                    )
                except Exception as exc:
                    self.repo.update_item(item["id"], send_status="failed", send_error=f"LLM 生成失败: {str(exc)[:400]}")
                    continue
                self.repo.update_item(item["id"],
                    scenario_slug=generated.scenario_slug,
                    scenario_stage=generated.stage,
                    match_phrase=generated.match_phrase,
                    llm_provider=generated.llm_provider,
                    llm_model=generated.llm_model,
                    generation_prompt=generated.prompt_used[:2000],
                    template_name=f"{generated.scenario_slug}.{generated.stage}",
                    message_subject=generated.subject,
                    message_body=generated.body,
                )
                try:
                    msg = EmailMessage()
                    msg["From"] = sender.email
                    msg["To"] = item["target_email"]
                    msg["Subject"] = generated.subject
                    if generated.match_phrase:
                        msg["X-Forward-Check-Hash"] = hashlib.md5(generated.match_phrase.encode()).hexdigest()[:12]
                    msg.set_content(generated.body)
                    provider = self.sender_factory(sender) if self.sender_factory else self.sender_provider
                    if provider is None:
                        raise RuntimeError("未配置发件 provider")
                    _send_with_optional_username(provider, sender=sender, recipient=item["target_email"], message=msg)
                    try:
                        sender_repo.record_send(sender.id, succeeded=True)
                    except Exception:
                        pass
                    self.scenario_engine.advance_after_send(item["target_email"], generated.scenario_slug, stage=generated.stage)
                    self.repo.update_item(item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
                except Exception as exc:
                    try:
                        sender_repo.record_send(sender.id, succeeded=False, error=str(exc)[:500])
                    except Exception:
                        pass
                    self.repo.update_item(item["id"], send_status="failed", send_error=f"邮件发送失败: {str(exc)[:400]}")
                continue
            try:
                provider = self.sender_factory(sender) if self.sender_factory else self.sender_provider
                if provider is None:
                    raise RuntimeError("未配置发件 provider")
                message = build_message(template, token=item["token"], task_id=run_id, sender=sender.email, recipient=item["target_email"])
                self.repo.update_item(item["id"], template_name=str(getattr(template, "name", "自定义模板") or "自定义模板"),
                                      template_category=str(getattr(template, "category", "") or ""),
                                      template_version=str(getattr(template, "updated_at", "") or getattr(template, "id", "") or "内置"),
                                      message_subject=message["Subject"], message_body=message.get_content())
                _send_with_optional_username(provider, sender=sender, recipient=item["target_email"], message=message)
                try:
                    sender_repo.record_send(sender.id, succeeded=True)
                except Exception:
                    pass
                self.repo.update_item(item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
            except Exception as exc:
                try:
                    sender_repo.record_send(sender.id, succeeded=False, error=str(exc)[:500])
                except Exception:
                    pass
                fallback_sent = False
                for candidate in senders.values():
                    if candidate.id == sender.id or not candidate.enabled:
                        continue
                    if candidate.id not in sender_repo.target_sender_ids(item["target_email"]):
                        continue
                    if not sender_repo.can_send(candidate.id)[0]:
                        continue
                    try:
                        fb_provider = self.sender_factory(candidate) if self.sender_factory else self.sender_provider
                        if fb_provider is None:
                            continue
                        fb_message = build_message(template, token=item["token"], task_id=run_id, sender=candidate.email, recipient=item["target_email"])
                        self.repo.update_item(item["id"], sender_id=candidate.id,
                                              template_name=str(getattr(template, "name", "自定义模板") or "自定义模板"),
                                              template_category=str(getattr(template, "category", "") or ""),
                                              template_version=str(getattr(template, "updated_at", "") or getattr(template, "id", "") or "内置"),
                                              message_subject=fb_message["Subject"], message_body=fb_message.get_content())
                        _send_with_optional_username(fb_provider, sender=candidate, recipient=item["target_email"], message=fb_message)
                        try:
                            sender_repo.record_send(candidate.id, succeeded=True)
                        except Exception:
                            pass
                        self.repo.update_item(item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
                        fallback_sent = True
                        break
                    except Exception:
                        continue
                if not fallback_sent:
                    self.repo.update_item(item["id"], send_status="failed", send_error=str(exc)[:500])
                    latest = sender_repo.get(sender.id)
                    level = "highest" if latest and latest.consecutive_failures >= latest.failure_threshold else "high"
                    alert_id = self.alerts.create(kind="sender_failure", level=level, message=f"发件失败：{sender.email}", run_id=run_id, item_id=item["id"], sender_id=sender.id, details={"error": str(exc)[:500]})
                    self.notifier.notify(alert_id)
        if retry_queue:
            retry_deadline = time.monotonic() + 60
            while retry_queue and time.monotonic() < retry_deadline:
                current = self.repo.get_run(run_id)
                if current is None or current.get("status") == "cancelled":
                    return
                time.sleep(5)
                remaining: list[tuple[dict[str, Any], Any, Any, str]] = []
                for queued_item, queued_sender, queued_template, queued_reason in retry_queue:
                    ok, _ = sender_repo.can_send(queued_sender.id)
                    if not ok:
                        remaining.append((queued_item, queued_sender, queued_template, queued_reason))
                        continue
                    try:
                        q_provider = self.sender_factory(queued_sender) if self.sender_factory else self.sender_provider
                        if q_provider is None:
                            raise RuntimeError("未配置发件 provider")
                        if using_auto:
                            # `queued_template` is always None for auto-generated (LLM
                            # scenario) items, since the main loop never resolves a
                            # static template for them. Re-run scenario generation here
                            # instead of calling build_message(None, ...), which would
                            # unconditionally raise and strand the item in this queue.
                            generated = self.scenario_engine.generate_email(
                                queued_item["target_email"], scenario_slug=queued_item.get("scenario_slug"),
                            )
                            self.repo.update_item(queued_item["id"],
                                scenario_slug=generated.scenario_slug,
                                scenario_stage=generated.stage,
                                match_phrase=generated.match_phrase,
                                llm_provider=generated.llm_provider,
                                llm_model=generated.llm_model,
                                generation_prompt=generated.prompt_used[:2000],
                                template_name=f"{generated.scenario_slug}.{generated.stage}",
                                message_subject=generated.subject,
                                message_body=generated.body,
                            )
                            q_msg = EmailMessage()
                            q_msg["From"] = queued_sender.email
                            q_msg["To"] = queued_item["target_email"]
                            q_msg["Subject"] = generated.subject
                            if generated.match_phrase:
                                q_msg["X-Forward-Check-Hash"] = hashlib.md5(generated.match_phrase.encode()).hexdigest()[:12]
                            q_msg.set_content(generated.body)
                            _send_with_optional_username(q_provider, sender=queued_sender, recipient=queued_item["target_email"], message=q_msg)
                            try:
                                sender_repo.record_send(queued_sender.id, succeeded=True)
                            except Exception:
                                pass
                            self.scenario_engine.advance_after_send(queued_item["target_email"], generated.scenario_slug, stage=generated.stage)
                        else:
                            q_msg = build_message(queued_template, token=queued_item["token"], task_id=run_id, sender=queued_sender.email, recipient=queued_item["target_email"])
                            self.repo.update_item(queued_item["id"],
                                                  template_name=str(getattr(queued_template, "name", "自定义模板") or "自定义模板"),
                                                  template_category=str(getattr(queued_template, "category", "") or ""),
                                                  template_version=str(getattr(queued_template, "updated_at", "") or getattr(queued_template, "id", "") or "内置"),
                                                  message_subject=q_msg["Subject"], message_body=q_msg.get_content())
                            _send_with_optional_username(q_provider, sender=queued_sender, recipient=queued_item["target_email"], message=q_msg)
                            try:
                                sender_repo.record_send(queued_sender.id, succeeded=True)
                            except Exception:
                                pass
                        self.repo.update_item(queued_item["id"], send_status="sent", forward_status="waiting", sent_at=datetime.now(timezone.utc).isoformat())
                    except Exception:
                        remaining.append((queued_item, queued_sender, queued_template, queued_reason))
                retry_queue = remaining
            for queued_item, queued_sender, _, queued_reason in retry_queue:
                self.repo.update_item(queued_item["id"], send_status="failed", send_error=queued_reason)
                alert_id = self.alerts.create(kind="sender_rate_limit", level="high", message=f"发件受限：{queued_sender.email}", run_id=run_id, item_id=queued_item["id"], sender_id=queued_sender.id, details={"error": queued_reason})
                self.notifier.notify(alert_id)
        self._refresh_run(run_id)
        current = self.repo.get_run(run_id)
        if current is None or current.get("status") == "cancelled":
            return
        stats = summarize_results(self.repo.list_items(run_id))
        if stats["target_count"] >= 5 and stats["success_rate"] < 0.5:
            alert_id = self.alerts.create(kind="run_low_success_rate", level="high", message=f"批次成功率偏低：任务 #{run_id}", run_id=run_id, details={"success_rate": stats["success_rate"], "target_count": stats["target_count"]})
            self.notifier.notify(alert_id)
        finished_at = datetime.now(timezone.utc).isoformat()
        if stats["sent_count"] == 0:
            self.repo.update_run(run_id, send_finished_at=finished_at)
            self._complete_run(run_id, status="failed", finished_at=finished_at, error_summary="所有目标邮件发送失败")
            return
        self.repo.update_run(run_id, status="waiting", send_finished_at=finished_at, poll_started_at=finished_at)

    def _complete_run(self, run_id: int, *, status: str, finished_at: str, error_summary: str | None = None) -> None:
        """Finish a run: persist final status, resolve alerts, send summary."""
        update_fields: dict[str, Any] = {"status": status, "finished_at": finished_at}
        if error_summary:
            update_fields["error_summary"] = error_summary
        self.repo.update_run(run_id, **update_fields)
        self.alerts.resolve_by_run(run_id)
        run = self.repo.get_run(run_id)
        if run is None:
            return
        items = self.repo.list_items(run_id)
        stats = summarize_results(items)
        summary = build_run_summary(run, items, stats)
        try:
            self.notifier.notify_run_summary(summary)
        except Exception:
            pass

    def _refresh_run(self, run_id: int) -> None:
        stats = summarize_results(self.repo.list_items(run_id))
        # target_count is kept in sync with the merged-by-email count (see
        # summarize_results) so the task list and the run detail page never
        # show two different "target" numbers for the same batch.
        self.repo.update_run(run_id, target_count=stats["target_count"], sent_count=stats["sent_count"], received_count=stats["received_count"], success_count=stats["success_count"], delayed_count=stats["delayed_count"], timeout_count=stats["timeout_count"], send_failed_count=stats["send_failed_count"])

    def _has_pending_items(self, run_id: int) -> bool:
        """True if any sent item is still waiting for its forwarded reply."""
        return any(
            item.get("send_status") == "sent" and item.get("forward_status") in ("waiting", "pending")
            for item in self.repo.list_items(run_id)
        )

    def _match_by_phrase(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Try to match a forwarded email by its match_phrase content."""
        body = str(message.get("body", ""))
        subject = str(message.get("subject", ""))
        search_text = subject + " " + body
        headers = message.get("headers") or {}
        msg_hash = ""
        if isinstance(headers, dict):
            for key, value in headers.items():
                if str(key).casefold() == "x-forward-check-hash":
                    msg_hash = str(value).strip()
                    break
        with self.repo.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_check_items WHERE match_phrase IS NOT NULL AND send_status='sent' AND forward_status='waiting'"
            ).fetchall()
        for row in rows:
            phrase = str(row["match_phrase"])
            if msg_hash:
                expected_hash = hashlib.md5(phrase.encode()).hexdigest()[:12]
                if msg_hash == expected_hash:
                    return {key: row[key] for key in row.keys()}
            if phrase in search_text:
                return {key: row[key] for key in row.keys()}
            if phrase.casefold() in search_text.casefold():
                return {key: row[key] for key in row.keys()}
            normalized_phrase = re.sub(r'\s+', '', phrase)
            normalized_text = re.sub(r'\s+', '', search_text)
            if normalized_phrase in normalized_text:
                return {key: row[key] for key in row.keys()}
            if normalized_phrase.casefold() in normalized_text.casefold():
                return {key: row[key] for key in row.keys()}
        return None

    def _try_self_heartbeat_match(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Match a heartbeat sent directly by the monitored account itself.

        The Apps Script heartbeat sends mail using the monitored account's
        own Gmail identity straight to the shared mailbox — it never goes
        through any forwarding rule — so the message's own ``From`` address
        already proves which account it came from. This lets the heartbeat
        body stay free-form (no token / fixed phrase needed), which keeps
        it from looking like templated bulk mail to spam filters.
        """
        sender = str(message.get("sender", ""))
        headers = message.get("headers") or {}
        candidates: list[str] = []
        if sender:
            candidates.append(sender.strip())
        if isinstance(headers, dict):
            from_header = headers.get("From", "")
            if from_header and "@" in str(from_header):
                candidates.append(str(from_header).strip())
        monitor_repo = ForwardMonitorRepository(self.repo.database)
        for candidate in candidates:
            clean = re.sub(r".*<(.+?)>.*", r"\1", candidate).strip()
            monitor = monitor_repo.get_by_email(clean)
            if monitor is None or monitor["setup_status"] not in ("awaiting_heartbeat", "active"):
                continue
            received_at = datetime.now(timezone.utc).isoformat()
            monitor_repo.update_heartbeat(monitor["id"], received_at)
            if monitor["setup_status"] == "awaiting_heartbeat":
                monitor_repo.update(monitor["id"], setup_status="active", health_status="healthy")
            elif monitor["setup_status"] == "active":
                monitor_repo.update(monitor["id"], health_status="healthy")
            ForwardMonitorEventRepository(self.repo.database).record(
                monitor["id"],
                "heartbeat",
                message_uid=str(message.get("uid", "")),
                sender_email=message.get("sender"),
                subject=str(message.get("subject", ""))[:200],
                received_at=received_at,
            )
            return monitor
        return None

    def _try_heartbeat_match(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Legacy fallback: match an ``HB-xxxxxxxxxx`` token in the body/subject.

        Superseded by ``_try_self_heartbeat_match`` (sender-address based),
        but kept so any already-deployed Apps Script that still embeds the
        token in its body keeps working without redeployment.
        """
        body = str(message.get("body", ""))
        subject = str(message.get("subject", ""))
        search_text = subject + " " + body
        match = _HEARTBEAT_RE.search(search_text)
        if not match:
            return None
        token = match.group(0)
        monitor_repo = ForwardMonitorRepository(self.repo.database)
        monitor = monitor_repo.get_by_heartbeat_token(token)
        if monitor is None:
            return None
        received_at = datetime.now(timezone.utc).isoformat()
        monitor_repo.update_heartbeat(monitor["id"], received_at)
        if monitor["setup_status"] == "awaiting_heartbeat":
            monitor_repo.update(
                monitor["id"],
                setup_status="active",
                health_status="healthy",
            )
        elif monitor["setup_status"] == "active":
            monitor_repo.update(monitor["id"], health_status="healthy")
        ForwardMonitorEventRepository(self.repo.database).record(
            monitor["id"],
            "heartbeat",
            message_uid=str(message.get("uid", "")),
            sender_email=message.get("sender"),
            subject=str(message.get("subject", ""))[:200],
            received_at=received_at,
        )
        return monitor

    def _try_natural_match(self, message: dict[str, Any]) -> dict[str, Any] | None:
        """Attribute a message to a monitor by its relay email address."""
        sender = str(message.get("sender", ""))
        headers = message.get("headers") or {}
        candidates: list[str] = []
        if sender:
            candidates.append(sender.strip())
        if isinstance(headers, dict):
            for key in ("From", "X-Original-Sender", "X-Forwarded-For"):
                value = headers.get(key, "")
                if value and "@" in str(value):
                    candidates.append(str(value).strip())
        monitor_repo = ForwardMonitorRepository(self.repo.database)
        for candidate in candidates:
            clean = re.sub(r".*<(.+?)>.*", r"\1", candidate).strip()
            monitor = monitor_repo.get_by_relay(clean)
            if monitor and monitor["setup_status"] in ("active", "awaiting_heartbeat"):
                received_at = datetime.now(timezone.utc).isoformat()
                monitor_repo.update_natural(monitor["id"], received_at)
                ForwardMonitorEventRepository(self.repo.database).record(
                    monitor["id"],
                    "natural",
                    message_uid=str(message.get("uid", "")),
                    sender_email=message.get("sender"),
                    subject=str(message.get("subject", ""))[:200],
                    received_at=received_at,
                )
                return monitor
        return None

    def check_monitor_health(self) -> dict[str, int]:
        """Evaluate health of all active monitors and generate alerts for transitions."""
        monitor_repo = ForwardMonitorRepository(self.repo.database)
        now = datetime.now(timezone.utc)
        counts: dict[str, int] = {"healthy": 0, "heartbeat_missing": 0, "silent": 0, "recovered": 0}

        for monitor in monitor_repo.list_all(setup_status="active"):
            old_health = monitor["health_status"]
            new_health = self._evaluate_monitor_health(monitor, now)
            if old_health != new_health:
                monitor_repo.update(monitor["id"], health_status=new_health)
                if new_health in ("heartbeat_missing", "silent"):
                    level = "high" if new_health == "silent" else "normal"
                    self.alerts.create(
                        kind=f"monitor_{new_health}",
                        level=level,
                        message=f"{'链路沉默' if new_health == 'silent' else '心跳缺失'}：{monitor['target_email']}",
                        details={
                            "monitor_id": monitor["id"],
                            "last_heartbeat_at": monitor.get("last_heartbeat_at"),
                            "last_natural_at": monitor.get("last_natural_at"),
                        },
                    )
                elif new_health == "healthy" and old_health in ("heartbeat_missing", "silent"):
                    self.alerts.create(
                        kind="monitor_recovered",
                        level="normal",
                        message=f"链路恢复：{monitor['target_email']}",
                        details={"monitor_id": monitor["id"]},
                    )
                    counts["recovered"] += 1
            counts[new_health] = counts.get(new_health, 0) + 1

        for monitor in monitor_repo.list_all(setup_status="awaiting_heartbeat"):
            marked = monitor.get("setup_marked_at")
            if not marked:
                continue
            try:
                days = (now - datetime.fromisoformat(
                    str(marked).replace("Z", "+00:00")
                )).days
            except (TypeError, ValueError):
                continue
            if days >= 7:
                self.alerts.create(
                    kind="setup_stale",
                    level="normal",
                    message=f"脚本部署已 {days} 天未收到心跳：{monitor['target_email']}",
                    details={"monitor_id": monitor["id"], "days_waiting": days},
                )

        return counts

    @staticmethod
    def _evaluate_monitor_health(
        monitor: dict[str, Any], now: datetime
    ) -> str:
        interval = int(monitor.get("expected_interval_hours") or 48)
        grace = float(monitor.get("grace_factor") or 1.5)
        natural_hours = int(monitor.get("natural_silence_hours") or 120)

        hb_at = monitor.get("last_heartbeat_at")
        nat_at = monitor.get("last_natural_at")

        heartbeat_overdue = True
        if hb_at:
            try:
                deadline = datetime.fromisoformat(
                    str(hb_at).replace("Z", "+00:00")
                ) + timedelta(hours=interval * grace)
                heartbeat_overdue = now > deadline
            except (TypeError, ValueError):
                pass

        natural_silent = True
        if nat_at:
            try:
                deadline = datetime.fromisoformat(
                    str(nat_at).replace("Z", "+00:00")
                ) + timedelta(hours=natural_hours)
                natural_silent = now > deadline
            except (TypeError, ValueError):
                pass

        if not heartbeat_overdue:
            return "healthy"
        if heartbeat_overdue and not natural_silent:
            return "heartbeat_missing"
        return "silent"

    def cleanup_monitor_events(self, retention_days: int = 30) -> int:
        return ForwardMonitorEventRepository(self.repo.database).cleanup(retention_days)

    def _retry_unmatched_messages(self, message_repo: ForwardMessageRepository, affected_runs: set[int]) -> int:
        """Compensating scan: re-examine recent unmatched messages.

        Messages that arrived before their check item entered 'waiting'
        (race condition) or whose body was garbled on first pass can be
        recovered here.  Limits to 50 messages per call to avoid blocking.
        """
        retried = 0
        for msg_row in message_repo.list_recent_unmatched(hours=1, limit=50):
            body_excerpt = str(msg_row.get("body_excerpt") or "")
            subject = str(msg_row.get("subject") or "")
            if not body_excerpt and not subject:
                continue
            fake_message: dict[str, Any] = {
                "body": body_excerpt,
                "subject": subject,
                "headers": msg_row.get("headers") or {},
            }
            phrase_item = self._match_by_phrase(fake_message)
            if phrase_item and phrase_item.get("send_status") == "sent" and not phrase_item.get("received_at"):
                received = datetime.now(timezone.utc)
                affected_runs.add(int(phrase_item["run_id"]))
                try:
                    sent = datetime.fromisoformat(str(phrase_item["sent_at"]).replace("Z", "+00:00"))
                except (TypeError, ValueError):
                    sent = received
                status = classify_forward_result(sent, received)
                self.repo.update_item(phrase_item["id"], forward_status=status, received_at=received.isoformat(), latency_seconds=(received - sent).total_seconds())
                message_repo.update(msg_row["id"], match_status="matched", item_id=phrase_item["id"], run_id=int(phrase_item["run_id"]))
                retried += 1
                continue
            saved_token = msg_row.get("token")
            if saved_token:
                item = self.repo.get_item_by_token(str(saved_token))
                if item and item.get("send_status") == "sent" and not item.get("received_at"):
                    received = datetime.now(timezone.utc)
                    affected_runs.add(int(item["run_id"]))
                    try:
                        sent = datetime.fromisoformat(str(item["sent_at"]).replace("Z", "+00:00"))
                    except (TypeError, ValueError):
                        sent = received
                    status = classify_forward_result(sent, received)
                    self.repo.update_item(item["id"], forward_status=status, received_at=received.isoformat(), latency_seconds=(received - sent).total_seconds())
                    message_repo.update(msg_row["id"], match_status="matched", item_id=item["id"], run_id=int(item["run_id"]))
                    retried += 1
        return retried

    def poll_once(self, run_id: int | None = None) -> int:
        """Pull new mailbox messages once.

        ``run_id`` is only used to make sure that run's stats get refreshed
        even if none of the fetched messages happen to belong to it. Passing
        ``None`` lets this be triggered independently of any particular
        check run (e.g. a manual "refresh" button on the messages page) —
        every matched token still updates its own run via ``affected_runs``.
        """
        if self.poll is None: return 0
        message_repo = ForwardMessageRepository(self.repo.database)
        with self._poll_lock:
            last_uid = message_repo.last_uid()
            try:
                parameters = inspect.signature(self.poll).parameters
            except (TypeError, ValueError):
                # Compatibility for injected poll callables that do not
                # expose a signature (or retain the old zero-argument API).
                parameters = None
            messages = self.poll(last_uid) if parameters else self.poll()
            matched = 0
            max_uid = last_uid
            affected_runs: set[int] = {int(run_id)} if run_id is not None else set()
            for message in messages:
                raw_uid = message.get("uid")
                try:
                    message_uid = str(int(raw_uid)) if raw_uid not in (None, "") else None
                    max_uid = max(max_uid, int(raw_uid or 0))
                except (TypeError, ValueError):
                    message_uid = None
                # UID anomaly: empty/missing UID → record as manual_review
                if message_uid is None:
                    try:
                        message_repo.record(run_id=None, item_id=None, message_uid=None, message_id=message.get("message_id") or None, sender_email=message.get("sender"), subject=message.get("subject"), token=None, received_at=datetime.now(timezone.utc).isoformat(), headers=message.get("headers"), body_excerpt=str(message.get("body", ""))[:500], match_status="manual_review")
                    except sqlite3.IntegrityError:
                        pass
                    continue
                # UID anomaly: duplicate UID → skip if already processed
                if message_repo.exists_by_uid(message_uid):
                    continue
                # Try match_phrase matching first (new scenario system)
                phrase_item = self._match_by_phrase(message)
                if phrase_item and phrase_item.get("send_status") == "sent" and not phrase_item.get("received_at"):
                    received = datetime.now(timezone.utc)
                    affected_runs.add(int(phrase_item["run_id"]))
                    try:
                        sent = datetime.fromisoformat(str(phrase_item["sent_at"]).replace("Z", "+00:00"))
                    except (TypeError, ValueError):
                        sent = received
                    status = classify_forward_result(sent, received)
                    self.repo.update_item(phrase_item["id"], forward_status=status, received_at=received.isoformat(), latency_seconds=(received-sent).total_seconds())
                    if status == "delayed":
                        alert_id = self.alerts.create(kind="forward_delayed", level="high", message=f"转发延迟：{phrase_item.get('target_email')}", run_id=int(phrase_item["run_id"]), item_id=int(phrase_item["id"]), details={"latency_seconds": (received-sent).total_seconds()})
                        self.notifier.notify(alert_id)
                    try:
                        message_repo.record(run_id=int(phrase_item["run_id"]), item_id=phrase_item["id"], message_uid=message_uid, message_id=message.get("message_id") or None, sender_email=message.get("sender"), subject=message.get("subject"), token=phrase_item.get("match_phrase"), received_at=received.isoformat(), headers=message.get("headers"), body_excerpt=str(message.get("body", ""))[:500], match_status="matched")
                    except sqlite3.IntegrityError:
                        pass
                    matched += 1
                    continue
                # --- Heartbeat / natural traffic matching ---
                # Prefer sender-address matching: the heartbeat script sends
                # directly as the monitored account, so its own From header
                # already identifies it without needing any token in the
                # body (keeps the email content free-form / less spam-like).
                self_heartbeat_monitor = self._try_self_heartbeat_match(message)
                if self_heartbeat_monitor:
                    continue
                # Legacy fallback for older deployed scripts that still embed
                # an HB-xxxxxxxxxx token in the body/subject.
                heartbeat_monitor = self._try_heartbeat_match(message)
                if heartbeat_monitor:
                    continue
                natural_monitor = self._try_natural_match(message)
                if natural_monitor:
                    continue
                token = _message_token(message)
                if not token:
                    try:
                        message_repo.record(run_id=None, item_id=None, message_uid=message_uid, message_id=message.get("message_id") or None, sender_email=message.get("sender"), subject=message.get("subject"), token=None, received_at=datetime.now(timezone.utc).isoformat(), headers=message.get("headers"), body_excerpt=str(message.get("body", ""))[:500], match_status="unmatched")
                    except sqlite3.IntegrityError:
                        pass
                    continue
                item = self.repo.get_item_by_token(token)
                headers = message.get("headers") or {}
                task_header = next((str(value).strip() for key, value in headers.items() if str(key).casefold() == "x-forward-check-task"), "") if isinstance(headers, dict) else ""
                if item and task_header and task_header not in {str(item.get("run_id")), f"run-{item.get('run_id')}"}:
                    item = None
                if not item or item.get("send_status") != "sent" or item.get("received_at"):
                    # A token from another active task is still consumed and
                    # recorded; it must not be lost because the current poll
                    # call belongs to a different run.
                    try:
                        if item:
                            affected_runs.add(int(item["run_id"]))
                        message_repo.record(run_id=item.get("run_id") if item else None, item_id=item.get("id") if item else None, message_uid=message_uid, message_id=message.get("message_id") or None, sender_email=message.get("sender"), subject=message.get("subject"), token=token, received_at=datetime.now(timezone.utc).isoformat(), headers=message.get("headers"), body_excerpt=str(message.get("body", ""))[:500], match_status="duplicate" if item else "unmatched")
                    except sqlite3.IntegrityError:
                        pass
                    continue
                received = datetime.now(timezone.utc)
                affected_runs.add(int(item["run_id"]))
                try:
                    sent = datetime.fromisoformat(str(item["sent_at"]).replace("Z", "+00:00"))
                except (TypeError, ValueError):
                    sent = received
                status = classify_forward_result(sent, received)
                self.repo.update_item(item["id"], forward_status=status, received_at=received.isoformat(), latency_seconds=(received-sent).total_seconds())
                if status == "delayed":
                    alert_id = self.alerts.create(kind="forward_delayed", level="high", message=f"转发延迟：{item.get('target_email')}", run_id=int(item["run_id"]), item_id=int(item["id"]), details={"latency_seconds": (received-sent).total_seconds()})
                    self.notifier.notify(alert_id)
                try:
                    message_repo.record(run_id=int(item["run_id"]), item_id=item["id"], message_uid=message_uid, message_id=message.get("message_id") or None, sender_email=message.get("sender"), subject=message.get("subject"), token=token, received_at=received.isoformat(), headers=message.get("headers"), body_excerpt=str(message.get("body", ""))[:500], match_status="matched")
                except sqlite3.IntegrityError:
                    pass
                matched += 1
            # Consume every fetched UID, including unrelated/unmatched mail.
            if max_uid > last_uid:
                message_repo.set_last_uid(max_uid)
            # Compensating scan: try to match previously unmatched messages
            # against items that may have entered 'waiting' since they arrived.
            matched += self._retry_unmatched_messages(message_repo, affected_runs)
        for affected_run_id in affected_runs:
            self._refresh_run(affected_run_id)
        return matched

    def poll_until_done(self, run_id: int, *, fast_seconds: int = 300, total_seconds: int = 2100, stop_event: threading.Event | None = None) -> None:
        """Unified polling schedule: 30s for 5 minutes, then 5 minutes."""
        try:
            with self.repo.database.connect() as conn:
                rows = conn.execute("SELECT key,value FROM forward_runtime_settings").fetchall()
            settings = {str(row["key"]): int(row["value"]) for row in rows}
            fast_seconds = settings.get("fast_seconds", fast_seconds)
            total_seconds = settings.get("total_seconds", total_seconds)
            fast_interval = settings.get("fast_interval", 30)
            slow_interval = settings.get("slow_interval", 300)
        except Exception:
            fast_interval, slow_interval = 30, 300
        started = time.monotonic()
        consecutive_poll_errors = 0
        while time.monotonic() - started <= total_seconds:
            current = self.repo.get_run(run_id)
            if current is None or current.get("status") == "cancelled":
                return
            if stop_event and stop_event.is_set(): return
            try:
                self.poll_once(run_id)
                consecutive_poll_errors = 0
                if not self._has_pending_items(run_id):
                    now = datetime.now(timezone.utc).isoformat()
                    self._refresh_run(run_id)
                    self._complete_run(run_id, status="completed", finished_at=now)
                    return
            except Exception as exc:
                consecutive_poll_errors += 1
                # A transient mailbox fetch error (e.g. a reset TCP
                # connection) must not clobber a run whose targets were
                # already fully resolved by an earlier successful poll —
                # that used to produce a misleading "任务失败" alert next
                # to 100% success stats. Give a couple of quick retries a
                # chance before giving up on runs that still have targets
                # waiting for their forwarded reply.
                if self._has_pending_items(run_id):
                    if consecutive_poll_errors < 3:
                        time.sleep(min(30, 5 * consecutive_poll_errors))
                        continue
                    now = datetime.now(timezone.utc).isoformat()
                    self._complete_run(run_id, status="failed", finished_at=now, error_summary=f"公共邮箱拉取失败：{str(exc)[:450]}")
                    return
                # Nothing left to wait for — the run already succeeded or
                # failed on its own merits, so finish it normally instead
                # of reporting an unrelated mailbox error as the cause.
                now = datetime.now(timezone.utc).isoformat()
                self._complete_run(run_id, status="completed", finished_at=now)
                return
            elapsed = time.monotonic() - started
            interval = fast_interval if elapsed < fast_seconds else slow_interval
            if elapsed + interval > total_seconds: break
            time.sleep(interval)
        now = datetime.now(timezone.utc).isoformat()
        current = self.repo.get_run(run_id)
        if current is None or current.get("status") == "cancelled":
            return
        items = self.repo.list_items(run_id)
        for item in items:
            if item.get("send_status") == "sent" and item.get("forward_status") in ("waiting", "pending"):
                self.repo.update_item(item["id"], forward_status="timeout", failure_reason="超过 35 分钟未收到转发")
                alert_id = self.alerts.create(kind="forward_timeout", level="high", message=f"转发超时：{item.get('target_email')}", run_id=run_id, item_id=int(item["id"]), details={"reason": "超过 35 分钟未收到转发"})
                self.notifier.notify(alert_id)
        self._refresh_run(run_id)
        stats = summarize_results(self.repo.list_items(run_id))
        if stats["target_count"] >= 5 and stats["success_rate"] < 0.5:
            alert_id = self.alerts.create(kind="run_low_forward_rate", level="high", message=f"批次转发成功率偏低：任务 #{run_id}", run_id=run_id, details={"success_rate": stats["success_rate"], "target_count": stats["target_count"]})
            self.notifier.notify(alert_id)
        self._complete_run(run_id, status="completed", finished_at=now)


class ForwardScheduleRunner:
    """Poll due schedules and invoke a supplied task factory."""
    def __init__(self, database: Any, execute: Callable[[dict[str, Any]], int | None], *, interval: float = 30.0) -> None:
        self.database, self.execute, self.interval = database, execute, interval
        self.stop_event = threading.Event()

    def tick(self) -> int:
        from .forward_repository import ForwardScheduleRepository
        now = datetime.now(timezone.utc)
        repo = ForwardScheduleRepository(self.database)
        count = 0
        for schedule in repo.list():
            if not schedule["enabled"] or not schedule.get("next_run_at"):
                continue
            try:
                due = datetime.fromisoformat(schedule["next_run_at"].replace("Z", "+00:00")) <= now
            except ValueError:
                continue
            if not due:
                continue
            try:
                run_id = self.execute(schedule)
                if run_id is not None:
                    repo.mark_run(schedule["id"], run_id=run_id, last_run_at=now.isoformat(), next_run_at=(now + __import__("datetime").timedelta(days=1)).isoformat())
                    count += 1
                else:
                    repo.mark_error(schedule["id"], "没有可执行的目标或可用发件邮箱")
                    repo.mark_attempt(schedule["id"], last_run_at=now.isoformat(), next_run_at=(now + __import__("datetime").timedelta(days=1)).isoformat())
            except Exception as exc:
                repo.mark_error(schedule["id"], str(exc))
                repo.mark_attempt(schedule["id"], last_run_at=now.isoformat(), next_run_at=(now + __import__("datetime").timedelta(days=1)).isoformat())
        return count

    def shutdown(self) -> None:
        """Signal the schedule runner to stop."""
        self.stop_event.set()

    def start(self) -> threading.Thread:
        def loop() -> None:
            while not self.stop_event.is_set():
                try:
                    self.tick()
                except Exception:
                    pass
                self.stop_event.wait(self.interval)
        thread = threading.Thread(target=loop, daemon=True, name="forward-schedule-runner")
        thread.start()
        return thread
