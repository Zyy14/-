from __future__ import annotations

import asyncio
import json
import os
import subprocess
import threading
import uuid
from datetime import datetime
from pathlib import Path
from typing import Any

from app import batch_store

PROJECT_ROOT = Path(__file__).resolve().parents[1]
PYTHON_BIN = PROJECT_ROOT / "venv" / "bin" / "python"
MAIN_PY = PROJECT_ROOT / "main.py"
LOGS_DIR = PROJECT_ROOT / "data" / "logs"
OUTPUT_DIR = PROJECT_ROOT / "output"
DUNS_DIR = Path("/Users/yangyuxin/Desktop/邓白氏查询")
DUNS_PYTHON = DUNS_DIR / "venv" / "bin" / "python"
DUNS_SCRIPT = DUNS_DIR / "duns_auto_apply.py"

_job_lock = threading.Lock()
_subscribers: dict[str, list[tuple[asyncio.AbstractEventLoop, asyncio.Queue]]] = {}
_sub_lock = threading.Lock()


class JobAlreadyRunningError(Exception):
    pass


def logs_root() -> Path:
    env = os.environ.get("BATCH_LOGS_DIR")
    if env:
        return Path(env)
    return LOGS_DIR


def build_ocr_command(
    material_dir: str,
    tag: str,
    zip_start: str,
    skip_compress: bool,
) -> list[str]:
    cmd = [str(PYTHON_BIN), str(MAIN_PY), "--dir", material_dir, "--tag", tag]
    if skip_compress:
        cmd.append("--skip-compress")
    else:
        cmd.extend(["--start", zip_start])
    cmd.append("--yes")
    return cmd


def subscribe(batch_id: str, queue: asyncio.Queue) -> None:
    loop = asyncio.get_running_loop()
    with _sub_lock:
        _subscribers.setdefault(batch_id, []).append((loop, queue))


def unsubscribe(batch_id: str, queue: asyncio.Queue) -> None:
    with _sub_lock:
        items = _subscribers.get(batch_id, [])
        _subscribers[batch_id] = [(loop, q) for loop, q in items if q is not queue]
        if not _subscribers[batch_id]:
            _subscribers.pop(batch_id, None)


def broadcast(batch_id: str, event: str, data: Any) -> None:
    payload = data if isinstance(data, str) else json.dumps(data, ensure_ascii=False, default=str)
    msg = {"event": event, "data": payload}
    with _sub_lock:
        targets = list(_subscribers.get(batch_id, []))
    for loop, queue in targets:
        loop.call_soon_threadsafe(queue.put_nowait, msg)


def start_ocr_job(batch_id: str) -> str:
    acquired = _job_lock.acquire(blocking=False)
    if not acquired:
        raise JobAlreadyRunningError("A job is already running")
    job_id = str(uuid.uuid4())
    thread = threading.Thread(
        target=_ocr_worker,
        args=(batch_id, job_id),
        daemon=True,
        name=f"ocr-{job_id}",
    )
    thread.start()
    return job_id


def duns_process_running() -> bool:
    from app.duns_board import duns_alive

    return duns_alive()


def start_duns_job(batch_id: str) -> str:
    """Detach duns_auto_apply so it survives API restarts; Chrome 填表会开很久。"""
    if duns_process_running():
        raise JobAlreadyRunningError("A job is already running")
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = (batch.artifact_paths or {}).get("qcc_verified") or ""
    if not excel or not Path(excel).is_file():
        raise FileNotFoundError("缺少外部验证表，请先回填企查查")
    if not DUNS_SCRIPT.is_file() or not DUNS_PYTHON.is_file():
        raise FileNotFoundError(f"邓白氏脚本不存在: {DUNS_SCRIPT}")

    job_id = str(uuid.uuid4())
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    log_path = OUTPUT_DIR / f"duns_run_{batch.tag}_{ts}.log"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(DUNS_PYTHON),
        "-u",
        str(PROJECT_ROOT / "scripts" / "run_duns_resume.py"),
    ]
    env = os.environ.copy()
    env["DUNS_EXCEL"] = excel
    env["PYTHONUNBUFFERED"] = "1"
    log_file = log_path.open("w", encoding="utf-8")
    subprocess.Popen(
        cmd,
        cwd=str(DUNS_DIR),
        stdout=log_file,
        stderr=subprocess.STDOUT,
        start_new_session=True,
        env=env,
    )
    _merge_prep(batch_id, duns="running", duns_progress=0)
    _merge_artifacts(batch_id, duns_log=str(log_path), qcc_verified=excel)
    return job_id


