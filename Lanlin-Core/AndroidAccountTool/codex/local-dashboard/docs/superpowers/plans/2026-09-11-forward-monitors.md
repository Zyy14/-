# 被动转发健康监控 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 新增被动监控子系统，通过心跳邮件和自然流量两类信号持续评估每个 Gmail 账号的转发链路健康状态，只对"曾经有心跳但后来断了"的退化情况告警。

**Architecture:** 在现有 `poll_once` IMAP 轮询中增加心跳 token 匹配和自然流量归属两步；新增 `forward_monitors` 表记录每个被监控账号的配置状态和健康状态；定时检查 active 账号的心跳超时并生成告警；飞书快照同步时自动维护监控列表。

**Tech Stack:** Python 3.9+, SQLite, FastAPI, Jinja2 templates, existing `forward_service` / `forward_repository` infrastructure

**Spec:** 本次聊天中确认的被动监控设计（心跳 48h 间隔 + 自然流量 + 五态配置模型 + 退化检测告警）

## Global Constraints

- 现有 run/item 主动探测逻辑不做任何修改
- Alert levels 只能使用现有 CHECK 约束值：`normal`, `high`, `highest`
- `forward_check_messages` 表的 `match_status` CHECK 约束不变——心跳和自然流量事件只写入新的 `forward_monitor_events` 表
- 测试使用 fake/stub，不访问真实邮箱或飞书
- 中文业务字段名保持现有风格

---

### Task 1: 数据库迁移 + Repository

**Files:**
- Create: `src/android_dashboard/migrations/0015_forward_monitors.sql`
- Create: `src/android_dashboard/forward_monitor_repository.py`
- Test: `tests/dashboard/test_forward_monitor_repository.py`

**Interfaces:**
- Consumes: `Database` from `db.py`, `utc_now()` from `db.py`
- Produces:
  - `ForwardMonitorRepository` with methods: `create(...)→int`, `get(id)→dict|None`, `get_by_email(email)→dict|None`, `get_by_heartbeat_token(token)→dict|None`, `get_by_relay(relay)→dict|None`, `list_all(setup_status=None, health_status=None)→list[dict]`, `update(id, **fields)→None`, `update_heartbeat(id, received_at)→None`, `update_natural(id, received_at)→None`, `bulk_upsert_from_sync(accounts, secret)→dict`, `delete(id)→bool`
  - `ForwardMonitorEventRepository` with methods: `record(monitor_id, event_type, message_uid, sender_email, subject, received_at)→int`, `list_by_monitor(monitor_id, limit=50)→list[dict]`, `cleanup(retention_days=30)→int`
  - `generate_heartbeat_token(target_email: str, secret: str) → str`

- [ ] **Step 1: Write migration SQL**

```sql
-- 0015_forward_monitors.sql

CREATE TABLE IF NOT EXISTS forward_monitors (
    id                      INTEGER PRIMARY KEY AUTOINCREMENT,
    target_email            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    relay_email             TEXT COLLATE NOCASE,
    google_account          TEXT,
    lifecycle               TEXT NOT NULL DEFAULT '',
    setup_status            TEXT NOT NULL DEFAULT 'pending_setup'
                            CHECK(setup_status IN ('pending_setup','awaiting_heartbeat','active','paused','excluded')),
    setup_marked_at         TEXT,
    heartbeat_token         TEXT UNIQUE,
    expected_interval_hours INTEGER NOT NULL DEFAULT 48,
    grace_factor            REAL    NOT NULL DEFAULT 1.5,
    natural_silence_hours   INTEGER NOT NULL DEFAULT 120,
    health_status           TEXT NOT NULL DEFAULT 'unknown'
                            CHECK(health_status IN ('unknown','healthy','heartbeat_missing','silent')),
    last_heartbeat_at       TEXT,
    last_natural_at         TEXT,
    last_signal_at          TEXT,
    created_at              TEXT NOT NULL,
    updated_at              TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_monitors_setup ON forward_monitors(setup_status);
CREATE INDEX IF NOT EXISTS idx_monitors_health ON forward_monitors(health_status);
CREATE INDEX IF NOT EXISTS idx_monitors_token ON forward_monitors(heartbeat_token);
CREATE INDEX IF NOT EXISTS idx_monitors_relay ON forward_monitors(relay_email);

CREATE TABLE IF NOT EXISTS forward_monitor_events (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    monitor_id      INTEGER NOT NULL REFERENCES forward_monitors(id) ON DELETE CASCADE,
    event_type      TEXT NOT NULL CHECK(event_type IN ('heartbeat','natural')),
    message_uid     TEXT,
    sender_email    TEXT,
    subject         TEXT,
    received_at     TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_monitor_events_received ON forward_monitor_events(received_at);
CREATE INDEX IF NOT EXISTS idx_monitor_events_monitor ON forward_monitor_events(monitor_id, received_at);
```

- [ ] **Step 2: Write failing tests for repository CRUD**

