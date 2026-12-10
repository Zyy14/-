import time
from pathlib import Path

from fastapi.testclient import TestClient


FAKE_MAIN = """\
import sys
print("ocr start", flush=True)
print("processing folder", flush=True)
print("ocr done", flush=True)
sys.exit(0)
"""


def _wait_ocr_status(batch_id: str, status: str, timeout: float = 5.0):
    from app import batch_store

    deadline = time.time() + timeout
    last = None
    while time.time() < deadline:
        last = batch_store.get_batch(batch_id)
        if last is not None and last.prep_status.get("ocr") == status:
            return last
        time.sleep(0.05)
    return last


def _wait_ocr_done(batch_id: str, timeout: float = 5.0):
    return _wait_ocr_status(batch_id, "done", timeout)


def test_start_ocr_job_writes_log_and_marks_done(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))

    fake_main = tmp_path / "fake_main.py"
    fake_main.write_text(FAKE_MAIN, encoding="utf-8")

    from app import jobs
    from app.db import init_db
    from app.main import create_app

    monkeypatch.setattr(jobs, "MAIN_PY", fake_main)
    monkeypatch.setattr(jobs, "OUTPUT_DIR", tmp_path / "output")
    (tmp_path / "output").mkdir()

    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    created = client.post(
        "/api/batches",
        json={
            "name": "OCR测试批",
            "tag": "ocr-fake",
            "material_dir": "料子资源/x",
            "zip_start": "t760",
            "skip_compress": True,
        },
    )
    assert created.status_code == 200
    batch_id = created.json()["id"]

    r = client.post(f"/api/batches/{batch_id}/jobs", json={"type": "ocr"})
    assert r.status_code == 200

    batch = _wait_ocr_done(batch_id)
    assert batch is not None
    assert batch.prep_status["ocr"] == "done"

    log_dir = tmp_path / "logs" / batch_id
    logs = list(log_dir.glob("*.log"))
    assert logs, "expected a job log file"
    assert logs[0].read_text(encoding="utf-8").strip()


def test_start_job_rejects_unknown_type(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))

    from app.db import init_db
    from app.main import create_app

    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    created = client.post(
        "/api/batches",
        json={
            "name": "批",
            "tag": "批",
            "material_dir": "料子资源/x",
            "zip_start": "t760",
        },
    )
    batch_id = created.json()["id"]
    r = client.post(f"/api/batches/{batch_id}/jobs", json={"type": "not-a-job"})
    assert r.status_code == 400


def test_start_job_unknown_batch_404(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))

    from app.db import init_db
    from app.main import create_app

    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    r = client.post("/api/batches/does-not-exist/jobs", json={"type": "ocr"})
    assert r.status_code == 404
    assert r.json()["detail"] == "Batch not found"


def test_second_ocr_job_returns_409(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))

    gate = tmp_path / "release.gate"
    fake_main = tmp_path / "fake_main.py"
    fake_main.write_text(
        "import time\n"
        "from pathlib import Path\n"
        "print('started', flush=True)\n"
        f"gate = Path(r'{gate}')\n"
        "for _ in range(200):\n"
        "    if gate.exists():\n"
        "        break\n"
        "    time.sleep(0.05)\n"
        "print('done', flush=True)\n",
        encoding="utf-8",
    )

    from app import jobs
    from app.db import init_db
    from app.main import create_app

    monkeypatch.setattr(jobs, "MAIN_PY", fake_main)
    monkeypatch.setattr(jobs, "OUTPUT_DIR", tmp_path / "output")
    (tmp_path / "output").mkdir()

    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    batch_id = client.post(
        "/api/batches",
        json={
            "name": "锁测试",
            "tag": "ocr-lock",
            "material_dir": "料子资源/x",
            "zip_start": "t760",
        },
    ).json()["id"]

    first = client.post(f"/api/batches/{batch_id}/jobs", json={"type": "ocr"})
    assert first.status_code == 200
    second = client.post(f"/api/batches/{batch_id}/jobs", json={"type": "ocr"})
    assert second.status_code == 409

    gate.write_text("go", encoding="utf-8")
    batch = _wait_ocr_done(batch_id)
    assert batch is not None
    assert batch.prep_status["ocr"] == "done"


