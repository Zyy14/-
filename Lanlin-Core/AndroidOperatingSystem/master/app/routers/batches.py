from __future__ import annotations

import asyncio
import json
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, StreamingResponse
from pydantic import BaseModel

from app import batch_store, jobs
from app.jobs import JobAlreadyRunningError
from app.models import Batch
from app.material_dirs import list_material_dirs, suggest_material_dir
from app.zip_suggest import scan_max_zip_number

router = APIRouter()

_ALLOWED_ARTIFACT_NAMES = frozenset(
    {"id_info", "query_list", "qcc_verified", "aftersales"}
)
PROJECT_ROOT = Path(__file__).resolve().parents[1]
QCC_DIR = PROJECT_ROOT / "企业查询结果"


class CreateBatchBody(BaseModel):
    name: str
    tag: str
    material_dir: str
    zip_start: str
    skip_compress: bool = False


class StartJobBody(BaseModel):
    type: str


class FillDunsBody(BaseModel):
    row: int
    duns: str


def _sse(event: str, data: str) -> str:
    return f"event: {event}\ndata: {data}\n\n"


def _sync_batches(batches: list[Batch]) -> list[Batch]:
    from app.duns_board import sync_duns_prep

    out: list[Batch] = []
    for b in batches:
        if b.prep_status.get("qcc_import") == "done" or b.artifact_paths.get(
            "qcc_verified"
        ):
            try:
                sync_duns_prep(b.id)
            except Exception:
                pass
        refreshed = batch_store.get_batch(b.id)
        out.append(refreshed or b)
    return out


@router.get("/batches", response_model=list[Batch])
def list_batches() -> list[Batch]:
    return _sync_batches(batch_store.list_batches())


@router.get("/batches/duns-board")
def duns_board(batch_id: str | None = None) -> dict:
    from app.duns_board import snapshot

    return snapshot(batch_id)


@router.get("/batches/next-zip-start")
def next_zip_start() -> dict:
    """Suggest next --start from max GGT/GG number under 压缩zip/."""
    return scan_max_zip_number()


@router.get("/batches/material-dirs")
def material_dirs(name: str = "") -> dict:
    """List 料子资源 folders and suggest one matching the batch name."""
    dirs = list_material_dirs()
    return {
        "dirs": dirs,
        "suggested": suggest_material_dir(name, dirs),
    }


@router.get("/batches/duns-screenshots")
def duns_screenshots(company: str = "") -> dict:
    """按公司名列出错误截图（须在 /batches/{id} 之前注册）。"""
    from app.duns_board import find_screenshots

    files = find_screenshots(company)
    return {"company": company, "files": files, "count": len(files)}


@router.get("/batches/duns-screenshots/{filename}")
def duns_screenshot_file(filename: str):
    from app.duns_board import resolve_screenshot_file

    try:
        path = resolve_screenshot_file(filename)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return FileResponse(path, media_type="image/png", filename=path.name)


@router.get("/batches/duns-remote-form-meta")
def duns_remote_form_meta() -> dict:
    """国家/省份下拉（须在 /batches/{id} 之前）。"""
    from app.duns_remote import form_meta

    return form_meta()