```python
# tests/dashboard/test_forward_monitor_repository.py
import pytest
from android_dashboard.db import Database
from android_dashboard.forward_monitor_repository import (
    ForwardMonitorRepository,
    ForwardMonitorEventRepository,
    generate_heartbeat_token,
)
from android_dashboard.migrations import apply_migrations


@pytest.fixture
def database(tmp_path):
    value = Database(tmp_path / "dashboard.sqlite3")
    apply_migrations(value)
    return value


SECRET = "test-hmac-secret-key"


def test_generate_heartbeat_token_is_stable():
    t1 = generate_heartbeat_token("user@gmail.com", SECRET)
    t2 = generate_heartbeat_token("user@gmail.com", SECRET)
    assert t1 == t2
    assert t1.startswith("HB-")
    assert len(t1) == 13  # "HB-" + 10 hex chars


def test_generate_heartbeat_token_differs_per_email():
    t1 = generate_heartbeat_token("a@gmail.com", SECRET)
    t2 = generate_heartbeat_token("b@gmail.com", SECRET)
    assert t1 != t2


def test_create_and_get_monitor(database):
    repo = ForwardMonitorRepository(database)
    monitor_id = repo.create(
        target_email="dev@gmail.com",
        relay_email="relay@example.com",
        heartbeat_token=generate_heartbeat_token("dev@gmail.com", SECRET),
    )
    monitor = repo.get(monitor_id)
    assert monitor is not None
    assert monitor["target_email"] == "dev@gmail.com"
    assert monitor["relay_email"] == "relay@example.com"
    assert monitor["setup_status"] == "pending_setup"
    assert monitor["health_status"] == "unknown"
    assert monitor["expected_interval_hours"] == 48


def test_get_by_email_case_insensitive(database):
    repo = ForwardMonitorRepository(database)
    repo.create(target_email="Dev@Gmail.com", heartbeat_token="HB-abc1234567")
    assert repo.get_by_email("dev@gmail.com") is not None
    assert repo.get_by_email("DEV@GMAIL.COM") is not None


def test_get_by_heartbeat_token(database):
    repo = ForwardMonitorRepository(database)
    token = generate_heartbeat_token("x@gmail.com", SECRET)
    repo.create(target_email="x@gmail.com", heartbeat_token=token)
    assert repo.get_by_heartbeat_token(token) is not None
    assert repo.get_by_heartbeat_token("HB-nonexistent") is None


def test_get_by_relay(database):
    repo = ForwardMonitorRepository(database)
    repo.create(target_email="a@gmail.com", relay_email="relay-a@corp.com",
                heartbeat_token="HB-aaaaaaaaaa")
    assert repo.get_by_relay("relay-a@corp.com") is not None
    assert repo.get_by_relay("Relay-A@Corp.com") is not None
    assert repo.get_by_relay("other@corp.com") is None


def test_update_heartbeat_sets_timestamps(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="h@gmail.com", heartbeat_token="HB-hhhhhhhhhh")
    repo.update_heartbeat(mid, "2026-09-11T08:00:00+00:00")
    m = repo.get(mid)
    assert m["last_heartbeat_at"] == "2026-09-11T08:00:00+00:00"
    assert m["last_signal_at"] == "2026-09-11T08:00:00+00:00"


def test_update_natural_sets_timestamps(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="n@gmail.com", heartbeat_token="HB-nnnnnnnnnn")
    repo.update_natural(mid, "2026-09-11T10:00:00+00:00")
    m = repo.get(mid)
    assert m["last_natural_at"] == "2026-09-11T10:00:00+00:00"
    assert m["last_signal_at"] == "2026-09-11T10:00:00+00:00"


def test_list_filters_by_status(database):
    repo = ForwardMonitorRepository(database)
    repo.create(target_email="a@gmail.com", heartbeat_token="HB-aaaaaaaaaa")
    mid_b = repo.create(target_email="b@gmail.com", heartbeat_token="HB-bbbbbbbbbb")
    repo.update(mid_b, setup_status="active")
    assert len(repo.list_all(setup_status="pending_setup")) == 1
    assert len(repo.list_all(setup_status="active")) == 1
    assert len(repo.list_all()) == 2


def test_event_record_and_list(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="e@gmail.com", heartbeat_token="HB-eeeeeeeeee")
    events = ForwardMonitorEventRepository(database)
    events.record(mid, "heartbeat", message_uid="100", sender_email="e@gmail.com",
                  subject="Daily Update", received_at="2026-09-11T08:00:00+00:00")
    events.record(mid, "natural", message_uid="101", sender_email="noreply@google.com",
                  subject="验证码", received_at="2026-09-11T09:00:00+00:00")
    rows = events.list_by_monitor(mid)
    assert len(rows) == 2
    assert rows[0]["event_type"] == "natural"  # newest first


def test_event_cleanup(database):
    repo = ForwardMonitorRepository(database)
    mid = repo.create(target_email="c@gmail.com", heartbeat_token="HB-cccccccccc")
    events = ForwardMonitorEventRepository(database)
    events.record(mid, "heartbeat", received_at="2026-07-01T00:00:00+00:00")
    events.record(mid, "heartbeat", received_at="2026-09-10T00:00:00+00:00")
    deleted = events.cleanup(retention_days=30)
    assert deleted == 1
    assert len(events.list_by_monitor(mid)) == 1


def test_bulk_upsert_from_sync(database):
    repo = ForwardMonitorRepository(database)
    accounts = [
        {"target_email": "new@gmail.com", "relay_email": "r1@corp.com",
         "google_account": "gg-1", "lifecycle": "投放阶段"},
        {"target_email": "early@gmail.com", "relay_email": "r2@corp.com",
         "google_account": "gg-2", "lifecycle": "白包审核中"},
    ]
    result = repo.bulk_upsert_from_sync(
        accounts, SECRET,
        monitored_stages=["白包通过", "投放阶段"],
    )
    assert result["created"] == 2
    m1 = repo.get_by_email("new@gmail.com")
    assert m1["setup_status"] == "pending_setup"
    m2 = repo.get_by_email("early@gmail.com")
    assert m2["setup_status"] == "excluded"

    # Second sync: update lifecycle → auto-promote
    accounts_v2 = [
        {"target_email": "early@gmail.com", "relay_email": "r2@corp.com",
         "google_account": "gg-2", "lifecycle": "投放阶段"},
    ]
    result2 = repo.bulk_upsert_from_sync(
        accounts_v2, SECRET,
        monitored_stages=["白包通过", "投放阶段"],
    )
    assert result2["updated"] >= 1
    m2 = repo.get_by_email("early@gmail.com")
    assert m2["setup_status"] == "pending_setup"
```