def test_build_ocr_command_flags():
    from app import jobs

    with_start = jobs.build_ocr_command("料子资源/x", "tag", "t760", False)
    assert "--dir" in with_start
    assert "--tag" in with_start
    assert "--start" in with_start
    assert "t760" in with_start
    assert "--yes" in with_start
    assert "--skip-compress" not in with_start

    skipped = jobs.build_ocr_command("料子资源/x", "tag", "t760", True)
    assert "--skip-compress" in skipped
    assert "--start" not in skipped
    assert "--yes" in skipped


def test_events_unknown_batch_404(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))

    from app.db import init_db
    from app.main import create_app

    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    missing = client.get("/api/batches/does-not-exist/events")
    assert missing.status_code == 404
    assert missing.json()["detail"] == "Batch not found"


def test_subscribe_broadcast_delivers_event():
    import asyncio

    from app import jobs

    async def run():
        queue: asyncio.Queue = asyncio.Queue()
        jobs.subscribe("batch-sse", queue)
        try:
            jobs.broadcast("batch-sse", "log", {"line": "hello"})
            msg = await asyncio.wait_for(queue.get(), timeout=1)
        finally:
            jobs.unsubscribe("batch-sse", queue)
        assert msg["event"] == "log"
        assert "hello" in msg["data"]

    asyncio.run(run())


def test_ocr_success_scans_artifacts(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))

    fake_main = tmp_path / "fake_main.py"
    fake_main.write_text(FAKE_MAIN, encoding="utf-8")
    output = tmp_path / "output"
    output.mkdir()
    id_info = output / "证件信息_ocr-art_20260101_000000.xlsx"
    query_list = output / "待查询企业_ocr-art_20260101_000000.xlsx"
    id_info.write_bytes(b"id")
    query_list.write_bytes(b"q")

    from app import jobs
    from app.db import init_db
    from app.main import create_app

    monkeypatch.setattr(jobs, "MAIN_PY", fake_main)
    monkeypatch.setattr(jobs, "OUTPUT_DIR", output)

    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    batch_id = client.post(
        "/api/batches",
        json={
            "name": "产物批",
            "tag": "ocr-art",
            "material_dir": "料子资源/x",
            "zip_start": "t760",
            "skip_compress": True,
        },
    ).json()["id"]

    r = client.post(f"/api/batches/{batch_id}/jobs", json={"type": "ocr"})
    assert r.status_code == 200
    batch = _wait_ocr_done(batch_id)
    assert batch is not None
    assert batch.prep_status["ocr"] == "done"
    assert batch.prep_status["query_list"] == "done"
    assert batch.artifact_paths["id_info"] == str(id_info)
    assert batch.artifact_paths["query_list"] == str(query_list)


def test_ocr_failure_broadcasts_status_with_failed(tmp_path: Path, monkeypatch):
    import asyncio
    import json

    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))

    fake_main = tmp_path / "fake_main.py"
    fake_main.write_text(
        "import sys\nprint('ocr boom', flush=True)\nsys.exit(1)\n",
        encoding="utf-8",
    )

    from app import jobs
    from app.db import init_db
    from app.main import create_app

    monkeypatch.setattr(jobs, "MAIN_PY", fake_main)
    monkeypatch.setattr(jobs, "OUTPUT_DIR", tmp_path / "output")
    (tmp_path / "output").mkdir()

    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    batch_id = client.post(
        "/api/batches",
        json={
            "name": "失败批",
            "tag": "ocr-fail",
            "material_dir": "料子资源/x",
            "zip_start": "t760",
        },
    ).json()["id"]

    async def run():
        queue: asyncio.Queue = asyncio.Queue()
        jobs.subscribe(batch_id, queue)
        try:
            r = client.post(f"/api/batches/{batch_id}/jobs", json={"type": "ocr"})
            assert r.status_code == 200
            batch = await asyncio.to_thread(_wait_ocr_status, batch_id, "failed")
            assert batch is not None
            assert batch.prep_status["ocr"] == "failed"

            found_failed_status = False
            deadline = time.time() + 1.0
            while time.time() < deadline:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=0.2)
                except TimeoutError:
                    break
                if msg["event"] != "status":
                    continue
                data = json.loads(msg["data"])
                if data.get("prep_status", {}).get("ocr") == "failed":
                    found_failed_status = True
                    break
            assert found_failed_status, "expected status event with ocr=failed"
        finally:
            jobs.unsubscribe(batch_id, queue)

    asyncio.run(run())
