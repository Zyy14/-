"""模特池 Blueprint 冒烟：列表 / 上传 / 读图 / 删除 / 越权路径。隔离到 tmp assets。"""
from __future__ import annotations

import hashlib
import io

import pytest
from PIL import Image
from flask import Flask

import config
import core.prompt_builder as pb


def _png_bytes(color=(180, 90, 110), size=(16, 16)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _png_upload(name="m.png", color=(180, 90, 110)):
    buf = io.BytesIO(_png_bytes(color))
    return (buf, name)


@pytest.fixture
def client(tmp_path, monkeypatch):
    import web.model_pool as mpw
    from web.model_pool import bp

    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path)
    monkeypatch.setattr(mpw.config, "ASSETS_DIR", tmp_path, raising=False)
    from core import model_pool as mp
    monkeypatch.setattr(mp.config, "ASSETS_DIR", tmp_path, raising=False)
    pb._model_refs.cache_clear()
    app = Flask(__name__, template_folder=str(
        __import__("pathlib").Path(__file__).resolve().parents[1] / "templates"
    ))
    app.register_blueprint(bp)
    app.config["TESTING"] = True
    yield app.test_client()
    pb._model_refs.cache_clear()


def test_list_empty(client):
    r = client.get("/api/model_pool")
    assert r.status_code == 200
    assert r.get_json() == {"female": [], "male": []}


def test_upload_and_list(client):
    data = _png_bytes((11, 22, 33))
    digest = hashlib.md5(data).hexdigest()
    r = client.post(
        "/api/model_pool/upload",
        data={"gender": "female", "files": [(io.BytesIO(data), "a.png")]},
        content_type="multipart/form-data",
    )
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["added"][0]["filename"] == f"{digest}.png"
    listed = client.get("/api/model_pool").get_json()
    assert listed["female"][0]["filename"] == f"{digest}.png"
    assert listed["male"] == []


def test_upload_rejects_bad_gender(client):
    r = client.post(
        "/api/model_pool/upload",
        data={"gender": "kid", "files": [_png_upload()]},
        content_type="multipart/form-data",
    )
    assert r.status_code == 400


def test_upload_requires_files(client):
    r = client.post(
        "/api/model_pool/upload",
        data={"gender": "male"},
        content_type="multipart/form-data",
    )
    assert r.status_code == 400


def test_serve_image_and_reject_traversal(client):
    data = _png_bytes((3, 4, 5))
    digest = hashlib.md5(data).hexdigest()
    client.post(
        "/api/model_pool/upload",
        data={"gender": "male", "files": [(io.BytesIO(data), "x.png")]},
        content_type="multipart/form-data",
    )
    ok = client.get(f"/api/model_pool/file/male/{digest}.png")
    assert ok.status_code == 200
    assert ok.data == data
    bad = client.get("/api/model_pool/file/male/../female_models/x.png")
    assert bad.status_code in (400, 403, 404)
    missing = client.get("/api/model_pool/file/female/nope.png")
    assert missing.status_code == 404


def test_delete_and_missing(client):
    data = _png_bytes((7, 8, 9))
    digest = hashlib.md5(data).hexdigest()
    client.post(
        "/api/model_pool/upload",
        data={"gender": "female", "files": [(io.BytesIO(data), "z.png")]},
        content_type="multipart/form-data",
    )
    r = client.post(
        "/api/model_pool/delete",
        json={"gender": "female", "filename": f"{digest}.png"},
    )
    assert r.status_code == 200
    assert r.get_json()["ok"] is True
    assert client.get("/api/model_pool").get_json()["female"] == []
    missing = client.post(
        "/api/model_pool/delete",
        json={"gender": "female", "filename": f"{digest}.png"},
    )
    assert missing.status_code == 404


def test_admin_page_renders(client):
    r = client.get("/model-pool")
    assert r.status_code == 200
    assert "模特池" in r.get_data(as_text=True)


# ---------- 生成种子自检：/api/model_pool/test_pick ----------
# 目的：让人能在页面上手动验证「模板生成未传 seed 时」的真实抽取路径——
# 现场派生随机种子 → 建 rng → 调 pick_model_refs。回归 core/collage_adapter.py
# 里「未传 seed 时退化成套号 variant」的 bug 修复后，这里应该每次点都可能不同。

def test_test_pick_rejects_bad_gender(client):
    r = client.get("/api/model_pool/test_pick?gender=kid")
    assert r.status_code == 400


def test_test_pick_empty_pool_returns_empty_picks(client):
    r = client.get("/api/model_pool/test_pick?gender=male")
    assert r.status_code == 200
    body = r.get_json()
    assert body["ok"] is True
    assert body["picks"] == []
    assert isinstance(body["seed"], int)