- [ ] **Step 3: Run tests to verify they fail**

Run: `pytest tests/dashboard/test_forward_monitor_repository.py -v`
Expected: ImportError — module does not exist yet

- [ ] **Step 4: Implement migration file and repository**

Create `src/android_dashboard/migrations/0015_forward_monitors.sql` with the SQL from Step 1.

Create `src/android_dashboard/forward_monitor_repository.py`:

```python
"""Repository for passive forwarding health monitors."""
from __future__ import annotations

import hashlib
import hmac
from datetime import datetime, timedelta, timezone
from typing import Any, Iterable

from .db import Database, utc_now


def generate_heartbeat_token(target_email: str, secret: str) -> str:
    digest = hmac.new(
        secret.encode(), target_email.strip().casefold().encode(), hashlib.sha256
    ).hexdigest()[:10]
    return f"HB-{digest}"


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
```

- [ ] **Step 5: Run tests to verify they pass**

Run: `pytest tests/dashboard/test_forward_monitor_repository.py -v`
Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add src/android_dashboard/migrations/0015_forward_monitors.sql \
        src/android_dashboard/forward_monitor_repository.py \
        tests/dashboard/test_forward_monitor_repository.py
git commit -m "feat: add forward_monitors tables and repository"
```

---

### Task 2: 心跳匹配 + poll_once 集成

**Files:**
- Modify: `src/android_dashboard/forward_service.py` — add `_try_heartbeat_match` method, modify `poll_once`
- Test: `tests/dashboard/test_forward_service.py` — add heartbeat matching tests

**Interfaces:**
- Consumes: `ForwardMonitorRepository.get_by_heartbeat_token()`, `ForwardMonitorRepository.update_heartbeat()`, `ForwardMonitorRepository.update()`, `ForwardMonitorEventRepository.record()` from Task 1
- Produces: `ForwardTaskService._try_heartbeat_match(message) → dict|None` — returns the matched monitor dict or None; `ForwardTaskService._try_natural_match(message) → dict|None`

- [ ] **Step 1: Write failing tests for heartbeat matching**

```python
# Append to tests/dashboard/test_forward_service.py

def test_poll_once_matches_heartbeat_token(database):
    """Heartbeat mail is matched to its monitor, not recorded as unmatched."""
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        ForwardMonitorEventRepository,
        generate_heartbeat_token,
    )
    from android_dashboard.forward_repository import ForwardMessageRepository

    secret = "test-secret"
    token = generate_heartbeat_token("dev@gmail.com", secret)
    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="dev@gmail.com",
        heartbeat_token=token,
        relay_email="relay@corp.com",
    )
    mon_repo.update(mid, setup_status="awaiting_heartbeat")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {
            "uid": 50,
            "message_id": "<hb-1>",
            "sender": "dev@gmail.com",
            "subject": "Daily Update 09-11 #x3kf",
            "body": f"项目进度更新\n\n参考编号：{token}\n整理时间：2026-09-11T08:00",
            "headers": {},
        },
    ]
    service._heartbeat_secret = secret
    matched = service.poll_once()

    # Monitor should be updated
    monitor = mon_repo.get(mid)
    assert monitor["last_heartbeat_at"] is not None
    assert monitor["setup_status"] == "active"  # auto-promoted from awaiting

    # Event should be recorded
    events = ForwardMonitorEventRepository(database).list_by_monitor(mid)
    assert len(events) == 1
    assert events[0]["event_type"] == "heartbeat"

    # Should NOT appear as unmatched in forward_check_messages
    unmatched = ForwardMessageRepository(database).list(match_status="unmatched")
    assert len(unmatched) == 0


