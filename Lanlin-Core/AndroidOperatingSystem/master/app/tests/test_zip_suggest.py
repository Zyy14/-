from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.zip_suggest import scan_max_zip_number


def test_scan_max_zip_number(tmp_path: Path):
    (tmp_path / "GGT-1409.zip").write_bytes(b"x")
    (tmp_path / "GGT-1000-张三.zip").write_bytes(b"x")
    (tmp_path / "无关文件夹").mkdir()
    out = scan_max_zip_number(tmp_path, material_root=tmp_path / "empty_mats")
    assert out["max_seen"] == 1409
    assert out["zip_start"] == "t1410"
    assert out["count"] == 2


def test_scan_includes_material_folders(tmp_path: Path):
    zips = tmp_path / "zips"
    mats = tmp_path / "mats"
    zips.mkdir()
    person = mats / "某批" / "GGT-1500-严俊"
    person.mkdir(parents=True)
    out = scan_max_zip_number(zips, material_root=mats)
    assert out["max_seen"] == 1500
    assert out["zip_start"] == "t1501"


def test_scan_empty_dir(tmp_path: Path):
    out = scan_max_zip_number(tmp_path, material_root=tmp_path / "nope")
    assert out["max_seen"] == 0
    assert out["zip_start"] == "t1"


def test_next_zip_start_api(tmp_path: Path, monkeypatch):
    (tmp_path / "GGT-999.zip").write_bytes(b"x")
    monkeypatch.setattr(
        "app.routers.batches.scan_max_zip_number",
        lambda zip_dir=None: scan_max_zip_number(tmp_path),
    )
    client = TestClient(create_app())
    r = client.get("/api/batches/next-zip-start")
    assert r.status_code == 200
    assert r.json()["zip_start"] == "t1000"
    assert r.json()["max_seen"] == 999
