from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from .config import (
    BASE_TOKEN,
    LARK_CLI_BIN,
    LARK_IDENTITY,
    SYNC_TIMEOUT_SECONDS,
    module_config,
)
from .db import (
    log_sync_finish,
    log_sync_start,
    now_iso,
    replace_module_records,
)


class SyncServiceError(RuntimeError):
    pass


_SYNC_LOCKS = {name: threading.Lock() for name in ("registration", "materials")}


def _find_cli() -> str:
    executable = shutil.which(LARK_CLI_BIN)
    if executable:
        return executable
    if Path(LARK_CLI_BIN).exists():
        return LARK_CLI_BIN
    raise SyncServiceError(
        "未找到 lark-cli。请先安装飞书 CLI 并完成 lark-cli auth login，然后重试。"
    )


def _run_cli(args: List[str]) -> subprocess.CompletedProcess:
    executable = _find_cli()
    command = [executable] + args + ["--as", LARK_IDENTITY]
    try:
        result = subprocess.run(
            command,
            capture_output=True,
            text=True,
            timeout=SYNC_TIMEOUT_SECONDS,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise SyncServiceError("同步超时，请稍后重试。") from exc
    if result.returncode != 0:
        detail = (result.stderr or result.stdout or "").strip()
        try:
            payload = json.loads(detail)
            detail = (
                payload.get("error", {}).get("message")
                or payload.get("message")
                or detail
            )
        except (json.JSONDecodeError, AttributeError):
            pass
        raise SyncServiceError(f"飞书数据读取失败：{detail[:500]}")
    stdout = (result.stdout or "").strip()
    if stdout.startswith("{"):
        try:
            payload = json.loads(stdout)
            if payload.get("ok") is False:
                message = payload.get("error") or payload.get("message") or "未知错误"
                raise SyncServiceError(f"飞书数据读取失败：{message}")
        except json.JSONDecodeError:
            pass
    return result


def _parse_json_output(result: subprocess.CompletedProcess) -> Dict[str, Any]:
    try:
        return json.loads(result.stdout or "{}")
    except json.JSONDecodeError as exc:
        raise SyncServiceError("飞书接口返回了无法解析的数据。") from exc


def _fetch_fields(
    base_token: str, table_id: str, view_id: str
) -> Tuple[List[Dict[str, Any]], str]:
    fields_result = _run_cli(
        [
            "base",
            "+field-list",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--format",
            "json",
        ]
    )
    fields_payload = _parse_json_output(fields_result)
    raw_fields = fields_payload.get("data", {}).get("fields", [])
    if not raw_fields:
        raise SyncServiceError("飞书表字段读取为空，已保留本地数据。")

    visible_result = _run_cli(
        [
            "base",
            "+view-get-visible-fields",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--view-id",
            view_id,
            "--format",
            "json",
        ]
    )
    visible_payload = _parse_json_output(visible_result)
    visible_fields = (
        visible_payload.get("data", {}).get("visible_fields", []) or []
    )

    by_name = {field.get("name"): field for field in raw_fields}
    order = list(visible_fields) + [
        field.get("name")
        for field in raw_fields
        if field.get("name") not in visible_fields
    ]
    fields: List[Dict[str, Any]] = []
    for name in order:
        field = by_name.get(name)
        if not field:
            continue
        options: List[str] = []
        for option in field.get("options", []) or []:
            option_name = option.get("name")
            if option_name and option_name not in options:
                options.append(option_name)
        item: Dict[str, Any] = {
            "id": field.get("id"),
            "name": field.get("name"),
            "type": field.get("type", "text"),
        }
        if options:
            item["options"] = options
        if field.get("description"):
            item["description"] = field["description"]
        fields.append(item)
    return fields, str(fields_payload.get("data", {}).get("rev", ""))


def _fetch_records(
    base_token: str, table_id: str, view_id: str, workdir: Path
) -> Tuple[List[Dict[str, Any]], str]:
    all_records: List[Dict[str, Any]] = []
    offset = 0
    page = 0
    last_manifest: Dict[str, Any] = {}
    while page < 10:
        page += 1
        output_path = workdir / f"records-{page}.ndjson"
        args = [
            "base",
            "+record-list",
            "--base-token",
            base_token,
            "--table-id",
            table_id,
            "--view-id",
            view_id,
            "--limit",
            "2000",
            "--offset",
            str(offset),
            "--format",
            "ndjson",
            "--output",
            str(output_path),
            "--overwrite",
        ]
        result = _run_cli(args)
        summary = _parse_json_output(result)
        manifest_path = summary.get("manifest_file")
        if manifest_path and Path(manifest_path).exists():
            last_manifest = json.loads(
                Path(manifest_path).read_text(encoding="utf-8")
            )
        else:
            last_manifest = summary
        if output_path.exists():
            for line in output_path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    all_records.append(json.loads(line))
        if not last_manifest.get("has_more"):
            break
        next_offset = last_manifest.get("next_offset")
        if next_offset is None:
            break
        offset = int(next_offset)
    if not all_records:
        raise SyncServiceError("飞书表中没有可同步的数据。")
    return all_records, str(last_manifest.get("rev", ""))


def sync_module(module: str) -> Dict[str, Any]:
    config = module_config(module)
    lock = _SYNC_LOCKS.setdefault(module, threading.Lock())
    if not lock.acquire(blocking=False):
        raise SyncServiceError("当前模块正在同步，请稍候。")

    log_id = log_sync_start(module)
    try:
        with tempfile.TemporaryDirectory(prefix=f"atlas-{module}-", dir="/tmp") as tmp:
            workdir = Path(tmp)
            fields, fields_rev = _fetch_fields(
                BASE_TOKEN, config["table_id"], config["view_id"]
            )
            records, records_rev = _fetch_records(
                BASE_TOKEN, config["table_id"], config["view_id"], workdir
            )
        source_rev = records_rev or fields_rev
        replace_module_records(module, records, fields, source_rev)
        log_sync_finish(log_id, "success", len(records), "同步完成")
        return {
            "module": module,
            "status": "success",
            "record_count": len(records),
            "synced_at": now_iso(),
            "source_rev": source_rev or None,
            "message": f"已同步 {len(records)} 条数据",
        }
    except Exception as exc:
        message = str(exc) or "同步失败"
        log_sync_finish(log_id, "error", None, message[:1000])
        if isinstance(exc, SyncServiceError):
            raise
        raise SyncServiceError(message) from exc
    finally:
        lock.release()
