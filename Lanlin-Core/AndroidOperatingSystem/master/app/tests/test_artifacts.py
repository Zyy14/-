from pathlib import Path

from fastapi.testclient import TestClient


def _client(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    from app.main import create_app
    from app.db import init_db

    init_db(tmp_path / "t.db")
    return TestClient(create_app())


def test_download_artifact_ok(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    from app import batch_store

    xlsx = tmp_path / "证件信息_测试.xlsx"
    xlsx.write_bytes(b"PK\x03\x04fake-xlsx")

    batch = batch_store.create_batch(
        name="测",
        tag="测",
        material_dir="料子资源/x",
        zip_start="t760",
        skip_compress=True,
    )
    batch_store.merge_artifact_paths(batch.id, id_info=str(xlsx))

    r = client.get(f"/api/batches/{batch.id}/artifacts/id_info")
    assert r.status_code == 200
    ct = r.headers.get("content-type", "")
    assert (
        "spreadsheet" in ct
        or "xlsx" in ct
        or ct.startswith("application/octet-stream")
        or "openxmlformats" in ct
    )
    assert r.content == b"PK\x03\x04fake-xlsx"


def test_download_artifact_missing_file(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    from app import batch_store

    batch = batch_store.create_batch(
        name="测",
        tag="测",
        material_dir="料子资源/x",
        zip_start="t760",
        skip_compress=True,
    )
    batch_store.merge_artifact_paths(
        batch.id, id_info=str(tmp_path / "gone.xlsx")
    )

    r = client.get(f"/api/batches/{batch.id}/artifacts/id_info")
    assert r.status_code == 404


def test_download_artifact_unknown_name(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    from app import batch_store

    batch = batch_store.create_batch(
        name="测",
        tag="测",
        material_dir="料子资源/x",
        zip_start="t760",
        skip_compress=True,
    )

    r = client.get(f"/api/batches/{batch.id}/artifacts/not_a_key")
    assert r.status_code == 404


def test_download_artifact_unknown_batch(tmp_path: Path, monkeypatch):
    client = _client(tmp_path, monkeypatch)
    r = client.get("/api/batches/does-not-exist/artifacts/id_info")
    assert r.status_code == 404
