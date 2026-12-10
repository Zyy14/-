from __future__ import annotations

import csv
import io
import json
import sqlite3
import time
from pathlib import Path
from math import ceil
from urllib.parse import urlencode
from typing import Any, Mapping, Optional
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse, Response

from ..migration_preview import build_migration_preview
from ..repositories import AuditRepository
from ..forward_alerts import ForwardAlertNotifier
from ..db import utc_now
from ..forward_monitor_repository import (
    ForwardMonitorRepository,
    ForwardMonitorEventRepository,
)
from ..forward_repository import AccountProgressRepository, ForwardAlertRepository, ForwardCheckRepository, ForwardScheduleRepository, ForwardMessageRepository, MatchPhraseRepository, ScenarioRepository, SenderMailboxRepository, ForwardRuntimeSettingsRepository
from ..scenario_engine import ScenarioEngine
from ..forwarding import (
    PLACEMENT_MODULE_FILTERS,
    assign_placement_modules,
    generate_check_token,
    high_retention_account_ids,
    pick_least_loaded_sender,
    summarize_results,
)
from ..forward_service import create_mail_sender
from ..microsoft_oauth import OAuthConfig, TokenStore, authorization_url, exchange_code
from ..sources import source_catalog
from ..status import summarize, migration_preview
from ..index import SnapshotIndex, normalize_text
from .auth import current_user, require_admin, require_user
from .dashboard import _current


router = APIRouter()


def _guard(request: Request):
    if current_user(request) is None:
        return RedirectResponse("/login", status_code=303)
    return None


def _payload(request: Request):
    snapshot = request.app.state.snapshots.current()
    return snapshot, snapshot.payload if snapshot else {}


def _developer_targets(request: Request, data: dict) -> list[dict]:
    """Build the developer-target list shown in the task/schedule dialogs.

    Historically this looped over every account and issued two separate
    SQLite queries per account (sender bindings + last check result) plus
    a full linear scan of the Gmail pool table to resolve the country.
    That N+1 pattern was the main reason ``/forwarding/tasks`` felt slow
    once the account list grew. It now resolves bindings and last-check
    results with two batched queries total, and looks up the Gmail
    country from a pre-built dict instead of scanning the pool per
    account.
    """
    snapshot, _ = _payload(request)
    index = SnapshotIndex(snapshot.payload if snapshot else {})
    sender_repo = SenderMailboxRepository(request.app.state.database)
    enabled = sender_repo.list(sendable_only=True)
    all_target_counts = sender_repo.count_active_targets()
    capacities = {sender.id: all_target_counts.get(sender.id, 0) for sender in enabled}
    max_targets_by_sender = {sender.id: sender.max_targets for sender in enabled}
    check_repo = ForwardCheckRepository(request.app.state.database)
    settings = ForwardRuntimeSettingsRepository(request.app.state.database).get_all()
    table_name = settings.get("feishu_source_table") or "谷歌开发者账号池子"
    email_field = settings.get("feishu_email_field") or "开发者邮箱"

    accounts = data.get("accounts", [])
    email_by_record: dict[str, str] = {}
    for account in accounts:
        record_id = str(account.get("record_id", ""))
        source = index.record(table_name, record_id)
        email = normalize_text(index.field(table_name, source, email_field)) if source else ""
        if email:
            email_by_record[record_id] = email

    # Build email(casefold) -> country once instead of scanning the Gmail
    # pool table for every account (was O(accounts * gmail_records)).
    country_by_email: dict[str, str] = {}
    for gmail in index.records("Gmail池子"):
        gmail_email = normalize_text(index.field("Gmail池子", gmail, "邮箱")).casefold()
        if gmail_email and gmail_email not in country_by_email:
            country_by_email[gmail_email] = normalize_text(index.field("Gmail池子", gmail, "国家"))

    all_emails = list(email_by_record.values())
    bindings_by_email = sender_repo.find_for_targets(all_emails)
    latest_item_by_email = check_repo.latest_by_targets(all_emails)

    result = []
    for account in accounts:
        record_id = str(account.get("record_id", ""))
        email = email_by_record.get(record_id, "")
        if not email: continue
        email_key = email.casefold()
        bindings = bindings_by_email.get(email_key, [])
        country = country_by_email.get(email_key, "")
        language = "zh" if not country or country.casefold() in {"中国", "中国大陆", "香港", "澳门", "台湾", "cn", "hk", "mo", "tw"} else "en"
        last_result = _status_from_item(latest_item_by_email.get(email_key))
        result.append({"account_id": account.get("record_id"), "google_account": account.get("account", ""), "target_email": email, "package": account.get("package", ""), "owner": account.get("owner", ""), "lifecycle": account.get("lifecycle", ""), "country": country, "language": language, "last_result": last_result, "senders": [x.sender_id for x in bindings], "available": bool(bindings) or any(count < max_targets_by_sender[sid] for sid, count in capacities.items())})
    schedules = ForwardScheduleRepository(request.app.state.database).list()
    assign_placement_modules(result, high_retention_account_ids(schedules))
    return result


_DEVELOPER_TARGETS_TTL = 300  # seconds


def _cached_developer_targets(request: Request, data: dict) -> tuple[list[dict], str]:
    """Return ``(targets, display_time)`` using a server-side cache.

    The cache is keyed by *snapshot_id* so a new sync automatically
    invalidates it.  It also expires after ``_DEVELOPER_TARGETS_TTL``
    seconds.  Callers can force a refresh via
    ``_invalidate_developer_targets_cache``.
    """
    snapshot_id = request.app.state.snapshots.current_id()
    now = time.monotonic()
    with request.app.state.developer_targets_cache_lock:
        cache_id = request.app.state.developer_targets_cache_id
        cache_time = request.app.state.developer_targets_cache_time
        if cache_id == snapshot_id and (now - cache_time) < _DEVELOPER_TARGETS_TTL:
            return (
                request.app.state.developer_targets_cache_value,
                request.app.state.developer_targets_cache_display_time,
            )
    value = _developer_targets(request, data)
    display_time = datetime.now(ZoneInfo("Asia/Shanghai")).strftime("%H:%M:%S")
    with request.app.state.developer_targets_cache_lock:
        request.app.state.developer_targets_cache_id = snapshot_id
        request.app.state.developer_targets_cache_value = value
        request.app.state.developer_targets_cache_time = now
        request.app.state.developer_targets_cache_display_time = display_time
    return value, display_time


def _invalidate_developer_targets_cache(request: Request) -> None:
    """Force the next ``_cached_developer_targets`` call to recompute."""
    with request.app.state.developer_targets_cache_lock:
        request.app.state.developer_targets_cache_id = object()
        request.app.state.developer_targets_cache_value = None
        request.app.state.developer_targets_cache_time = 0.0
        request.app.state.developer_targets_cache_display_time = ""


def _status_from_item(item: dict[str, Any] | None) -> str:
    """Translate a forward-check item into its display status, or 'unchecked'."""
    if not item:
        return "unchecked"
    status = str(item.get("forward_status") or "")
    return status if status in {"success", "delayed", "timeout", "waiting"} else ("failed" if item.get("send_status") == "failed" else "unchecked")


_SCENARIO_OPTIONS_TTL = 300  # seconds


def _build_scenario_options(request: Request) -> list[dict[str, object]]:
    repo = ScenarioRepository(request.app.state.database)
    return [
        {
            "value": scenario.slug,
            "name": scenario.name,
            "category": scenario.category,
            "stages": [{"value": stage.stage, "name": stage.stage_name} for stage in scenario.stages],
        }
        for scenario in repo.list(enabled_only=True)
    ]


def _invalidate_scenario_options_cache(request: Request) -> None:
    """Force the next ``_scenario_options`` call to recompute."""
    with request.app.state.scenario_options_cache_lock:
        request.app.state.scenario_options_cache_value = None
        request.app.state.scenario_options_cache_time = 0.0


def _migration_preview(request: Request):
    snapshot, projection = _current(request)
    snapshot_id = snapshot.id if snapshot is not None else None
    with request.app.state.projection_cache_lock:
        if request.app.state.migration_preview_cache_id == snapshot_id:
            return snapshot, request.app.state.migration_preview_cache_value
        payload = snapshot.payload if snapshot else {}
        preview = build_migration_preview(payload, projection=projection)
        request.app.state.migration_preview_cache_id = snapshot_id
        request.app.state.migration_preview_cache_value = preview
        return snapshot, preview


