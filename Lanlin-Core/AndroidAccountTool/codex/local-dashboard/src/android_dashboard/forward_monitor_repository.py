"""Repository for passive forwarding health monitors."""
from __future__ import annotations

import hashlib
import hmac
import re
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from .db import Database, utc_now


def generate_heartbeat_token(target_email: str, secret: str) -> str:
    digest = hmac.new(
        secret.encode(), target_email.strip().casefold().encode(), hashlib.sha256
    ).hexdigest()[:10]
    return f"HB-{digest}"


_RELAY_FIELD_SEPARATOR = "----"
_FULL_EMAIL_RE = re.compile(r"^[\w.+-]+@[\w-]+(?:\.[\w-]+)+$")


def extract_relay_email(raw_value: str | None) -> str:
    """Parse the raw "邮箱转发" field value into a usable relay email.

    The source field in `谷歌账号信息表` is free text and can hold either a
    plain relay email, or a composite record such as
    "{中转邮箱}----{密码/2fa}----{其他备注}" joined by "----". When multiple
    "----"-separated segments look like an email address, the *first* one is
    treated as the relay/forwarding mailbox. Segments that hold passwords,
    2FA codes, or URLs are ignored. Returns "" when no email-looking segment
    is found.
    """
    if not raw_value:
        return ""
    segments = [part.strip() for part in raw_value.split(_RELAY_FIELD_SEPARATOR)]
    emails = [part for part in segments if _FULL_EMAIL_RE.match(part)]
    return emails[0] if emails else ""


class ForwardMonitorRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(
        self,
        target_email: str,
        *,
        relay_email: str | None = None,
        google_account: str | None = None,
        lifecycle: str = "",
        heartbeat_token: str | None = None,
        setup_status: str = "pending_setup",
        expected_interval_hours: int = 48,
        grace_factor: float = 1.5,
        natural_silence_hours: int = 120,
    ) -> int:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "INSERT INTO forward_monitors("
                "target_email,relay_email,google_account,lifecycle,"
                "setup_status,heartbeat_token,"
                "expected_interval_hours,grace_factor,natural_silence_hours,"
                "created_at,updated_at"
                ") VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                (
                    target_email.strip(),
                    relay_email,
                    google_account,
                    lifecycle,
                    setup_status,
                    heartbeat_token,
                    expected_interval_hours,
                    grace_factor,
                    natural_silence_hours,
                    now,
                    now,
                ),
            )
            return int(cur.lastrowid)

    def get(self, monitor_id: int) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_monitors WHERE id=?", (monitor_id,)
            ).fetchone()
        return dict(row) if row else None

    def get_by_email(self, email: str) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_monitors WHERE target_email=?",
                (email.strip(),),
            ).fetchone()
        return dict(row) if row else None

    def get_by_heartbeat_token(self, token: str) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_monitors WHERE heartbeat_token=?",
                (token,),
            ).fetchone()
        return dict(row) if row else None

    def get_by_relay(self, relay_email: str) -> dict[str, Any] | None:
        with self.database.connect() as conn:
            row = conn.execute(
                "SELECT * FROM forward_monitors WHERE relay_email=?",
                (relay_email.strip(),),
            ).fetchone()
        return dict(row) if row else None

    def list_all(
        self,
        *,
        setup_status: str | None = None,
        health_status: str | None = None,
    ) -> list[dict[str, Any]]:
        clauses: list[str] = []
        args: list[Any] = []
        if setup_status:
            clauses.append("setup_status=?")
            args.append(setup_status)
        if health_status:
            clauses.append("health_status=?")
            args.append(health_status)
        where = (" WHERE " + " AND ".join(clauses)) if clauses else ""
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_monitors" + where + " ORDER BY id",
                args,
            ).fetchall()
        return [dict(row) for row in rows]

    def update(self, monitor_id: int, **fields: Any) -> None:
        allowed = {
            "relay_email", "google_account", "lifecycle",
            "setup_status", "setup_marked_at",
            "heartbeat_token",
            "expected_interval_hours", "grace_factor", "natural_silence_hours",
            "health_status",
            "last_heartbeat_at", "last_natural_at", "last_signal_at",
        }
        if set(fields) - allowed:
            raise ValueError("不支持的监控字段")
        if not fields:
            return
        values = list(fields.values()) + [utc_now(), monitor_id]
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_monitors SET "
                + ",".join(f"{k}=?" for k in fields)
                + ",updated_at=? WHERE id=?",
                values,
            )

    def update_heartbeat(self, monitor_id: int, received_at: str) -> None:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_monitors SET "
                "last_heartbeat_at=?, last_signal_at=?, updated_at=? "
                "WHERE id=?",
                (received_at, received_at, now, monitor_id),
            )

    def update_natural(self, monitor_id: int, received_at: str) -> None:
        now = utc_now()
        with self.database.transaction(immediate=True) as conn:
            conn.execute(
                "UPDATE forward_monitors SET "
                "last_natural_at=?, last_signal_at=MAX(COALESCE(last_signal_at,''),?), updated_at=? "
                "WHERE id=?",
                (received_at, received_at, now, monitor_id),
            )

    def delete(self, monitor_id: int) -> bool:
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "DELETE FROM forward_monitors WHERE id=?", (monitor_id,)
            )
        return cur.rowcount > 0

    def summary(self) -> dict[str, Any]:
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT setup_status, health_status, COUNT(*) AS cnt "
                "FROM forward_monitors GROUP BY setup_status, health_status"
            ).fetchall()
        result: dict[str, int] = {}
        total = 0
        for row in rows:
            key = f"{row['setup_status']}:{row['health_status']}"
            result[key] = int(row["cnt"])
            total += int(row["cnt"])
        active = sum(v for k, v in result.items() if k.startswith("active:"))
        return {
            "total": total,
            "active": active,
            "healthy": result.get("active:healthy", 0),
            "heartbeat_missing": result.get("active:heartbeat_missing", 0),
            "silent": result.get("active:silent", 0),
            "pending_setup": sum(v for k, v in result.items() if k.startswith("pending_setup:")),
            "awaiting_heartbeat": sum(v for k, v in result.items() if k.startswith("awaiting_heartbeat:")),
            "excluded": sum(v for k, v in result.items() if k.startswith("excluded:")),
            "paused": sum(v for k, v in result.items() if k.startswith("paused:")),
        }

    def bulk_upsert_from_sync(
        self,
        accounts: Iterable[dict[str, Any]],
        secret: str,
        *,
        monitored_stages: list[str] | None = None,
    ) -> dict[str, int]:
        stages = set(monitored_stages or ["白包通过", "投放阶段"])
        created = updated = 0
        for account in accounts:
            email = str(account.get("target_email", "")).strip()
            if not email:
                continue
            relay = account.get("relay_email") or None
            google_account = account.get("google_account") or None
            lifecycle = str(account.get("lifecycle", ""))
            existing = self.get_by_email(email)
            if existing:
                fields: dict[str, Any] = {
                    "google_account": google_account,
                    "lifecycle": lifecycle,
                }
                if relay:
                    fields["relay_email"] = relay
                if (
                    existing["setup_status"] == "excluded"
                    and lifecycle in stages
                ):
                    fields["setup_status"] = "pending_setup"
                self.update(existing["id"], **fields)
                updated += 1
            else:
                setup = "pending_setup" if lifecycle in stages else "excluded"
                token = generate_heartbeat_token(email, secret)
                self.create(
                    target_email=email,
                    relay_email=relay,
                    google_account=google_account,
                    lifecycle=lifecycle,
                    heartbeat_token=token,
                    setup_status=setup,
                )
                created += 1
        return {"created": created, "updated": updated}


class ForwardMonitorEventRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def record(
        self,
        monitor_id: int,
        event_type: str,
        *,
        message_uid: str | None = None,
        sender_email: str | None = None,
        subject: str | None = None,
        received_at: str | None = None,
    ) -> int:
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "INSERT INTO forward_monitor_events("
                "monitor_id,event_type,message_uid,sender_email,subject,received_at"
                ") VALUES (?,?,?,?,?,?)",
                (
                    monitor_id,
                    event_type,
                    message_uid,
                    sender_email,
                    (subject or "")[:200],
                    received_at or utc_now(),
                ),
            )
            return int(cur.lastrowid)

    def list_by_monitor(
        self, monitor_id: int, *, limit: int = 50
    ) -> list[dict[str, Any]]:
        with self.database.connect() as conn:
            rows = conn.execute(
                "SELECT * FROM forward_monitor_events "
                "WHERE monitor_id=? ORDER BY id DESC LIMIT ?",
                (monitor_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    def cleanup(self, retention_days: int = 30) -> int:
        cutoff = (
            datetime.now(timezone.utc) - timedelta(days=retention_days)
        ).isoformat()
        with self.database.transaction(immediate=True) as conn:
            cur = conn.execute(
                "DELETE FROM forward_monitor_events WHERE received_at < ?",
                (cutoff,),
            )
        return cur.rowcount