def test_test_pick_forwards_freshly_generated_seed_to_pick_model_refs(client, monkeypatch):
    """派生种子必须真正建 rng 传给 pick_model_refs（而不是任何写死的量），
    这条测试锁死「seed 来自 random.randrange，且 rng 状态与该种子一致」的契约。"""
    import random as _random

    import web.model_pool as mpw

    captured = {}

    def fake_pick(gender, n, rng=None, exclude=None):
        captured["gender"] = gender
        captured["n"] = n
        captured["rng_state"] = rng.getstate() if rng is not None else None
        captured["exclude"] = exclude
        return ["/pool/female/aaa.png"]

    monkeypatch.setattr(mpw, "pick_model_refs", fake_pick)
    monkeypatch.setattr(mpw.random, "randrange", lambda *_a, **_k: 999)

    r = client.get("/api/model_pool/test_pick?gender=female")

    assert r.status_code == 200
    body = r.get_json()
    assert body["seed"] == 999
    assert body["picks"] == [{"filename": "aaa.png"}]
    assert captured["gender"] == "female"
    assert captured["n"] == 1
    assert captured["rng_state"] == _random.Random(999).getstate()


def test_test_pick_returns_uploaded_filename(client):
    data = _png_bytes((44, 55, 66))
    digest = hashlib.md5(data).hexdigest()
    client.post(
        "/api/model_pool/upload",
        data={"gender": "female", "files": [(io.BytesIO(data), "q.png")]},
        content_type="multipart/form-data",
    )

    r = client.get("/api/model_pool/test_pick?gender=female")

    assert r.status_code == 200
    body = r.get_json()
    assert body["picks"] == [{"filename": f"{digest}.png"}]


# ---------- 采用计数 / 审核黑名单可视化：/api/model_pool 附带的计数与不可用标记 ----------

def _upload(client, gender, color):
    data = _png_bytes(color)
    digest = hashlib.md5(data).hexdigest()
    client.post(
        "/api/model_pool/upload",
        data={"gender": gender, "files": [(io.BytesIO(data), "u.png")]},
        content_type="multipart/form-data",
    )
    return f"{digest}.png"


@pytest.fixture
def sidecars(tmp_path, monkeypatch):
    """把采用计数 / 黑名单 JSON 隔离到 tmp，返回两个文件路径。"""
    from core import model_blacklist as bl
    from core import model_usage as usage
    bl_p = tmp_path / "bl.json"
    us_p = tmp_path / "us.json"
    monkeypatch.setattr(bl, "_path", lambda: bl_p)
    monkeypatch.setattr(usage, "_path", lambda: us_p)
    return bl_p, us_p


def test_list_defaults_have_zero_counts_and_available(client, sidecars):
    name = _upload(client, "female", (1, 2, 3))
    it = client.get("/api/model_pool").get_json()["female"][0]
    assert it["filename"] == name
    assert it["usage_count"] == 0 and it["block_count"] == 0
    assert it["unavailable"] is False
    assert it["unavailable_reason"] == ""
    assert it["usage_threshold"] == 3 and it["block_threshold"] == 3


def test_list_reports_partial_and_exhausted_usage(client, sidecars):
    from core import model_usage as usage
    a = _upload(client, "female", (10, 0, 0))
    b = _upload(client, "female", (0, 10, 0))
    ref_a = str(config.ASSETS_DIR / "female_models" / a)
    ref_b = str(config.ASSETS_DIR / "female_models" / b)
    usage.record_adoption([ref_a])
    for _ in range(3):
        usage.record_adoption([ref_b])
    items = {i["filename"]: i for i in client.get("/api/model_pool").get_json()["female"]}
    assert items[a]["usage_count"] == 1 and items[a]["unavailable"] is False
    assert items[b]["usage_count"] == 3
    assert items[b]["unavailable"] is True
    assert items[b]["unavailable_reason"] == "exhausted"


def test_list_reports_blacklisted_and_both(client, sidecars):
    from core import model_blacklist as bl
    from core import model_usage as usage
    a = _upload(client, "male", (0, 0, 10))
    b = _upload(client, "male", (5, 5, 5))
    ref_a = str(config.ASSETS_DIR / "male_models" / a)
    ref_b = str(config.ASSETS_DIR / "male_models" / b)
    for _ in range(3):
        bl.record_moderation_hit(ref_a)
        bl.record_moderation_hit(ref_b)
        usage.record_adoption([ref_b])
    items = {i["filename"]: i for i in client.get("/api/model_pool").get_json()["male"]}
    assert items[a]["block_count"] == 3
    assert items[a]["unavailable_reason"] == "blocked"
    assert items[b]["unavailable_reason"] == "both"


def test_list_matches_legacy_absolute_key_by_tail(client, sidecars):
    """历史遗留的跨机器绝对路径 key 也能靠末两段对上同一张图。"""
    import json
    _, us_p = sidecars
    name = _upload(client, "female", (9, 9, 9))
    us_p.write_text(json.dumps({
        f"/Users/other/proj/assets/female_models/{name}": {"count": 3, "last": "t"},
        "__alert_state__": {"female": "below"},
    }))
    it = client.get("/api/model_pool").get_json()["female"][0]
    assert it["usage_count"] == 3 and it["unavailable"] is True


def test_list_survives_corrupt_sidecars(client, sidecars):
    bl_p, us_p = sidecars
    bl_p.write_text("{not json")
    us_p.write_text("[1,2]")
    _upload(client, "female", (7, 7, 7))
    r = client.get("/api/model_pool")
    assert r.status_code == 200
    it = r.get_json()["female"][0]
    assert it["unavailable"] is False and it["usage_count"] == 0