def test_poll_once_heartbeat_does_not_steal_run_token(database):
    """Active check tokens take priority over heartbeat matching."""
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        generate_heartbeat_token,
    )
    sender = SenderMailboxRepository(database).create("from@example.invalid", "secret")
    token = generate_check_token("test")
    run_id = ForwardCheckRepository(database).create_run(
        [{"target_email": "to@example.invalid", "sender_id": sender.id, "token": token}]
    )
    repo = ForwardCheckRepository(database)
    item = repo.list_items(run_id)[0]
    repo.update_item(item["id"], send_status="sent", forward_status="waiting",
                     sent_at=datetime.now(timezone.utc).isoformat())

    # Also create a monitor (should not interfere)
    mon_repo = ForwardMonitorRepository(database)
    hb_token = generate_heartbeat_token("to@example.invalid", "secret")
    mon_repo.create(target_email="to@example.invalid", heartbeat_token=hb_token)

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {"uid": 20, "message_id": "<fwd>", "subject": "转发",
         "body": f"内容 {token}", "headers": {"X-Forward-Check-Token": token}},
    ]
    service._heartbeat_secret = "secret"
    assert service.poll_once(run_id) == 1
    # Run item should be matched, not the monitor
    assert repo.get_item_by_id(item["id"])["forward_status"] == "success"


def test_poll_once_natural_traffic_attribution(database):
    """Messages from a known relay address update the monitor's natural signal."""
    from android_dashboard.forward_monitor_repository import (
        ForwardMonitorRepository,
        ForwardMonitorEventRepository,
    )

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="dev@gmail.com",
        relay_email="relay-dev@corp.com",
        heartbeat_token="HB-1234567890",
    )
    mon_repo.update(mid, setup_status="active")

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service.poll = lambda uid=0: [
        {
            "uid": 60,
            "message_id": "<natural-1>",
            "sender": "relay-dev@corp.com",
            "subject": "Google 验证码",
            "body": "您的验证码是 123456",
            "headers": {"From": "relay-dev@corp.com"},
        },
    ]
    service._heartbeat_secret = "secret"
    service.poll_once()

    monitor = mon_repo.get(mid)
    assert monitor["last_natural_at"] is not None

    events = ForwardMonitorEventRepository(database).list_by_monitor(mid)
    assert len(events) == 1
    assert events[0]["event_type"] == "natural"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/dashboard/test_forward_service.py::test_poll_once_matches_heartbeat_token -v`
Expected: AttributeError or assertion failure

- [ ] **Step 3: Implement heartbeat and natural matching in `forward_service.py`**

Add these imports at the top of `forward_service.py`:

```python
from .forward_monitor_repository import (
    ForwardMonitorRepository,
    ForwardMonitorEventRepository,
)
```

Add a regex for heartbeat tokens:

```python
_HEARTBEAT_RE = re.compile(r"\bHB-[a-f0-9]{10}\b")
```

Add these methods to `ForwardTaskService`:

```python
def _try_heartbeat_match(self, message: dict[str, Any]) -> dict[str, Any] | None:
    """Match a heartbeat token in the message body/subject."""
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
```

Modify `poll_once` — insert the heartbeat/natural matching block right before the existing unmatched fallthrough. Find the section in the `for message in messages:` loop where `token = _message_token(message)` is called and `if not token:` leads to unmatched recording. Insert BEFORE that block:

```python
                # --- Heartbeat / natural traffic matching ---
                heartbeat_monitor = self._try_heartbeat_match(message)
                if heartbeat_monitor:
                    if max_uid < int(raw_uid or 0):
                        max_uid = int(raw_uid or 0)
                    continue
                natural_monitor = self._try_natural_match(message)
                if natural_monitor:
                    if max_uid < int(raw_uid or 0):
                        max_uid = int(raw_uid or 0)
                    continue
```

Also add `_heartbeat_secret` attribute to `__init__`:

```python
self._heartbeat_secret = ""
```

- [ ] **Step 4: Run tests to verify they pass**

Run: `pytest tests/dashboard/test_forward_service.py -v -k "heartbeat or natural_traffic"`
Expected: all PASS

- [ ] **Step 5: Run full test suite to check for regressions**

Run: `pytest tests/dashboard/ -v`
Expected: all existing tests still PASS

- [ ] **Step 6: Commit**

```bash
git add src/android_dashboard/forward_service.py \
        tests/dashboard/test_forward_service.py
git commit -m "feat: heartbeat and natural traffic matching in poll_once"
```

---

### Task 3: 健康检查 + 清理 + 监听集成

**Files:**
- Modify: `src/android_dashboard/forward_service.py` — add `check_monitor_health()`, `cleanup_monitor_events()`, integrate into `start_listener`
- Modify: `src/android_dashboard/forward_alerts.py` — add `build_monitor_daily_report()`
- Test: `tests/dashboard/test_forward_service.py` — add health check tests

**Interfaces:**
- Consumes: `ForwardMonitorRepository.list_all()`, `ForwardMonitorRepository.update()`, `ForwardMonitorEventRepository.cleanup()`, `ForwardAlertRepository.create()` from Task 1
- Produces: `ForwardTaskService.check_monitor_health() → dict[str, int]` returns counts of status transitions; `build_monitor_daily_report(summary, problems) → str`

- [ ] **Step 1: Write failing tests for health check logic**

```python
# Append to tests/dashboard/test_forward_service.py

