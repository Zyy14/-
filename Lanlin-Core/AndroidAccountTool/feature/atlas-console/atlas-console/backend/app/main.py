from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .config import (
    MODULES,
    PROJECT_DIR,
    module_config,
    normalize_portal_url,
    portal_config,
)
from .db import (
    get_app_setting,
    get_meta,
    get_record,
    get_records,
    get_saved_filter,
    init_db,
    latest_sync,
    recent_syncs,
    save_app_setting,
    save_filter,
)
from .metadata import build_field_options, build_metadata
from .query import QueryValidationError, query_records
from .schemas import FilterPreset, PortalSettingsUpdate, QueryRequest
from .sync import SyncServiceError, sync_module
from .values import is_eligible_material


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


app = FastAPI(
    title="Atlas Operations API",
    version="1.0.0",
    description="飞书多维表格驱动的开发者运营数据台",
    lifespan=lifespan,
)

app.add_middleware(GZipMiddleware, minimum_size=1000)
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://127.0.0.1:5173",
        "http://localhost:5173",
        "http://127.0.0.1:8000",
        "http://localhost:8000",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


def _validate_module(module: str) -> None:
    if module not in MODULES:
        raise HTTPException(status_code=404, detail=f"未知模块：{module}")


def _meta_and_records(module: str):
    stored_meta = get_meta(module)
    if not stored_meta:
        raise HTTPException(status_code=503, detail="本地数据尚未初始化。")
    records = get_records(module)
    meta = build_metadata(module, stored_meta, records)
    return stored_meta, records, meta


@app.get("/api/health")
def health() -> Dict[str, str]:
    return {"status": "ok", "service": "atlas-api"}


def _portal_settings_payload(portal_id: str) -> Dict[str, Any]:
    config = portal_config(portal_id)
    stored = get_app_setting(config["setting_key"])
    if not stored:
        return {
            "module": portal_id,
            "base_url": config["default_url"],
            "saved_at": None,
            "is_default": True,
        }
    return {
        "module": portal_id,
        "base_url": stored["value"],
        "saved_at": stored["updated_at"],
        "is_default": False,
    }


def _save_portal_settings(portal_id: str, raw_url: str) -> Dict[str, Any]:
    config = portal_config(portal_id)
    base_url = normalize_portal_url(raw_url)
    stored = save_app_setting(config["setting_key"], base_url)
    return {
        "module": portal_id,
        "base_url": stored["value"],
        "saved_at": stored["updated_at"],
        "is_default": False,
    }


