from __future__ import annotations

import csv
import io
from math import ceil
from urllib.parse import urlencode

from fastapi import APIRouter, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response

from ..migration_preview import build_migration_preview
from ..repositories import AuditRepository
from ..sources import source_catalog
from ..status import summarize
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
