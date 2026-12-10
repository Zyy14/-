from __future__ import annotations

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import JSONResponse

from .auth import require_user, validate_csrf


router = APIRouter()


def _start(request: Request, csrf_token: str) -> JSONResponse:
    actor = require_user(request)
    validate_csrf(request, csrf_token)
    result = request.app.state.sync_service.start(actor.id)
    status_code = 202 if result.status == "running" else 200
    return JSONResponse(
        {
            "run_id": result.run_id,
            "job_id": result.run_id,
            "status": result.status,
        },
        status_code=status_code,
    )


@router.post("/sync/start")
def start_sync(request: Request, csrf_token: str = Form(...)):
    return _start(request, csrf_token)


@router.post("/api/sync/start")
def start_sync_compatibility(request: Request):
    return _start(request, request.headers.get("x-csrf-token", ""))


def _run_payload(request: Request, run_id: int) -> dict:
    require_user(request)
    try:
        run = request.app.state.sync_service.get(run_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail="同步记录不存在") from exc
    payload = run.as_dict()
    payload["job_id"] = run.id
    return payload


@router.get("/sync/{run_id}")
def sync_status(request: Request, run_id: int):
    return _run_payload(request, run_id)


@router.get("/api/sync/status/{run_id}")
def sync_status_compatibility(request: Request, run_id: int):
    return _run_payload(request, run_id)


@router.get("/system/syncs")
def sync_history(request: Request):
    require_user(request)
    return {
        "runs": [
            run.as_dict()
            for run in request.app.state.sync_service.list_recent()
        ]
    }
