"""SQLite repositories for forwarding-check runs and sender configuration."""

from __future__ import annotations

import json
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from typing import Any, Iterable, Mapping
from zoneinfo import ZoneInfo

from .db import Database, utc_now
from .forwarding import AccountProgress, MatchPhraseTemplate, Scenario, ScenarioStage, can_recheck_item


def _encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def _decode(value: str, fallback: Any) -> Any:
    try:
        result = json.loads(value)
    except (TypeError, json.JSONDecodeError):
        return fallback
    return result


_RATE_WINDOW_SECONDS = 3600  # matches the widest limit we enforce (per hour)
_TODAY_TZ = ZoneInfo("Asia/Shanghai")


def _recent_send_times(raw: str | None, now: datetime) -> list[datetime]:
    """Parse ``recent_sends_json`` and drop entries older than the rate window.

    Storing actual timestamps (instead of a counter that only "resets" when
    idle for 60s/3600s) is what makes the per-minute/per-hour limits a real
    sliding window: a sender that has been sending steadily is correctly
    throttled once N sends land inside the last 60 real seconds, and
    recovers as soon as the oldest of those N sends ages out — not only
    after a full 60s/3600s gap with no sends at all.
    """
    try:
        values = json.loads(raw) if raw else []
    except (TypeError, json.JSONDecodeError):
        values = []
    if not isinstance(values, list):
        values = []
    cutoff = now - timedelta(seconds=_RATE_WINDOW_SECONDS)
    parsed: list[datetime] = []
    for value in values:
        try:
            ts = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
        except (TypeError, ValueError):
            continue
        if ts >= cutoff:
            parsed.append(ts)
    return parsed


def _as_aware(value: datetime) -> datetime:
    return value if value.tzinfo is not None else value.replace(tzinfo=timezone.utc)


def _calendar_date(value: datetime) -> date:
    """Calendar date for the senders-page "今日发送" column.

    Uses Asia/Shanghai so "today" matches the operator's business day, not
    UTC midnight (which would roll over 8 hours early in China).
    """
    return _as_aware(value).astimezone(_TODAY_TZ).date()


def _sent_count_for_today(count: int, last_sent_at: str | None, now: datetime | None = None) -> int:
    """Return ``count`` only when the last successful send was today.

    ``sent_count_today`` is a stored incrementing counter; without this
    date check it never reset, so the senders page showed a lifetime
    total under the label "今日发送".
    """
    if count <= 0 or not last_sent_at:
        return 0
    try:
        last = datetime.fromisoformat(str(last_sent_at).replace("Z", "+00:00"))
    except (TypeError, ValueError):
        return 0
    current = now or datetime.now(timezone.utc)
    return count if _calendar_date(last) == _calendar_date(current) else 0


def _chunked(values: list[str], size: int) -> Iterable[list[str]]:
    """Yield ``values`` in chunks of at most ``size`` items.

    Keeps batch ``IN (...)`` queries under SQLite's bound-parameter limit
    even for unusually large account lists.
    """
    for start in range(0, len(values), size):
        yield values[start:start + size]


@dataclass(frozen=True)
class SenderMailboxRecord:
    id: int
    email: str
    username: str | None
    password: str
    enabled: bool
    status: str
    consecutive_failures: int
    sent_count_today: int
    sent_count_minute: int
    sent_count_hour: int
    last_sent_at: str | None
    paused_reason: str | None
    created_at: str
    updated_at: str
    provider: str = "smtp"
    host: str | None = None
    port: int | None = None
    use_tls: bool = True
    max_per_minute: int = 20
    max_per_hour: int = 200
    failure_threshold: int = 3
    max_targets: int = 3
    last_error: str | None = None
    connection_test_at: str | None = None
    connection_test_error: str | None = None
    recent_sends_json: str = "[]"


@dataclass(frozen=True)
class SenderTargetRecord:
    id: int
    sender_id: int
    target_email: str
    google_account: str | None
    package_name: str | None
    active: bool
    created_at: str


class SenderMailboxRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    @staticmethod
    def _load(row: Any) -> SenderMailboxRecord:
        return SenderMailboxRecord(
            id=int(row["id"]), email=str(row["email"]),
            username=row["username"], password=str(row["password"]),
            enabled=bool(row["enabled"]), status=str(row["status"]),
            consecutive_failures=int(row["consecutive_failures"]),
            sent_count_today=_sent_count_for_today(int(row["sent_count_today"]), row["last_sent_at"]),
            sent_count_minute=int(row["sent_count_minute"]),
            sent_count_hour=int(row["sent_count_hour"]),
            last_sent_at=row["last_sent_at"], paused_reason=row["paused_reason"],
            created_at=str(row["created_at"]), updated_at=str(row["updated_at"]),
            provider=str(row["provider"] or "smtp"), host=row["host"], port=row["port"], use_tls=bool(row["use_tls"]),
            max_per_minute=int(row["max_per_minute"]), max_per_hour=int(row["max_per_hour"]),
            failure_threshold=int(row["failure_threshold"]), max_targets=int(row["max_targets"]),
            last_error=row["last_error"],
            connection_test_at=row["connection_test_at"], connection_test_error=row["connection_test_error"],
            recent_sends_json=str(row["recent_sends_json"]) if "recent_sends_json" in row.keys() and row["recent_sends_json"] is not None else "[]",
        )

    def create(self, email: str, password: str, *, username: str | None = None, provider: str = "smtp", host: str | None = None, port: int | None = None, use_tls: bool = True, max_targets: int = 3) -> SenderMailboxRecord:
        if not email.strip() or not password:
            raise ValueError("发件邮箱和密码不能为空")
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "INSERT INTO forward_sender_mailboxes(email,username,password,provider,host,port,use_tls,max_targets,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?)",
                (email.strip(), username, password, provider, host, port, int(use_tls), int(max_targets), now, now),
            )
            sender_id = int(cur.lastrowid)
        value = self.get(sender_id)
        if value is None:
            raise RuntimeError("发件邮箱创建后无法读取")
        return value

    def get(self, sender_id: int) -> SenderMailboxRecord | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_sender_mailboxes WHERE id=?", (sender_id,)).fetchone()
        return self._load(row) if row else None

    def list(self, *, enabled_only: bool = False, sendable_only: bool = False) -> list[SenderMailboxRecord]:
        conditions: list[str] = []
        if enabled_only or sendable_only:
            conditions.append("enabled=1")
        if sendable_only:
            conditions.append("status NOT IN ('degraded','auth_failed','paused')")
        clause = (" WHERE " + " AND ".join(conditions)) if conditions else ""
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_sender_mailboxes" + clause + " ORDER BY id").fetchall()
        return [self._load(row) for row in rows]

    def record_send(self, sender_id: int, *, succeeded: bool, error: str | None = None) -> None:
        now_dt = datetime.now(timezone.utc)
        now = now_dt.isoformat()
        with self.database.transaction(immediate=True) as conn:
            if succeeded:
                row = conn.execute(
                    "SELECT recent_sends_json, last_sent_at, sent_count_today FROM forward_sender_mailboxes WHERE id=?",
                    (sender_id,),
                ).fetchone()
                recent = _recent_send_times(row["recent_sends_json"] if row else None, now_dt)
                recent.append(now_dt)
                recent_json = _encode([ts.isoformat() for ts in recent])
                stored_today = int(row["sent_count_today"]) if row and row["sent_count_today"] is not None else 0
                last_sent_at = row["last_sent_at"] if row else None
                today_count = _sent_count_for_today(stored_today, last_sent_at, now_dt) + 1
                conn.execute(
                    "UPDATE forward_sender_mailboxes SET status='healthy', consecutive_failures=0, last_error=NULL, "
                    "sent_count_today=?, sent_count_minute=sent_count_minute+1, sent_count_hour=sent_count_hour+1, "
                    "last_sent_at=?, paused_reason=NULL, recent_sends_json=?, updated_at=? WHERE id=?",
                    (today_count, now, recent_json, now, sender_id),
                )
            else:
                conn.execute(
                    "UPDATE forward_sender_mailboxes SET status=CASE WHEN consecutive_failures+1 >= failure_threshold THEN 'paused' ELSE 'degraded' END, enabled=CASE WHEN consecutive_failures+1 >= failure_threshold THEN 0 ELSE enabled END, consecutive_failures=consecutive_failures+1, last_error=?, paused_reason=CASE WHEN consecutive_failures+1 >= failure_threshold THEN '连续发送失败，已自动暂停' ELSE ? END, updated_at=? WHERE id=?",
                    (error, error, now, sender_id),
                )

    def add_target(self, sender_id: int, target_email: str, *, google_account: str | None = None, package_name: str | None = None) -> SenderTargetRecord:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            normalized_email = target_email.strip()
            existing = conn.execute(
                "SELECT id FROM forward_sender_targets WHERE sender_id=? AND target_email=?",
                (sender_id, normalized_email),
            ).fetchone()
            if existing:
                target_id = int(existing[0])
                conn.execute(
                    "UPDATE forward_sender_targets SET active=1,google_account=?,package_name=? WHERE id=?",
                    (google_account, package_name, target_id),
                )
            else:
                cur = conn.execute(
                    "INSERT INTO forward_sender_targets(sender_id,target_email,google_account,package_name,created_at) VALUES (?,?,?,?,?)",
                    (sender_id, normalized_email, google_account, package_name, now),
                )
                target_id = int(cur.lastrowid)
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_sender_targets WHERE id=?", (target_id,)).fetchone()
        if row is None:
            raise RuntimeError("目标邮箱创建后无法读取")
        return SenderTargetRecord(int(row["id"]), int(row["sender_id"]), str(row["target_email"]), row["google_account"], row["package_name"], bool(row["active"]), str(row["created_at"]))

    def remove_target(self, sender_id: int, target_id: int) -> bool:
        """Deactivate a binding while preserving its historical record."""
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "UPDATE forward_sender_targets SET active=0 WHERE id=? AND sender_id=? AND active=1",
                (target_id, sender_id),
            )
        return cur.rowcount > 0

    def clear_targets(self, sender_id: int) -> int:
        """Deactivate every active binding for this sender in one step.

        Historical rows stay in the table (``active=0``) so later rebinds
        can reuse the same target record, matching ``remove_target``.
        """
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "UPDATE forward_sender_targets SET active=0 WHERE sender_id=? AND active=1",
                (sender_id,),
            )
        return int(cur.rowcount)

    def list_targets(self, sender_id: int, *, active_only: bool = False) -> list[SenderTargetRecord]:
        clause = " AND active=1" if active_only else ""
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_sender_targets WHERE sender_id=?" + clause + " ORDER BY id", (sender_id,)).fetchall()
        return [SenderTargetRecord(int(r["id"]), int(r["sender_id"]), str(r["target_email"]), r["google_account"], r["package_name"], bool(r["active"]), str(r["created_at"])) for r in rows]

    def count_active_targets(self) -> dict[int, int]:
        """Return ``{sender_id: count}`` for all senders with active targets.

        A single ``GROUP BY`` query replaces the previous pattern of calling
        ``len(list_targets(sender_id, active_only=True))`` per sender,
        eliminating the N+1 bottleneck when computing sender capacities.
        """
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT sender_id, COUNT(*) AS cnt "
                "FROM forward_sender_targets WHERE active=1 GROUP BY sender_id"
            ).fetchall()
        return {int(row["sender_id"]): int(row["cnt"]) for row in rows}

    def target_sender_ids(self, target_email: str) -> list[int]:
        with self.database.connect() as conn:
            rows = conn.execute("SELECT sender_id FROM forward_sender_targets WHERE target_email=? AND active=1 ORDER BY sender_id", (target_email.strip(),)).fetchall()
        return [int(row[0]) for row in rows]

    def set_status(self, sender_id: int, status: str, reason: str | None = None) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_sender_mailboxes SET status=?, paused_reason=?, updated_at=? WHERE id=?", (status, reason, utc_now(), sender_id))

    def pause(self, sender_id: int, reason: str = "管理员暂停") -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_sender_mailboxes SET enabled=0,status='paused',paused_reason=?,updated_at=? WHERE id=?", (reason, utc_now(), sender_id))

    def resume(self, sender_id: int) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_sender_mailboxes SET enabled=1,status='healthy',consecutive_failures=0,paused_reason=NULL,last_error=NULL,updated_at=? WHERE id=?", (utc_now(), sender_id))

    def can_send(self, sender_id: int) -> tuple[bool, str | None]:
        """True if ``sender_id`` has spare capacity right now.

        Uses a real sliding window over the timestamps of its last hour of
        sends (see ``_recent_send_times``) instead of counters that only
        reset after an idle gap — that older design let the configured
        per-minute/per-hour limits drift from actual behaviour whenever
        sends kept happening steadily (see migration 0016).
        """
        sender = self.get(sender_id)
        if sender is None or not sender.enabled or sender.status in {"paused", "auth_failed", "rate_limited"}:
            return False, "发件邮箱未启用或已暂停"
        now = datetime.now(timezone.utc)
        recent = _recent_send_times(sender.recent_sends_json, now)
        minute_count = sum(1 for ts in recent if (now - ts).total_seconds() < 60)
        hour_count = len(recent)  # already pruned to the last hour
        if minute_count >= sender.max_per_minute:
            return False, "已达到每分钟发送上限"
        if hour_count >= sender.max_per_hour:
            return False, "已达到每小时发送上限"
        return True, None

    def record_connection_test(self, sender_id: int, *, succeeded: bool, error: str | None = None) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_sender_mailboxes SET connection_test_at=?,connection_test_error=?,status=CASE WHEN ? THEN 'healthy' ELSE 'degraded' END,updated_at=? WHERE id=?", (utc_now(), error, int(succeeded), utc_now(), sender_id))

    def update(self, sender_id: int, **fields: Any) -> None:
        allowed = {"email", "username", "password", "enabled", "max_per_minute", "max_per_hour", "failure_threshold", "max_targets", "provider", "host", "port", "use_tls"}
        if set(fields) - allowed:
            raise ValueError("不支持的发件邮箱字段")
        for key in ("max_per_minute", "max_per_hour", "failure_threshold", "max_targets"):
            if key in fields:
                try:
                    value = int(fields[key])
                except (TypeError, ValueError) as exc:
                    raise ValueError("发送上限、失败阈值和最大绑定数必须是正整数") from exc
                if value <= 0:
                    raise ValueError("发送上限、失败阈值和最大绑定数必须是正整数")
                fields[key] = value
        if "max_per_minute" in fields and "max_per_hour" in fields:
            if fields["max_per_hour"] < fields["max_per_minute"]:
                raise ValueError("每小时上限不能小于每分钟上限")
        if fields:
            with self.database.transaction(immediate=True) as conn:
                conn.execute("UPDATE forward_sender_mailboxes SET " + ",".join(f"{key}=?" for key in fields) + ",updated_at=? WHERE id=?", (*fields.values(), utc_now(), sender_id))

    def delete(self, sender_id: int) -> bool:
        """Remove a sender mailbox and its target bindings.

        Historical check items keep their rows but lose the sender
        reference (set to NULL) so that FK constraints do not block the
        deletion.  Targets are removed by the CASCADE rule.
        """
        with self.database.transaction(immediate=True) as conn:
            exists = conn.execute(
                "SELECT id FROM forward_sender_mailboxes WHERE id=?",
                (sender_id,),
            ).fetchone()
            if not exists:
                return False
            active = conn.execute(
                "SELECT COUNT(*) FROM forward_check_items i "
                "JOIN forward_check_runs r ON r.id=i.run_id "
                "WHERE i.sender_id=? AND r.status IN ('sending','waiting')",
                (sender_id,),
            ).fetchone()[0]
            if active:
                raise ValueError("该发件邮箱有正在执行的任务，请先等待任务完成或取消")
            conn.execute(
                "UPDATE forward_check_items SET sender_id=NULL WHERE sender_id=?",
                (sender_id,),
            )
            conn.execute(
                "DELETE FROM forward_sender_mailboxes WHERE id=?",
                (sender_id,),
            )
        return True

    def find_for_target(self, target_email: str) -> list[SenderTargetRecord]:
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_sender_targets WHERE target_email=? AND active=1 ORDER BY sender_id", (target_email.strip(),)).fetchall()
        return [SenderTargetRecord(int(r["id"]), int(r["sender_id"]), str(r["target_email"]), r["google_account"], r["package_name"], bool(r["active"]), str(r["created_at"])) for r in rows]

    def find_for_targets(self, target_emails: Iterable[str]) -> dict[str, list[SenderTargetRecord]]:
        """Batch variant of :meth:`find_for_target` for many emails at once.

        Runs a single ``IN`` query instead of one query per email, which
        avoids the N+1 pattern that made pages like the forwarding task
        center slow to load once the account list grew. The result is
        keyed by ``target_email.casefold()`` so callers can look up a
        binding list without worrying about case differences (the column
        is ``COLLATE NOCASE`` but Python dict lookups are not).
        """
        emails = [e.strip() for e in target_emails if e and e.strip()]
        if not emails:
            return {}
        result: dict[str, list[SenderTargetRecord]] = {}
        for batch in _chunked(emails, 400):
            placeholders = ",".join("?" for _ in batch)
            with self.database.connect() as conn:
                rows = conn.execute(
                    f"SELECT * FROM forward_sender_targets WHERE target_email IN ({placeholders}) AND active=1 ORDER BY sender_id",
                    batch,
                ).fetchall()
            for r in rows:
                record = SenderTargetRecord(int(r["id"]), int(r["sender_id"]), str(r["target_email"]), r["google_account"], r["package_name"], bool(r["active"]), str(r["created_at"]))
                result.setdefault(record.target_email.casefold(), []).append(record)
        return result


