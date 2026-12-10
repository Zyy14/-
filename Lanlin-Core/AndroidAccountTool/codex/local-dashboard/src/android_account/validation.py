from __future__ import annotations

import json
import re
from collections import defaultdict
from datetime import datetime, timezone
from html import escape
from pathlib import Path
from typing import Any

from feishu import FeishuBot, FeishuBotChannel, FeishuClient, load_bot_channels

from .metadata import DEFAULT_OUTPUT_PATH, load_metadata, refresh_metadata


DEFAULT_RULES_PATH = Path("config/android_account_validation.json")
DEFAULT_REPORT_PATH = Path("local_data/android_account/validation_report.html")
VALID_SEVERITIES = {"error", "warning"}


def is_empty(value: Any) -> bool:
    if value is None:
        return True
    if isinstance(value, str):
        return not value.strip()
    if isinstance(value, (list, tuple, set)):
        return not value or all(is_empty(item) for item in value)
    if isinstance(value, dict):
        return not value or all(is_empty(item) for item in value.values())
    return False


def readable_primary_value(value: Any) -> str:
    if is_empty(value):
        return "未填写"
    if isinstance(value, str):
        return value.strip()
    if isinstance(value, list):
        parts = [readable_primary_value(item) for item in value if not is_empty(item)]
        return "、".join(part for part in parts if part != "未填写") or "未填写"
    if isinstance(value, dict):
        for key in ("text", "name", "link", "value"):
            if not is_empty(value.get(key)):
                return readable_primary_value(value[key])
        return "、".join(
            readable_primary_value(item)
            for item in value.values()
            if not is_empty(item)
        ) or "未填写"
    return str(value)


def normalize_value(value: Any, mode: str = "text") -> str:
    if isinstance(value, list):
        normalized_items = sorted(normalize_value(item, mode) for item in value)
        return json.dumps(normalized_items, ensure_ascii=False, separators=(",", ":"))
    if isinstance(value, dict):
        normalized_dict = {
            key: normalize_value(item, mode) for key, item in sorted(value.items())
        }
        return json.dumps(normalized_dict, ensure_ascii=False, separators=(",", ":"))
    if not isinstance(value, str):
        return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    normalized = value.strip().casefold()
    if mode == "email":
        return re.sub(r"\s+", "", normalized)
    if mode == "domain":
        normalized = re.sub(r"^https?://", "", normalized)
        return normalized.rstrip("/")
    if mode == "phone":
        return re.sub(r"[\s()\-]", "", normalized)
    if mode != "text":
        raise ValueError(f"不支持的 normalize 模式：{mode}")
    return normalized


def load_rules(path: str | Path = DEFAULT_RULES_PATH) -> dict[str, Any]:
    rules = json.loads(Path(path).read_text(encoding="utf-8"))
    if rules.get("schema_version") != 1:
        raise ValueError("校验规则 schema_version 必须为 1")
    return rules


def _validate_severity(value: Any, location: str) -> str | None:
    if value is None:
        return None
    if value not in VALID_SEVERITIES:
        raise ValueError(f"{location} 必须是 error 或 warning")
    return str(value)


def _option_aliases(
    metadata: dict[str, Any], table: dict[str, Any], field: dict[str, Any]
) -> dict[str, str]:
    target_table = table
    target_field = field
    property_data = field.get("property", {})
    target_table_id = property_data.get("filter_info", {}).get("target_table")
    target_field_id = property_data.get("target_field")
    if target_table_id and target_field_id:
        target_table = next(
            (
                item
                for item in metadata["tables"]
                if item["table_id"] == target_table_id
            ),
            table,
        )
        target_field = next(
            (
                item
                for item in target_table["fields"]
                if item["field_id"] == target_field_id
            ),
            field,
        )
    return {
        str(option["name"]): str(option["id"])
        for option in target_field.get("property", {}).get("options", [])
    }