def test_check_monitor_health_detects_heartbeat_missing(database):
    """Active monitor with overdue heartbeat transitions to heartbeat_missing."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="dev@gmail.com",
        heartbeat_token="HB-1111111111",
        expected_interval_hours=48,
        grace_factor=1.5,
    )
    # Set to active with a heartbeat from 4 days ago (> 72h threshold)
    four_days_ago = (datetime.now(timezone.utc) - timedelta(days=4)).isoformat()
    mon_repo.update(mid, setup_status="active", health_status="healthy",
                    last_heartbeat_at=four_days_ago, last_signal_at=four_days_ago,
                    last_natural_at=datetime.now(timezone.utc).isoformat())

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result["heartbeat_missing"] >= 1

    monitor = mon_repo.get(mid)
    assert monitor["health_status"] == "heartbeat_missing"


def test_check_monitor_health_detects_silent(database):
    """Active monitor with all signals overdue transitions to silent."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="gone@gmail.com",
        heartbeat_token="HB-2222222222",
        expected_interval_hours=48,
        grace_factor=1.5,
        natural_silence_hours=120,
    )
    old = (datetime.now(timezone.utc) - timedelta(days=10)).isoformat()
    mon_repo.update(mid, setup_status="active", health_status="healthy",
                    last_heartbeat_at=old, last_natural_at=old, last_signal_at=old)

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result["silent"] >= 1

    monitor = mon_repo.get(mid)
    assert monitor["health_status"] == "silent"


