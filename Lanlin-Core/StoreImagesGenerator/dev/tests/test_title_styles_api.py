"""标题风格库 Blueprint：列表 / 上传入库 / 删最后一条 400 / 读参考图。隔离到 tmp。"""
from __future__ import annotations

import io
import json
from pathlib import Path

import pytest
from PIL import Image
from flask import Flask

from core import title_gen


def _png_bytes(color=(220, 60, 100), size=(40, 20)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _seed(tmp_path, monkeypatch, styles=None, default="keep_me"):
    styles = styles or [
        {"id": "keep_me", "label_cn": "保留", "prompt_fragment": "keep style",
         "ref_image": "keep_me.png", "main_words": 1, "fill_frac": 0.8},
        {"id": "other", "label_cn": "另一", "prompt_fragment": "other style",
         "ref_image": "other.png", "main_words": 1, "fill_frac": 0.8},
    ]
    styles_path = tmp_path / "title_styles.json"
    refs = tmp_path / "title_refs"
    refs.mkdir(exist_ok=True)
    styles_path.write_text(
        json.dumps({"default": default, "styles": styles}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    (refs / "keep_me.png").write_bytes(_png_bytes((10, 10, 10)))
    monkeypatch.setattr(title_gen, "_STYLES_PATH", styles_path)
    monkeypatch.setattr(title_gen, "_REFS_DIR", refs)
    title_gen.load_style_library.cache_clear()
    return styles_path, refs


@pytest.fixture
def client(tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch)
    from web.title_styles import bp
    templates = Path(__file__).resolve().parents[1] / "templates"
    app = Flask(__name__, template_folder=str(templates))
    app.register_blueprint(bp)
    app.config["TESTING"] = True
    yield app.test_client()
    title_gen.load_style_library.cache_clear()


def test_full_list(client):
    r = client.get("/api/title_styles/full")
    assert r.status_code == 200
    body = r.get_json()
    assert body["default"] == "keep_me"
    ids = [s["id"] for s in body["styles"]]
    assert "keep_me" in ids and "other" in ids


def test_add_persists(client, tmp_path):
    r = client.post(
        "/api/title_styles/add",
        data={
            "label_cn": "新风格",
            "prompt_fragment": "bold candy letters",
            "style_id": "candy_new",
            "image": (io.BytesIO(_png_bytes()), "ref.png"),
        },
        content_type="multipart/form-data",
    )
    assert r.status_code == 200
    item = r.get_json()["item"]
    assert item["id"] == "candy_new"
    listed = client.get("/api/title_styles/full").get_json()["styles"]
    assert any(s["id"] == "candy_new" for s in listed)
    img = client.get("/api/title_styles/ref/candy_new.png")
    assert img.status_code == 200


def test_delete_last_is_400(client, tmp_path, monkeypatch):
    _seed(tmp_path, monkeypatch, styles=[
        {"id": "keep_me", "label_cn": "保留", "prompt_fragment": "keep",
         "ref_image": "keep_me.png"},
    ])
    r = client.post("/api/title_styles/delete", json={"id": "keep_me"})
    assert r.status_code == 400
    assert "最后" in (r.get_json().get("error") or "")


def test_delete_ok_and_missing(client):
    r = client.post("/api/title_styles/delete", json={"id": "other"})
    assert r.status_code == 200
    ids = [s["id"] for s in client.get("/api/title_styles/full").get_json()["styles"]]
    assert "other" not in ids
    missing = client.post("/api/title_styles/delete", json={"id": "other"})
    assert missing.status_code == 404


def test_ref_rejects_traversal(client):
    bad = client.get("/api/title_styles/ref/../title_styles.json")
    assert bad.status_code in (400, 403, 404)


def test_admin_page_renders(client):
    r = client.get("/title-styles")
    assert r.status_code == 200
    assert "标题风格" in r.get_data(as_text=True)


def test_infer_stubbed(client, monkeypatch):
    from core import title_style_infer as inf

    def _fake(_path, client=None):
        return {"label_cn": "反推名", "prompt_fragment": "inferred fragment"}

    monkeypatch.setattr(inf, "infer_title_style", _fake)
    r = client.post(
        "/api/title_styles/infer",
        data={"image": (io.BytesIO(_png_bytes()), "s.png")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 200
    assert r.get_json()["label_cn"] == "反推名"


def test_add_accepts_cjk_only_filename(client):
    r = client.post(
        "/api/title_styles/add",
        data={
            "label_cn": "粉泡字",
            "prompt_fragment": "pink bubble letters",
            "style_id": "pink_bubble",
            "image": (io.BytesIO(_png_bytes()), "粉泡字.png"),
        },
        content_type="multipart/form-data",
    )
    assert r.status_code == 200, r.get_json()
    item = r.get_json()["item"]
    assert item["id"] == "pink_bubble"
    assert item["ref_image"] == "pink_bubble.png"


def test_infer_accepts_cjk_uppercase_ext(client, monkeypatch):
    from core import title_style_infer as inf

    def _fake(_path, client=None):
        return {"label_cn": "反推名", "prompt_fragment": "inferred fragment"}

    monkeypatch.setattr(inf, "infer_title_style", _fake)
    r = client.post(
        "/api/title_styles/infer",
        data={"image": (io.BytesIO(_png_bytes()), "参考图.PNG")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["label_cn"] == "反推名"


def test_infer_rejects_cjk_gif_and_keeps_suffix(client):
    r = client.post(
        "/api/title_styles/infer",
        data={"image": (io.BytesIO(b"GIF89a"), "动图.gif")},
        content_type="multipart/form-data",
    )
    assert r.status_code == 400
    assert r.get_json()["error"] == "不支持的格式：.gif"


def test_add_rejects_heic(client):
    r = client.post(
        "/api/title_styles/add",
        data={
            "label_cn": "粉泡字",
            "prompt_fragment": "pink bubble letters",
            "image": (io.BytesIO(b"not-heic"), "photo.heic"),
        },
        content_type="multipart/form-data",
    )
    assert r.status_code == 400
    assert r.get_json()["error"] == "不支持的格式：.heic"