class ForwardCheckRepository:
    """Persistence operations for runs and their individual target items."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def create_run(self, items: Iterable[Mapping[str, Any]], *, scope: Mapping[str, Any] | None = None, template_mode: str = "rotate") -> int:
        values = list(items)
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute("INSERT INTO forward_check_runs(scope_json,template_mode,target_count,created_at,updated_at) VALUES (?,?,?,?,?)", (_encode(dict(scope or {})), template_mode, len(values), now, now))
            run_id = int(cur.lastrowid)
            for item in values:
                conn.execute("INSERT INTO forward_check_items(run_id,target_email,google_account,package_name,owner,source_record_id,sender_id,template_id,token,language,lifecycle,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)", (run_id, item["target_email"], item.get("google_account"), item.get("package_name"), item.get("owner"), item.get("source_record_id"), item.get("sender_id"), item.get("template_id"), item["token"], item.get("language", "zh"), item.get("lifecycle"), now, now))
        return run_id

    def get_run(self, run_id: int) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_check_runs WHERE id=?", (run_id,)).fetchone()
        if row is None:
            return None
        return {key: row[key] for key in row.keys()} | {"scope": _decode(row["scope_json"], {})}

    def list_items(self, run_id: int) -> list[dict[str, Any]]:
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_check_items WHERE run_id=? ORDER BY id", (run_id,)).fetchall()
        return [{key: row[key] for key in row.keys()} for row in rows]

    def get_item_by_token(self, token: str) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_check_items WHERE token=?", (token,)).fetchone()
        return {key: row[key] for key in row.keys()} if row else None

    def get_item_by_id(self, item_id: int) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_check_items WHERE id=?", (item_id,)).fetchone()
        return {key: row[key] for key in row.keys()} if row else None

    def update_item(self, item_id: int, **fields: Any) -> None:
        allowed = {
            "sender_id", "template_id", "template_name", "template_category",
            "template_version", "message_subject", "message_body", "send_status",
            "forward_status", "sent_at", "received_at", "latency_seconds",
            "send_error", "failure_reason",
            "scenario_slug", "scenario_stage", "match_phrase",
            "llm_provider", "llm_model", "generation_prompt",
        }
        if set(fields) - allowed:
            raise ValueError("不支持的检测项字段")
        if not fields:
            return
        values = list(fields.values()) + [utc_now(), item_id]
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_check_items SET " + ",".join(f"{key}=?" for key in fields) + ",updated_at=? WHERE id=?", values)

    def reset_item_for_recheck(self, item_id: int) -> dict[str, Any] | None:
        """Reset an unmatched item so it can be resent within the same run.

        Anything that is not already ``success`` or ``delayed`` is eligible
        (see :func:`can_recheck_item`). Matched items are returned unchanged
        so the caller can reject them without wiping their result.
        """
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            row = conn.execute("SELECT * FROM forward_check_items WHERE id=?", (item_id,)).fetchone()
            if row is None:
                return None
            item = {key: row[key] for key in row.keys()}
            if not can_recheck_item(item):
                return item
            conn.execute(
                "UPDATE forward_check_items SET send_status='pending', forward_status='pending', "
                "sent_at=NULL, received_at=NULL, latency_seconds=NULL, send_error=NULL, failure_reason=NULL, "
                "message_subject=NULL, message_body=NULL, scenario_slug=NULL, scenario_stage=NULL, "
                "match_phrase=NULL, llm_provider=NULL, llm_model=NULL, generation_prompt=NULL, "
                "updated_at=? WHERE id=?",
                (now, item_id),
            )
            row = conn.execute("SELECT * FROM forward_check_items WHERE id=?", (item_id,)).fetchone()
        return {key: row[key] for key in row.keys()} if row else None

    def update_run(self, run_id: int, **fields: Any) -> None:
        allowed = {"status", "target_count", "sent_count", "received_count", "success_count", "delayed_count", "timeout_count", "send_failed_count", "poll_started_at", "send_started_at", "send_finished_at", "finished_at", "error_summary"}
        if set(fields) - allowed:
            raise ValueError("不支持的任务字段")
        if not fields:
            return
        values = list(fields.values()) + [utc_now(), run_id]
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_check_runs SET " + ",".join(f"{key}=?" for key in fields) + ",updated_at=? WHERE id=?", values)

    def list_runs(self, limit: int = 50, *, status: str = "") -> list[dict[str, Any]]:
        with self.database.connect() as conn:
            if status:
                rows = conn.execute("SELECT * FROM forward_check_runs WHERE status=? ORDER BY id DESC LIMIT ?", (status, limit)).fetchall()
            else:
                rows = conn.execute("SELECT * FROM forward_check_runs ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
        return [{key: row[key] for key in row.keys()} | {"scope": _decode(row["scope_json"], {})} for row in rows]

    def history(self, *, target_email: str = "", google_account: str = "", limit: int = 100) -> list[dict[str, Any]]:
        clauses, args = [], []
        if target_email:
            # target_email is declared COLLATE NOCASE and indexed
            # (forward_check_items_target); comparing the bare column
            # keeps this query on that index. Wrapping it in lower() would
            # force SQLite to scan every row instead.
            clauses.append("target_email=?"); args.append(target_email.strip())
        if google_account:
            clauses.append("lower(google_account)=lower(?)"); args.append(google_account.strip())
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_check_items" + where + " ORDER BY created_at DESC, id DESC LIMIT ?", (*args, limit)).fetchall()
        return [{key: row[key] for key in row.keys()} for row in rows]

    def latest_by_targets(self, target_emails: Iterable[str]) -> dict[str, dict[str, Any]]:
        """Return the most recent check item for each of ``target_emails``.

        Batch variant of ``history(target_email=..., limit=1)`` used in a
        loop; a single query replaces one query per account. Keyed by
        ``target_email.casefold()`` (see :meth:`SenderMailboxRepository.find_for_targets`).
        """
        emails = [e.strip() for e in target_emails if e and e.strip()]
        if not emails:
            return {}
        result: dict[str, dict[str, Any]] = {}
        for batch in _chunked(emails, 400):
            placeholders = ",".join("?" for _ in batch)
            with self.database.connect() as conn:
                rows = conn.execute(
                    f"SELECT * FROM forward_check_items WHERE target_email IN ({placeholders}) "
                    "ORDER BY target_email, created_at DESC, id DESC",
                    batch,
                ).fetchall()
            for row in rows:
                key = str(row["target_email"]).casefold()
                if key not in result:
                    result[key] = {k: row[k] for k in row.keys()}
        return result

    @staticmethod
    def _is_matched(item: Mapping[str, Any]) -> bool:
        """True when a check actually got its forwarded reply back."""
        return item.get("send_status") == "sent" and item.get("forward_status") in ("success", "delayed")

    @staticmethod
    def _is_unmatched_terminal(item: Mapping[str, Any]) -> bool:
        """True when a check finished without ever matching a forwarded reply.

        Excludes ``waiting``/``pending`` items still mid-flight — those
        are not yet a confirmed regression, just an in-progress check.
        """
        if item.get("send_status") == "failed":
            return True
        return item.get("send_status") == "sent" and item.get("forward_status") in ("timeout", "manual_review")

    def regressions(self, *, limit: int = 200) -> list[dict[str, Any]]:
        """Accounts whose most recent check no longer matches, even though
        an earlier check for the same target email once did.

        This flags accounts worth investigating: something about their
        forwarding setup likely broke between the last successful check
        and now, as opposed to an account that has simply never worked.
        Results are ordered by how recently the regression was observed.
        """
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_check_items ORDER BY target_email, created_at, id"
            ).fetchall()
        by_target: dict[str, list[dict[str, Any]]] = {}
        for row in rows:
            item = {key: row[key] for key in row.keys()}
            by_target.setdefault(item["target_email"], []).append(item)

        results: list[dict[str, Any]] = []
        for target_email, history in by_target.items():
            latest = history[-1]
            if not self._is_unmatched_terminal(latest):
                continue
            last_match_index = -1
            for index, item in enumerate(history[:-1]):
                if self._is_matched(item):
                    last_match_index = index
            if last_match_index < 0:
                continue
            last_match = history[last_match_index]
            results.append({
                "target_email": target_email,
                "google_account": latest.get("google_account"),
                "package_name": latest.get("package_name"),
                "latest_run_id": latest.get("run_id"),
                "latest_item_id": latest.get("id"),
                "latest_forward_status": latest.get("forward_status"),
                "latest_send_status": latest.get("send_status"),
                "latest_failure_reason": latest.get("failure_reason") or latest.get("send_error"),
                "latest_checked_at": latest.get("sent_at") or latest.get("created_at"),
                "last_matched_run_id": last_match.get("run_id"),
                "last_matched_at": last_match.get("received_at") or last_match.get("sent_at"),
                # Number of resolved attempts since the last success,
                # including the latest one — i.e. how many times in a row
                # this account has failed to match.
                "unmatched_streak": (len(history) - 1) - last_match_index,
            })
        results.sort(key=lambda r: r["latest_checked_at"] or "", reverse=True)
        return results[:limit]

    def delete_run(self, run_id: int) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM forward_check_runs WHERE id=?", (run_id,))

    def template_stats(self, *, limit: int = 100, min_samples: int = 0, since: str | None = None) -> list[dict[str, Any]]:
        with self.database.connect() as conn:
            where = " WHERE created_at >= ?" if since else ""
            having = " HAVING COUNT(*) >= ?" if min_samples > 0 else ""
            args: list[Any] = [since] if since else []
            args += [min_samples] if min_samples > 0 else []
            args.append(limit)
            rows = conn.execute("""SELECT COALESCE(template_name, '未记录模板') AS template_name,
                COALESCE(template_category, '') AS template_category, COALESCE(template_version, '') AS template_version,
                COUNT(*) AS target_count, SUM(CASE WHEN send_status='sent' THEN 1 ELSE 0 END) AS sent_count,
                SUM(CASE WHEN send_status='failed' THEN 1 ELSE 0 END) AS send_failed_count,
                SUM(CASE WHEN forward_status='success' THEN 1 ELSE 0 END) AS success_count,
                SUM(CASE WHEN forward_status='delayed' THEN 1 ELSE 0 END) AS delayed_count,
                SUM(CASE WHEN forward_status='timeout' THEN 1 ELSE 0 END) AS timeout_count
                FROM forward_check_items""" + where + " GROUP BY template_name, template_category, template_version" + having + " ORDER BY target_count DESC LIMIT ?", args).fetchall()
        result = []
        for row in rows:
            value = {key: row[key] for key in row.keys()}
            sent = int(value['sent_count'] or 0)
            value['send_success_rate'] = sent / int(value['target_count'] or 1)
            value['forward_success_rate'] = int(value['success_count'] or 0) / sent if sent else 0.0
            result.append(value)
        return result


class ForwardMessageRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def record(self, *, run_id: int | None, item_id: int | None, message_uid: str | None, message_id: str | None, sender_email: str | None, subject: str | None, token: str | None, received_at: str, headers: Mapping[str, Any] | None = None, body_excerpt: str | None = None, match_status: str = "unmatched") -> int:
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute("INSERT INTO forward_check_messages(run_id,item_id,message_uid,message_id,sender_email,subject,token,received_at,headers_json,body_excerpt,match_status,created_at) VALUES (?,?,?,?,?,?,?,?,?,?,?,?)", (run_id, item_id, message_uid, message_id, sender_email, subject, token, received_at, _encode(dict(headers or {})), body_excerpt, match_status, utc_now()))
            return int(cur.lastrowid)

    def last_uid(self) -> int:
        with self.database.connect() as conn:
            row = conn.execute("SELECT last_uid FROM forward_mailbox_state WHERE id=1").fetchone()
        return int(row[0]) if row else 0

    def set_last_uid(self, value: int) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_mailbox_state SET last_uid=?, updated_at=? WHERE id=1", (int(value), utc_now()))

    def list(self, *, match_status: str = "", limit: int = 100) -> list[dict[str, Any]]:
        clause = " WHERE match_status=?" if match_status else ""
        args = (match_status, limit) if match_status else (limit,)
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_check_messages" + clause + " ORDER BY id DESC LIMIT ?", args).fetchall()
        return [{key: row[key] for key in row.keys()} | {"headers": _decode(row["headers_json"], {})} for row in rows]

    def get(self, message_id: int) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_check_messages WHERE id=?", (message_id,)).fetchone()
        return ({key: row[key] for key in row.keys()} | {"headers": _decode(row["headers_json"], {})}) if row else None

    def update(self, message_id: int, **fields: Any) -> None:
        allowed = {"run_id", "item_id", "token", "match_status"}
        if set(fields) - allowed:
            raise ValueError("不支持的回收邮件字段")
        if not fields:
            return
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_check_messages SET " + ",".join(f"{key}=?" for key in fields) + " WHERE id=?", (*fields.values(), message_id))

    def list_recent_unmatched(self, *, hours: int = 1, limit: int = 50) -> list[dict[str, Any]]:
        """Return unmatched messages from the last *hours* with body excerpts."""
        from datetime import datetime, timezone, timedelta
        cutoff = (datetime.now(timezone.utc) - timedelta(hours=hours)).isoformat()
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_check_messages "
                "WHERE match_status='unmatched' AND received_at >= ? AND body_excerpt IS NOT NULL "
                "ORDER BY id DESC LIMIT ?",
                (cutoff, limit),
            ).fetchall()
        return [{key: row[key] for key in row.keys()} | {"headers": _decode(row["headers_json"], {})} for row in rows]

    def exists_by_uid(self, uid: str) -> bool:
        """Check whether a message with the given UID has been recorded."""
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT 1 FROM forward_check_messages WHERE message_uid=? LIMIT 1",
                (uid,),
            ).fetchone()
        return row is not None


class ForwardAlertRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(self, *, kind: str, level: str, message: str, run_id: int | None = None, item_id: int | None = None, sender_id: int | None = None, details: Mapping[str, Any] | None = None) -> int:
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute("INSERT INTO forward_alerts(run_id,item_id,sender_id,kind,level,message,details_json,created_at) VALUES (?,?,?,?,?,?,?,?)", (run_id, item_id, sender_id, kind, level, message, _encode(dict(details or {})), utc_now()))
            return int(cur.lastrowid)

    def mark_notified(self, alert_id: int) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_alerts SET last_notified_at=? WHERE id=?", (utc_now(), alert_id))

    def set_status(self, alert_id: int, status: str) -> None:
        if status not in {"open", "acknowledged", "resolved"}:
            raise ValueError("无效的告警状态")
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_alerts SET status=?, resolved_at=CASE WHEN ?='resolved' THEN ? ELSE resolved_at END WHERE id=?", (status, status, utc_now(), alert_id))

    def get(self, alert_id: int) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_alerts WHERE id=?", (alert_id,)).fetchone()
        return {key: row[key] for key in row.keys()} if row else None

    def silence(self, alert_id: int, minutes: int = 30) -> None:
        from datetime import datetime, timezone, timedelta
        until = (datetime.now(timezone.utc) + timedelta(minutes=minutes)).isoformat()
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_alerts SET silent_until=? WHERE id=?", (until, alert_id))

    def set_last_error(self, alert_id: int, error: str) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_alerts SET details_json=json_set(details_json,'$.last_error',?) WHERE id=?", (error[:500], alert_id))

    def resolve_by_run(self, run_id: int) -> int:
        """Resolve all open alerts tied to a specific run."""
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "UPDATE forward_alerts SET status='resolved', resolved_at=? WHERE run_id=? AND status='open'",
                (now, run_id),
            )
        return cur.rowcount

    def list(self, *, status: str = "", limit: int = 100) -> list[dict[str, Any]]:
        clause = " WHERE status=?" if status else ""
        args = (status, limit) if status else (limit,)
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_alerts" + clause + " ORDER BY id DESC LIMIT ?", args).fetchall()
        return [{key: row[key] for key in row.keys()} for row in rows]


class ForwardRuntimeSettingsRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get_all(self) -> dict[str, str]:
        with self.database.connect() as conn:
            return {str(row["key"]): str(row["value"]) for row in conn.execute("SELECT key,value FROM forward_runtime_settings")}

    def set_many(self, values: Mapping[str, Any]) -> None:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            for key, value in values.items():
                conn.execute("INSERT INTO forward_runtime_settings(key,value,updated_at) VALUES (?,?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value,updated_at=excluded.updated_at", (str(key), str(value), now))


class ForwardScheduleRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(self, name: str, run_time: str, *, scope: Mapping[str, Any] | None = None, template_mode: str = "rotate", enabled: bool = True, next_run_at: str | None = None) -> int:
        if not name.strip():
            raise ValueError("定时任务名称不能为空")
        if len(run_time) != 5 or run_time[2] != ":":
            raise ValueError("执行时间必须是 HH:MM")
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "INSERT INTO forward_check_schedules(name,enabled,run_time,scope_json,template_mode,next_run_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (name.strip(), int(enabled), run_time, _encode(dict(scope or {})), template_mode, next_run_at, now, now),
            )
            return int(cur.lastrowid)

    def list(self) -> list[dict[str, Any]]:
        with self.database.connect() as conn:
            rows = conn.execute("SELECT * FROM forward_check_schedules ORDER BY id DESC").fetchall()
        return [{key: row[key] for key in row.keys()} | {"scope": _decode(row["scope_json"], {})} for row in rows]

    def get(self, schedule_id: int) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_check_schedules WHERE id=?", (schedule_id,)).fetchone()
        return ({key: row[key] for key in row.keys()} | {"scope": _decode(row["scope_json"], {})}) if row else None

    def set_enabled(self, schedule_id: int, enabled: bool) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_check_schedules SET enabled=?, updated_at=? WHERE id=?", (int(enabled), utc_now(), schedule_id))

    def mark_run(self, schedule_id: int, *, run_id: int, last_run_at: str, next_run_at: str) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_check_schedules SET last_run_at=?, last_run_id=?, next_run_at=?, last_error=NULL, updated_at=? WHERE id=?", (last_run_at, run_id, next_run_at, utc_now(), schedule_id))

    def mark_error(self, schedule_id: int, error: str) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_check_schedules SET last_error=?, updated_at=? WHERE id=?", (error[:500], utc_now(), schedule_id))

    def mark_attempt(self, schedule_id: int, *, last_run_at: str, next_run_at: str) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("UPDATE forward_check_schedules SET last_run_at=?,next_run_at=?,updated_at=? WHERE id=?", (last_run_at, next_run_at, utc_now(), schedule_id))

    def delete(self, schedule_id: int) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM forward_check_schedules WHERE id=?", (schedule_id,))

    def update(self, schedule_id: int, **fields: Any) -> None:
        allowed = {"name", "enabled", "run_time", "scope_json", "template_mode", "next_run_at"}
        if set(fields) - allowed:
            raise ValueError("不支持的定时任务字段")
        if fields:
            with self.database.transaction(immediate=True) as conn:
                conn.execute("UPDATE forward_check_schedules SET " + ",".join(f"{key}=?" for key in fields) + ",updated_at=? WHERE id=?", (*fields.values(), utc_now(), schedule_id))


class ListenerStateRepository:
    """Persist the mailbox listener's runtime status (singleton row)."""

    def __init__(self, database: Database) -> None:
        self.database = database

    def update_status(self, status: str, *, error: str | None = None) -> None:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            if status == "error" and error:
                conn.execute(
                    "UPDATE forward_listener_state SET status=?, last_error=?, last_error_at=?, updated_at=? WHERE id=1",
                    (status, error[:500], now, now),
                )
            else:
                updates = {"status": status, "updated_at": now}
                if status == "running":
                    updates["last_success_at"] = now
                conn.execute(
                    "UPDATE forward_listener_state SET " + ",".join(f"{k}=?" for k in updates) + " WHERE id=1",
                    tuple(updates.values()),
                )

    def get(self) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_listener_state WHERE id=1").fetchone()
        return {key: row[key] for key in row.keys()} if row else None


class ScenarioRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self, *, enabled_only: bool = False) -> list[Scenario]:
        """Return scenarios with their stages eager-loaded.

        Uses one query for the scenarios and one batched query for all of
        their stages (instead of the caller looping and calling ``get()``
        per scenario, which used to run ``1 + 2*N`` queries).
        """
        clause = " WHERE enabled=1" if enabled_only else ""
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_scenarios" + clause + " ORDER BY sort_order, slug"
            ).fetchall()
            slugs = [str(row["slug"]) for row in rows]
            stage_rows_by_slug: dict[str, list[Any]] = {slug: [] for slug in slugs}
            if slugs:
                placeholders = ",".join("?" for _ in slugs)
                for stage_row in conn.execute(
                    f"SELECT * FROM forward_scenario_stages WHERE scenario_slug IN ({placeholders}) ORDER BY scenario_slug, stage",
                    slugs,
                ).fetchall():
                    stage_rows_by_slug[str(stage_row["scenario_slug"])].append(stage_row)
        return [self._load_scenario(row, stage_rows_by_slug[str(row["slug"])]) for row in rows]

    def get(self, slug: str) -> Scenario | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_scenarios WHERE slug=?", (slug,)
            ).fetchone()
            if row is None:
                return None
            stages = conn.execute(
                "SELECT * FROM forward_scenario_stages WHERE scenario_slug=? ORDER BY stage",
                (slug,),
            ).fetchall()
        return self._load_scenario(row, stages)

    def create(
        self,
        slug: str,
        *,
        name: str,
        category: str,
        description: str = "",
        sort_order: int = 0,
    ) -> Scenario:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "INSERT INTO forward_scenarios(slug,name,category,description,sort_order,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                (slug, name, category, description, sort_order, now, now),
            )
        result = self.get(slug)
        if result is None:
            raise RuntimeError("场景创建后无法读取")
        return result

    def update(self, slug: str, **fields: Any) -> None:
        allowed = {"name", "category", "description", "enabled", "sort_order"}
        if set(fields) - allowed:
            raise ValueError("不支持的场景字段")
        if not fields:
            return
        values = list(fields.values()) + [utc_now(), slug]
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_scenarios SET "
                + ",".join(f"{k}=?" for k in fields)
                + ",updated_at=? WHERE slug=?",
                values,
            )

    def delete(self, slug: str) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM forward_scenario_stages WHERE scenario_slug=?", (slug,))
            conn.execute("DELETE FROM forward_account_progress WHERE scenario_slug=?", (slug,))
            conn.execute("DELETE FROM forward_scenarios WHERE slug=?", (slug,))

    def set_enabled(self, slug: str, enabled: bool) -> None:
        self.update(slug, enabled=int(enabled))

    def create_stage(
        self,
        scenario_slug: str,
        stage: int,
        stage_name: str,
        *,
        system_prompt: str,
        user_prompt: str,
        constraints: dict[str, Any] | None = None,
    ) -> int:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "INSERT INTO forward_scenario_stages(scenario_slug,stage,stage_name,system_prompt,user_prompt,constraints_json,created_at,updated_at) VALUES (?,?,?,?,?,?,?,?)",
                (scenario_slug, stage, stage_name, system_prompt, user_prompt, _encode(constraints or {}), now, now),
            )
            return int(cur.lastrowid)

    def update_stage(self, stage_id: int, **fields: Any) -> None:
        allowed = {"stage_name", "system_prompt", "user_prompt", "constraints_json"}
        if set(fields) - allowed:
            raise ValueError("不支持的阶段字段")
        if not fields:
            return
        values = list(fields.values()) + [utc_now(), stage_id]
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_scenario_stages SET "
                + ",".join(f"{k}=?" for k in fields)
                + ",updated_at=? WHERE id=?",
                values,
            )

    def delete_stage(self, stage_id: int) -> None:
        with self.database.transaction(immediate=True) as conn:
            conn.execute("DELETE FROM forward_scenario_stages WHERE id=?", (stage_id,))

    @staticmethod
    def _load_scenario(row: Any, stage_rows: list[Any] | None = None) -> Scenario:
        stages = tuple(
            ScenarioStage(
                id=int(s["id"]),
                scenario_slug=str(s["scenario_slug"]),
                stage=int(s["stage"]),
                stage_name=str(s["stage_name"]),
                system_prompt=str(s["system_prompt"]),
                user_prompt=str(s["user_prompt"]),
                constraints=_decode(s["constraints_json"], {}),
            )
            for s in (stage_rows or [])
        )
        return Scenario(
            slug=str(row["slug"]),
            name=str(row["name"]),
            category=str(row["category"]),
            description=str(row["description"]),
            enabled=bool(row["enabled"]),
            sort_order=int(row["sort_order"]),
            stages=stages,
        )


class AccountProgressRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def get(self, email: str, scenario_slug: str) -> AccountProgress | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_account_progress WHERE target_email=? AND scenario_slug=?",
                (email, scenario_slug),
            ).fetchone()
        if row is None:
            return None
        return AccountProgress(
            target_email=str(row["target_email"]),
            scenario_slug=str(row["scenario_slug"]),
            current_stage=int(row["current_stage"]),
            completed=bool(row["completed"]),
            last_sent_at=row["last_sent_at"],
        )

    def get_current(self, email: str) -> list[AccountProgress]:
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_account_progress WHERE target_email=? ORDER BY updated_at",
                (email,),
            ).fetchall()
        return [
            AccountProgress(
                target_email=str(r["target_email"]),
                scenario_slug=str(r["scenario_slug"]),
                current_stage=int(r["current_stage"]),
                completed=bool(r["completed"]),
                last_sent_at=r["last_sent_at"],
            )
            for r in rows
        ]

    def advance(
        self,
        email: str,
        scenario_slug: str,
        *,
        current_stage: int,
        max_stage: int,
    ) -> None:
        now = utc_now()
        completed = current_stage >= max_stage
        next_stage = current_stage + 1 if not completed else current_stage
        with self.database.transaction(immediate=True) as conn:
            existing = conn.execute(
                "SELECT 1 FROM forward_account_progress WHERE target_email=? AND scenario_slug=?",
                (email, scenario_slug),
            ).fetchone()
            if existing:
                conn.execute(
                    "UPDATE forward_account_progress SET current_stage=?, completed=?, last_sent_at=?, updated_at=? WHERE target_email=? AND scenario_slug=?",
                    (next_stage, int(completed), now, now, email, scenario_slug),
                )
            else:
                conn.execute(
                    "INSERT INTO forward_account_progress(target_email,scenario_slug,current_stage,completed,last_sent_at,created_at,updated_at) VALUES (?,?,?,?,?,?,?)",
                    (email, scenario_slug, next_stage, int(completed), now, now, now),
                )

    def reset(self, email: str, scenario_slug: str) -> None:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_account_progress SET current_stage=1, completed=0, updated_at=? WHERE target_email=? AND scenario_slug=?",
                (now, email, scenario_slug),
            )


class MatchPhraseRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def list(self, category: str | None = None) -> list[MatchPhraseTemplate]:
        if category:
            with self.database.connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM forward_match_phrases WHERE category=? AND enabled=1 ORDER BY id",
                    (category,),
                ).fetchall()
        else:
            with self.database.connect() as conn:
                rows = conn.execute(
                    "SELECT * FROM forward_match_phrases WHERE enabled=1 ORDER BY id"
                ).fetchall()
        return [
            MatchPhraseTemplate(
                id=int(r["id"]),
                category=str(r["category"]),
                phrase_template=str(r["phrase_template"]),
                variables=_decode(r["variables_json"], {}),
                enabled=bool(r["enabled"]),
            )
            for r in rows
        ]

    def active_phrases(self, run_id: int | None = None) -> set[str]:
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT match_phrase FROM forward_check_items WHERE match_phrase IS NOT NULL AND forward_status IN ('waiting','pending')"
            ).fetchall()
        return {str(r[0]) for r in rows if r[0]}
