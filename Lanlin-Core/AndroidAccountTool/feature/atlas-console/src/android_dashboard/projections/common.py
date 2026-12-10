from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class QualityIssue:
    code: str
    table: str
    record_id: str
    message: str


@dataclass(frozen=True)
class EmailRow:
    id: str
    record_id: str
    email: str
    state: str
    acceptance: str
    source: str
    country: str
    account_ids: tuple[str, ...]
    check_ids: tuple[str, ...]
    progress_state: str = ""
    nurture_state: str = ""


@dataclass(frozen=True)
class IpRow:
    id: str
    record_id: str
    ip: str
    base: str
    base_state: str
    state: str
    attempts: int
    country: str
    source: str
    bound_account_ids: tuple[str, ...]


@dataclass(frozen=True)
class AccountRow:
    id: str
    record_id: str
    account: str
    month: str
    lifecycle: str
    raw_lifecycle: str
    current: str
    preparation: dict[str, bool]
    registration_ready: bool
    registration: str
    white_package: str
    protocol: str
    protocol_missing: list[str]
    white_submission_ready: bool
    next_action: str
    blockers: list[str]
    stages: dict[str, str]
    next: str
    blocked: str
    relations: dict[str, Any]


@dataclass(frozen=True)
class CardRow:
    id: str
    record_id: str
    state: str
    region: str
    channel: str
    bound_account_ids: tuple[str, ...]
    abnormal: bool
    duplicate: bool


@dataclass(frozen=True)
class PhoneRow:
    id: str
    record_id: str
    state: str
    channel: str
    location: str
    renewal: str
    bound_account_ids: tuple[str, ...]
