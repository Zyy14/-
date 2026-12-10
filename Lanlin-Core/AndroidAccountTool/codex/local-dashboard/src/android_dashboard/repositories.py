from __future__ import annotations

import hmac
import json
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any
from zoneinfo import ZoneInfo

from .auth import (
    PasswordService,
    Role,
    SessionGrant,
    User,
    new_token,
    token_digest,
)
from .db import Database, utc_now
from .field_policy import ALLOWED_FIELDS, sanitize_snapshot

# Forwarding-check persistence lives in its own module to keep this file's
# existing authentication and snapshot repositories stable.  Re-export the
# public classes here for callers that already import repositories centrally.
# Forwarding persistence will be wired after the domain module stabilizes.


def _user_from_row(row: Any) -> User:
    return User(
        id=int(row["id"]),
        username=str(row["username"]),
        password_hash=str(row["password_hash"]),
        role=Role(str(row["role"])),
        active=bool(row["active"]),
        session_epoch=int(row["session_epoch"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
    )


class UserRepository:
    def __init__(
        self,
        database: Database,
        passwords: PasswordService | None = None,
    ) -> None:
        self.database = database
        self.passwords = passwords or PasswordService()

    def create_user(self, username: str, password: str, role: Role) -> User:
        normalized = username.strip()
        if not normalized:
            raise ValueError("用户名不能为空")
        password_hash = self.passwords.hash(password)
        now = utc_now()
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                "INSERT INTO users("
                "username,password_hash,role,active,session_epoch,created_at,updated_at"
                ") VALUES (?,?,?,1,0,?,?)",
                (normalized, password_hash, role.value, now, now),
            )
            user_id = int(cursor.lastrowid)
        user = self.get(user_id)
        if user is None:
            raise RuntimeError("用户创建后无法读取")
        return user

    def get(self, user_id: int) -> User | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE id=?", (user_id,)
            ).fetchone()
        return _user_from_row(row) if row else None

    def get_by_username(self, username: str) -> User | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM users WHERE username=? COLLATE NOCASE",
                (username.strip(),),
            ).fetchone()
        return _user_from_row(row) if row else None

    def list_users(self) -> list[User]:
        with self.database.connect() as connection:
            rows = connection.execute(
                "SELECT * FROM users ORDER BY username COLLATE NOCASE"
            ).fetchall()
        return [_user_from_row(row) for row in rows]

    def active_admin_count(self) -> int:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT COUNT(*) FROM users WHERE role='admin' AND active=1"
            ).fetchone()
        return int(row[0])

    def authenticate(self, username: str, password: str) -> User | None:
        user = self.get_by_username(username)
        if user is None or not user.active:
            return None
        return user if self.passwords.verify(user.password_hash, password) else None

    def set_active(self, user_id: int, active: bool) -> None:
        now = utc_now()
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                "UPDATE users SET active=?, session_epoch=session_epoch+1, "
                "updated_at=? WHERE id=?",
                (int(active), now, user_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(f"用户不存在: {user_id}")

    def reset_password(self, user_id: int, password: str) -> None:
        password_hash = self.passwords.hash(password)
        now = utc_now()
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                "UPDATE users SET password_hash=?, session_epoch=session_epoch+1, "
                "updated_at=? WHERE id=?",
                (password_hash, now, user_id),
            )
            if cursor.rowcount != 1:
                raise KeyError(f"用户不存在: {user_id}")


class SessionRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def create(self, user: User, hours: int) -> SessionGrant:
        if not user.active:
            raise ValueError("停用用户不能创建会话")
        if hours <= 0:
            raise ValueError("会话时长必须大于 0")
        token = new_token()
        csrf_token = new_token()
        now = datetime.now(timezone.utc)
        expires = now + timedelta(hours=hours)
        with self.database.transaction(immediate=True) as connection:
            connection.execute(
                "INSERT INTO sessions("
                "token_hash,user_id,csrf_hash,session_epoch,created_at,last_seen_at,expires_at"
                ") VALUES (?,?,?,?,?,?,?)",
                (
                    token_digest(token),
                    user.id,
                    token_digest(csrf_token),
                    user.session_epoch,
                    now.isoformat(),
                    now.isoformat(),
                    expires.isoformat(),
                ),
            )
        return SessionGrant(
            token=token,
            csrf_token=csrf_token,
            expires_at=expires.isoformat(),
        )

    def resolve(self, raw_token: str) -> User | None:
        if not raw_token:
            return None
        digest = token_digest(raw_token)
        now = datetime.now(timezone.utc)
        with self.database.transaction(immediate=True) as connection:
            row = connection.execute(
                "SELECT u.*, s.expires_at, s.session_epoch AS stored_epoch "
                "FROM sessions s JOIN users u ON u.id=s.user_id "
                "WHERE s.token_hash=?",
                (digest,),
            ).fetchone()
            if row is None:
                return None
            expires_at = datetime.fromisoformat(str(row["expires_at"]))
            if (
                not bool(row["active"])
                or int(row["stored_epoch"]) != int(row["session_epoch"])
                or expires_at <= now
            ):
                connection.execute(
                    "DELETE FROM sessions WHERE token_hash=?", (digest,)
                )
                return None
            connection.execute(
                "UPDATE sessions SET last_seen_at=? WHERE token_hash=?",
                (now.isoformat(), digest),
            )
        return _user_from_row(row)

    def verify_csrf(self, raw_token: str, csrf_token: str) -> bool:
        if self.resolve(raw_token) is None or not csrf_token:
            return False
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT csrf_hash FROM sessions WHERE token_hash=?",
                (token_digest(raw_token),),
            ).fetchone()
        return bool(
            row
            and hmac.compare_digest(
                str(row["csrf_hash"]), token_digest(csrf_token)
            )
        )

    def revoke(self, raw_token: str) -> None:
        if not raw_token:
            return
        with self.database.transaction(immediate=True) as connection:
            connection.execute(
                "DELETE FROM sessions WHERE token_hash=?",
                (token_digest(raw_token),),
            )


_SENSITIVE_PARTS = ("password", "secret", "2fa", "backup", "token", "webhook")


def _assert_safe_details(value: Any, path: str = "details") -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            normalized = str(key).casefold()
            if any(part in normalized for part in _SENSITIVE_PARTS):
                raise ValueError(f"审计详情包含敏感字段: {path}.{key}")
            _assert_safe_details(item, f"{path}.{key}")
    elif isinstance(value, list):
        for index, item in enumerate(value):
            _assert_safe_details(item, f"{path}[{index}]")


class AuditRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def record(
        self,
        actor_id: int | None,
        action: str,
        target: str,
        details: dict[str, Any],
        result: str,
    ) -> int:
        _assert_safe_details(details)
        encoded = json.dumps(details, ensure_ascii=False, sort_keys=True)
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                "INSERT INTO audit_logs("
                "actor_id,action,target,details_json,result,created_at"
                ") VALUES (?,?,?,?,?,?)",
                (actor_id, action, target, encoded, result, utc_now()),
            )
            return int(cursor.lastrowid)

    def list_entries(
        self,
        *,
        action: str = "",
        result: str = "",
        limit: int = 50,
        offset: int = 0,
    ) -> tuple[list[dict[str, Any]], int]:
        where: list[str] = []
        parameters: list[Any] = []
        if action:
            where.append("a.action=?")
            parameters.append(action)
        if result:
            where.append("a.result=?")
            parameters.append(result)
        clause = " WHERE " + " AND ".join(where) if where else ""
        with self.database.connect() as connection:
            total = int(
                connection.execute(
                    "SELECT COUNT(*) FROM audit_logs a" + clause,
                    parameters,
                ).fetchone()[0]
            )
            rows = connection.execute(
                "SELECT a.id, a.action, a.target, a.details_json, a.result, "
                "a.created_at, u.username AS actor "
                "FROM audit_logs a LEFT JOIN users u ON u.id=a.actor_id"
                + clause
                + " ORDER BY a.id DESC LIMIT ? OFFSET ?",
                (*parameters, limit, offset),
            ).fetchall()
        return (
            [
                {
                    "id": int(row["id"]),
                    "actor": str(row["actor"] or "系统"),
                    "action": str(row["action"]),
                    "target": str(row["target"]),
                    "details": json.loads(str(row["details_json"])),
                    "result": str(row["result"]),
                    "created_at": str(row["created_at"]),
                }
                for row in rows
            ],
            total,
        )


@dataclass(frozen=True)
class Snapshot:
    id: int
    source: str
    status: str
    created_at: str
    published_at: str | None
    table_count: int
    record_count: int
    payload: dict[str, Any]

    @property
    def fetched_at(self) -> str:
        return self.published_at or self.created_at

    @property
    def fetched_at_display(self) -> str:
        local = datetime.fromisoformat(self.fetched_at).astimezone(
            ZoneInfo("Asia/Shanghai")
        )
        return local.strftime("%Y-%m-%d %H:%M:%S")


