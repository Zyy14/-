from __future__ import annotations

import json
import re
from typing import Any, Dict, Iterable, List

from .config import STATUS_LABELS

MULTI_VALUE_FIELDS = {
    "审核状态",
    "审核状态-映射",
    "审核状态（核验）",
}

TRUE_VALUES = {"true", "yes", "1", "是"}
FALSE_VALUES = {"false", "no", "0", "否"}


def is_present(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return bool(value.strip())
    if isinstance(value, (list, dict, tuple)):
        return len(value) > 0
    return True


_EMOJI_PATTERN = re.compile(
    "["
    "\U0001F000-\U0001FAFF"
    "\u2600-\u27BF"
    "\uFE0F\u200D"
    "]+",
    flags=re.UNICODE,
)


def canonical_token(value: Any) -> str:
    text = _EMOJI_PATTERN.sub("", str(value or ""))
    return text.strip()


def normalize_option(value: Any) -> str:
    token = canonical_token(value)
    return STATUS_LABELS.get(token, token)


def _object_token(item: Dict[str, Any]) -> str:
    for key in ("name", "text", "title", "en_name", "id", "file_token"):
        value = item.get(key)
        if value:
            return str(value)
    return ""


def tokens_for_value(
    value: Any, *, split_commas: bool = False
) -> List[str]:
    if value is None:
        return []
    if isinstance(value, bool):
        return ["TRUE" if value else "FALSE"]
    if isinstance(value, dict):
        token = _object_token(value)
        return [token] if token else []
    if isinstance(value, (list, tuple)):
        tokens: List[str] = []
        for item in value:
            if isinstance(item, dict):
                token = _object_token(item)
                if token:
                    tokens.append(token)
            elif item is not None:
                token = str(item).strip()
                if token:
                    tokens.append(token)
        return tokens
    text = str(value).strip()
    if not text:
        return []
    if split_commas and "," in text:
        return [part.strip() for part in text.split(",") if part.strip()]
    return [text]


def tokens_for_field(record: Dict[str, Any], field_name: str) -> List[str]:
    return tokens_for_value(
        record.get(field_name), split_commas=field_name in MULTI_VALUE_FIELDS
    )


def canonical_tokens(record: Dict[str, Any], field_name: str) -> List[str]:
    return [canonical_token(token) for token in tokens_for_field(record, field_name)]


def display_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, dict):
        return _object_token(value)
    if isinstance(value, (list, tuple)):
        parts: List[str] = []
        for item in value:
            if isinstance(item, dict):
                token = _object_token(item)
                if token:
                    parts.append(token)
            elif item is not None and str(item).strip():
                parts.append(str(item).strip())
        return " / ".join(parts)
    return str(value).strip()


def normalized_blob(record: Dict[str, Any], fields: Iterable[str]) -> str:
    parts = [display_text(record.get(field)) for field in fields]
    return " ".join(part for part in parts if part).casefold()


def searchable_blob(record: Dict[str, Any]) -> str:
    parts: List[str] = []
    for value in record.values():
        text = display_text(value)
        if text:
            parts.append(text)
    return " ".join(parts).casefold()


def has_app_name(record: Dict[str, Any]) -> bool:
    return bool(str(record.get("应用名称") or "").strip())


def has_developer_link(record: Dict[str, Any]) -> bool:
    return is_present(record.get("关联开发者账号"))


def is_eligible_material(record: Dict[str, Any]) -> bool:
    return has_app_name(record) and has_developer_link(record)


def material_status_keys(record: Dict[str, Any]) -> List[str]:
    from .config import module_config

    field_name = module_config("materials").get("status_field") or "审核状态"
    values = canonical_tokens(record, field_name)
    return [normalize_option(token) for token in values]


def month_sort_key(value: str) -> tuple:
    match = re.match(r"(\d{2,4})年(\d{1,2})月", str(value or ""))
    if match:
        year = int(match.group(1))
        if year < 100:
            year += 2000
        return (year, int(match.group(2)), str(value))
    return (9999, 99, str(value))


def sortable_value(record: Dict[str, Any], field_name: str) -> Any:
    value = record.get(field_name)
    if value is None:
        return ""
    if isinstance(value, (list, tuple)):
        return " ".join(tokens_for_value(value)).casefold()
    if isinstance(value, dict):
        return display_text(value).casefold()
    return value


def natural_sort_key(value: Any) -> tuple:
    text = str(value or "")
    parts = re.split(r"(\d+)", text.casefold())
    return tuple(
        (0, int(part)) if part.isdigit() else (1, part) for part in parts
    )


def json_preview(value: Any) -> str:
    try:
        return json.dumps(value, ensure_ascii=False)
    except (TypeError, ValueError):
        return str(value)
