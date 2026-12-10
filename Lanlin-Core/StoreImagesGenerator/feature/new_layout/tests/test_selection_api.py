"""选套接口测试（生成器 Tab：confirm / clear / get）。

用 Flask test client 覆盖 confirm→get 往返、clear 后 get 返回 null、
confirm 传不存在的 batch/variant 报 4xx。落盘走真实 project_store，
OUTPUT_DIR 指向临时目录隔离。
"""
from __future__ import annotations

from PIL import Image
import pytest

import config
import app as appmod


@pytest.fixture
def tmp_outputs(tmp_path, monkeypatch):
    """把 OUTPUT_DIR 指向临时目录，隔离选套落盘与产出图扫描。"""
    root = tmp_path / "outputs"
    root.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", root)
    return root


def _make_variant(root, pid, batch, variant, pages=(1, 2, 3, 4)):
    """在 outputs/<pid>/ 造出一套图，文件名符合 _list_outputs 解析格式。"""
    pdir = root / pid
    pdir.mkdir(parents=True, exist_ok=True)
    for p in pages:
        f = pdir / f"{pid}_p{p}_v{variant}_{batch}.png"
        Image.new("RGB", (8, 8)).save(f)


def test_confirm_then_get_roundtrip(tmp_outputs):
    """confirm 选定一套后，get 返回完整选套对象。"""
    pid = "app1"
    batch = "20260706_101530123456"
    _make_variant(tmp_outputs, pid, batch, 2)

    c = appmod.app.test_client()
    r = c.post("/api/selection/confirm", json={
        "product_id": pid, "batch": batch, "variant": 2,
    })
    assert r.status_code == 200
    sel = r.get_json()["selection"]
    assert sel["batch"] == batch
    assert sel["variant"] == 2
    assert sel["done"] is True

    r2 = c.get(f"/api/selection?product_id={pid}")
    assert r2.status_code == 200
    got = r2.get_json()["selection"]
    assert got["batch"] == batch
    assert got["variant"] == 2


def test_get_returns_null_when_unselected(tmp_outputs):
    """未选定时 get 返回 selection=null。"""
    c = appmod.app.test_client()
    r = c.get("/api/selection?product_id=nope")
    assert r.status_code == 200
    assert r.get_json()["selection"] is None


def test_clear_then_get_returns_null(tmp_outputs):
    """clear 撤销后 get 返回 null。"""
    pid = "app2"
    batch = "20260706_090000000000"
    _make_variant(tmp_outputs, pid, batch, 1)

    c = appmod.app.test_client()
    c.post("/api/selection/confirm", json={
        "product_id": pid, "batch": batch, "variant": 1,
    })
    assert c.get(f"/api/selection?product_id={pid}").get_json()["selection"] is not None

    r = c.post("/api/selection/clear", json={"product_id": pid})
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    assert c.get(f"/api/selection?product_id={pid}").get_json()["selection"] is None


def test_confirm_nonexistent_variant_rejected(tmp_outputs):
    """confirm 传不存在的 batch/variant 返回 4xx，且不写入 selection.json。"""
    pid = "app3"
    batch = "20260706_120000000000"
    _make_variant(tmp_outputs, pid, batch, 1)

    c = appmod.app.test_client()
    # variant 9 不存在
    r = c.post("/api/selection/confirm", json={
        "product_id": pid, "batch": batch, "variant": 9,
    })
    assert 400 <= r.status_code < 500
    assert not (tmp_outputs / pid / "selection.json").exists()

    # 不存在的 batch
    r2 = c.post("/api/selection/confirm", json={
        "product_id": pid, "batch": "20260101_000000000000", "variant": 1,
    })
    assert 400 <= r2.status_code < 500
    assert not (tmp_outputs / pid / "selection.json").exists()


def test_confirm_missing_params_rejected(tmp_outputs):
    """缺参数返回 4xx。"""
    c = appmod.app.test_client()
    r = c.post("/api/selection/confirm", json={"product_id": "x"})
    assert 400 <= r.status_code < 500


def test_get_carries_review_field(tmp_outputs):
    """selection 里的 review（plan 110）随 /api/selection 响应体整份带出。"""
    from core import project_store

    pid = "app_rev"
    batch = "20260706_101530123456"
    _make_variant(tmp_outputs, pid, batch, 1)

    c = appmod.app.test_client()
    c.post("/api/selection/confirm", json={
        "product_id": pid, "batch": batch, "variant": 1,
    })
    # 经数据层写 review（模拟 plan 111 的同步写回）
    review = {"status": "approved", "raw": "彻底OK", "source": "feishu"}
    project_store.set_review(pid, review)

    r = c.get(f"/api/selection?product_id={pid}")
    assert r.status_code == 200
    got = r.get_json()["selection"]
    assert got["review"]["status"] == "approved"
    assert got["review"]["raw"] == "彻底OK"