class SnapshotRepository:
    def __init__(self, database: Database) -> None:
        self.database = database

    def publish(
        self,
        payload: dict[str, Any],
        source: str,
        sync_run_id: int | None,
    ) -> int:
        return self._publish(
            payload,
            source=source,
            sync_run_id=sync_run_id,
            require_complete=True,
        )

    def import_local(
        self,
        payload: dict[str, Any],
        actor_id: int | None,
        *,
        partial: bool = False,
    ) -> int:
        version_id = self._publish(
            payload,
            source="local-import",
            sync_run_id=None,
            require_complete=not partial,
        )
        AuditRepository(self.database).record(
            actor_id=actor_id,
            action="snapshot.imported",
            target=str(version_id),
            details={"partial": partial},
            result="succeeded",
        )
        return version_id

    def _publish(
        self,
        payload: dict[str, Any],
        *,
        source: str,
        sync_run_id: int | None,
        require_complete: bool,
    ) -> int:
        clean = sanitize_snapshot(payload)
        table_names = {table["name"] for table in clean["tables"]}
        missing = set(ALLOWED_FIELDS) - table_names
        if require_complete and missing:
            raise ValueError("缺少必需表: " + "、".join(sorted(missing)))
        now = utc_now()
        table_count = len(clean["tables"])
        record_count = sum(
            len(table["records"]) for table in clean["tables"]
        )
        with self.database.transaction(immediate=True) as connection:
            cursor = connection.execute(
                "INSERT INTO snapshot_versions("
                "source,sync_run_id,status,source_json,table_count,record_count,"
                "created_at,published_at) VALUES (?,?, 'staging', ?,?,?,?,NULL)",
                (
                    source,
                    sync_run_id,
                    json.dumps(clean["source"], ensure_ascii=False),
                    table_count,
                    record_count,
                    now,
                ),
            )
            version_id = int(cursor.lastrowid)
            for table in clean["tables"]:
                connection.execute(
                    "INSERT INTO snapshot_tables("
                    "version_id,table_id,table_name,fields_json,records_json"
                    ") VALUES (?,?,?,?,?)",
                    (
                        version_id,
                        table["table_id"],
                        table["name"],
                        json.dumps(table["fields"], ensure_ascii=False),
                        json.dumps(table["records"], ensure_ascii=False),
                    ),
                )
            current = connection.execute(
                "SELECT current_snapshot_id FROM dashboard_state WHERE id=1"
            ).fetchone()[0]
            if current is not None:
                connection.execute(
                    "UPDATE snapshot_versions SET status='superseded' WHERE id=?",
                    (current,),
                )
            connection.execute(
                "UPDATE snapshot_versions SET status='current', published_at=? "
                "WHERE id=?",
                (now, version_id),
            )
            connection.execute(
                "UPDATE dashboard_state SET current_snapshot_id=? WHERE id=1",
                (version_id,),
            )
        return version_id

    def current(self) -> Snapshot | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT v.* FROM dashboard_state s "
                "LEFT JOIN snapshot_versions v ON v.id=s.current_snapshot_id "
                "WHERE s.id=1"
            ).fetchone()
            if row is None or row["id"] is None:
                return None
            return self._load(connection, row)

    def current_id(self) -> int | None:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT current_snapshot_id FROM dashboard_state WHERE id=1"
            ).fetchone()
            if row is None or row["current_snapshot_id"] is None:
                return None
            return int(row["current_snapshot_id"])

    def get(self, version_id: int) -> Snapshot:
        with self.database.connect() as connection:
            row = connection.execute(
                "SELECT * FROM snapshot_versions WHERE id=?", (version_id,)
            ).fetchone()
            if row is None:
                raise KeyError(f"快照不存在: {version_id}")
            return self._load(connection, row)

    @staticmethod
    def _load(connection: Any, row: Any) -> Snapshot:
        tables = []
        table_rows = connection.execute(
            "SELECT * FROM snapshot_tables WHERE version_id=? ORDER BY rowid",
            (row["id"],),
        ).fetchall()
        for table in table_rows:
            tables.append(
                {
                    "table_id": str(table["table_id"]),
                    "name": str(table["table_name"]),
                    "fields": json.loads(table["fields_json"]),
                    "records": json.loads(table["records_json"]),
                }
            )
        return Snapshot(
            id=int(row["id"]),
            source=str(row["source"]),
            status=str(row["status"]),
            created_at=str(row["created_at"]),
            published_at=(
                str(row["published_at"]) if row["published_at"] else None
            ),
            table_count=int(row["table_count"]),
            record_count=int(row["record_count"]),
            payload={
                "schema_version": 1,
                "source": json.loads(row["source_json"]),
                "tables": tables,
            },
        )