def _csv_response(rows: list[dict[str, object]], filename: str) -> Response:
    output = io.StringIO(newline="")
    fields = tuple(rows[0]) if rows else (
        "actor",
        "action",
        "target",
        "details",
        "result",
        "created_at",
    )
    writer = csv.DictWriter(output, fieldnames=fields)
    writer.writeheader()
    for row in rows:
        clean = {}
        for key, value in row.items():
            text = str(value if value is not None else "")
            clean[key] = "'" + text if text.lstrip().startswith(("=", "+", "-", "@")) else text
        writer.writerow(clean)
    content = "\ufeff" + output.getvalue()
    return Response(
        content,
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.get("/quality", response_class=HTMLResponse)
def quality(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, preview = _migration_preview(request)
    payload = snapshot.payload if snapshot else {}
    return request.app.state.templates.TemplateResponse(
        request,
        "quality.html",
        {
            "snapshot": snapshot,
            "preview": preview,
            "summary": summarize(payload),
        },
    )


@router.get("/quality/preview", response_class=HTMLResponse)
def preview_page(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    snapshot, preview = _migration_preview(request)
    return request.app.state.templates.TemplateResponse(
        request,
        "migration_preview.html",
        {
            "snapshot": snapshot,
            "preview": preview,
            "can_export": request.state.user.role.value == "admin",
        },
    )


@router.get("/quality/preview.csv")
def preview_csv(request: Request):
    actor = require_admin(request)
    snapshot, preview = _migration_preview(request)
    rows = [
        {
            "table": item.table,
            "record_id": item.record_id,
            "locator": item.locator,
            "category": item.category,
            "current_value": item.current_value,
            "target_value": item.target_value,
            "recommended_action": item.recommended_action,
            "confirmed_action": "",
            "reason": item.reason,
        }
        for item in preview.items
    ]
    AuditRepository(request.app.state.database).record(
        actor_id=actor.id,
        action="migration.preview.exported",
        target=str(snapshot.id if snapshot else "none"),
        details={"item_count": len(rows)},
        result="succeeded",
    )
    return _csv_response(rows, "migration-confirmation.csv")


@router.get("/sources", response_class=HTMLResponse)
def sources(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    return request.app.state.templates.TemplateResponse(
        request,
        "sources.html",
        {
            "snapshot": request.app.state.snapshots.current(),
            "sources": source_catalog(),
        },
    )


@router.get("/system", response_class=HTMLResponse)
def system(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    return request.app.state.templates.TemplateResponse(
        request,
        "system.html",
        {"is_admin": request.state.user.role.value == "admin"},
    )


@router.get("/tasks", response_class=HTMLResponse)
def tasks(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    return request.app.state.templates.TemplateResponse(request, "tasks.html", {})


@router.get("/forwarding")
def forwarding(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    return request.app.state.templates.TemplateResponse(request, "forwarding.html", {})

@router.get("/forwarding/tasks", response_class=HTMLResponse)
def forwarding_tasks(request: Request, package: str = "", owner: str = "", lifecycle: str = "", result: str = ""):
    guarded = _guard(request)
    if guarded:
        return guarded
    stages = ("申请开发者中", "已注册开发者", "白包审核中", "白包通过", "投放阶段")
    llm_cfg = _resolve_llm_settings(request)
    llm_configured = bool(llm_cfg.get("api_key"))
    return request.app.state.templates.TemplateResponse(request, "forwarding_tasks.html", {
        "targets": [], "stages": stages, "placement_groups": PLACEMENT_MODULE_FILTERS,
        "runs": ForwardCheckRepository(request.app.state.database).list_runs(),
        "scenario_options": _scenario_options(request),
        "llm_configured": llm_configured,
        "error": None, "filter_package": package, "filter_owner": owner, "filter_lifecycle": lifecycle, "filter_result": result,
        "targets_cached_at": "",
        "lazy_targets": True,
    })

def _scenario_options(request: Request) -> list[dict[str, object]]:
    """Return scenario/stage options for the task dialogs, with a cache.

    ``ScenarioRepository.list()`` already avoids the N+1 query pattern
    (see its docstring), but scenarios rarely change, so this also adds a
    short-lived cache to skip the DB entirely on repeat visits. Any route
    that mutates scenarios or their stages must call
    ``_invalidate_scenario_options_cache``.
    """
    now = time.monotonic()
    with request.app.state.scenario_options_cache_lock:
        cache_value = request.app.state.scenario_options_cache_value
        cache_time = request.app.state.scenario_options_cache_time
        if cache_value is not None and (now - cache_time) < _SCENARIO_OPTIONS_TTL:
            return cache_value
    value = _build_scenario_options(request)
    with request.app.state.scenario_options_cache_lock:
        request.app.state.scenario_options_cache_value = value
        request.app.state.scenario_options_cache_time = now
    return value


def _resolve_llm_settings(request: Request) -> dict[str, str]:
    """Read LLM config from DB runtime settings, falling back to env vars."""
    rt = ForwardRuntimeSettingsRepository(request.app.state.database).get_all()
    env = request.app.state.settings
    return {
        "provider": rt.get("llm_provider") or env.llm_provider_name or "deepseek",
        "api_key": rt.get("llm_api_key") or env.llm_api_key or "",
        "model": rt.get("llm_model") or env.llm_model or "",
        "base_url": rt.get("llm_base_url") or env.llm_base_url or "",
        "temperature": rt.get("llm_temperature") or str(env.llm_temperature) or "0.8",
        "max_tokens": rt.get("llm_max_tokens") or str(env.llm_max_tokens) or "500",
    }


def _build_llm_provider(llm_cfg: dict[str, str]):
    """Create an LLMProvider from resolved settings dict, or None."""
    if not llm_cfg.get("api_key"):
        return None
    from ..llm_provider import create_llm_provider
    return create_llm_provider(
        llm_cfg["provider"],
        llm_cfg["api_key"],
        model=llm_cfg.get("model") or None,
        base_url=llm_cfg.get("base_url") or None,
    )


def _rebuild_scenario_engine(request: Request) -> None:
    """Rebuild ScenarioEngine from current DB+env LLM settings and attach to service."""
    llm_cfg = _resolve_llm_settings(request)
    llm = _build_llm_provider(llm_cfg)
    engine = None
    if llm is not None:
        database = request.app.state.database
        engine = ScenarioEngine(
            ScenarioRepository(database),
            AccountProgressRepository(database),
            MatchPhraseRepository(database),
            llm,
        )
    request.app.state.scenario_engine = engine
    service = request.app.state.forward_task_service
    service.scenario_engine = engine


def _scenario_engine(request: Request) -> ScenarioEngine | None:
    llm_cfg = _resolve_llm_settings(request)
    llm = _build_llm_provider(llm_cfg)
    if llm is None:
        return None
    database = request.app.state.database
    return ScenarioEngine(
        ScenarioRepository(database),
        AccountProgressRepository(database),
        MatchPhraseRepository(database),
        llm,
    )

@router.get("/forwarding/scenarios", response_class=HTMLResponse)
def forwarding_scenarios(request: Request, min_samples: int = 0, days: int = 0):
    guarded = _guard(request)
    if guarded:
        return guarded
    db = request.app.state.database
    repo = ScenarioRepository(db)
    scenarios = repo.list()
    grouped: dict[str, list[dict[str, object]]] = {}
    for scenario in scenarios:
        full = repo.get(scenario.slug) or scenario
        grouped.setdefault(scenario.category, []).append({
            "slug": scenario.slug,
            "name": scenario.name,
            "category": scenario.category,
            "description": scenario.description,
            "enabled": scenario.enabled,
            "sort_order": scenario.sort_order,
            "stage_count": len(full.stages),
            "stages": full.stages,
        })
    since = (datetime.utcnow() - timedelta(days=days)).isoformat() if days > 0 else None
    stats = ForwardCheckRepository(db).template_stats(min_samples=max(0, min_samples), since=since)
    return request.app.state.templates.TemplateResponse(
        request,
        "forwarding_scenarios.html",
        {
            "grouped": grouped,
            "scenario_count": len(scenarios),
            "stats": stats,
            "min_samples": max(0, min_samples),
            "days": max(0, days),
            "error": request.query_params.get("error"),
        },
    )


@router.get("/forwarding/scenarios/{slug}/edit", response_class=HTMLResponse)
def forwarding_scenario_edit(request: Request, slug: str):
    guarded = _guard(request)
    if guarded:
        return guarded
    scenario = ScenarioRepository(request.app.state.database).get(slug)
    if scenario is None:
        raise HTTPException(status_code=404, detail="场景不存在")
    return request.app.state.templates.TemplateResponse(
        request,
        "forwarding_scenario_edit.html",
        {"scenario": scenario, "error": request.query_params.get("error")},
    )


@router.post("/forwarding/scenarios/create")
def forwarding_scenario_create(
    request: Request,
    csrf_token: str = Form(...),
    slug: str = Form(...),
    name: str = Form(...),
    category: str = Form(...),
    description: str = Form(""),
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    slug = slug.strip()
    if not slug or not name.strip() or not category.strip():
        raise HTTPException(status_code=400, detail="slug、名称和分类不能为空")
    try:
        ScenarioRepository(request.app.state.database).create(
            slug,
            name=name.strip(),
            category=category.strip(),
            description=description.strip(),
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _invalidate_scenario_options_cache(request)
    return RedirectResponse(f"/forwarding/scenarios/{slug}/edit", status_code=303)


@router.post("/forwarding/scenarios/{slug}/update")
def forwarding_scenario_update(
    request: Request,
    slug: str,
    csrf_token: str = Form(...),
    name: str = Form(...),
    category: str = Form(...),
    description: str = Form(""),
    sort_order: int = Form(0),
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ScenarioRepository(request.app.state.database)
    if repo.get(slug) is None:
        raise HTTPException(status_code=404, detail="场景不存在")
    try:
        repo.update(slug, name=name.strip(), category=category.strip(), description=description.strip(), sort_order=sort_order)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _invalidate_scenario_options_cache(request)
    return RedirectResponse(f"/forwarding/scenarios/{slug}/edit", status_code=303)


@router.post("/forwarding/scenarios/{slug}/toggle")
def forwarding_scenario_toggle(request: Request, slug: str, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ScenarioRepository(request.app.state.database)
    scenario = repo.get(slug)
    if scenario is None:
        raise HTTPException(status_code=404, detail="场景不存在")
    repo.set_enabled(slug, not scenario.enabled)
    _invalidate_scenario_options_cache(request)
    return RedirectResponse("/forwarding/scenarios", status_code=303)


@router.post("/forwarding/scenarios/{slug}/delete")
def forwarding_scenario_delete(request: Request, slug: str, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ScenarioRepository(request.app.state.database)
    if repo.get(slug) is None:
        raise HTTPException(status_code=404, detail="场景不存在")
    repo.delete(slug)
    _invalidate_scenario_options_cache(request)
    return RedirectResponse("/forwarding/scenarios", status_code=303)


@router.post("/forwarding/scenarios/{slug}/stages/create")
def forwarding_scenario_stage_create(
    request: Request,
    slug: str,
    csrf_token: str = Form(...),
    stage: int = Form(...),
    stage_name: str = Form(...),
    system_prompt: str = Form(...),
    user_prompt: str = Form(...),
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ScenarioRepository(request.app.state.database)
    if repo.get(slug) is None:
        raise HTTPException(status_code=404, detail="场景不存在")
    try:
        repo.create_stage(slug, stage, stage_name.strip(), system_prompt=system_prompt, user_prompt=user_prompt)
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _invalidate_scenario_options_cache(request)
    return RedirectResponse(f"/forwarding/scenarios/{slug}/edit", status_code=303)


@router.post("/forwarding/scenarios/{slug}/stages/{stage_id}/update")
def forwarding_scenario_stage_update(
    request: Request,
    slug: str,
    stage_id: int,
    csrf_token: str = Form(...),
    stage_name: str = Form(...),
    system_prompt: str = Form(...),
    user_prompt: str = Form(...),
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    scenario = ScenarioRepository(request.app.state.database).get(slug)
    if scenario is None:
        raise HTTPException(status_code=404, detail="场景不存在")
    if not any(item.id == stage_id for item in scenario.stages):
        raise HTTPException(status_code=404, detail="阶段不存在")
    try:
        ScenarioRepository(request.app.state.database).update_stage(
            stage_id,
            stage_name=stage_name.strip(),
            system_prompt=system_prompt,
            user_prompt=user_prompt,
        )
    except Exception as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    _invalidate_scenario_options_cache(request)
    return RedirectResponse(f"/forwarding/scenarios/{slug}/edit", status_code=303)


@router.post("/forwarding/scenarios/{slug}/stages/{stage_id}/delete")
def forwarding_scenario_stage_delete(request: Request, slug: str, stage_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    scenario = ScenarioRepository(request.app.state.database).get(slug)
    if scenario is None:
        raise HTTPException(status_code=404, detail="场景不存在")
    if not any(item.id == stage_id for item in scenario.stages):
        raise HTTPException(status_code=404, detail="阶段不存在")
    ScenarioRepository(request.app.state.database).delete_stage(stage_id)
    _invalidate_scenario_options_cache(request)
    return RedirectResponse(f"/forwarding/scenarios/{slug}/edit", status_code=303)


@router.post("/forwarding/scenarios/{slug}/preview")
def forwarding_scenario_preview(
    request: Request,
    slug: str,
    csrf_token: str = Form(default=""),
    stage: Optional[int] = Form(None),
):
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token or request.headers.get("x-csrf-token", ""))
    engine = _scenario_engine(request)
    if engine is None:
        return JSONResponse({"error": "LLM 未配置，无法生成预览"}, status_code=400)
    try:
        generated = engine.generate_email(
            "preview@example.local",
            scenario_slug=slug,
            stage=stage,
        )
    except Exception as exc:
        return JSONResponse({"error": str(exc)}, status_code=400)
    return JSONResponse({
        "subject": generated.subject,
        "body": generated.body,
        "match_phrase": generated.match_phrase,
        "scenario_slug": generated.scenario_slug,
        "stage": generated.stage,
    })


@router.get("/forwarding/new", response_class=HTMLResponse)
def forwarding_new(request: Request, stage: str = "全部"):
    guarded = _guard(request)
    if guarded: return guarded
    return RedirectResponse("/forwarding/tasks", status_code=303)

@router.get("/api/forwarding/targets")
def forwarding_targets(request: Request, package: str = "", owner: str = "", lifecycle: str = "", result: str = ""):
    require_user(request)
    _, data = _current(request)
    targets, cached_at = _cached_developer_targets(request, data)
    if package: targets = [t for t in targets if str(t.get("package", "")) == package]
    if owner: targets = [t for t in targets if str(t.get("owner", "")) == owner]
    if lifecycle: targets = [t for t in targets if str(t.get("lifecycle", "")) == lifecycle]
    if result: targets = [t for t in targets if t.get("last_result") == result]
    senders = SenderMailboxRepository(request.app.state.database).list(sendable_only=True)
    return JSONResponse({"targets": targets, "count": len(targets), "cached_at": cached_at, "senders": [{"id": s.id, "email": s.email} for s in senders]})


@router.post("/api/forwarding/refresh-targets")
def forwarding_refresh_targets(request: Request):
    """Invalidate the developer-targets cache and recompute immediately."""
    require_user(request)
    _invalidate_developer_targets_cache(request)
    _, data = _current(request)
    targets, cached_at = _cached_developer_targets(request, data)
    return JSONResponse({"count": len(targets), "cached_at": cached_at})

def _parse_sender_overrides(raw: str | Mapping[str, Any] | None) -> dict[str, int]:
    """Parse the task dialog's per-target "指定发件邮箱" override payload.

    Accepts the JSON string posted by the dialog, or an already-decoded
    mapping stored on a schedule's ``scope``. Malformed input degrades to
    "no overrides" instead of failing the whole request, since it only
    affects which mailbox is used, not whether the task can be created.
    """
    if isinstance(raw, Mapping):
        parsed: Any = raw
    else:
        try:
            parsed = json.loads(raw) if raw else {}
        except (TypeError, ValueError):
            return {}
    if not isinstance(parsed, dict):
        return {}
    result: dict[str, int] = {}
    for key, value in parsed.items():
        try:
            result[str(key)] = int(value)
        except (TypeError, ValueError):
            continue
    return result


def _assign_senders_for_targets(
    targets_list: list[dict[str, Any]],
    selected: set[str],
    overrides: dict[str, int],
    *,
    sender_repo: "SenderMailboxRepository",
    enabled_senders: dict[int, Any],
    capacities: dict[int, int],
    token_kind: str = "notice",
    strict_overrides: bool = True,
) -> list[dict[str, Any]]:
    """Build ``create_run`` rows for the selected targets, each assigned a
    sender mailbox.

    - A target already bound to a currently enabled sender keeps using it,
      so re-checking an account doesn't silently move it to a different
      mailbox between runs.
    - A target the caller explicitly picked a mailbox for (``overrides``)
      is forced onto that sender, binding it if it isn't already bound
      (raises ``ValueError`` if that sender is disabled or already full
      and ``strict_overrides`` is true; otherwise falls back to auto).
    - Everything else is a brand-new assignment, spread across the pool by
      spare relative capacity (see ``pick_least_loaded_sender``) instead
      of always filling the first sender before touching the next one.
    """
    rows: list[dict[str, Any]] = []
    for target in targets_list:
        account_key = str(target["account_id"])
        if account_key not in selected or not target["available"]:
            continue
        sender_id: int | None = None
        requested_sender_id = overrides.get(account_key)
        if requested_sender_id is not None:
            sender = enabled_senders.get(requested_sender_id)
            if sender is None:
                if strict_overrides:
                    raise ValueError(f"指定的发件邮箱不可用：{target['target_email']}")
            else:
                sender_id = requested_sender_id
                if sender_id not in target["senders"]:
                    try:
                        sender_repo.add_target(sender_id, target["target_email"], google_account=str(target.get("google_account") or ""), package_name=str(target.get("package") or ""))
                    except sqlite3.IntegrityError as exc:
                        if strict_overrides:
                            raise ValueError(f"发件邮箱 {sender.email} 已达到最大绑定数，无法指定给 {target['target_email']}") from exc
                        sender_id = None
                    else:
                        capacities[sender_id] = capacities.get(sender_id, 0) + 1
        if sender_id is None:
            sender_id = next((sid for sid in target["senders"] if sid in enabled_senders), None)
            if sender_id is None:
                sender_id = pick_least_loaded_sender(capacities, {sid: s.max_targets for sid, s in enabled_senders.items()})
                if sender_id is not None:
                    sender_repo.add_target(sender_id, target["target_email"], google_account=str(target.get("google_account") or ""), package_name=str(target.get("package") or ""))
                    capacities[sender_id] = capacities.get(sender_id, 0) + 1
        if sender_id is None:
            continue
        rows.append({"target_email": target["target_email"], "google_account": target.get("google_account"), "package_name": target.get("package"), "owner": target.get("owner"), "source_record_id": target.get("account_id"), "sender_id": sender_id, "language": target.get("language", "zh"), "lifecycle": target.get("lifecycle"), "token": generate_check_token(token_kind)})
    return rows


@router.post("/forwarding/new")
def forwarding_create(request: Request, csrf_token: str = Form(...), target_ids: list[str] = Form(default=[]), template_mode: str = Form("rotate"), sender_overrides: str = Form(default="{}")):
    require_user(request); from .auth import validate_csrf; validate_csrf(request, csrf_token)
    _, data = _current(request); selected = {x.strip() for x in target_ids if x.strip()}
    overrides = _parse_sender_overrides(sender_overrides)
    sender_repo = SenderMailboxRepository(request.app.state.database)
    sendable_records = sender_repo.list(sendable_only=True)
    enabled_senders = {sender.id: sender for sender in sendable_records}
    capacities = {sender.id: len(sender_repo.list_targets(sender.id, active_only=True)) for sender in sendable_records}
    targets_list, _ = _cached_developer_targets(request, data)
    try:
        rows = _assign_senders_for_targets(targets_list, selected, overrides, sender_repo=sender_repo, enabled_senders=enabled_senders, capacities=capacities)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not rows:
        raise HTTPException(status_code=400, detail="没有可检测的目标邮箱：请先选择账号并绑定启用中的发件邮箱")
    llm_cfg = _resolve_llm_settings(request)
    if not llm_cfg.get("api_key"):
        raise HTTPException(status_code=400, detail="未配置 LLM API Key，无法发送邮件。请先到「运行设置」配置后再创建任务")
    run_id = ForwardCheckRepository(request.app.state.database).create_run(rows, scope={"account_ids": list(selected)}, template_mode=template_mode)
    sender_ids = {int(row["sender_id"]) for row in rows}
    sender_records = {sender_id: enabled_senders[sender_id] for sender_id in sender_ids}
    first_sender = next(iter(sender_records.values()))
    try:
        def sender_factory(sender):
            return create_mail_sender({
                "provider": sender.provider,
                "host": sender.host,
                "port": sender.port,
                "use_tls": sender.use_tls,
            })
        request.app.state.forward_task_service.sender_factory = sender_factory
        request.app.state.forward_task_service.sender_provider = sender_factory(first_sender)
        request.app.state.forward_task_service.start(
            run_id,
            templates={},
            senders=sender_records,
        )
    except Exception as exc:
        ForwardCheckRepository(request.app.state.database).update_run(run_id, status="failed", error_summary=str(exc)[:500])
        raise HTTPException(status_code=400, detail=f"无法启动发件任务：{exc}") from exc
    return RedirectResponse(f"/forwarding/runs/{run_id}", status_code=303)


@router.get("/forwarding/runs", response_class=HTMLResponse)
def forwarding_runs(request: Request, status: str = ""):
    guarded = _guard(request)
    if guarded: return guarded
    return RedirectResponse("/forwarding/tasks", status_code=303)

@router.get("/forwarding/runs/{run_id}", response_class=HTMLResponse)
def forwarding_run(request: Request, run_id: int):
    guarded = _guard(request)
    if guarded: return guarded
    repo = ForwardCheckRepository(request.app.state.database); run = repo.get_run(run_id)
    if run is None: raise HTTPException(status_code=404, detail="检测任务不存在")
    items = repo.list_items(run_id)
    senders = {s.id: s.email for s in SenderMailboxRepository(request.app.state.database).list()}
    return request.app.state.templates.TemplateResponse(request, "forwarding_run.html", {"run": run, "items": items, "stats": summarize_results(items), "senders": senders})

@router.get("/api/forwarding/runs/{run_id}")
def forwarding_run_status(request: Request, run_id: int):
    require_user(request); repo = ForwardCheckRepository(request.app.state.database); run = repo.get_run(run_id)
    if run is None: raise HTTPException(status_code=404, detail="检测任务不存在")
    items = repo.list_items(run_id)
    senders = {s.id: s.email for s in SenderMailboxRepository(request.app.state.database).list()}
    for item in items:
        item["sender_email"] = senders.get(item.get("sender_id"), "")
    return {"run": run, "items": items, "stats": summarize_results(items)}

@router.get("/api/forwarding/tasks")
def forwarding_tasks_api(request: Request):
    """API for task list auto-refresh."""
    require_user(request)
    runs = ForwardCheckRepository(request.app.state.database).list_runs()
    return {"runs": runs}

@router.get("/forwarding/history", response_class=HTMLResponse)
def forwarding_history(request: Request, target_email: str = "", google_account: str = ""):
    guarded = _guard(request)
    if guarded: return guarded
    items = ForwardCheckRepository(request.app.state.database).history(target_email=target_email, google_account=google_account)
    return request.app.state.templates.TemplateResponse(request, "forwarding_history.html", {"items": items, "target_email": target_email, "google_account": google_account})

@router.get("/api/forwarding/history")
def forwarding_history_api(request: Request, target_email: str = "", google_account: str = ""):
    require_user(request)
    return {"items": ForwardCheckRepository(request.app.state.database).history(target_email=target_email, google_account=google_account)}

@router.get("/forwarding/regressions", response_class=HTMLResponse)
def forwarding_regressions(request: Request):
    """Accounts that used to match but no longer do — worth investigating."""
    guarded = _guard(request)
    if guarded: return guarded
    regressions = ForwardCheckRepository(request.app.state.database).regressions()
    return request.app.state.templates.TemplateResponse(request, "forwarding_regressions.html", {"regressions": regressions})

@router.get("/api/forwarding/regressions")
def forwarding_regressions_api(request: Request):
    require_user(request)
    return {"regressions": ForwardCheckRepository(request.app.state.database).regressions()}

@router.get("/forwarding/messages", response_class=HTMLResponse)
def forwarding_messages(request: Request, match_status: str = "unmatched"):
    guarded = _guard(request)
    if guarded: return guarded
    messages = ForwardMessageRepository(request.app.state.database).list(match_status=match_status)
    return request.app.state.templates.TemplateResponse(request, "forwarding_messages.html", {"messages": messages, "match_status": match_status})

@router.post("/forwarding/messages/{message_id}/match")
def forwarding_message_match(request: Request, message_id: int, item_id: int = Form(...), csrf_token: str = Form(...)):
    from .auth import require_admin
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardMessageRepository(request.app.state.database)
    message = repo.get(message_id)
    item = ForwardCheckRepository(request.app.state.database).get_item_by_id(item_id)
    if not message or not item:
        raise HTTPException(status_code=404, detail="邮件或检测项不存在")
    if message.get("match_status") != "unmatched":
        raise HTTPException(status_code=409, detail="该邮件已经处理，不能重复关联")
    if item.get("received_at"):
        raise HTTPException(status_code=409, detail="检测项已经有回收结果，不能覆盖")
    if message.get("token") and message.get("token") != item.get("token"):
        raise HTTPException(status_code=400, detail="邮件识别标记与检测项不一致")
    repo.update(message_id, run_id=item["run_id"], item_id=item_id, token=item["token"], match_status="matched")
    received_at = message.get("received_at")
    sent_at = item.get("sent_at")
    if received_at and sent_at:
        try:
            received = datetime.fromisoformat(str(received_at)); sent = datetime.fromisoformat(str(sent_at))
            status = "success" if (received - sent).total_seconds() <= 300 else "delayed"
            ForwardCheckRepository(request.app.state.database).update_item(item_id, forward_status=status, received_at=str(received_at), latency_seconds=(received - sent).total_seconds())
        except (TypeError, ValueError):
            pass
    return RedirectResponse("/forwarding/messages", status_code=303)

@router.post("/api/forwarding/messages/poll")
def forwarding_messages_poll(request: Request, csrf_token: str = Form(default="")):
    """Manually trigger a public-mailbox pull independent of any check run.

    Uses the header token (like ``/api/sync/start``) when the caller is a
    fetch-based UI button rather than a plain HTML form.
    """
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token or request.headers.get("x-csrf-token", ""))
    service = getattr(request.app.state, "forward_task_service", None)
    if service is None or service.poll is None:
        raise HTTPException(status_code=409, detail="公共邮箱未配置")
    matched = service.poll_once()
    return {"matched": matched}


@router.get("/api/forwarding/messages/{message_id}")
def forwarding_message_detail(request: Request, message_id: int):
    require_user(request)
    message = ForwardMessageRepository(request.app.state.database).get(message_id)
    if message is None:
        raise HTTPException(status_code=404, detail="邮件不存在")
    return message


@router.post("/forwarding/messages/{message_id}/review")
def forwarding_message_review(request: Request, message_id: int, csrf_token: str = Form(...)):
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    if ForwardMessageRepository(request.app.state.database).get(message_id) is None:
        raise HTTPException(status_code=404, detail="邮件不存在")
    ForwardMessageRepository(request.app.state.database).update(message_id, match_status="manual_review")
    return RedirectResponse("/forwarding/messages", status_code=303)

@router.get("/forwarding/alerts", response_class=HTMLResponse)
def forwarding_alerts(request: Request):
    guarded = _guard(request)
    if guarded: return guarded
    alerts = ForwardAlertRepository(request.app.state.database).list()
    return request.app.state.templates.TemplateResponse(request, "forwarding_alerts.html", {"alerts": alerts})

@router.post("/forwarding/alerts/{alert_id}/status")
def forwarding_alert_status(request: Request, alert_id: int, status: str = Form(...), csrf_token: str = Form(...)):
    from .auth import require_admin, validate_csrf
    require_admin(request); validate_csrf(request, csrf_token)
    repo = ForwardAlertRepository(request.app.state.database)
    alert = repo.get(alert_id)
    try:
        repo.set_status(alert_id, status)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if status == "resolved" and alert and alert.get("kind") in {"sender_failure", "sender_rate_limit"}:
        notifier = ForwardAlertNotifier(repo)
        notifier.notify_recovery(alert_id)
    return RedirectResponse("/forwarding/alerts", status_code=303)

@router.post("/forwarding/alerts/{alert_id}/silence")
def forwarding_alert_silence(request: Request, alert_id: int, csrf_token: str = Form(...), minutes: int = Form(30)):
    from .auth import require_admin, validate_csrf
    require_admin(request); validate_csrf(request, csrf_token)
    repo = ForwardAlertRepository(request.app.state.database)
    if repo.get(alert_id) is None:
        raise HTTPException(status_code=404, detail="告警不存在")
    repo.silence(alert_id, minutes=max(1, minutes))
    return RedirectResponse("/forwarding/alerts", status_code=303)

@router.get("/forwarding/settings", response_class=HTMLResponse)
def forwarding_settings(request: Request):
    guarded = _guard(request)
    if guarded: return guarded
    values = ForwardRuntimeSettingsRepository(request.app.state.database).get_all()
    mailbox_path = Path("local_data/forwarding_mailbox_bluedgo.json")
    mailbox = {}
    if mailbox_path.exists():
        try: mailbox = json.loads(mailbox_path.read_text(encoding="utf-8"))
        except (OSError, ValueError): mailbox = {}
    mailbox_state = {"status": "未知", "last_pull": "—", "last_error": "—"}
    try:
        with request.app.state.database.connect() as conn:
            row = conn.execute("SELECT * FROM forward_listener_state ORDER BY id DESC LIMIT 1").fetchone()
        if row:
            mailbox_state["status"] = str(row["status"]) if row["status"] else "未知"
            mailbox_state["last_pull"] = str(row["last_pull_at"])[:16] if row["last_pull_at"] else "—"
            mailbox_state["last_error"] = str(row["last_error"])[:120] if row["last_error"] else "—"
    except Exception:
        pass
    return request.app.state.templates.TemplateResponse(request, "forwarding_settings.html", {"values": values, "mailbox": mailbox, "mailbox_state": mailbox_state, "llm": _resolve_llm_settings(request)})

@router.post("/forwarding/settings")
def forwarding_settings_save(request: Request, csrf_token: str = Form(...), fast_seconds: int = Form(300), total_seconds: int = Form(2100), fast_interval: int = Form(30), slow_interval: int = Form(300), send_interval_seconds: float = Form(2.0), notification_channel: str = Form(""), feishu_source_table: str = Form(""), feishu_email_field: str = Form("")):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    if not (0 < fast_seconds < total_seconds and fast_interval > 0 and slow_interval > 0):
        raise HTTPException(status_code=400, detail="轮询参数无效")
    if send_interval_seconds < 0:
        raise HTTPException(status_code=400, detail="发送间隔不能为负数")
    values: dict[str, object] = {"fast_seconds": fast_seconds, "total_seconds": total_seconds, "fast_interval": fast_interval, "slow_interval": slow_interval, "send_interval_seconds": send_interval_seconds}
    values["notification_channel"] = notification_channel.strip()
    values["feishu_source_table"] = feishu_source_table.strip() or "谷歌开发者账号池子"
    values["feishu_email_field"] = feishu_email_field.strip() or "开发者邮箱"
    ForwardRuntimeSettingsRepository(request.app.state.database).set_many(values)
    request.app.state.forward_task_service.send_interval_seconds = send_interval_seconds
    return RedirectResponse("/forwarding/settings", status_code=303)

@router.post("/forwarding/settings/mailbox")
def forwarding_mailbox_save(request: Request, csrf_token: str = Form(...), host: str = Form(...), username: str = Form(...), password: str = Form(...), folder: str = Form("INBOX"), port: int = Form(993)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    if not host.strip() or not username.strip() or not password or not (1 <= port <= 65535):
        raise HTTPException(status_code=400, detail="公共邮箱配置无效")
    path = Path("local_data/forwarding_mailbox_bluedgo.json")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps({"host": host.strip(), "username": username.strip(), "password": password, "folder": folder.strip() or "INBOX", "port": port, "ssl": True}, ensure_ascii=False, indent=2), encoding="utf-8")
    from ..forward_service import ImapMailbox
    mailbox = ImapMailbox(host.strip(), username.strip(), password, port=port, folder=folder.strip() or "INBOX", ssl=True)
    service = request.app.state.forward_task_service
    service.mailbox = mailbox
    service.poll = lambda uid=0: mailbox.fetch_since(uid)
    return RedirectResponse("/forwarding/settings", status_code=303)

@router.post("/forwarding/settings/mailbox/test")
def forwarding_mailbox_test(request: Request, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    mailbox_path = Path("local_data/forwarding_mailbox_bluedgo.json")
    if not mailbox_path.exists():
        return JSONResponse({"ok": False, "error": "公共邮箱未配置"})
    try:
        cfg = json.loads(mailbox_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return JSONResponse({"ok": False, "error": "公共邮箱配置文件读取失败"})
    import imaplib
    try:
        host, port, ssl = cfg["host"], int(cfg.get("port", 993)), bool(cfg.get("ssl", True))
        client = imaplib.IMAP4_SSL(host, port) if ssl else imaplib.IMAP4(host, port)
        try:
            typ, _ = client.login(cfg["username"], cfg["password"])
            if str(typ).upper() != "OK":
                raise RuntimeError("登录失败")
            typ, data = client.select(cfg.get("folder", "INBOX"), readonly=True)
            if str(typ).upper() != "OK":
                raise RuntimeError(f"文件夹不可用：{cfg.get('folder', 'INBOX')}")
            count = int(data[0]) if data and data[0] else 0
        finally:
            try:
                client.logout()
            except Exception:
                pass
        return JSONResponse({"ok": True, "message": f"连接成功，文件夹 {cfg.get('folder', 'INBOX')} 含 {count} 封邮件"})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": f"连接失败：{str(exc)[:200]}"})

_LLM_SENTINEL = "••••••••"

@router.post("/forwarding/settings/llm")
def forwarding_llm_save(
    request: Request,
    csrf_token: str = Form(...),
    llm_provider: str = Form("deepseek"),
    llm_api_key: str = Form(""),
    llm_model: str = Form(""),
    llm_base_url: str = Form(""),
    llm_temperature: str = Form("0.8"),
    llm_max_tokens: str = Form("500"),
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    provider = llm_provider.strip().lower() or "deepseek"
    if provider not in ("deepseek", "openai", "anthropic"):
        raise HTTPException(status_code=400, detail=f"不支持的 LLM provider: {provider}")
    try:
        temp = float(llm_temperature)
        tokens = int(llm_max_tokens)
    except (ValueError, TypeError):
        raise HTTPException(status_code=400, detail="temperature / max_tokens 格式无效")
    values: dict[str, object] = {
        "llm_provider": provider,
        "llm_model": llm_model.strip(),
        "llm_base_url": llm_base_url.strip(),
        "llm_temperature": str(temp),
        "llm_max_tokens": str(tokens),
    }
    api_key = llm_api_key.strip()
    if api_key and api_key != _LLM_SENTINEL and not api_key.startswith("•"):
        values["llm_api_key"] = api_key
    ForwardRuntimeSettingsRepository(request.app.state.database).set_many(values)
    _rebuild_scenario_engine(request)
    return RedirectResponse("/forwarding/settings", status_code=303)

@router.post("/forwarding/settings/llm/test")
def forwarding_llm_test(request: Request, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    llm_cfg = _resolve_llm_settings(request)
    if not llm_cfg.get("api_key"):
        return JSONResponse({"ok": False, "error": "LLM API Key 未配置"})
    try:
        llm = _build_llm_provider(llm_cfg)
        result = llm.generate("You are a helpful assistant.", "Reply with exactly: OK", temperature=0.1, max_tokens=10)
        return JSONResponse({"ok": True, "message": f"连接成功，模型回复：{result[:50]}"})
    except Exception as exc:
        return JSONResponse({"ok": False, "error": f"调用失败：{str(exc)[:200]}"})

@router.post("/forwarding/runs/{run_id}/items/{item_id}/recheck")
def forwarding_recheck(request: Request, run_id: int, item_id: int, csrf_token: str = Form(...)):
    """Reset an unmatched item and resend it within the same run."""
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardCheckRepository(request.app.state.database)
    run = repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="检测任务不存在")
    sender_repo = SenderMailboxRepository(request.app.state.database)
    sendable = {s.id: s for s in sender_repo.list(sendable_only=True)}
    if not sendable:
        if "application/json" in request.headers.get("accept", ""):
            return JSONResponse({"ok": False, "error": "没有可用的发件邮箱"}, status_code=400)
        raise HTTPException(status_code=400, detail="没有可用的发件邮箱")
    service = request.app.state.forward_task_service
    want_json = "application/json" in request.headers.get("accept", "")
    try:
        service.recheck_item(run_id, item_id, senders=sendable)
    except ValueError as exc:
        if want_json:
            return JSONResponse({"ok": False, "error": str(exc)}, status_code=400)
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if want_json:
        return JSONResponse({"ok": True})
    return RedirectResponse(f"/forwarding/runs/{run_id}", status_code=303)


@router.post("/forwarding/runs/{run_id}/recheck-all")
def forwarding_recheck_all(request: Request, run_id: int, csrf_token: str = Form(...)):
    """一键重发: resend every unmatched (not success/delayed) item in this run."""
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardCheckRepository(request.app.state.database)
    run = repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="检测任务不存在")
    want_json = "application/json" in request.headers.get("accept", "")
    sender_repo = SenderMailboxRepository(request.app.state.database)
    sendable = {s.id: s for s in sender_repo.list(sendable_only=True)}
    if not sendable:
        if want_json:
            return JSONResponse({"ok": False, "error": "没有可用的发件邮箱"}, status_code=400)
        raise HTTPException(status_code=400, detail="没有可用的发件邮箱")
    service = request.app.state.forward_task_service
    result = service.recheck_all_failed_items(run_id, senders=sendable)
    if want_json:
        return JSONResponse({"ok": True, **result})
    return RedirectResponse(f"/forwarding/runs/{run_id}", status_code=303)


def _wants_json(request: Request) -> bool:
    return "application/json" in request.headers.get("accept", "")


def _sender_page_redirect(sender_id: int | None = None) -> RedirectResponse:
    """Stay on the edited sender after a POST so the page does not jump to top."""
    url = "/forwarding/senders"
    if sender_id is not None:
        url += f"#sender-{sender_id}"
    return RedirectResponse(url, status_code=303)


@router.get("/forwarding/senders", response_class=HTMLResponse)
def forwarding_senders(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    repo = SenderMailboxRepository(request.app.state.database)
    senders = []
    for sender in repo.list():
        senders.append({"sender": sender, "targets": repo.list_targets(sender.id, active_only=True)})
    test_ok = request.query_params.get("test_ok")
    test_fail = request.query_params.get("test_fail")
    test_msg = request.query_params.get("test_msg", "")
    return request.app.state.templates.TemplateResponse(
        request, "forwarding_senders.html", {"senders": senders, "error": None, "test_ok": test_ok, "test_fail": test_fail, "test_msg": test_msg}
    )


@router.post("/forwarding/senders")
def forwarding_senders_create(
    request: Request,
    csrf_token: str = Form(...),
    email: str = Form(...),
    username: str = Form(""),
    password: str = Form(...),
    provider: str = Form("smtp"),
    host: str = Form(""),
    port: Optional[int] = Form(None),
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    try:
        sender = repo.create(email, password, username=username.strip() or None, provider=provider, host=host.strip() or None, port=port)
    except Exception as exc:
        senders = [{"sender": item, "targets": repo.list_targets(item.id, active_only=True)} for item in repo.list()]
        return request.app.state.templates.TemplateResponse(
            request, "forwarding_senders.html", {"senders": senders, "error": str(exc)}, status_code=400
        )
    return _sender_page_redirect(sender.id)

@router.post("/forwarding/senders/{sender_id}/limits")
def forwarding_sender_limits(
    request: Request,
    sender_id: int,
    csrf_token: str = Form(...),
    max_per_minute: int = Form(...),
    max_per_hour: int = Form(...),
    max_targets: int = Form(...),
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    if repo.get(sender_id) is None:
        raise HTTPException(status_code=404, detail="发件邮箱不存在")
    try:
        repo.update(sender_id, max_per_minute=max_per_minute, max_per_hour=max_per_hour, max_targets=max_targets)
    except ValueError as exc:
        senders = [{"sender": item, "targets": repo.list_targets(item.id, active_only=True)} for item in repo.list()]
        return request.app.state.templates.TemplateResponse(
            request, "forwarding_senders.html", {"senders": senders, "error": str(exc)}, status_code=400
        )
    return _sender_page_redirect(sender_id)

@router.post("/forwarding/senders/{sender_id}/edit")
def forwarding_sender_edit(request: Request, sender_id: int, csrf_token: str = Form(...), email: str = Form(...), username: str = Form(""), password: str = Form(""), provider: str = Form("smtp"), host: str = Form(""), port: Optional[int] = Form(None), use_tls: bool = Form(True), failure_threshold: int = Form(3), max_per_minute: int = Form(2), max_per_hour: int = Form(10), max_targets: int = Form(3)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    if repo.get(sender_id) is None: raise HTTPException(status_code=404, detail="发件邮箱不存在")
    fields = {"email": email.strip(), "username": username.strip() or None, "provider": provider, "host": host.strip() or None, "port": port, "use_tls": use_tls, "failure_threshold": failure_threshold, "max_per_minute": max_per_minute, "max_per_hour": max_per_hour, "max_targets": max_targets}
    if password: fields["password"] = password
    try: repo.update(sender_id, **fields)
    except ValueError as exc: raise HTTPException(status_code=400, detail=str(exc)) from exc
    if _wants_json(request):
        return JSONResponse({"ok": True, "id": sender_id, "email": email.strip(), "provider": provider})
    return _sender_page_redirect(sender_id)

@router.post("/forwarding/senders/{sender_id}/targets/{target_id}/remove")
def forwarding_sender_target_remove(request: Request, sender_id: int, target_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    if repo.get(sender_id) is None:
        raise HTTPException(status_code=404, detail="发件邮箱不存在")
    if not repo.remove_target(sender_id, target_id):
        raise HTTPException(status_code=404, detail="绑定账号不存在或已移除")
    _invalidate_developer_targets_cache(request)
    if _wants_json(request):
        return JSONResponse({"ok": True, "removed": 1})
    return _sender_page_redirect(sender_id)


@router.post("/forwarding/senders/{sender_id}/targets/clear")
def forwarding_sender_targets_clear(request: Request, sender_id: int, csrf_token: str = Form(...)):
    """One-click unbind: deactivate every target currently tied to this sender."""
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    if repo.get(sender_id) is None:
        raise HTTPException(status_code=404, detail="发件邮箱不存在")
    removed = repo.clear_targets(sender_id)
    _invalidate_developer_targets_cache(request)
    if _wants_json(request):
        return JSONResponse({"ok": True, "removed": removed})
    return _sender_page_redirect(sender_id)

@router.post("/forwarding/senders/{sender_id}/remove")
def forwarding_sender_remove(request: Request, sender_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    sender = repo.get(sender_id)
    if sender is None:
        raise HTTPException(status_code=404, detail="发件邮箱不存在")
    try:
        repo.delete(sender_id)
    except ValueError as exc:
        senders = [{"sender": item, "targets": repo.list_targets(item.id, active_only=True)} for item in repo.list()]
        return request.app.state.templates.TemplateResponse(
            request, "forwarding_senders.html", {"senders": senders, "error": str(exc)}, status_code=400
        )
    return RedirectResponse("/forwarding/senders", status_code=303)

@router.post("/forwarding/senders/{sender_id}/toggle")
def forwarding_sender_toggle(request: Request, sender_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    sender = repo.get(sender_id)
    if sender is None:
        raise HTTPException(status_code=404, detail="发件邮箱不存在")
    if sender.enabled:
        repo.pause(sender_id)
    else:
        repo.resume(sender_id)
    return _sender_page_redirect(sender_id)

def _friendly_smtp_error(exc: Exception) -> str:
    """Turn raw SMTP / network exceptions into readable Chinese messages."""
    import smtplib, socket, ssl as _ssl
    raw = str(exc)
    if isinstance(exc, smtplib.SMTPAuthenticationError):
        return f"授权码或密码错误，登录被拒绝（{_smtp_code(exc)}）"
    if isinstance(exc, smtplib.SMTPConnectError):
        return f"无法连接到邮件服务器（{_smtp_code(exc)}）"
    if isinstance(exc, smtplib.SMTPServerDisconnected):
        return "服务器断开连接，请检查端口和 TLS 设置是否正确"
    if isinstance(exc, smtplib.SMTPResponseException):
        return f"服务器返回错误 {exc.smtp_code}：{_decode_smtp_msg(exc.smtp_error)}"
    if isinstance(exc, socket.timeout):
        return "连接超时，请检查网络或服务器地址是否正确"
    if isinstance(exc, (ConnectionRefusedError, ConnectionResetError)):
        return "服务器拒绝连接，请确认地址、端口和 TLS 设置"
    if isinstance(exc, socket.gaierror):
        return "无法解析服务器地址，请检查 SMTP 主机名"
    if isinstance(exc, _ssl.SSLError):
        return f"SSL/TLS 握手失败：{raw[:120]}"
    if isinstance(exc, OSError) and "timed out" in raw.lower():
        return "连接超时，请检查网络或服务器地址是否正确"
    return raw[:200]


def _smtp_code(exc: Exception) -> str:
    code = getattr(exc, "smtp_code", None)
    return f"错误码 {code}" if code else "无错误码"


def _decode_smtp_msg(value: object) -> str:
    if isinstance(value, bytes):
        return value.decode("utf-8", errors="replace")
    return str(value)[:200]


@router.post("/forwarding/senders/{sender_id}/test")
def forwarding_sender_test(request: Request, sender_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    sender = repo.get(sender_id)
    if sender is None:
        if "application/json" in request.headers.get("accept", ""):
            return JSONResponse({"ok": False, "email": "", "error": "发件邮箱不存在"}, status_code=404)
        raise HTTPException(status_code=404, detail="发件邮箱不存在")
    want_json = "application/json" in request.headers.get("accept", "")
    try:
        sender_impl = create_mail_sender({"provider": sender.provider, "host": sender.host, "port": sender.port, "use_tls": sender.use_tls})
        tester = getattr(sender_impl, "test_connection", None)
        if tester is None:
            raise RuntimeError("该发件器不支持连接测试")
        tester(sender=sender.email, password=sender.password, username=sender.username)
        repo.record_connection_test(sender_id, succeeded=True)
        if want_json:
            updated = repo.get(sender_id)
            return JSONResponse({"ok": True, "email": sender.email, "status": updated.status if updated else "healthy", "tested_at": (updated.connection_test_at or "")[:16] if updated else ""})
        query = urlencode({"test_ok": sender.email})
    except Exception as exc:
        friendly = _friendly_smtp_error(exc)
        repo.record_connection_test(sender_id, succeeded=False, error=str(exc)[:500])
        if want_json:
            updated = repo.get(sender_id)
            return JSONResponse({"ok": False, "email": sender.email, "error": friendly, "status": updated.status if updated else "degraded", "tested_at": (updated.connection_test_at or "")[:16] if updated else ""})
        query = urlencode({"test_fail": sender.email, "test_msg": friendly})
    return RedirectResponse(f"/forwarding/senders?{query}", status_code=303)


@router.post("/api/forwarding/senders/test-all")
def forwarding_sender_test_all(request: Request, csrf_token: str = Form(...)):
    """Test SMTP connection for every enabled sender and return a JSON summary."""
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = SenderMailboxRepository(request.app.state.database)
    senders = [s for s in repo.list() if s.enabled]
    results: list[dict[str, Any]] = []
    for sender in senders:
        try:
            sender_impl = create_mail_sender({"provider": sender.provider, "host": sender.host, "port": sender.port, "use_tls": sender.use_tls})
            tester = getattr(sender_impl, "test_connection", None)
            if tester is None:
                raise RuntimeError("该发件器不支持连接测试")
            tester(sender=sender.email, password=sender.password, username=sender.username)
            repo.record_connection_test(sender.id, succeeded=True)
            updated = repo.get(sender.id)
            results.append({"id": sender.id, "email": sender.email, "ok": True, "status": updated.status if updated else "healthy", "tested_at": (updated.connection_test_at or "")[:16] if updated else ""})
        except Exception as exc:
            friendly = _friendly_smtp_error(exc)
            repo.record_connection_test(sender.id, succeeded=False, error=str(exc)[:500])
            updated = repo.get(sender.id)
            results.append({"id": sender.id, "email": sender.email, "ok": False, "error": friendly, "status": updated.status if updated else "degraded", "tested_at": (updated.connection_test_at or "")[:16] if updated else ""})
    ok_count = sum(1 for r in results if r["ok"])
    return JSONResponse({"total": len(results), "ok": ok_count, "failed": len(results) - ok_count, "results": results})


@router.post("/api/forwarding/runs/{run_id}/poll")
def forwarding_poll(request: Request, run_id: int):
    require_user(request)
    count = request.app.state.forward_task_service.poll_once(run_id)
    return {"run_id": run_id, "matched": count}

@router.get("/forwarding/schedules", response_class=HTMLResponse)
def forwarding_schedules(request: Request):
    guarded = _guard(request)
    if guarded:
        return guarded
    schedules = ForwardScheduleRepository(request.app.state.database).list()
    stages = ("申请开发者中", "已注册开发者", "白包审核中", "白包通过", "投放阶段")
    return request.app.state.templates.TemplateResponse(request, "forwarding_schedules.html", {"schedules": schedules, "targets": [], "stages": stages, "placement_groups": PLACEMENT_MODULE_FILTERS, "scenario_options": _scenario_options(request), "llm_configured": bool(_resolve_llm_settings(request).get("api_key")), "error": None, "targets_cached_at": "", "lazy_targets": True})

@router.get("/forwarding/monitors", response_class=HTMLResponse)
def forwarding_monitors(
    request: Request, status: str = "", synced: str = "", created: int = 0, updated: int = 0
):
    guarded = _guard(request)
    if guarded:
        return guarded
    mon_repo = ForwardMonitorRepository(request.app.state.database)
    if status:
        if status in ("healthy", "heartbeat_missing", "silent"):
            monitors = mon_repo.list_all(setup_status="active", health_status=status)
        else:
            monitors = mon_repo.list_all(setup_status=status)
    else:
        monitors = mon_repo.list_all()
    summary = mon_repo.summary()
    snapshot = request.app.state.snapshots.current()
    return request.app.state.templates.TemplateResponse(
        request,
        "forwarding_monitors.html",
        {
            "monitors": monitors,
            "summary": summary,
            "filter_status": status,
            "synced": synced,
            "sync_created": created,
            "sync_updated": updated,
            "snapshot_fetched_at": snapshot.fetched_at_display if snapshot else "",
        },
    )


@router.post("/forwarding/monitors/sync")
def forwarding_monitors_sync(request: Request, csrf_token: str = Form(...)):
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    sync_fn = getattr(request.app.state, "sync_monitors", None)
    result = sync_fn() if sync_fn else None
    if result is None:
        return RedirectResponse("/forwarding/monitors?synced=fail", status_code=303)
    return RedirectResponse(
        f"/forwarding/monitors?synced=ok&created={result['created']}&updated={result['updated']}",
        status_code=303,
    )


@router.post("/forwarding/monitors/{monitor_id}/mark-deployed")
def forwarding_monitor_mark_deployed(
    request: Request, monitor_id: int, csrf_token: str = Form(...)
):
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardMonitorRepository(request.app.state.database)
    monitor = repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="监控项不存在")
    if monitor["setup_status"] != "pending_setup":
        raise HTTPException(status_code=400, detail="只有待部署状态才能标记")
    repo.update(monitor_id, setup_status="awaiting_heartbeat",
                setup_marked_at=utc_now())
    return RedirectResponse("/forwarding/monitors", status_code=303)


@router.post("/forwarding/monitors/{monitor_id}/toggle")
def forwarding_monitor_toggle(
    request: Request, monitor_id: int, csrf_token: str = Form(...)
):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardMonitorRepository(request.app.state.database)
    monitor = repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="监控项不存在")
    new_status = "paused" if monitor["setup_status"] != "paused" else "active"
    repo.update(monitor_id, setup_status=new_status)
    return RedirectResponse("/forwarding/monitors", status_code=303)



# Casual, free-form small-talk variants for the Apps Script heartbeat mail.
# There is no token or fixed phrase here on purpose: the monitored account
# sends this mail directly (not via a forwarding rule), so the shared
# mailbox already sees its own address as the ``From`` header, which is
# what `_try_self_heartbeat_match` in forward_service.py keys off. Varying
# both the wording and the display name below keeps every account's mail
# from looking like the same templated bulk message.
_HEARTBEAT_CONTENT_VARIANTS = [
    {"subject": "在吗", "body": "最近怎么样呀，好久没聊了，抽空聊聊呗。"},
    {"subject": "最近还好吗", "body": "嗨，最近状态怎么样？有空一起喝杯咖啡呀。"},
    {"subject": "突然想起你", "body": "刚好想起你，最近工作顺利吗？有空叙叙旧。"},
    {"subject": "周末有空吗", "body": "周末打算干什么？如果没安排的话一起出来转转。"},
    {"subject": "好久不见", "body": "好久没联系了，最近在忙什么呢？"},
]

_HEARTBEAT_DISPLAY_NAMES = [
    "晓宇", "文博", "雅婷", "子豪", "思远",
    "佳琪", "浩然", "梦琪", "泽宇", "雨萱",
]


@router.get("/api/forwarding/monitors/{monitor_id}/script")
def forwarding_monitor_script(request: Request, monitor_id: int):
    require_user(request)
    repo = ForwardMonitorRepository(request.app.state.database)
    monitor = repo.get(monitor_id)
    if monitor is None:
        raise HTTPException(status_code=404, detail="监控项不存在")
    relay = monitor["relay_email"] or "RELAY_NOT_SET"
    # Deterministic per monitor so the same account always signs with the
    # same name (natural), while different accounts get different names.
    display_name = _HEARTBEAT_DISPLAY_NAMES[monitor_id % len(_HEARTBEAT_DISPLAY_NAMES)]
    script = (
        "function sendHeartbeat() {\n"
        f"  var relay = {json.dumps(relay)};\n"
        f"  var displayName = {json.dumps(display_name, ensure_ascii=False)};\n"
        f"  var variants = {json.dumps(_HEARTBEAT_CONTENT_VARIANTS, ensure_ascii=False)};\n"
        "  var pick = variants[Math.floor(Math.random() * variants.length)];\n"
        "  GmailApp.sendEmail(relay, pick.subject, pick.body, {name: displayName});\n"
        "}\n"
    )
    return JSONResponse({"script": script, "relay": relay, "display_name": display_name})


@router.get("/api/forwarding/monitors/{monitor_id}/events")
def forwarding_monitor_events(request: Request, monitor_id: int, limit: int = 50):
    require_user(request)
    events = ForwardMonitorEventRepository(request.app.state.database).list_by_monitor(
        monitor_id, limit=min(limit, 200)
    )
    return {"events": events}


@router.get("/forwarding/{section}", response_class=HTMLResponse)
def forwarding_placeholder(request: Request, section: str):
    guarded = _guard(request)
    if guarded: return guarded
    # "senders" and "schedules" now have dedicated routes registered above,
    # which always match first; only unresolved sections reach this catch-all.
    labels = {"metabase": "Metabase 流水"}
    if section not in labels: raise HTTPException(status_code=404, detail="页面不存在")
    return request.app.state.templates.TemplateResponse(request, "forwarding_placeholder.html", {"title": labels[section], "section": section})

@router.post("/forwarding/runs/{run_id}/pause")
def forwarding_run_pause(request: Request, run_id: int, csrf_token: str = Form(...)):
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardCheckRepository(request.app.state.database)
    run = repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="检测任务不存在")
    if run["status"] in {"sending", "waiting", "preparing"}:
        repo.update_run(run_id, status="cancelled", error_summary="已由用户暂停")
    referer = request.headers.get("referer", "")
    if f"/forwarding/runs/{run_id}" in referer:
        return RedirectResponse(f"/forwarding/runs/{run_id}", status_code=303)
    return RedirectResponse("/forwarding/tasks", status_code=303)


@router.post("/forwarding/runs/{run_id}/resume")
def forwarding_run_resume(request: Request, run_id: int, csrf_token: str = Form(...)):
    """Resume a cancelled (paused) run by resending all pending items."""
    require_user(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardCheckRepository(request.app.state.database)
    run = repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="检测任务不存在")
    if run["status"] != "cancelled":
        raise HTTPException(status_code=400, detail="只有已暂停的任务才能恢复")
    items = repo.list_items(run_id)
    pending = [item for item in items if item["send_status"] == "pending"]
    if not pending:
        raise HTTPException(status_code=400, detail="没有待发送的检测项")
    sender_repo = SenderMailboxRepository(request.app.state.database)
    sendable = {s.id: s for s in sender_repo.list(sendable_only=True)}
    if not sendable:
        raise HTTPException(status_code=400, detail="没有可用的发件邮箱")
    repo.update_run(run_id, status="preparing", error_summary="")
    try:
        request.app.state.forward_task_service.start(run_id, templates={}, senders=sendable)
    except Exception as exc:
        repo.update_run(run_id, status="failed", error_summary=str(exc)[:500])
        raise HTTPException(status_code=400, detail=f"无法恢复任务：{exc}") from exc
    return RedirectResponse(f"/forwarding/runs/{run_id}", status_code=303)


@router.post("/forwarding/runs/{run_id}/delete")
def forwarding_run_delete(request: Request, run_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardCheckRepository(request.app.state.database)
    run = repo.get_run(run_id)
    if run is None:
        raise HTTPException(status_code=404, detail="检测任务不存在")
    if run["status"] in {"preparing", "sending", "waiting"}:
        raise HTTPException(status_code=409, detail="运行中的任务请先暂停，再执行删除")
    repo.delete_run(run_id)
    return RedirectResponse("/forwarding/tasks", status_code=303)

@router.post("/forwarding/schedules")
def forwarding_schedule_create(request: Request, csrf_token: str = Form(...), name: str = Form(...), run_time: str = Form(...), target_ids: list[str] = Form(default=[]), template_mode: str = Form("rotate"), template_choice: str = Form(""), package_name: str = Form(""), scope_stages: list[str] = Form(default=[]), sender_overrides: str = Form(default="{}")):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    try:
        hour, minute = (int(value) for value in run_time.split(":", 1))
        if not (0 <= hour <= 23 and 0 <= minute <= 59):
            raise ValueError
        now = datetime.now(ZoneInfo("Asia/Shanghai"))
        next_run = now.replace(hour=hour, minute=minute, second=0, microsecond=0)
        if next_run <= now:
            next_run += timedelta(days=1)
        selected = [x.strip() for x in target_ids if x.strip()]
        stages_list = [x.strip() for x in scope_stages if x.strip()]
        if not name.strip() or (not selected and not stages_list and not package_name.strip()):
            raise ValueError
        scope = {"account_ids": selected, "package_name": package_name.strip(), "stages": stages_list}
        overrides = _parse_sender_overrides(sender_overrides)
        if overrides:
            scope["sender_overrides"] = overrides
        ForwardScheduleRepository(request.app.state.database).create(name, f"{hour:02d}:{minute:02d}", scope=scope, template_mode=template_mode, next_run_at=next_run.astimezone(ZoneInfo("UTC")).isoformat())
    except ValueError:
        schedules = ForwardScheduleRepository(request.app.state.database).list()
        stages = ("申请开发者中", "已注册开发者", "白包审核中", "白包通过", "投放阶段")
        return request.app.state.templates.TemplateResponse(request, "forwarding_schedules.html", {"schedules": schedules, "targets": [], "stages": stages, "placement_groups": PLACEMENT_MODULE_FILTERS, "scenario_options": _scenario_options(request), "llm_configured": bool(_resolve_llm_settings(request).get("api_key")), "error": "名称、执行时间、选择的账号或阶段无效", "targets_cached_at": "", "lazy_targets": True}, status_code=400)
    return RedirectResponse("/forwarding/schedules", status_code=303)

@router.post("/forwarding/schedules/{schedule_id}/toggle")
def forwarding_schedule_toggle(request: Request, schedule_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardScheduleRepository(request.app.state.database)
    schedule = repo.get(schedule_id)
    if schedule is None:
        raise HTTPException(status_code=404, detail="定时任务不存在")
    repo.set_enabled(schedule_id, not bool(schedule["enabled"]))
    return RedirectResponse("/forwarding/schedules", status_code=303)

@router.post("/forwarding/schedules/{schedule_id}/delete")
def forwarding_schedule_delete(request: Request, schedule_id: int, csrf_token: str = Form(...)):
    require_admin(request)
    from .auth import validate_csrf
    validate_csrf(request, csrf_token)
    repo = ForwardScheduleRepository(request.app.state.database)
    if repo.get(schedule_id) is None:
        raise HTTPException(status_code=404, detail="定时任务不存在")
    repo.delete(schedule_id)
    return RedirectResponse("/forwarding/schedules", status_code=303)


@router.get("/oauth/microsoft/start")
def microsoft_oauth_start(request: Request, email: str = ""):
    require_user(request)
    config = getattr(request.app.state.settings, "microsoft_oauth", None) or {}
    oauth = OAuthConfig.from_mapping(config)
    url, state = authorization_url(oauth)
    request.app.state.microsoft_oauth_state = state
    request.app.state.microsoft_oauth_email = email.strip()
    return RedirectResponse(url, status_code=307)


@router.get("/oauth/microsoft/callback", response_class=HTMLResponse)
def microsoft_oauth_callback(request: Request, code: str = "", state: str = "", error_description: str = ""):
    if error_description:
        return HTMLResponse(f"授权失败：{error_description}", status_code=400)
    expected = getattr(request.app.state, "microsoft_oauth_state", "")
    if not code or not state or state != expected:
        return HTMLResponse("授权回调无效，请重新开始授权。", status_code=400)
    config = getattr(request.app.state.settings, "microsoft_oauth", None) or {}
    oauth = OAuthConfig.from_mapping(config)
    email = getattr(request.app.state, "microsoft_oauth_email", "")
    if not email: return HTMLResponse("授权成功，但缺少发件邮箱地址。", status_code=400)
    token = exchange_code(oauth, code, client_secret=str(config.get("client_secret", "")))
    TokenStore(config.get("token_path", "local_data/microsoft_tokens.json")).save(email, token)
    return HTMLResponse("Microsoft 授权成功，token 已保存，可以关闭此页面。")


@router.get("/system/audit", response_class=HTMLResponse)
def audit_page(
    request: Request,
    action: str = "",
    result: str = "",
    page: int = Query(1, ge=1),
    page_size: int = Query(50, ge=1, le=200),
):
    guarded = _guard(request)
    if guarded:
        return guarded
    require_admin(request)
    rows, total = AuditRepository(request.app.state.database).list_entries(
        action=action,
        result=result,
        limit=page_size,
        offset=(page - 1) * page_size,
    )
    pages = ceil(total / page_size) if total else 0

    def page_url(value: int) -> str:
        return "/system/audit?" + urlencode(
            {"action": action, "result": result, "page": value, "page_size": page_size}
        )

    return request.app.state.templates.TemplateResponse(
        request,
        "audit.html",
        {
            "rows": rows,
            "total": total,
            "filters": {"action": action, "result": result},
            "pagination": {
                "previous": page_url(page - 1) if page > 1 else None,
                "next": page_url(page + 1) if page < pages else None,
            },
            "result": {"page": page, "pages": pages},
            "page": page,
            "pages": pages,
        },
    )


@router.get("/system/audit.csv")
def audit_csv(request: Request, action: str = "", result: str = ""):
    require_admin(request)
    rows, _ = AuditRepository(request.app.state.database).list_entries(
        action=action, result=result, limit=10000
    )
    exported = [
        {
            "actor": row["actor"],
            "action": row["action"],
            "target": row["target"],
            "details": row["details"],
            "result": row["result"],
            "created_at": row["created_at"],
        }
        for row in rows
    ]
    return _csv_response(exported, "dashboard-audit.csv")


@router.get("/api/overview")
def overview_api(request: Request):
    require_user(request)
    _, payload = _payload(request)
    return summarize(payload)


@router.get("/api/sources")
def sources_api(request: Request):
    require_user(request)
    snapshot, _ = _payload(request)
    return {
        "snapshot": snapshot.fetched_at if snapshot else None,
        "sources": source_catalog(),
    }


@router.get("/api/migration-preview")
def migration_preview_api(request: Request):
    require_user(request)
    _, payload = _payload(request)
    return migration_preview(payload)