@app.get("/api/portals/{portal_id}/settings")
def get_portal_settings(portal_id: str) -> Dict[str, Any]:
    try:
        return _portal_settings_payload(portal_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@app.put("/api/portals/{portal_id}/settings")
def update_portal_settings(
    portal_id: str,
    request: PortalSettingsUpdate,
) -> Dict[str, Any]:
    try:
        portal_config(portal_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    try:
        return _save_portal_settings(portal_id, request.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


# Backward-compatible alias for the original website portal endpoint.
@app.get("/api/portal/settings")
def legacy_portal_settings() -> Dict[str, Any]:
    return _portal_settings_payload("website")


@app.put("/api/portal/settings")
def legacy_update_portal_settings(request: PortalSettingsUpdate) -> Dict[str, Any]:
    try:
        return _save_portal_settings("website", request.base_url)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/overview")
@app.get("/api/overview")
def overview() -> Dict[str, Any]:
    modules: List[Dict[str, Any]] = []
    for key, config in MODULES.items():
        stored_meta = get_meta(key) or {}
        last = latest_sync(key) or {}
        record_count = stored_meta.get("record_count", 0)
        visible_record_count = record_count
        if key == "materials":
            visible_record_count = sum(
                1 for record in get_records(key) if is_eligible_material(record)
            )
        modules.append(
            {
                "module": key,
                "title": config["title"],
                "record_count": record_count,
                "visible_record_count": visible_record_count,
                "last_synced_at": stored_meta.get("synced_at"),
                "last_sync_status": last.get("status"),
            }
        )
    return {
        "modules": modules,
        "recent_syncs": recent_syncs(limit=6),
    }


@app.get("/api/modules/{module}/meta")
def module_meta(module: str) -> Dict[str, Any]:
    _validate_module(module)
    _, _, meta = _meta_and_records(module)
    return meta


@app.get("/api/modules/{module}/filters")
def module_saved_filter(module: str) -> Dict[str, Any]:
    _validate_module(module)
    config = module_config(module)
    stored = get_saved_filter(module)
    default_fields = [
        {"field": item["field"], "values": []}
        for item in config["fixed_filters"]
    ]
    if stored:
        config_values = stored.get("config") or {}
        raw_fields = config_values.get("fields") or []
        valid_names = {field["name"] for field in (get_meta(module) or {}).get("fields", [])}
        fields = []
        seen = set()
        for item in raw_fields:
            name = item.get("field")
            if not name or name in seen or (valid_names and name not in valid_names):
                continue
            fields.append(
                {
                    "field": name,
                    "values": [str(value) for value in item.get("values", [])],
                }
            )
            seen.add(name)
        if fields:
            return {
                "module": module,
                "saved": True,
                "updated_at": stored.get("updated_at"),
                "config": {"fields": fields},
            }
    return {
        "module": module,
        "saved": False,
        "updated_at": None,
        "config": {"fields": default_fields},
    }


@app.post("/api/modules/{module}/filters")
def module_save_filter(module: str, request: FilterPreset) -> Dict[str, Any]:
    _validate_module(module)
    stored_meta = get_meta(module)
    if not stored_meta:
        raise HTTPException(status_code=503, detail="本地数据尚未初始化。")
    valid_names = {field["name"] for field in stored_meta.get("fields", [])}
    fixed_names = [item["field"] for item in module_config(module)["fixed_filters"]]
    requested = {item.field: item.values for item in request.fields}
    ordered_names = fixed_names + [
        name for name in requested
        if name not in fixed_names and name in valid_names
    ]
    fields = []
    for name in ordered_names:
        if name not in valid_names:
            continue
        fields.append(
            {
                "field": name,
                "values": [str(value) for value in requested.get(name, [])],
            }
        )
    config = {"fields": fields}
    saved = save_filter(module, config)
    return {
        "module": module,
        "saved": True,
        "updated_at": saved["updated_at"],
        "config": config,
    }


@app.get("/api/modules/{module}/field-options")
def module_field_options(
    module: str,
    field: str,
    q: str = "",
    limit: int = 1000,
) -> Dict[str, Any]:
    _validate_module(module)
    stored_meta = get_meta(module)
    if not stored_meta:
        raise HTTPException(status_code=503, detail="本地数据尚未初始化。")
    records = get_records(module)
    try:
        return build_field_options(module, stored_meta, records, field, q=q, limit=limit)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=f"字段不存在：{field}") from exc


@app.post("/api/modules/{module}/query")
def module_query(module: str, request: QueryRequest) -> Dict[str, Any]:
    _validate_module(module)
    if request.logic not in {"and", "or"}:
        raise HTTPException(status_code=422, detail="筛选逻辑参数无效。")
    stored_meta, records, meta = _meta_and_records(module)
    try:
        return query_records(
            module,
            records,
            request,
            {**stored_meta, "fields": meta["fields"]},
        )
    except QueryValidationError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc


@app.get("/api/modules/{module}/records/{record_id}")
def module_record(module: str, record_id: str) -> Dict[str, Any]:
    _validate_module(module)
    record = get_record(module, record_id)
    if not record:
        raise HTTPException(status_code=404, detail="记录不存在。")
    return {"record_id": record_id, "values": record}


@app.post("/api/modules/{module}/sync")
def module_sync(module: str) -> Dict[str, Any]:
    _validate_module(module)
    try:
        return sync_module(module)
    except SyncServiceError as exc:
        raise HTTPException(status_code=502, detail=str(exc)) from exc


@app.get("/api/sync-logs")
def sync_logs() -> Dict[str, Any]:
    return {"items": recent_syncs(limit=12)}


# Serve the built React app when available, so the project can run as one service.
FRONTEND_DIST = PROJECT_DIR / "frontend" / "dist"
if FRONTEND_DIST.exists():
    assets_dir = FRONTEND_DIST / "assets"
    if assets_dir.exists():
        app.mount("/assets", StaticFiles(directory=str(assets_dir)), name="assets")

    @app.get("/{full_path:path}", include_in_schema=False)
    def serve_frontend(full_path: str):
        if full_path.startswith("api/"):
            raise HTTPException(status_code=404, detail="Not found")
        candidate = FRONTEND_DIST / full_path
        if full_path and candidate.is_file():
            return FileResponse(candidate)
        return FileResponse(FRONTEND_DIST / "index.html")