def _merge_prep(batch_id: str, **updates: Any) -> None:
    try:
        batch_store.merge_prep_status(batch_id, **updates)
    except KeyError:
        return


def _merge_artifacts(batch_id: str, **updates: Any) -> None:
    try:
        batch_store.merge_artifact_paths(batch_id, **updates)
    except KeyError:
        return


def _scan_artifacts(tag: str) -> dict[str, str]:
    found: dict[str, str] = {}
    id_matches = sorted(OUTPUT_DIR.glob(f"证件信息_{tag}_*.xlsx"))
    # 外部验证表也匹配 证件信息_外部验证_{tag}_*
    verified = sorted(OUTPUT_DIR.glob(f"证件信息_外部验证_{tag}_*.xlsx"))
    query_matches = sorted(OUTPUT_DIR.glob(f"待查询企业_{tag}_*.xlsx"))
    after_matches = sorted(OUTPUT_DIR.glob(f"售后异常_{tag}_*.xlsx"))
    # id_info 优先用非外部验证的证件信息表
    plain_id = [p for p in id_matches if "外部验证" not in p.name]
    if plain_id:
        found["id_info"] = str(plain_id[-1])
    elif id_matches:
        found["id_info"] = str(id_matches[-1])
    if verified:
        found["qcc_verified"] = str(verified[-1])
    if query_matches:
        found["query_list"] = str(query_matches[-1])
    if after_matches:
        found["aftersales"] = str(after_matches[-1])
    return found


