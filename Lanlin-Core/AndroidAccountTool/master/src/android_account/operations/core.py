from __future__ import annotations

from copy import deepcopy
from pathlib import Path
from typing import Any, Iterator

from feishu import FeishuClient

from ..metadata import DEFAULT_OUTPUT_PATH, load_metadata


DEFAULT_METADATA_PATH = DEFAULT_OUTPUT_PATH
REDACTED_VALUE = "[已隐藏]"
SENSITIVE_FIELD_MARKERS = (
    "密码",
    "备用码",
    "2fa",
    "secret",
    "token",
    "私钥",
    "ip地址",
    "邮箱",
    "email",
    "手机号",
    "手机号码",
)


class TableNotFoundError(LookupError):
    """The requested table name or ID does not exist in the metadata snapshot."""


def _field_is_sensitive(field_name: str) -> bool:
    folded = field_name.strip().casefold()
    return any(marker.casefold() in folded for marker in SENSITIVE_FIELD_MARKERS)


def redact_record(record: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of a record with sensitive field values removed."""
    output = deepcopy(record)
    fields = output.get("fields")
    if isinstance(fields, dict):
        for field_name in fields:
            if _field_is_sensitive(str(field_name)):
                fields[field_name] = REDACTED_VALUE
    return output


def _compare_value(value: Any) -> str:
    if isinstance(value, str):
        return value.strip().casefold()
    if isinstance(value, list):
        return "、".join(_compare_value(item) for item in value)
    if isinstance(value, dict):
        for key in ("text", "name", "value", "option", "id"):
            if key in value:
                return _compare_value(value[key])
    return str(value).strip().casefold()


def filter_records(
    records: list[dict[str, Any]], field_name: str, expected: str
) -> list[dict[str, Any]]:
    """Filter records by a field's display value, case-insensitively."""
    expected_value = expected.strip().casefold()
    result: list[dict[str, Any]] = []
    for record in records:
        value = record.get("fields", {}).get(field_name)
        values = value if isinstance(value, list) else [value]
        if any(_compare_value(item) == expected_value for item in values):
            result.append(record)
    return result


class AndroidAccountOperations:
    """Resolve Android account tables from metadata and operate on records."""

    def __init__(
        self,
        metadata: dict[str, Any],
        client: FeishuClient | None = None,
    ) -> None:
        source = metadata.get("source", {})
        app_token = str(source.get("app_token", "")).strip()
        if not app_token:
            raise ValueError("元数据缺少 source.app_token")
        tables = metadata.get("tables")
        if not isinstance(tables, list):
            raise ValueError("元数据缺少 tables 数组")
        self.metadata = metadata
        self.app_token = app_token
        self.client = client
        self._tables = tables

    def _get_client(self) -> FeishuClient:
        if self.client is None:
            self.client = FeishuClient()
        return self.client

    @classmethod
    def from_metadata(
        cls,
        metadata_path: str | Path = DEFAULT_METADATA_PATH,
        client: FeishuClient | None = None,
    ) -> "AndroidAccountOperations":
        return cls(load_metadata(metadata_path), client=client)

    def list_tables(self) -> list[dict[str, Any]]:
        """Return table metadata without making a remote request."""
        return list(self._tables)

    def resolve_table(self, table_ref: str) -> dict[str, Any]:
        value = table_ref.strip()
        if not value:
            raise TableNotFoundError("表名或 table_id 不能为空")
        matches = [
            table
            for table in self._tables
            if str(table.get("table_id")) == value or str(table.get("name")) == value
        ]
        if not matches:
            raise TableNotFoundError(f"找不到子表：{table_ref}")
        if len(matches) > 1:
            raise TableNotFoundError(f"子表引用不唯一：{table_ref}")
        return matches[0]

    def iter_records(
        self,
        table_ref: str,
        *,
        page_size: int = 500,
        field_names: list[str] | None = None,
    ) -> Iterator[dict[str, Any]]:
        table = self.resolve_table(table_ref)
        yield from self._get_client().get_bitable_records(
            self.app_token,
            str(table["table_id"]),
            page_size=page_size,
            field_names=field_names,
        )

    def list_records(
        self,
        table_ref: str,
        *,
        limit: int | None = None,
        where: tuple[str, str] | None = None,
        field_names: list[str] | None = None,
    ) -> list[dict[str, Any]]:
        if limit is not None and limit < 1:
            raise ValueError("limit 必须大于 0")
        table = self.resolve_table(table_ref)
        if where:
            field_name, _ = where
            known_fields = {str(field["field_name"]) for field in table.get("fields", [])}
            if field_name not in known_fields:
                raise ValueError(f"{table['name']} 中不存在字段：{field_name}")
        records: list[dict[str, Any]] = []
        for record in self.iter_records(table_ref, field_names=field_names):
            records.append(record)
            if where:
                records = filter_records(records, *where)
            if limit is not None and len(records) >= limit:
                return records[:limit]
        return records[:limit] if limit is not None else records

    def get_record(self, table_ref: str, record_id: str) -> dict[str, Any] | None:
        if not record_id.strip():
            raise ValueError("record_id 不能为空")
        table = self.resolve_table(table_ref)
        records = self._get_client().batch_get_bitable_records(
            self.app_token, str(table["table_id"]), [record_id.strip()]
        )
        return records[0] if records else None

    def create_records(
        self, table_ref: str, records: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Create records in a resolved table; callers must provide confirmation."""
        table = self.resolve_table(table_ref)
        if not records:
            return []
        return self._get_client().create_bitable_records(
            self.app_token, str(table["table_id"]), records
        )

    def update_records(
        self, table_ref: str, records: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """Update records in a resolved table; callers must provide confirmation."""
        table = self.resolve_table(table_ref)
        if not records:
            return []
        return self._get_client().update_bitable_records(
            self.app_token, str(table["table_id"]), records
        )