def _resolve_condition_values(
    metadata: dict[str, Any],
    table: dict[str, Any],
    condition: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not condition:
        return None
    resolved = dict(condition)
    condition_field = next(
        (
            item
            for item in table["fields"]
            if item["field_name"] == resolved["field"]
        ),
        None,
    )
    if condition_field is None:
        return resolved
    aliases = _option_aliases(metadata, table, condition_field)
    for key in ("equals", "not_equals"):
        if key in resolved:
            original = resolved[key]
            alias = aliases.get(str(original))
            resolved[key] = [original, alias] if alias and alias != original else original
    for key in ("in", "not_in"):
        if key in resolved:
            values: list[Any] = []
            for value in resolved[key]:
                values.append(value)
                alias = aliases.get(str(value))
                if alias and alias != value:
                    values.append(alias)
            resolved[key] = values
    return resolved


def resolve_rules(metadata: dict[str, Any], config: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    resolved: dict[str, list[dict[str, Any]]] = defaultdict(list)
    primary_rule = config.get("primary_field", {})
    primary_required = _validate_severity(
        primary_rule.get("required"), "primary_field.required"
    )
    primary_unique = _validate_severity(
        primary_rule.get("unique"), "primary_field.unique"
    )
    required_exempt = set(config.get("primary_required_exempt_tables", []))
    unique_exempt = set(config.get("primary_unique_exempt_tables", []))

    tables_by_name = {table["name"]: table for table in metadata["tables"]}
    exclusions: dict[str, dict[str, Any]] = {}
    for index, exclusion in enumerate(config.get("exclude_records", [])):
        table = tables_by_name.get(exclusion.get("table"))
        if table is None:
            raise ValueError(
                f"exclude_records[{index}] 引用了不存在的子表：{exclusion.get('table')}"
            )
        exclusions[table["table_id"]] = _resolve_condition_values(
            metadata, table, exclusion.get("when")
        ) or {}
    unknown_exempt = (required_exempt | unique_exempt) - tables_by_name.keys()
    if unknown_exempt:
        raise ValueError(
            f"主字段豁免列表引用了不存在的子表：{', '.join(sorted(unknown_exempt))}"
        )
    for table in metadata["tables"]:
        primary = next(
            (field for field in table["fields"] if field.get("is_primary")), None
        )
        if primary:
            resolved[table["table_id"]].append(
                {
                    "field": primary,
                    "required": (
                        None if table["name"] in required_exempt else primary_required
                    ),
                    "unique": (
                        None if table["name"] in unique_exempt else primary_unique
                    ),
                    "normalize": "text",
                    "ignore_values": [],
                    "source": "primary_field",
                    "exclude_when": exclusions.get(table["table_id"]),
                }
            )

    for index, raw_rule in enumerate(config.get("fields", [])):
        location = f"fields[{index}]"
        table_name = raw_rule.get("table")
        field_name = raw_rule.get("field")
        table = tables_by_name.get(table_name)
        if table is None:
            raise ValueError(f"{location} 引用了不存在的子表：{table_name}")
        field = next(
            (item for item in table["fields"] if item["field_name"] == field_name),
            None,
        )
        if field is None:
            raise ValueError(
                f"{location} 引用了 {table_name} 中不存在的字段：{field_name}"
            )
        when = _resolve_condition_values(metadata, table, raw_rule.get("when"))
        if when is not None:
            if not isinstance(when, dict) or not when.get("field"):
                raise ValueError(f"{location}.when 必须包含 field")
            condition_field = next(
                (
                    item
                    for item in table["fields"]
                    if item["field_name"] == when["field"]
                ),
                None,
            )
            if condition_field is None:
                raise ValueError(
                    f"{location}.when 引用了不存在的字段：{when['field']}"
                )
            operators = {
                key for key in ("equals", "not_equals", "in", "not_in", "is_empty")
                if key in when
            }
            if len(operators) != 1:
                raise ValueError(f"{location}.when 必须且只能配置一个条件操作符")
            if operators & {"in", "not_in"} and not isinstance(
                when[next(iter(operators))], list
            ):
                raise ValueError(f"{location}.when 的 in/not_in 必须是数组")
            if "is_empty" in when and not isinstance(when["is_empty"], bool):
                raise ValueError(f"{location}.when.is_empty 必须是布尔值")
        required_any_of = raw_rule.get("required_any_of", [])
        if required_any_of:
            if not isinstance(required_any_of, list):
                raise ValueError(f"{location}.required_any_of 必须是数组")
            unknown_fields = set(required_any_of) - {
                item["field_name"] for item in table["fields"]
            }
            if unknown_fields:
                raise ValueError(
                    f"{location}.required_any_of 引用了不存在的字段："
                    f"{', '.join(sorted(unknown_fields))}"
                )
        incoming = {
            "field": field,
            "required": _validate_severity(raw_rule.get("required"), f"{location}.required"),
            "unique": _validate_severity(raw_rule.get("unique"), f"{location}.unique"),
            "normalize": raw_rule.get("normalize", "text"),
            "ignore_values": raw_rule.get("ignore_values", []),
            "required_any_of": required_any_of,
            "when": when,
            "source": location,
            "exclude_when": exclusions.get(table["table_id"]),
        }
        existing = next(
            (
                item
                for item in resolved[table["table_id"]]
                if item["field"]["field_id"] == field["field_id"]
            ),
            None,
        )
        if existing:
            existing.update(
                {key: value for key, value in incoming.items() if value is not None}
            )
        else:
            resolved[table["table_id"]].append(incoming)

    for index, raw_rule in enumerate(config.get("unique_together", [])):
        location = f"unique_together[{index}]"
        table_name = raw_rule.get("table")
        field_names = raw_rule.get("fields", [])
        table = tables_by_name.get(table_name)
        if table is None:
            raise ValueError(f"{location} 引用了不存在的子表：{table_name}")
        if not isinstance(field_names, list) or len(field_names) < 2:
            raise ValueError(f"{location}.fields 至少需要两个字段")
        fields_by_name = {field["field_name"]: field for field in table["fields"]}
        unknown_fields = set(field_names) - fields_by_name.keys()
        if unknown_fields:
            raise ValueError(
                f"{location} 引用了不存在的字段：{', '.join(sorted(unknown_fields))}"
            )
        resolved[table["table_id"]].append(
            {
                "field": {
                    "field_id": "+".join(fields_by_name[name]["field_id"] for name in field_names),
                    "field_name": " + ".join(field_names),
                },
                "unique": _validate_severity(raw_rule.get("severity"), f"{location}.severity"),
                "unique_fields": field_names,
                "normalize": raw_rule.get("normalize", "text"),
                "ignore_values": [],
                "required": None,
                "required_any_of": [],
                "when": None,
                "source": location,
                "exclude_when": exclusions.get(table["table_id"]),
            }
        )
    return resolved


def _matches_condition(record: dict[str, Any], condition: dict[str, Any] | None) -> bool:
    if not condition:
        return True
    value = record.get("fields", {}).get(condition["field"])
    values = value if isinstance(value, list) else [value]
    if "equals" in condition:
        expected = (
            condition["equals"]
            if isinstance(condition["equals"], list)
            else [condition["equals"]]
        )
        return any(item in expected for item in values)
    if "not_equals" in condition:
        if is_empty(value):
            return False
        excluded = (
            condition["not_equals"]
            if isinstance(condition["not_equals"], list)
            else [condition["not_equals"]]
        )
        return all(item not in excluded for item in values)
    if "in" in condition:
        return any(item in condition["in"] for item in values)
    if "not_in" in condition:
        if is_empty(value):
            return False
        return all(item not in condition["not_in"] for item in values)
    return is_empty(value) is condition["is_empty"]


def _field_profile(records: list[dict[str, Any]], field_name: str) -> dict[str, int]:
    values = [record.get("fields", {}).get(field_name) for record in records]
    groups: dict[str, int] = defaultdict(int)
    for value in values:
        if not is_empty(value):
            groups[normalize_value(value)] += 1
    return {
        "filled_count": sum(not is_empty(value) for value in values),
        "empty_count": sum(is_empty(value) for value in values),
        "duplicate_group_count": sum(count > 1 for count in groups.values()),
        "duplicate_record_count": sum(count for count in groups.values() if count > 1),
    }


def validate_table(
    table: dict[str, Any],
    records: list[dict[str, Any]],
    rules: list[dict[str, Any]],
) -> dict[str, Any]:
    issues: list[dict[str, Any]] = []
    affected_records: set[int] = set()
    checks: list[dict[str, Any]] = []
    primary = next(
        (field for field in table["fields"] if field.get("is_primary")), None
    )
    primary_name = primary["field_name"] if primary else ""

    def record_reference(record: dict[str, Any]) -> dict[str, str]:
        return {
            "primary_key": readable_primary_value(
                record.get("fields", {}).get(primary_name)
            )
        }

    for rule in rules:
        field = rule["field"]
        field_name = field["field_name"]
        if rule.get("required"):
            checks.append(
                {
                    "check": "required",
                    "field_name": " / ".join(
                        rule.get("required_any_of") or [field_name]
                    ),
                    "severity": rule["required"],
                    "when": rule.get("when"),
                }
            )
        if rule.get("unique"):
            checks.append(
                {
                    "check": "unique",
                    "field_name": field_name,
                    "severity": rule["unique"],
                    "when": rule.get("when"),
                }
            )
        applicable_records = [
            record
            for record in records
            if (
                not rule.get("exclude_when")
                or not _matches_condition(record, rule.get("exclude_when"))
            )
            and _matches_condition(record, rule.get("when"))
        ]
        if rule.get("required"):
            required_fields = rule.get("required_any_of") or [field_name]
            empty_records = [
                record_reference(record)
                for record in applicable_records
                if all(
                    is_empty(record.get("fields", {}).get(required_field))
                    for required_field in required_fields
                )
            ]
            if empty_records:
                affected_records.update(
                    id(record)
                    for record in applicable_records
                    if all(
                        is_empty(record.get("fields", {}).get(required_field))
                        for required_field in required_fields
                    )
                )
                issues.append(
                    {
                        "check": "required",
                        "severity": rule["required"],
                        "field_id": field["field_id"],
                        "field_name": " / ".join(required_fields),
                        "count": len(empty_records),
                        "records": empty_records,
                    }
                )

        if rule.get("unique"):
            grouped: dict[str, list[dict[str, Any]]] = defaultdict(list)
            normalize_mode = rule.get("normalize", "text")
            ignored = {
                normalize_value(value, normalize_mode)
                for value in rule.get("ignore_values", [])
            }
            for record in applicable_records:
                if rule.get("unique_fields"):
                    value = [
                        record.get("fields", {}).get(unique_field)
                        for unique_field in rule["unique_fields"]
                    ]
                    if all(is_empty(item) for item in value):
                        continue
                else:
                    value = record.get("fields", {}).get(field_name)
                if is_empty(value):
                    continue
                if rule.get("unique_fields"):
                    key = json.dumps(
                        [normalize_value(item, normalize_mode) for item in value],
                        ensure_ascii=False,
                        separators=(",", ":"),
                    )
                else:
                    key = normalize_value(value, normalize_mode)
                if key in ignored:
                    continue
                grouped[key].append(record)
            duplicate_groups = []
            for duplicates in grouped.values():
                if len(duplicates) < 2:
                    continue
                duplicate_groups.append(
                    {
                        "count": len(duplicates),
                        "records": [
                            record_reference(record)
                            for record in duplicates
                        ],
                    }
                )
            if duplicate_groups:
                affected_records.update(
                    id(record)
                    for duplicates in grouped.values()
                    if len(duplicates) > 1
                    for record in duplicates
                )
                issues.append(
                    {
                        "check": "unique",
                        "severity": rule["unique"],
                        "field_id": field["field_id"],
                        "field_name": field_name,
                        "count": sum(group["count"] for group in duplicate_groups),
                        "group_count": len(duplicate_groups),
                        "groups": duplicate_groups,
                    }
                )

    profiles = []
    for field in table["fields"]:
        profiles.append(
            {
                "field_id": field["field_id"],
                "field_name": field["field_name"],
                "field_type": field["type"],
                **_field_profile(records, field["field_name"]),
            }
        )
    return {
        "table_id": table["table_id"],
        "table_name": table["name"],
        "record_count": len(records),
        "affected_record_count": len(affected_records),
        "checks": checks,
        "issues": issues,
        "field_profiles": profiles,
    }


def build_validation_report(
    metadata: dict[str, Any],
    config: dict[str, Any],
    records_by_table: dict[str, list[dict[str, Any]]],
) -> dict[str, Any]:
    rules = resolve_rules(metadata, config)
    tables = [
        validate_table(
            table,
            records_by_table.get(table["table_id"], []),
            rules.get(table["table_id"], []),
        )
        for table in metadata["tables"]
    ]
    issues = [issue for table in tables for issue in table["issues"]]
    return {
        "report_version": 1,
        "validated_at": datetime.now(timezone.utc).isoformat(),
        "source": metadata["source"],
        "rules_schema_version": config["schema_version"],
        "summary": {
            "table_count": len(tables),
            "record_count": sum(table["record_count"] for table in tables),
            "error_check_count": sum(
                issue["severity"] == "error" for issue in issues
            ),
            "warning_check_count": sum(
                issue["severity"] == "warning" for issue in issues
            ),
            "issue_occurrence_count": sum(issue["count"] for issue in issues),
            "affected_record_count": sum(
                table["affected_record_count"] for table in tables
            ),
        },
        "tables": tables,
    }


def render_validation_html(report: dict[str, Any]) -> str:
    summary = report["summary"]
    problem_tables = [table for table in report["tables"] if table["issues"]]
    generated_at = escape(str(report["validated_at"]))
    source_title = escape(str(report.get("source", {}).get("title", "Android 账号生产表")))

    issue_sections: list[str] = []
    for table in problem_tables:
        issue_rows: list[str] = []
        for issue in table["issues"]:
            severity_label = "错误" if issue["severity"] == "error" else "警告"
            check_label = "必填为空" if issue["check"] == "required" else "存在重复"
            if issue["check"] == "required":
                primary_keys = "、".join(
                    escape(record["primary_key"])
                    for record in issue.get("records", [])
                )
                detail = f'<div class="primary-keys">{primary_keys}</div>'
                amount = f"{issue['count']} 条"
            else:
                group_rows = []
                for index, group in enumerate(issue.get("groups", []), start=1):
                    primary_keys = "、".join(
                        escape(record["primary_key"])
                        for record in group["records"]
                    )
                    group_rows.append(
                        f'<li>第 {index} 组（{group["count"]} 条）：{primary_keys}</li>'
                    )
                detail = (
                    '<details><summary>查看重复组的主键</summary>'
                    f'<ol class="primary-groups">{"".join(group_rows)}</ol></details>'
                )
                amount = f"{issue.get('group_count', 0)} 组 / {issue['count']} 条"
            issue_rows.append(
                "<tr>"
                f'<td><span class="badge {issue["severity"]}">{severity_label}</span></td>'
                f'<td>{escape(str(issue["field_name"]))}</td>'
                f"<td>{check_label}</td><td>{amount}</td><td>{detail}</td>"
                "</tr>"
            )
        issue_sections.append(
            '<section class="table-section">'
            f'<div class="section-heading"><h2>{escape(str(table["table_name"]))}</h2>'
            f'<span>{table["record_count"]} 条记录</span></div>'
            '<div class="table-wrap"><table><thead><tr>'
            '<th>级别</th><th>字段</th><th>检查</th><th>数量</th><th>主键定位</th>'
            f'</tr></thead><tbody>{"".join(issue_rows)}</tbody></table></div></section>'
        )

    profile_sections: list[str] = []
    for table in report["tables"]:
        profile_rows = []
        for field in table["field_profiles"]:
            record_count = table["record_count"]
            filled_rate = (
                field["filled_count"] / record_count * 100 if record_count else 0.0
            )
            profile_rows.append(
                "<tr>"
                f'<td>{escape(str(field["field_name"]))}</td>'
                f'<td>{field["filled_count"]}</td><td>{field["empty_count"]}</td>'
                f'<td>{filled_rate:.1f}%</td>'
                f'<td>{field["duplicate_group_count"]}</td>'
                "</tr>"
            )
        profile_sections.append(
            '<details class="profile-table"><summary>'
            f'{escape(str(table["table_name"]))} · {table["record_count"]} 条记录'
            '</summary><div class="table-wrap"><table><thead><tr>'
            '<th>字段</th><th>已填写</th><th>空值</th><th>完整度</th><th>重复组</th>'
            f'</tr></thead><tbody>{"".join(profile_rows)}</tbody></table></div></details>'
        )

    coverage_rows: list[str] = []
    for table in report["tables"]:
        required_fields = [
            check["field_name"]
            for check in table["checks"]
            if check["check"] == "required"
        ]
        unique_fields = [
            check["field_name"]
            for check in table["checks"]
            if check["check"] == "unique"
        ]
        coverage_rows.append(
            "<tr>"
            f'<td>{escape(str(table["table_name"]))}</td>'
            f'<td>{escape("、".join(required_fields) or "-")}</td>'
            f'<td>{escape("、".join(unique_fields) or "-")}</td>'
            "</tr>"
        )

    issue_content = (
        "".join(issue_sections)
        if issue_sections
        else '<div class="empty-state">未发现校验问题。</div>'
    )
    return f"""<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>Android 账号生产表校验报告</title>
  <style>
    :root {{ color-scheme: light; --text: #17202a; --muted: #667085; --line: #dfe3e8; --soft: #f6f8fa; --error: #b42318; --error-bg: #fee4e2; --warning: #8a4b08; --warning-bg: #fef0c7; --accent: #176b5b; }}
    * {{ box-sizing: border-box; }}
    body {{ margin: 0; background: #fff; color: var(--text); font: 14px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", sans-serif; letter-spacing: 0; }}
    main {{ width: min(1180px, calc(100% - 32px)); margin: 0 auto; padding: 40px 0 64px; }}
    header {{ border-bottom: 1px solid var(--line); padding-bottom: 24px; }}
    h1 {{ margin: 0 0 6px; font-size: 28px; letter-spacing: 0; }}
    h2 {{ margin: 0; font-size: 18px; letter-spacing: 0; }}
    h3 {{ margin: 36px 0 14px; font-size: 20px; letter-spacing: 0; }}
    .subtitle, .generated {{ color: var(--muted); }}
    .generated {{ margin-top: 8px; font-size: 12px; }}
    .metrics {{ display: grid; grid-template-columns: repeat(5, minmax(120px, 1fr)); gap: 1px; margin: 24px 0 8px; background: var(--line); border: 1px solid var(--line); }}
    .metric {{ background: #fff; padding: 16px; }}
    .metric strong {{ display: block; font-size: 24px; }}
    .metric span {{ color: var(--muted); }}
    .table-section {{ margin-top: 24px; }}
    .section-heading {{ display: flex; align-items: baseline; justify-content: space-between; gap: 16px; margin-bottom: 8px; }}
    .section-heading span {{ color: var(--muted); white-space: nowrap; }}
    .table-wrap {{ overflow-x: auto; border: 1px solid var(--line); }}
    table {{ width: 100%; border-collapse: collapse; min-width: 760px; }}
    th, td {{ padding: 10px 12px; border-bottom: 1px solid var(--line); text-align: left; vertical-align: top; }}
    th {{ background: var(--soft); color: #344054; font-weight: 600; }}
    tbody tr:last-child td {{ border-bottom: 0; }}
    .badge {{ display: inline-block; min-width: 42px; padding: 2px 7px; text-align: center; font-size: 12px; font-weight: 600; border-radius: 4px; }}
    .badge.error {{ color: var(--error); background: var(--error-bg); }}
    .badge.warning {{ color: var(--warning); background: var(--warning-bg); }}
    details summary {{ cursor: pointer; color: var(--accent); }}
    .primary-keys, .primary-groups {{ margin-top: 6px; color: var(--muted); font-size: 12px; overflow-wrap: anywhere; }}
    .primary-groups {{ padding-left: 22px; }}
    .profile-table {{ border-top: 1px solid var(--line); padding: 12px 0; }}
    .profile-table > summary {{ font-weight: 600; color: var(--text); }}
    .profile-table .table-wrap {{ margin-top: 10px; }}
    .empty-state {{ padding: 28px; background: var(--soft); border: 1px solid var(--line); }}
    @media (max-width: 760px) {{ main {{ width: min(100% - 20px, 1180px); padding-top: 24px; }} .metrics {{ grid-template-columns: repeat(2, 1fr); }} h1 {{ font-size: 23px; }} }}
  </style>
</head>
<body>
  <main>
    <header>
      <h1>Android 账号生产表校验报告</h1>
      <div class="subtitle">{source_title}</div>
      <div class="generated">生成时间：{generated_at}</div>
    </header>
    <section class="metrics" aria-label="校验摘要">
      <div class="metric"><strong>{summary['table_count']}</strong><span>子表</span></div>
      <div class="metric"><strong>{summary['record_count']}</strong><span>记录</span></div>
      <div class="metric"><strong>{summary['error_check_count']}</strong><span>错误类型</span></div>
      <div class="metric"><strong>{summary['warning_check_count']}</strong><span>警告类型</span></div>
      <div class="metric"><strong>{summary['affected_record_count']}</strong><span>受影响记录</span></div>
    </section>
    <h3>规则覆盖</h3>
    <div class="table-wrap"><table><thead><tr><th>子表</th><th>必填检查</th><th>重复检查</th></tr></thead><tbody>{''.join(coverage_rows)}</tbody></table></div>
    <h3>问题清单</h3>
    <p class="subtitle">定位信息使用每张子表的主字段值；主字段为空时显示“未填写”。</p>
    {issue_content}
    <h3>字段完整度</h3>
    {''.join(profile_sections)}
  </main>
</body>
</html>
"""


def validate_remote_data(
    client: FeishuClient | None = None,
    metadata_path: str | Path = DEFAULT_OUTPUT_PATH,
    rules_path: str | Path = DEFAULT_RULES_PATH,
    report_path: str | Path = DEFAULT_REPORT_PATH,
    refresh_schema: bool = True,
) -> dict[str, Any]:
    feishu = client or FeishuClient()
    if refresh_schema:
        metadata = refresh_metadata(feishu, output_path=metadata_path)
    else:
        metadata = load_metadata(metadata_path)
    config = load_rules(rules_path)
    app_token = metadata["source"]["app_token"]
    records_by_table = {
        table["table_id"]: list(
            feishu.get_bitable_records(app_token, table["table_id"])
        )
        for table in metadata["tables"]
    }
    report = build_validation_report(metadata, config, records_by_table)
    destination = Path(report_path)
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix(f"{destination.suffix}.tmp")
    temporary.write_text(
        render_validation_html(report), encoding="utf-8"
    )
    temporary.replace(destination)
    return report


def format_validation_notification(report: dict[str, Any], limit: int = 8) -> str:
    summary = report["summary"]
    issue_rows: list[tuple[int, int, str]] = []
    for table in report["tables"]:
        for issue in table["issues"]:
            priority = 0 if issue["severity"] == "error" else 1
            if issue["check"] == "required":
                detail = f"空值 {issue['count']} 条"
            else:
                detail = (
                    f"重复 {issue.get('group_count', 0)} 组 / {issue['count']} 条"
                )
            issue_rows.append(
                (
                    priority,
                    -issue["count"],
                    f"- **{table['table_name']} / {issue['field_name']}**：{detail}",
                )
            )
    issue_rows.sort()
    lines = [
        f"**校验范围**：{summary['table_count']} 张子表，{summary['record_count']} 条记录",
        (
            f"**校验结果**：{summary['error_check_count']} 类错误，"
            f"{summary['warning_check_count']} 类警告，"
            f"影响 {summary['affected_record_count']} 条记录"
        ),
    ]
    if issue_rows:
        lines.extend(["", "**优先处理**", *(row[2] for row in issue_rows[:limit])])
    else:
        lines.extend(["", "未发现校验问题。"])
    if len(issue_rows) > limit:
        lines.append(f"- 其余 {len(issue_rows) - limit} 类问题请查看本地报告")
    return "\n".join(lines)


def send_validation_notification(
    report: dict[str, Any],
    channel_name: str,
    *,
    channels: list[FeishuBotChannel] | None = None,
) -> dict[str, Any]:
    available = channels if channels is not None else load_bot_channels()
    channel = next(
        (
            item
            for item in available
            if item.name == channel_name and item.is_active
        ),
        None,
    )
    if channel is None:
        active_names = ", ".join(item.name for item in available if item.is_active)
        raise ValueError(
            f"找不到已启用的机器人渠道 {channel_name!r}；可用渠道：{active_names or '无'}"
        )
    summary = report["summary"]
    color = "red" if summary["error_check_count"] else "green"
    return FeishuBot.from_channel(channel).send_card(
        "Android 账号生产表校验",
        format_validation_notification(report),
        color=color,
    )