def run_qcc_import(
    batch_id: str,
    basic_path: Path,
    risk_path: Path,
) -> dict[str, Any]:
    """同步跑 import_external_result，写回 qcc_verified / aftersales。"""
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = (batch.artifact_paths or {}).get("id_info") or ""
    if not excel or not Path(excel).is_file():
        raise FileNotFoundError("缺少证件信息表，请先跑 OCR")

    _merge_prep(batch_id, qcc_import="running")
    out_dir = OUTPUT_DIR
    out_dir.mkdir(parents=True, exist_ok=True)
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = out_dir / f"证件信息_外部验证_{batch.tag}_{ts}.xlsx"
    cmd = [
        str(PYTHON_BIN),
        str(PROJECT_ROOT / "import_external_result.py"),
        "--excel",
        excel,
        "--basic",
        str(basic_path),
        "--risk",
        str(risk_path),
        "--output",
        str(output),
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        _merge_prep(batch_id, qcc_import="failed")
        raise RuntimeError(proc.stdout[-800:] or proc.stderr[-800:] or "企查查回填失败")

    artifacts = _scan_artifacts(batch.tag)
    if output.is_file():
        artifacts["qcc_verified"] = str(output)
    # 售后表可能刚生成
    after = sorted(OUTPUT_DIR.glob(f"售后异常_{batch.tag}_*.xlsx"))
    if after:
        artifacts["aftersales"] = str(after[-1])
    _merge_artifacts(batch_id, **artifacts)
    prep: dict[str, Any] = {"qcc_import": "done"}
    if artifacts.get("aftersales"):
        prep["aftersales"] = "done"
    _merge_prep(batch_id, **prep)
    return {
        "qcc_verified": artifacts.get("qcc_verified", ""),
        "aftersales": artifacts.get("aftersales", ""),
        "log": (proc.stdout or "")[-500:],
    }


def generate_aftersales(batch_id: str) -> dict[str, Any]:
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        raise KeyError(batch_id)
    excel = (
        (batch.artifact_paths or {}).get("qcc_verified")
        or (batch.artifact_paths or {}).get("id_info")
        or ""
    )
    if not excel or not Path(excel).is_file():
        raise FileNotFoundError("缺少总表，请先 OCR / 企查查回填")

    try:
        from finalize_usable import finalize_usable_flags

        finalize_usable_flags(excel)
    except Exception:
        pass

    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    output = OUTPUT_DIR / f"售后异常_{batch.tag}_{ts}.xlsx"
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(PYTHON_BIN),
        str(PROJECT_ROOT / "export_aftersales.py"),
        "--excel",
        excel,
        "--tag",
        batch.tag,
        "--output",
        str(output),
    ]
    proc = subprocess.run(
        cmd,
        cwd=str(PROJECT_ROOT),
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0 or not output.is_file():
        raise RuntimeError(proc.stdout[-500:] or proc.stderr[-500:] or "导出售后失败")
    _merge_artifacts(batch_id, aftersales=str(output))
    _merge_prep(batch_id, aftersales="done")
    # 粗算行数：文件存在即 ok
    return {"aftersales": str(output), "log": (proc.stdout or "").strip()}


def _progress_from_lines(n: int) -> int:
    if n <= 0:
        return 0
    return min(95, n)


def _broadcast_failed(batch_id: str, message: str) -> None:
    _merge_prep(batch_id, ocr="failed")
    failed_batch = batch_store.get_batch(batch_id)
    if failed_batch is not None:
        broadcast(batch_id, "status", failed_batch.model_dump())
    broadcast(batch_id, "error", {"message": message})


def _ocr_worker(batch_id: str, job_id: str) -> None:
    try:
        _run_ocr(batch_id, job_id)
    except Exception as exc:
        _broadcast_failed(batch_id, str(exc))
    finally:
        _job_lock.release()


def _run_ocr(batch_id: str, job_id: str) -> None:
    batch = batch_store.get_batch(batch_id)
    if batch is None:
        broadcast(batch_id, "error", {"message": "Batch not found"})
        return

    _merge_prep(batch_id, ocr="running", ocr_progress=0)
    updated = batch_store.get_batch(batch_id)
    if updated is not None:
        broadcast(batch_id, "status", updated.model_dump())
    broadcast(batch_id, "progress", {"ocr_progress": 0})

    log_path = logs_root() / batch_id / f"{job_id}.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    cmd = build_ocr_command(
        batch.material_dir,
        batch.tag,
        batch.zip_start,
        batch.skip_compress,
    )

    line_count = 0
    with log_path.open("w", encoding="utf-8") as log_file:
        proc = subprocess.Popen(
            cmd,
            cwd=str(PROJECT_ROOT),
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )
        assert proc.stdout is not None
        for line in proc.stdout:
            log_file.write(line)
            log_file.flush()
            line_count += 1
            progress = _progress_from_lines(line_count)
            _merge_prep(batch_id, ocr="running", ocr_progress=progress)
            broadcast(batch_id, "log", {"line": line.rstrip("\n")})
            broadcast(batch_id, "progress", {"ocr_progress": progress})
        returncode = proc.wait()

    if returncode != 0:
        _broadcast_failed(batch_id, f"OCR exited with {returncode}")
        return

    artifacts = _scan_artifacts(batch.tag)
    if artifacts:
        _merge_artifacts(batch_id, **artifacts)

    prep_updates: dict[str, Any] = {"ocr": "done", "ocr_progress": 100}
    if "query_list" in artifacts:
        prep_updates["query_list"] = "done"
    _merge_prep(batch_id, **prep_updates)

    done_batch = batch_store.get_batch(batch_id)
    payload = done_batch.model_dump() if done_batch is not None else {"ok": True}
    broadcast(batch_id, "status", payload)
    broadcast(batch_id, "done", payload)
