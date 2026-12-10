"""贴纸编辑 API 端点测试：列表 / 新增（mock 生成）/ 删除 / 越权防护。"""

from __future__ import annotations

import io

from PIL import Image

import app as appmod
from core import layers_store as ls


def _png_bytes(color=(40, 60, 90), size=(80, 80)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _setup(tmp_path, monkeypatch, pid="stk"):
    monkeypatch.setattr(appmod.config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(ls.config, "OUTPUT_DIR", tmp_path)
    rel = f"{pid}/{pid}_p1_v1_20260615_000000000000.png"
    (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (100, 200)).save(tmp_path / rel)
    return pid, rel


def test_api_stickers_list_empty(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/stickers?product_id={pid}&rel_path={rel}")
    assert r.status_code == 200
    data = r.get_json()
    assert data["ok"] is True
    assert data["stickers"] == []
    assert data["theme_suggestions"] == []
    assert data["canvas_w"] > 0


def test_api_stickers_list_theme_suggestions(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_meta(pid, stem, {"stickers": [], "ai_theme": {"theme_stickers": [
        {"subject": "a cute glossy 3D lizard", "label": "蜥蜴"},
    ]}})
    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/stickers?product_id={pid}&rel_path={rel}")
    data = r.get_json()
    assert data["theme_suggestions"] == [
        {"subject": "a cute glossy 3D lizard", "label": "蜥蜴"},
    ]


def test_api_stickers_list_returns_existing(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_meta(pid, stem, {"stickers": [
        {"index": 0, "subject": "a glossy plump heart", "label": "爱心",
         "x_frac": 0.1, "y_frac": 0.2, "w_frac": 0.15, "angle": 15},
    ]})
    ls.save_layer_bytes(ls.sticker_path(pid, stem, 0), _png_bytes((255, 0, 0), (60, 120)))
    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/stickers?product_id={pid}&rel_path={rel}")
    data = r.get_json()
    assert len(data["stickers"]) == 1
    s = data["stickers"][0]
    assert s["index"] == 0
    assert s["label"] == "爱心"
    assert s["angle"] == 15
    assert s["sticker_ar"] == 2.0  # 120/60
    assert s["sticker_rel"].endswith("__sticker_0.png")


def test_api_stickers_list_skips_missing_layer(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    # meta 有条目但图层缺失 → 跳过。
    ls.save_meta(pid, stem, {"stickers": [
        {"index": 0, "type": "star", "x_frac": 0.1, "y_frac": 0.2, "w_frac": 0.1},
    ]})
    c = appmod.app.test_client()
    r = c.get(f"/api/recompose/stickers?product_id={pid}&rel_path={rel}")
    assert r.get_json()["stickers"] == []


def test_api_stickers_path_traversal_blocked(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    c = appmod.app.test_client()
    # rel_path 不属于 product_id。
    r = c.get(f"/api/recompose/stickers?product_id={pid}&rel_path=other/x.png")
    assert r.status_code == 403


def test_api_stickers_add_generates_and_appends(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    # 预置图层 + meta，让 has_layers 成立、recompose 可跑。
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
    ls.save_meta(pid, stem, {"variant": 1, "page_index": 1, "stickers": []})

    # mock 生成：返回固定透明 PNG 字节。
    monkeypatch.setattr(
        "core.sticker_gen.generate_sticker_bytes",
        lambda *a, **k: _png_bytes((0, 200, 0), (50, 50)),
    )
    # mock recompose 避免真合成开销（只验证落盘 + meta 追加 + 返回 box）。
    monkeypatch.setattr(appmod.generator, "recompose_single",
                        lambda *a, **k: {"ok": True, "rel_path": rel})

    c = appmod.app.test_client()
    r = c.post("/api/recompose/stickers/add", json={
        "product_id": pid, "rel_path": rel,
        "subject": "a cute glossy 3D lizard", "label": "蜥蜴",
    })
    assert r.status_code == 200
    data = r.get_json()
    assert data["ok"] is True
    assert data["sticker"]["index"] == 0
    assert data["sticker"]["label"] == "蜥蜴"
    assert data["sticker"]["subject"] == "a cute glossy 3D lizard"
    # 图层落盘 + meta 追加。
    assert ls.sticker_path(pid, stem, 0).exists()
    saved = ls.load_meta(pid, stem)["stickers"]
    assert len(saved) == 1 and saved[0]["label"] == "蜥蜴"


def test_api_stickers_add_legacy_sticker_type_param(tmp_path, monkeypatch):
    # 兼容旧入参名 sticker_type（预设 id 仍可用）。
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
    ls.save_meta(pid, stem, {"variant": 1, "page_index": 1, "stickers": []})
    monkeypatch.setattr(
        "core.sticker_gen.generate_sticker_bytes",
        lambda *a, **k: _png_bytes((0, 200, 0), (50, 50)),
    )
    monkeypatch.setattr(appmod.generator, "recompose_single",
                        lambda *a, **k: {"ok": True, "rel_path": rel})
    c = appmod.app.test_client()
    r = c.post("/api/recompose/stickers/add", json={
        "product_id": pid, "rel_path": rel, "sticker_type": "heart",
    })
    assert r.status_code == 200
    assert r.get_json()["sticker"]["index"] == 0


def test_api_stickers_add_rejects_empty_subject(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    c = appmod.app.test_client()
    r = c.post("/api/recompose/stickers/add", json={
        "product_id": pid, "rel_path": rel, "subject": "   ",
    })
    assert r.status_code == 400


def test_api_stickers_add_generation_failure_502(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
    ls.save_meta(pid, stem, {"variant": 1, "page_index": 1})
    monkeypatch.setattr("core.sticker_gen.generate_sticker_bytes", lambda *a, **k: None)
    c = appmod.app.test_client()
    r = c.post("/api/recompose/stickers/add", json={
        "product_id": pid, "rel_path": rel, "subject": "a glossy sparkle star",
    })
    assert r.status_code == 502


def test_api_stickers_upload_appends_without_matting(tmp_path, monkeypatch):
    # 本地上传：原样落盘（不抠图）+ meta 追加 + 返回 box。
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
    ls.save_meta(pid, stem, {"variant": 1, "page_index": 1, "stickers": []})
    monkeypatch.setattr(appmod.generator, "recompose_single",
                        lambda *a, **k: {"ok": True, "rel_path": rel})

    c = appmod.app.test_client()
    r = c.post("/api/recompose/stickers/upload", data={
        "product_id": pid, "rel_path": rel, "label": "我的贴纸",
        "sticker": (io.BytesIO(_png_bytes((0, 0, 200), (40, 80))), "logo.png"),
    }, content_type="multipart/form-data")
    assert r.status_code == 200
    data = r.get_json()
    assert data["ok"] is True
    assert data["sticker"]["index"] == 0
    assert data["sticker"]["label"] == "我的贴纸"
    assert data["sticker"]["sticker_ar"] == 2.0  # 80/40，原图未被抠图改尺寸
    assert ls.sticker_path(pid, stem, 0).exists()
    saved = ls.load_meta(pid, stem)["stickers"]
    assert len(saved) == 1 and saved[0]["label"] == "我的贴纸"


def test_api_stickers_upload_rejects_bad_ext(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
    ls.save_meta(pid, stem, {"stickers": []})
    c = appmod.app.test_client()
    r = c.post("/api/recompose/stickers/upload", data={
        "product_id": pid, "rel_path": rel,
        "sticker": (io.BytesIO(b"x"), "evil.gif"),
    }, content_type="multipart/form-data")
    assert r.status_code == 400


def test_api_stickers_upload_missing_file(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_meta(pid, stem, {"stickers": []})
    c = appmod.app.test_client()
    r = c.post("/api/recompose/stickers/upload", data={
        "product_id": pid, "rel_path": rel,
    }, content_type="multipart/form-data")
    assert r.status_code == 400


def test_api_stickers_delete(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
    ls.save_layer_bytes(ls.sticker_path(pid, stem, 0), _png_bytes((255, 0, 0), (50, 50)))
    ls.save_meta(pid, stem, {
        "stickers": [{"index": 0, "type": "star", "x_frac": 0.1, "y_frac": 0.1, "w_frac": 0.1}],
    })
    monkeypatch.setattr(appmod.generator, "recompose_single",
                        lambda *a, **k: {"ok": True, "rel_path": rel})

    c = appmod.app.test_client()
    r = c.delete(f"/api/recompose/stickers/0?product_id={pid}&rel_path={rel}")
    assert r.status_code == 200
    assert ls.sticker_path(pid, stem, 0).exists() is False
    assert ls.load_meta(pid, stem)["stickers"] == []


def test_api_stickers_delete_idempotent(tmp_path, monkeypatch):
    pid, rel = _setup(tmp_path, monkeypatch)
    stem = ls._stem(rel)
    ls.save_layer_bytes(ls.bg_path(pid, stem), _png_bytes((20, 20, 20), (100, 200)))
    ls.save_meta(pid, stem, {"stickers": []})
    monkeypatch.setattr(appmod.generator, "recompose_single",
                        lambda *a, **k: {"ok": True, "rel_path": rel})
    c = appmod.app.test_client()
    # 删不存在的 index 不报错。
    r = c.delete(f"/api/recompose/stickers/9?product_id={pid}&rel_path={rel}")
    assert r.status_code == 200
