from pathlib import Path

from fastapi.testclient import TestClient


def _setup(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    monkeypatch.setenv("BATCH_LOGS_DIR", str(tmp_path / "logs"))
    from app.db import init_db
    from app.main import create_app

    init_db(tmp_path / "t.db")
    return TestClient(create_app()), tmp_path / "logs"


def test_list_logs_and_filter_by_batch(tmp_path: Path, monkeypatch):
    client, logs_dir = _setup(tmp_path, monkeypatch)
    from app import batch_store

    a = batch_store.create_batch(
        name="批次甲",
        tag="甲",
        material_dir="料子资源/a",
        zip_start="t760",
    )
    b = batch_store.create_batch(
        name="批次乙",
        tag="乙",
        material_dir="料子资源/b",
        zip_start="t761",
    )

    log_a = logs_dir / a.id / "job-a.log"
    log_b = logs_dir / b.id / "job-b.log"
    log_a.parent.mkdir(parents=True)
    log_b.parent.mkdir(parents=True)
    lines_a = [f"a-line-{i}" for i in range(25)]
    log_a.write_text("\n".join(lines_a) + "\n", encoding="utf-8")
    log_b.write_text("b-only\nb-second\n", encoding="utf-8")

    all_logs = client.get("/api/logs")
    assert all_logs.status_code == 200
    items = all_logs.json()
    assert len(items) == 2
    by_job = {item["job_id"]: item for item in items}

    assert by_job["job-a"]["batch_id"] == a.id
    assert by_job["job-a"]["batch_name"] == "批次甲"
    assert by_job["job-a"]["path"] == str(log_a)
    assert isinstance(by_job["job-a"]["mtime"], (int, float))
    assert by_job["job-a"]["preview_tail"].splitlines() == lines_a[-20:]

    assert by_job["job-b"]["batch_id"] == b.id
    assert by_job["job-b"]["batch_name"] == "批次乙"
    assert by_job["job-b"]["path"] == str(log_b)
    assert by_job["job-b"]["preview_tail"].splitlines() == ["b-only", "b-second"]

    filtered = client.get("/api/logs", params={"batch_id": a.id})
    assert filtered.status_code == 200
    only_a = filtered.json()
    assert len(only_a) == 1
    assert only_a[0]["batch_id"] == a.id
    assert only_a[0]["job_id"] == "job-a"
    assert only_a[0]["batch_name"] == "批次甲"
