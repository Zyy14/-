from __future__ import annotations

import json

import pytest

from android_dashboard.auth import Role
from android_dashboard.repositories import (
    AuditRepository,
    SessionRepository,
    UserRepository,
)


def test_passwords_are_argon2_hashed(database):
    users = UserRepository(database)

    user = users.create_user(
        "admin", "correct horse battery staple", Role.ADMIN
    )

    assert user.password_hash.startswith("$argon2id$")
    assert users.authenticate("admin", "wrong password") is None
    authenticated = users.authenticate(
        "ADMIN", "correct horse battery staple"
    )
    assert authenticated is not None
    assert authenticated.id == user.id


def test_short_password_is_rejected(database):
    with pytest.raises(ValueError, match="至少需要 12 个字符"):
        UserRepository(database).create_user("ops", "short", Role.OPERATOR)


def test_disabling_user_invalidates_existing_session(database):
    users = UserRepository(database)
    sessions = SessionRepository(database)
    user = users.create_user(
        "ops", "a sufficiently long password", Role.OPERATOR
    )
    grant = sessions.create(user, hours=12)

    resolved = sessions.resolve(grant.token)
    assert resolved is not None
    assert resolved.id == user.id

    users.set_active(user.id, False)

    assert sessions.resolve(grant.token) is None


def test_password_reset_invalidates_existing_session(database):
    users = UserRepository(database)
    sessions = SessionRepository(database)
    user = users.create_user(
        "ops", "first sufficiently long password", Role.OPERATOR
    )
    grant = sessions.create(user, hours=12)

    users.reset_password(user.id, "second sufficiently long password")

    assert sessions.resolve(grant.token) is None
    assert users.authenticate(
        "ops", "second sufficiently long password"
    ) is not None


def test_session_stores_only_token_digests_and_verifies_csrf(database):
    users = UserRepository(database)
    sessions = SessionRepository(database)
    user = users.create_user(
        "ops", "a sufficiently long password", Role.OPERATOR
    )

    grant = sessions.create(user, hours=12)

    with database.connect() as connection:
        row = connection.execute(
            "SELECT token_hash, csrf_hash FROM sessions"
        ).fetchone()
    assert grant.token not in tuple(row)
    assert grant.csrf_token not in tuple(row)
    assert sessions.verify_csrf(grant.token, grant.csrf_token) is True
    assert sessions.verify_csrf(grant.token, "wrong") is False


def test_revoking_session_removes_access(database):
    users = UserRepository(database)
    sessions = SessionRepository(database)
    user = users.create_user(
        "ops", "a sufficiently long password", Role.OPERATOR
    )
    grant = sessions.create(user, hours=12)

    sessions.revoke(grant.token)

    assert sessions.resolve(grant.token) is None


def test_audit_log_rejects_sensitive_detail_keys(database):
    audit = AuditRepository(database)

    with pytest.raises(ValueError, match="敏感字段"):
        audit.record(
            actor_id=None,
            action="user.create",
            target="ops",
            details={"password": "must-not-be-stored"},
            result="rejected",
        )


def test_audit_log_serializes_safe_details(database):
    audit = AuditRepository(database)

    audit_id = audit.record(
        actor_id=None,
        action="login.failed",
        target="unknown",
        details={"username": "unknown"},
        result="failed",
    )

    with database.connect() as connection:
        row = connection.execute(
            "SELECT details_json, result FROM audit_logs WHERE id=?",
            (audit_id,),
        ).fetchone()
    assert json.loads(row["details_json"]) == {"username": "unknown"}
    assert row["result"] == "failed"
