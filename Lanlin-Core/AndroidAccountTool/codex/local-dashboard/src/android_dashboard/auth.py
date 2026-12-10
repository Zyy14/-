from __future__ import annotations

import hashlib
import secrets
from dataclasses import dataclass
from enum import Enum

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError


class Role(str, Enum):
    ADMIN = "admin"
    OPERATOR = "operator"


@dataclass(frozen=True)
class User:
    id: int
    username: str
    password_hash: str
    role: Role
    active: bool
    session_epoch: int
    created_at: str
    updated_at: str


@dataclass(frozen=True)
class SessionGrant:
    token: str
    csrf_token: str
    expires_at: str


class PasswordService:
    def __init__(self) -> None:
        self._hasher = PasswordHasher()

    def hash(self, password: str) -> str:
        if len(password) < 12:
            raise ValueError("密码至少需要 12 个字符")
        return self._hasher.hash(password)

    def verify(self, encoded: str, password: str) -> bool:
        try:
            return self._hasher.verify(encoded, password)
        except (InvalidHashError, VerificationError):
            return False


def new_token() -> str:
    return secrets.token_urlsafe(32)


def token_digest(value: str) -> str:
    return hashlib.sha256(value.encode("ascii")).hexdigest()
