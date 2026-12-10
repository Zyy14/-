from fastapi.testclient import TestClient


def test_create_batch_api(tmp_path, monkeypatch):
    monkeypatch.setenv("BATCHES_DB", str(tmp_path / "t.db"))
    from app.main import create_app
    from app.db import init_db
    init_db(tmp_path / "t.db")
    client = TestClient(create_app())
    r = client.post("/api/batches", json={
        "name": "测试批",
        "tag": "测试批",
        "material_dir": "料子资源/x",
        "zip_start": "t760",
        "skip_compress": True,
    })
    assert r.status_code == 200
    assert r.json()["name"] == "测试批"
    r2 = client.get("/api/batches")
    assert len(r2.json()) == 1
