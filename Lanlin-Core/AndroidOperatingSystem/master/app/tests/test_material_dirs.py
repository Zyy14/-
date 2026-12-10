from pathlib import Path

from fastapi.testclient import TestClient

from app.main import create_app
from app.material_dirs import list_material_dirs, suggest_material_dir


def test_list_and_suggest(tmp_path: Path):
    (tmp_path / "9月第一批料子").mkdir()
    (tmp_path / "9月第二批料子").mkdir()
    (tmp_path / "8月第二批次料子").mkdir()
    dirs = list_material_dirs(tmp_path)
    assert dirs == [
        "料子资源/8月第二批次料子",
        "料子资源/9月第一批料子",
        "料子资源/9月第二批料子",
    ]
    assert suggest_material_dir("9月第二批次", dirs) == "料子资源/9月第二批料子"
    assert suggest_material_dir("9月第一批", dirs) == "料子资源/9月第一批料子"
    assert suggest_material_dir("没有这批", dirs) == "料子资源/没有这批料子"


def test_material_dirs_api(tmp_path: Path, monkeypatch):
    (tmp_path / "9月第二批料子").mkdir()
    monkeypatch.setattr(
        "app.routers.batches.list_material_dirs",
        lambda: list_material_dirs(tmp_path),
    )
    monkeypatch.setattr(
        "app.routers.batches.suggest_material_dir",
        lambda name, dirs=None: suggest_material_dir(name, dirs or list_material_dirs(tmp_path)),
    )
    client = TestClient(create_app())
    r = client.get("/api/batches/material-dirs", params={"name": "9月第二批次"})
    assert r.status_code == 200
    body = r.json()
    assert "料子资源/9月第二批料子" in body["dirs"]
    assert body["suggested"] == "料子资源/9月第二批料子"