def test_check_monitor_health_ignores_non_active(database):
    """Monitors not in 'active' status are not checked."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="pending@gmail.com",
        heartbeat_token="HB-3333333333",
    )
    # stays as pending_setup, no heartbeat ever
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result.get("heartbeat_missing", 0) == 0
    assert result.get("silent", 0) == 0


def test_check_monitor_health_recovery(database):
    """Monitor that was heartbeat_missing recovers when heartbeat arrives."""
    from android_dashboard.forward_monitor_repository import ForwardMonitorRepository

    mon_repo = ForwardMonitorRepository(database)
    mid = mon_repo.create(
        target_email="recover@gmail.com",
        heartbeat_token="HB-4444444444",
        expected_interval_hours=48,
        grace_factor=1.5,
    )
    recent = (datetime.now(timezone.utc) - timedelta(hours=1)).isoformat()
    mon_repo.update(mid, setup_status="active", health_status="heartbeat_missing",
                    last_heartbeat_at=recent, last_signal_at=recent)

    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    result = service.check_monitor_health()
    assert result.get("recovered", 0) >= 1

    monitor = mon_repo.get(mid)
    assert monitor["health_status"] == "healthy"
```

- [ ] **Step 2: Run tests to verify they fail**

Run: `pytest tests/dashboard/test_forward_service.py -v -k "check_monitor_health"`
Expected: AttributeError — method not defined

- [ ] **Step 3: Implement health check method**

Add to `ForwardTaskService`:

```python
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

    # Check stale awaiting_heartbeat (> 7 days without first heartbeat)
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
```

Add `cleanup_monitor_events` method:

```python
def cleanup_monitor_events(self, retention_days: int = 30) -> int:
    return ForwardMonitorEventRepository(self.repo.database).cleanup(retention_days)
```

- [ ] **Step 4: Integrate into `start_listener` loop**

Modify the `loop()` function inside `start_listener` — add health check and cleanup on a slower cadence:

```python
def loop() -> None:
    monitor_check_counter = 0
    cleanup_counter = 0
    while not stop.is_set():
        try:
            for run in self.repo.list_runs(limit=200, status="waiting"):
                run_id = int(run["id"])
                self.poll_once(run_id)
                self._finalize_expired_run(run_id)
            try:
                listener_state.update_status("running")
            except Exception:
                pass
            # Health check every ~120 iterations (≈ 1 hour at 30s interval)
            monitor_check_counter += 1
            if monitor_check_counter >= 120:
                try:
                    self.check_monitor_health()
                except Exception:
                    pass
                monitor_check_counter = 0
            # Cleanup once per ~2880 iterations (≈ 24 hours)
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
```

- [ ] **Step 5: Add `build_monitor_daily_report` to `forward_alerts.py`**

```python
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
```

- [ ] **Step 6: Run tests**

Run: `pytest tests/dashboard/test_forward_service.py -v -k "check_monitor_health"`
Expected: all PASS

Run: `pytest tests/dashboard/ -v`
Expected: all PASS

- [ ] **Step 7: Commit**

```bash
git add src/android_dashboard/forward_service.py \
        src/android_dashboard/forward_alerts.py \
        tests/dashboard/test_forward_service.py
git commit -m "feat: monitor health check, cleanup, and daily report"
```

---

### Task 4: 路由 + 管理页面

**Files:**
- Modify: `src/android_dashboard/routes/system.py` — add monitor routes
- Create: `src/android_dashboard/templates/forwarding_monitors.html`
- Modify: `src/android_dashboard/templates/_forwarding_subnav.html` — add monitor entry
- Test: `tests/dashboard/test_web.py` — add smoke test for monitor page

**Interfaces:**
- Consumes: `ForwardMonitorRepository` from Task 1, routes/templates from existing system
- Produces: `/forwarding/monitors` page, `/forwarding/monitors/{id}/mark-deployed` POST, `/forwarding/monitors/{id}/toggle` POST, `/api/forwarding/monitors/script` GET

- [ ] **Step 1: Add subnav entry**

In `_forwarding_subnav.html`, add after the `scenarios` entry:

```html
  {'href': '/forwarding/monitors', 'label': '链路监控'},
```

- [ ] **Step 2: Add routes in `system.py`**

```python
from ..forward_monitor_repository import (
    ForwardMonitorRepository,
    ForwardMonitorEventRepository,
    generate_heartbeat_token,
)

@router.get("/forwarding/monitors", response_class=HTMLResponse)
def forwarding_monitors(request: Request, status: str = ""):
    guarded = _guard(request)
    if guarded:
        return guarded
    mon_repo = ForwardMonitorRepository(request.app.state.database)
    if status:
        if status in ("healthy", "heartbeat_missing", "silent"):
            monitors = mon_repo.list_all(setup_status="active", health_status=status)
        else:
            monitors = mon_repo.list_all(setup_status=status)
    else:
        monitors = mon_repo.list_all()
    summary = mon_repo.summary()
    return request.app.state.templates.TemplateResponse(
        request,
        "forwarding_monitors.html",
        {"monitors": monitors, "summary": summary, "filter_status": status},
    )

@router.post("/forwarding/monitors/{monitor_id}/mark-deployed")
def forwarding_monitor_mark_deployed(
    request: Request, monitor_id: int, csrf_token: str = Form(...)
):
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardMonitorRepository(request.app.state.database)
    monitor = repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="监控项不存在")
    if monitor["setup_status"] != "pending_setup":
        raise HTTPException(status_code=400, detail="只有待部署状态才能标记")
    repo.update(monitor_id, setup_status="awaiting_heartbeat",
                setup_marked_at=utc_now())
    return RedirectResponse("/forwarding/monitors", status_code=303)

@router.post("/forwarding/monitors/{monitor_id}/toggle")
def forwarding_monitor_toggle(
    request: Request, monitor_id: int, csrf_token: str = Form(...)
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardMonitorRepository(request.app.state.database)
    monitor = repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="监控项不存在")
    new_status = "paused" if monitor["setup_status"] != "paused" else "active"
    repo.update(monitor_id, setup_status=new_status)
    return RedirectResponse("/forwarding/monitors", status_code=303)

@router.get("/api/forwarding/monitors/{monitor_id}/script")
def forwarding_monitor_script(request: Request, monitor_id: int):
    require_user(request)
    repo = ForwardMonitorRepository(request.app.state.database)
    monitor = repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="监控项不存在")
    token = monitor["heartbeat_token"] or "TOKEN_NOT_SET"
    relay = monitor["relay_email"] or "RELAY_NOT_SET"
    script = (
        'function sendHeartbeat() {\n'
        f'  var token = "{token}";\n'
        f'  var relay = "{relay}";\n'
        '  var d = new Date();\n'
        '  var subject = "Daily Update "\n'
        '    + Utilities.formatDate(d, "GMT+8", "MM-dd")\n'
        '    + " #" + Math.random().toString(36).substr(2, 4);\n'
        '  var body = "项目进度更新\\n\\n"\n'
        '    + "参考编号：" + token + "\\n"\n'
        '    + "整理时间：" + d.toISOString().substr(0, 16);\n'
        '  MailApp.sendEmail(relay, subject, body);\n'
        '}\n'
    )
    return JSONResponse({"script": script, "token": token, "relay": relay})

@router.get("/api/forwarding/monitors/{monitor_id}/events")
def forwarding_monitor_events(request: Request, monitor_id: int, limit: int = 50):
    require_user(request)
    events = ForwardMonitorEventRepository(request.app.state.database).list_by_monitor(
        monitor_id, limit=min(limit, 200)
    )
    return {"events": events}
```

- [ ] **Step 3: Create `forwarding_monitors.html` template**

```html
{% extends "base.html" %}
{% block title %}链路监控{% endblock %}
{% block content %}
{% include '_forwarding_subnav.html' %}
<h2>链路监控</h2>

<div class="monitor-summary" style="display:flex;gap:1.5rem;margin-bottom:1rem;flex-wrap:wrap;">
  <span>监控中：<strong>{{ summary.active }}</strong></span>
  <span style="color:var(--green,#22c55e)">健康：{{ summary.healthy }}</span>
  <span style="color:var(--yellow,#eab308)">心跳缺失：{{ summary.heartbeat_missing }}</span>
  <span style="color:var(--red,#ef4444)">沉默：{{ summary.silent }}</span>
  <span class="muted">待部署：{{ summary.pending_setup }}</span>
  <span class="muted">等待心跳：{{ summary.awaiting_heartbeat }}</span>
  <span class="muted">排除：{{ summary.excluded }}</span>
</div>

<div class="filter-bar" style="margin-bottom:1rem;">
  <a href="/forwarding/monitors" class="{% if not filter_status %}active{% endif %}">全部</a>
  <a href="/forwarding/monitors?status=pending_setup" class="{% if filter_status=='pending_setup' %}active{% endif %}">待部署</a>
  <a href="/forwarding/monitors?status=awaiting_heartbeat" class="{% if filter_status=='awaiting_heartbeat' %}active{% endif %}">等待心跳</a>
  <a href="/forwarding/monitors?status=healthy" class="{% if filter_status=='healthy' %}active{% endif %}">健康</a>
  <a href="/forwarding/monitors?status=heartbeat_missing" class="{% if filter_status=='heartbeat_missing' %}active{% endif %}">心跳缺失</a>
  <a href="/forwarding/monitors?status=silent" class="{% if filter_status=='silent' %}active{% endif %}">沉默</a>
  <a href="/forwarding/monitors?status=excluded" class="{% if filter_status=='excluded' %}active{% endif %}">已排除</a>
</div>

<table class="data-table">
<thead><tr>
  <th>邮箱</th><th>中转邮箱</th><th>生命周期</th>
  <th>配置状态</th><th>健康</th>
  <th>最后心跳</th><th>最后自然流量</th><th>操作</th>
</tr></thead>
<tbody>
{% for m in monitors %}
<tr>
  <td>{{ m.target_email }}</td>
  <td class="muted">{{ m.relay_email or '—' }}</td>
  <td>{{ m.lifecycle or '—' }}</td>
  <td>
    {% if m.setup_status == 'active' %}✅ 监控中
    {% elif m.setup_status == 'pending_setup' %}⏳ 待部署
    {% elif m.setup_status == 'awaiting_heartbeat' %}⏱ 等待心跳
    {% elif m.setup_status == 'paused' %}⏸ 已暂停
    {% elif m.setup_status == 'excluded' %}⬚ 已排除
    {% endif %}
  </td>
  <td>
    {% if m.setup_status == 'active' %}
      {% if m.health_status == 'healthy' %}🟢
      {% elif m.health_status == 'heartbeat_missing' %}🟡
      {% elif m.health_status == 'silent' %}🔴
      {% else %}—{% endif %}
    {% else %}—{% endif %}
  </td>
  <td class="muted">{{ (m.last_heartbeat_at or '—')[:16] }}</td>
  <td class="muted">{{ (m.last_natural_at or '—')[:16] }}</td>
  <td>
    {% if m.setup_status == 'pending_setup' %}
      <button class="quiet-button" onclick="showScript({{ m.id }})">生成脚本</button>
      <form method="post" action="/forwarding/monitors/{{ m.id }}/mark-deployed" style="display:inline">
        <input type="hidden" name="csrf_token" value="{{ request.cookies.get('dashboard_csrf','') }}">
        <button class="quiet-button">标记已部署</button>
      </form>
    {% elif m.setup_status in ('active', 'paused') %}
      <form method="post" action="/forwarding/monitors/{{ m.id }}/toggle" style="display:inline">
        <input type="hidden" name="csrf_token" value="{{ request.cookies.get('dashboard_csrf','') }}">
        <button class="quiet-button">{{ '恢复' if m.setup_status == 'paused' else '暂停' }}</button>
      </form>
    {% elif m.setup_status == 'awaiting_heartbeat' %}
      <button class="quiet-button" onclick="showScript({{ m.id }})">查看脚本</button>
    {% endif %}
  </td>
</tr>
{% endfor %}
</tbody>
</table>

<dialog id="script-dialog" style="max-width:600px;padding:1.5rem;">
  <h3>Apps Script 代码</h3>
  <pre id="script-code" style="background:#f5f5f5;padding:1rem;overflow:auto;font-size:0.85rem;"></pre>
  <p class="muted">复制上述代码到目标 Gmail 账号的 Apps Script 编辑器，设置每 2 天触发一次。</p>
  <button onclick="this.closest('dialog').close()" class="quiet-button">关闭</button>
</dialog>

<script>
function showScript(id) {
  fetch('/api/forwarding/monitors/' + id + '/script')
    .then(function(r){ return r.json(); })
    .then(function(data){
      document.getElementById('script-code').textContent = data.script;
      document.getElementById('script-dialog').showModal();
    });
}
</script>
{% endblock %}
```

- [ ] **Step 4: Add smoke test**

```python
# Append to tests/dashboard/test_web.py (or create a focused test)

def test_forwarding_monitors_page_loads(client):
    response = client.get("/forwarding/monitors")
    assert response.status_code in (200, 303)  # 303 if auth redirect
```

- [ ] **Step 5: Run tests**

Run: `pytest tests/dashboard/ -v`
Expected: all PASS

- [ ] **Step 6: Commit**

```bash
git add src/android_dashboard/routes/system.py \
        src/android_dashboard/templates/forwarding_monitors.html \
        src/android_dashboard/templates/_forwarding_subnav.html \
        tests/dashboard/test_web.py
git commit -m "feat: monitor management page and routes"
```

---

### Task 5: 应用启动集成 + 飞书同步

**Files:**
- Modify: `src/android_dashboard/app.py` — add heartbeat_secret config, wire monitor sync
- Modify: `src/android_dashboard/routes/system.py` — import `utc_now`
- Test: `tests/dashboard/test_forward_service.py` — add integration test

**Interfaces:**
- Consumes: `ForwardMonitorRepository.bulk_upsert_from_sync()` from Task 1, `app.py` startup flow
- Produces: monitors auto-populated on snapshot sync, `_heartbeat_secret` on service

- [ ] **Step 1: Write integration test**

```python
# Append to tests/dashboard/test_forward_service.py

def test_heartbeat_secret_on_service(database):
    """Service should accept a heartbeat secret."""
    service = ForwardTaskService(database, sender_provider=_RecordingSender())
    service._heartbeat_secret = "my-secret"
    assert service._heartbeat_secret == "my-secret"
```

- [ ] **Step 2: Modify `app.py` to set heartbeat secret and add sync hook**

In `create_app`, after `forward_service` is created, add:

```python
import secrets as _secrets
from .forward_monitor_repository import ForwardMonitorRepository
from .forward_repository import ForwardRuntimeSettingsRepository as _RtSettingsRepo

_rt_settings = _RtSettingsRepo(database).get_all()
_hb_secret = _rt_settings.get("heartbeat_secret")
if not _hb_secret:
    _hb_secret = _secrets.token_hex(32)
    _RtSettingsRepo(database).set_many({"heartbeat_secret": _hb_secret})
forward_service._heartbeat_secret = _hb_secret
app.state.heartbeat_secret = _hb_secret
```

In the `execute_schedule` function (or as a separate sync hook), add monitor sync after projection is built:

```python
# After projection is computed and before rows loop:
try:
    _mon_rt = _RtSettingsRepo(database).get_all()
    _mon_secret = _mon_rt.get("heartbeat_secret", "")
    _mon_stages = [s.strip() for s in _mon_rt.get("monitor_stages", "白包通过,投放阶段").split(",") if s.strip()]
    _mon_accounts = []
    for account in projection.get("accounts", []):
        _acct_id = str(account.get("record_id", ""))
        source = index.record(table_name, _acct_id)
        _email = normalize_text(index.field(table_name, source, email_field)) if source else ""
        if _email:
            _mon_accounts.append({
                "target_email": _email,
                "google_account": account.get("account"),
                "lifecycle": str(account.get("lifecycle", "")),
            })
    if _mon_accounts and _mon_secret:
        ForwardMonitorRepository(database).bulk_upsert_from_sync(
            _mon_accounts, _mon_secret, monitored_stages=_mon_stages
        )
except Exception:
    pass
```

- [ ] **Step 3: Add `utc_now` import to `system.py`**

Add to the imports in `routes/system.py`:

```python
from ..db import utc_now
```

- [ ] **Step 4: Run full test suite**

Run: `pytest tests/dashboard/ -v`
Expected: all PASS

- [ ] **Step 5: Commit**

```bash
git add src/android_dashboard/app.py \
        src/android_dashboard/routes/system.py \
        tests/dashboard/test_forward_service.py
git commit -m "feat: wire monitor system into app startup and schedule sync"
```

---

## Self-Review Checklist

1. **Spec coverage:** ✅ 心跳匹配、自然流量归属、五态配置模型、退化检测告警、数据清理、飞书同步、管理页面均有对应 task
2. **Placeholder scan:** ✅ 所有步骤包含实际代码，无 TBD/TODO
3. **Type consistency:** ✅ `ForwardMonitorRepository` 方法签名在 Task 1 定义、Task 2-5 消费时一致；`_heartbeat_secret` 属性在 Task 2 添加、Task 5 初始化
4. **Existing system impact:** ✅ 现有 run/item 逻辑不修改；`forward_check_messages` schema 不变；alert levels 使用现有 `normal`/`high`/`highest`
5. **Missing from spec:** 日报定时发送——已在 Task 3 的 `build_monitor_daily_report` 中实现函数，实际定时触发可挂到现有 schedule runner 上，属于配置而非代码变更

## Post-Implementation Amendment（2026-09-11）

实测中发现 Task 4 生成的 Apps Script（固定"Daily Update + 随机后缀"主题、"参考编号/整理时间"结构化正文）容易被目标邮箱判定为垃圾邮件。据此对心跳信号的匹配方式做了调整：

- **新增 `ForwardTaskService._try_self_heartbeat_match`**（`forward_service.py`），优先按发件人地址（`From` == 某个 monitor 的 `target_email`）匹配心跳信号，不再要求正文里有 `HB-` token。心跳脚本本来就是被监控账号自己直接发到共享邮箱，不经过转发规则，所以 `From` 地址本身已经是唯一身份凭证。
- 原有的 `_try_heartbeat_match`（token 正则）保留作为**兼容旧版脚本的回退**，`poll_once` 里的匹配顺序是：自身发件人匹配 → 兼容 token 匹配 → 自然流量匹配 → 主动检测 token 匹配。
- `/api/forwarding/monitors/{monitor_id}/script` 生成的内容改为若干条"找朋友聊天"风格的随机短文案（`Math.random()` 挑一条），且用 `GmailApp.sendEmail(relay, subject, body, {name: displayName})` 代替 `MailApp.sendEmail`，`displayName` 按 `monitor_id` 从一个固定名字池里取，保证不同账号显示不同发件人名称。
- `heartbeat_token`/`generate_heartbeat_token` 字段和函数保留在 `forward_monitor_repository.py` 里未删除（仍用于兼容匹配及未来可能的调试用途），只是脚本生成器不再把它写进邮件正文。
- 新增测试：`test_poll_once_matches_self_heartbeat_by_sender_without_token`、`test_poll_once_legacy_token_fallback_when_sender_is_unrelated`（`tests/dashboard/test_forward_service.py`）。