@router.post("/batches/duns-open-browser")
def duns_open_browser() -> dict:
    from app.duns_board import open_manual_browser

    try:
        return open_manual_browser()
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.post("/batches/{id}/finish-prep")
def finish_prep_stage(id: str) -> dict:
    from app.workbook import finish_prep

    try:
        return finish_prep(id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")


@router.get("/batches/{id}/workbook")
def batch_workbook(id: str, filter: str = "all") -> dict:
    from app.workbook import read_workbook

    allowed = {
        "all",
        "usable",
        "got",
        "anomaly",
        "manual",
        "skipped",
        "pending",
    }
    if filter not in allowed:
        raise HTTPException(status_code=400, detail=f"filter 须为 {sorted(allowed)}")
    try:
        return read_workbook(id, filter_key=filter)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/batches/{id}/workbook/export-got")
def export_got(id: str):
    from app.workbook import export_got_xlsx

    try:
        path = export_got_xlsx(id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    batch = batch_store.get_batch(id)
    name = f"已获编码_{(batch.name if batch else id)}.xlsx"
    return FileResponse(
        path,
        filename=name,
        media_type=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
    )


@router.post("/batches", response_model=Batch)
def create_batch(body: CreateBatchBody) -> Batch:
    return batch_store.create_batch(
        name=body.name,
        tag=body.tag,
        material_dir=body.material_dir,
        zip_start=body.zip_start,
        skip_compress=body.skip_compress,
    )


@router.get("/batches/{id}", response_model=Batch)
def get_batch(id: str) -> Batch:
    batch = batch_store.get_batch(id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    synced = _sync_batches([batch])
    return synced[0]


@router.get("/batches/{id}/artifacts/{name}")
def download_artifact(id: str, name: str) -> FileResponse:
    if name not in _ALLOWED_ARTIFACT_NAMES:
        raise HTTPException(status_code=404, detail="Artifact not found")
    batch = batch_store.get_batch(id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    path_str = batch.artifact_paths.get(name)
    if not path_str:
        raise HTTPException(status_code=404, detail="Artifact not found")
    path = Path(path_str)
    if not path.is_file():
        raise HTTPException(status_code=404, detail="Artifact file missing")
    return FileResponse(
        path,
        filename=path.name,
        media_type=(
            "application/vnd.openxmlformats-officedocument"
            ".spreadsheetml.sheet"
        ),
    )


@router.post("/batches/{id}/upload-qcc")
async def upload_qcc(
    id: str,
    basic: UploadFile = File(...),
    risk: UploadFile = File(...),
) -> dict:
    batch = batch_store.get_batch(id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    QCC_DIR.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    basic_path = QCC_DIR / f"企业基础工商信息_{batch.tag}_{ts}.xlsx"
    risk_path = QCC_DIR / f"风险排查_{batch.tag}_{ts}.xlsx"
    for src, dest in ((basic, basic_path), (risk, risk_path)):
        data = await src.read()
        dest.write_bytes(data)
    try:
        result = jobs.run_qcc_import(id, basic_path, risk_path)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    refreshed = batch_store.get_batch(id)
    return {
        "ok": True,
        **result,
        "batch": refreshed.model_dump() if refreshed else None,
    }


@router.post("/batches/{id}/aftersales")
def create_aftersales(id: str) -> dict:
    try:
        result = jobs.generate_aftersales(id)
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=500, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    refreshed = batch_store.get_batch(id)
    return {
        "ok": True,
        **result,
        "batch": refreshed.model_dump() if refreshed else None,
    }


@router.get("/batches/{id}/prep-summary")
def batch_prep_summary(id: str) -> dict:
    from app.duns_board import prep_summary

    try:
        return prep_summary(id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")


@router.post("/batches/{id}/duns-retry-anomalies")
def duns_retry_anomalies(id: str) -> dict:
    """清异常行状态并启动保活续跑。"""
    from app.duns_board import reset_anomalies_for_retry

    try:
        reset = reset_anomalies_for_retry(id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))

    if reset["reset"] == 0:
        return {"ok": True, "started": False, **reset, "message": "没有可重跑的异常行"}

    try:
        job_id = jobs.start_duns_job(id)
    except JobAlreadyRunningError:
        raise HTTPException(status_code=409, detail="邓白氏任务已在跑，请稍后再试")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    return {"ok": True, "started": True, "job_id": job_id, **reset}


@router.get("/batches/{id}/duns-manual")
def duns_manual(id: str) -> dict:
    from app.duns_board import list_manual_rows

    try:
        rows = list_manual_rows(id)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    return {"rows": rows, "count": len(rows)}


@router.post("/batches/{id}/duns-fill")
def duns_fill(id: str, body: FillDunsBody) -> dict:
    from app.duns_board import fill_duns

    try:
        return fill_duns(id, body.row, body.duns)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


@router.get("/batches/{id}/duns-remote-prefill")
def duns_remote_prefill(id: str, row: int) -> dict:
    from app.duns_remote import prefill_row

    try:
        return prefill_row(id, row)
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))


class RemoteDunsBody(BaseModel):
    row: int | None = None
    公司中文名: str = ""
    公司英文名: str = ""
    公司地址: str = ""
    城市: str = ""
    省份: str = ""
    邮政编码: str = ""
    国家地区: str = "China mainland"


@router.post("/batches/{id}/duns-remote-apply")
def duns_remote_apply(id: str, body: RemoteDunsBody) -> dict:
    from app.duns_remote import submit_remote_apply

    try:
        return submit_remote_apply(id, body.model_dump())
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except RuntimeError as exc:
        raise HTTPException(status_code=409, detail=str(exc))


@router.post("/batches/{id}/jobs")
def start_job(id: str, body: StartJobBody) -> dict:
    if body.type not in {"ocr", "duns"}:
        raise HTTPException(status_code=400, detail="Unsupported job type")
    batch = batch_store.get_batch(id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")
    try:
        if body.type == "duns":
            job_id = jobs.start_duns_job(id)
        else:
            job_id = jobs.start_ocr_job(id)
    except JobAlreadyRunningError:
        raise HTTPException(status_code=409, detail="A job is already running")
    except FileNotFoundError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    except KeyError:
        raise HTTPException(status_code=404, detail="Batch not found")
    return {"job_id": job_id, "type": body.type}


@router.get("/batches/{id}/events")
async def batch_events(id: str) -> StreamingResponse:
    batch = batch_store.get_batch(id)
    if batch is None:
        raise HTTPException(status_code=404, detail="Batch not found")

    queue: asyncio.Queue = asyncio.Queue()
    jobs.subscribe(id, queue)

    async def gen():
        try:
            yield _sse(
                "status",
                json.dumps(batch.model_dump(), ensure_ascii=False, default=str),
            )
            while True:
                msg = await queue.get()
                yield _sse(msg["event"], msg["data"])
        finally:
            jobs.unsubscribe(id, queue)

    return StreamingResponse(
        gen(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
