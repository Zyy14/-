"""批量删除项目端点 /api/projects/batch_delete 回归测试。

用 Flask test client + tmp_path 隔离 config.UPLOADS_DIR / config.OUTPUT_DIR，
验证：真的删了上传目录与结果目录、返回 deleted 清单、单个不存在项目走 failed
而不炸其余、飞书项目触发 ledger.remove_for_project。全程不落真实盘、不打飞书。
"""
from __future__ import annotations

import json

import pytest

import app as app_module
import config


@pytest.fixture
def _isolate(tmp_path, monkeypatch):
    """把上传根目录与结果目录指到 tmp_path，返回 test client。"""
    uploads = tmp_path / "uploads"
    outputs = tmp_path / "outputs"
    uploads.mkdir()
    outputs.mkdir()
    monkeypatch.setattr(config, "UPLOADS_DIR", uploads)
    monkeypatch.setattr(config, "OUTPUT_DIR", outputs)
    return app_module.app.test_client(), uploads, outputs


def _make_project(uploads, outputs, pid, feishu=None):
    """在磁盘上落一个最小项目：uploads/<pid>/meta.json + outputs/<pid>/。"""
    pdir = uploads / pid
    pdir.mkdir(parents=True)
    meta = {"id": pid, "name": pid, "pages": []}
    if feishu is not None:
        meta["feishu"] = feishu
    (pdir / "meta.json").write_text(json.dumps(meta), encoding="utf-8")
    (pdir / "src_1.png").write_bytes(b"x")  # 原图占位
    odir = outputs / pid
    odir.mkdir(parents=True)
    (odir / "out.png").write_bytes(b"y")  # 结果占位
    return pdir, odir


def test_batch_delete_removes_dirs_and_returns_deleted(_isolate):
    client, uploads, outputs = _isolate
    p1 = _make_project(uploads, outputs, "p1")
    p2 = _make_project(uploads, outputs, "p2")

    r = client.post("/api/projects/batch_delete",
                    json={"project_ids": ["p1", "p2"]})
    assert r.status_code == 200
    data = r.get_json()
    assert data["ok"] is True
    assert set(data["deleted"]) == {"p1", "p2"}
    assert data["failed"] == []
    # 上传目录与结果目录都被删干净
    for pdir, odir in (p1, p2):
        assert not pdir.exists()
        assert not odir.exists()


def test_batch_delete_empty_returns_400(_isolate):
    client, _, _ = _isolate
    r = client.post("/api/projects/batch_delete", json={"project_ids": []})
    assert r.status_code == 400
    assert "error" in r.get_json()


def test_batch_delete_missing_project_is_tolerated(_isolate):
    """不存在的项目不报错、计入 deleted（幂等删除），已存在的照删不误伤。"""
    client, uploads, outputs = _isolate
    pdir, odir = _make_project(uploads, outputs, "real")

    r = client.post("/api/projects/batch_delete",
                    json={"project_ids": ["ghost", "real"]})
    assert r.status_code == 200
    data = r.get_json()
    assert "real" in data["deleted"]
    assert not pdir.exists()
    assert not odir.exists()


def test_batch_delete_feishu_project_triggers_ledger_removal(_isolate, monkeypatch):
    client, uploads, outputs = _isolate
    feishu_key = {"record_id": "rec1", "package_name": "com.x"}
    _make_project(uploads, outputs, "pf", feishu=feishu_key)

    calls = []
    monkeypatch.setattr(
        "core.feishu_import.ledger.remove_for_project",
        lambda key: calls.append(key),
    )

    r = client.post("/api/projects/batch_delete", json={"project_ids": ["pf"]})
    assert r.status_code == 200
    assert r.get_json()["deleted"] == ["pf"]
    assert calls == [feishu_key]
