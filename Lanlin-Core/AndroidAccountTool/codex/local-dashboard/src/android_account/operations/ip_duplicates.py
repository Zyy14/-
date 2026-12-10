from __future__ import annotations

import csv
import ipaddress
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable

from ..validation import is_empty


IP_TABLE_NAME = "住宅IP管理池"
IP_FIELD_NAME = "ip"
AVAILABILITY_FIELD_NAME = "是否可用"
AVAILABLE_STATUS = "可用"
UNAVAILABLE_STATUS = "不可用"
UNKNOWN_NEW_STATUS = "新增状态未提供"


@dataclass(frozen=True)
class NewIp:
    value: str
    status: str = UNKNOWN_NEW_STATUS


def build_duplicate_report(
    new_ips: Iterable[NewIp], duplicates: Iterable[dict[str, Any]]
) -> dict[str, list[str]]:
    """Build explicit duplicate and non-duplicate lists for the current input."""
    checked_ips: list[str] = []
    seen: set[str] = set()
    for item in new_ips:
        key = _normalise_ip(item.value)
        if key not in seen:
            checked_ips.append(key)
            seen.add(key)
    duplicate_ips = [str(item["ip"]) for item in duplicates]
    duplicate_set = set(duplicate_ips)
    return {
        "checked_ips": checked_ips,
        "duplicate_ips": duplicate_ips,
        "non_duplicate_ips": [ip for ip in checked_ips if ip not in duplicate_set],
    }


def _tokens(value: Any) -> set[str]:
    if isinstance(value, list):
        result: set[str] = set()
        for item in value:
            result.update(_tokens(item))
        return result
    if isinstance(value, dict):
        result: set[str] = set()
        for key in ("id", "name", "text", "value", "option"):
            if key in value:
                result.update(_tokens(value[key]))
        return result
    if value is None:
        return set()
    return {str(value).strip().casefold()}


def _normalise_ip(value: str) -> str:
    normalised = value.strip().casefold()
    if not normalised:
        raise ValueError("IP 地址不能为空")

    candidates = [normalised]
    if normalised.startswith("[") and "]" in normalised:
        candidates.insert(0, normalised[1 : normalised.index("]")])
    elif ":" in normalised:
        candidates.insert(0, normalised.split(":", 1)[0])
    for candidate in candidates:
        try:
            return str(ipaddress.ip_address(candidate))
        except ValueError:
            continue
    return normalised


def _status_display(field: dict[str, Any], value: Any) -> str:
    tokens = _tokens(value)
    if not tokens:
        return "未填写"
    for option in (field.get("property") or {}).get("options", []):
        name = str(option.get("name", "")).strip()
        option_id = str(option.get("id", "")).strip().casefold()
        if name and (name.casefold() in tokens or option_id in tokens):
            return name
    if isinstance(value, str):
        return value.strip()
    return "、".join(sorted(tokens))


def _parse_input_row(row: list[str], default_status: str) -> NewIp | None:
    if not row or not row[0].strip():
        return None
    value = row[0].strip()
    if value.casefold() in {"ip", "ip地址"}:
        return None
    status = next((item.strip() for item in row[1:] if item.strip()), default_status)
    return NewIp(value=value, status=status or UNKNOWN_NEW_STATUS)


def load_new_ips(
    values: Iterable[str] = (),
    files: Iterable[str | Path] = (),
    *,
    default_status: str = UNKNOWN_NEW_STATUS,
) -> list[NewIp]:
    """Load new IPs from repeated CLI values and line/CSV files."""
    result = [
        NewIp(value=value.strip(), status=default_status or UNKNOWN_NEW_STATUS)
        for value in values
        if value.strip()
    ]
    for file_name in files:
        path = Path(file_name)
        with path.open("r", encoding="utf-8-sig", newline="") as handle:
            sample = handle.read(2048)
            handle.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",\t") if sample else csv.excel
            except csv.Error:
                dialect = csv.excel
            for row in csv.reader(handle, dialect):
                item = _parse_input_row(row, default_status)
                if item:
                    result.append(item)
    for item in result:
        _normalise_ip(item.value)
    if not result:
        raise ValueError("至少提供一个 IP 地址（使用 --ip 或 --file）")
    return result


def find_ip_duplicates(
    ip_table: dict[str, Any],
    existing_records: Iterable[dict[str, Any]],
    new_ips: Iterable[NewIp],
) -> list[dict[str, Any]]:
    """Find duplicates involving the supplied new IPs only."""
    ip_field = next(
        (field for field in ip_table.get("fields", []) if field.get("field_name") == IP_FIELD_NAME),
        None,
    )
    availability_field = next(
        (field for field in ip_table.get("fields", []) if field.get("field_name") == AVAILABILITY_FIELD_NAME),
        None,
    )
    if ip_field is None:
        raise ValueError(f"{IP_TABLE_NAME} 中不存在字段：{IP_FIELD_NAME}")
    if availability_field is None:
        raise ValueError(f"{IP_TABLE_NAME} 中不存在字段：{AVAILABILITY_FIELD_NAME}")

    existing_by_ip: dict[str, list[str]] = defaultdict(list)
    for record in existing_records:
        raw_ip = record.get("fields", {}).get(IP_FIELD_NAME)
        if is_empty(raw_ip):
            continue
        ip_value = raw_ip if isinstance(raw_ip, str) else str(raw_ip)
        key = _normalise_ip(ip_value)
        existing_by_ip[key].append(
            _status_display(availability_field, record.get("fields", {}).get(AVAILABILITY_FIELD_NAME))
        )

    new_by_ip: dict[str, list[NewIp]] = defaultdict(list)
    for item in new_ips:
        new_by_ip[_normalise_ip(item.value)].append(item)

    duplicates: list[dict[str, Any]] = []
    for key, items in new_by_ip.items():
        existing_statuses = existing_by_ip.get(key, [])
        duplicate_types: list[str] = []
        if len(items) > 1:
            duplicate_types.append("新增 IP 本身重复")
        if existing_statuses:
            duplicate_types.append("与已有 IP 重复")
        if not duplicate_types:
            continue
        new_statuses = sorted({item.status or UNKNOWN_NEW_STATUS for item in items})
        statuses = sorted(set(new_statuses + existing_statuses))
        availability_types = [
            status
            for status in (AVAILABLE_STATUS, UNAVAILABLE_STATUS)
            if status in statuses
        ]
        duplicates.append(
            {
                "ip": key,
                "duplicate_types": duplicate_types,
                "new_statuses": new_statuses,
                "existing_statuses": sorted(set(existing_statuses)),
                "availability_types": availability_types or ["其他/未填写"],
            }
        )
    return duplicates
