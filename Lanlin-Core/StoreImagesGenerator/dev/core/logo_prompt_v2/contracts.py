"""Shared validation primitives for the local Logo Prompt v2 system."""

from __future__ import annotations

import re


class PromptContractError(ValueError):
    """Raised when a Prompt v2 value violates its JSON contract."""


_ID_PATTERN = re.compile(r"^[a-z][a-z0-9_-]{0,127}$")


def validate_id(value: str, field: str = "id") -> str:
    if not isinstance(value, str) or not _ID_PATTERN.fullmatch(value):
        raise PromptContractError(f"{field} is not a valid identifier")
    return value
