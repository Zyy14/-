from __future__ import annotations

from collections import defaultdict
from typing import Any


def normalize_text(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, list):
        return "、".join(
            part for part in (normalize_text(item) for item in value) if part
        )
    if isinstance(value, dict):
        for key in ("text", "name", "value", "link"):
            if key in value:
                return normalize_text(value[key])
        return "、".join(
            part for part in (normalize_text(item) for item in value.values()) if part
        )
    return str(value).strip()


def linked_ids(value: Any) -> tuple[str, ...]:
    values = value if isinstance(value, list) else [value]
    ids: list[str] = []
    for item in values:
        if not isinstance(item, dict):
            continue
        single = item.get("record_id") or item.get("id")
        if single:
            ids.append(str(single))
            continue
        # Some Feishu link-field renditions (lookup/text display of a link
        # field) carry the linked record ids as a list under "record_ids"
        # instead of a single "record_id".
        multi = item.get("record_ids")
        if isinstance(multi, list):
            ids.extend(str(rid) for rid in multi if rid)
    return tuple(ids)


class SnapshotIndex:
    def __init__(self, payload: dict[str, Any]) -> None:
        self.payload = payload
        self.tables = {
            str(table.get("name") or table.get("table_name") or ""): table
            for table in payload.get("tables", [])
        }
        self.tables_by_id = {
            str(table.get("table_id", "")): table
            for table in payload.get("tables", [])
            if table.get("table_id")
        }
        self.records_by_id: dict[str, dict[str, dict[str, Any]]] = {}
        for name, table in self.tables.items():
            self.records_by_id[name] = {
                str(record.get("record_id", "")): record
                for record in table.get("records", [])
                if record.get("record_id")
            }
        self._options = self._build_option_maps()

    def records(self, table: str) -> list[dict[str, Any]]:
        return list(self.tables.get(table, {}).get("records", []))

    def record(self, table: str, record_id: str) -> dict[str, Any] | None:
        return self.records_by_id.get(table, {}).get(str(record_id))

    def field(
        self, table: str, record: dict[str, Any], name: str
    ) -> Any:
        del table
        return record.get("fields", record).get(name)

    def display(self, table: str, field: str, value: Any) -> str:
        raw = normalize_text(value)
        mapping = self._options.get((table, field), {})
        return "、".join(
            mapping.get(part, part) for part in raw.split("、") if part
        )

    @staticmethod
    def linked_ids(value: Any) -> tuple[str, ...]:
        return linked_ids(value)

    def _build_option_maps(self) -> dict[tuple[str, str], dict[str, str]]:
        result: dict[tuple[str, str], dict[str, str]] = defaultdict(dict)
        for table_name, table in self.tables.items():
            for field in table.get("fields", []):
                option_field = field
                prop = field.get("property") or {}
                target_table = self.tables_by_id.get(
                    str((prop.get("filter_info") or {}).get("target_table", ""))
                )
                target_field_id = prop.get("target_field")
                if target_table is not None and target_field_id:
                    option_field = next(
                        (
                            candidate
                            for candidate in target_table.get("fields", [])
                            if candidate.get("field_id") == target_field_id
                        ),
                        field,
                    )
                result[(table_name, str(field.get("field_name", "")))] = {
                    str(option.get("id")): str(option.get("name"))
                    for option in (option_field.get("property") or {}).get(
                        "options", []
                    )
                    if option.get("id") is not None
                }
        return dict(result)
