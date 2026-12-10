"""突破式内嵌 × recompose 接入测试。

验证之前的缺陷已修复：突破图层被持久化，且 recompose 纯 PIL 重贴突破人像而不毁版：
  1. 生成时突破单图人像图层落盘（__breakout_single.png）+ meta.breakout 记几何。
  2. recompose_single 从 meta.breakout 读回图层 + 几何，透传给 _finalize_composite。
  3. clear_layers 联动清理突破图层。

复用 test_recompose 的「本地上传背景最短路径」，避开真实 AI/VLM。
"""
from __future__ import annotations

import io
from unittest import mock

from PIL import Image

import config
from core import orchestrator as orch
from core import layers_store as ls


def _png_bytes(color=(40, 60, 90), size=(1080, 1920)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _make_png(path, color=(200, 200, 200), size=(20, 40)) -> str:
    Image.new("RGB", size, color).save(path)
    return str(path)


def _setup_outputs(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path)
    monkeypatch.setattr(orch.config, "OUTPUT_DIR", tmp_path, raising=False)
    monkeypatch.setattr(orch.config, "get_client", lambda: mock.MagicMock())
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)


def _generate_breakout(tmp_path, monkeypatch):
    """跑通一次「本地背景 + 突破单图」生成，返回 (res, box, b_single)。"""
    _setup_outputs(tmp_path, monkeypatch)
    shot = tmp_path / "shot.png"
    shot.write_bytes(_png_bytes((200, 210, 220), (1179, 2556)))
    bg = tmp_path / "bg.png"
    bg.write_bytes(_png_bytes((30, 30, 40)))
    model_ref = _make_png(tmp_path / "model.png")
    b_single = _make_png(tmp_path / "bsingle.png", (120, 30, 30), (60, 120))

    box = (100, 200, 900, 2000)
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: {"box_px": box, "area_frac": 0.9, "label": "room"},
    )
    monkeypatch.setattr(orch, "generate_breakout_scene_model", lambda *a, **k: b_single)

    product = {"id": "acme", "name": "Acme App", "type": "App", "pages": [
        {"index": 1, "title": "Hello World", "screenshot": str(shot),
         "background": str(bg)},
    ]}
    res = orch.generate_single(
        product, product["pages"][0], variant=0,
        background_source="upload", batch_stamp="20260708_000000000099",
        model_ref_override=model_ref,
        breakout=True,
        overrides={"stickers": "off", "headline": "off"},
    )
    return res, box, b_single


def test_generate_persists_breakout_layer_and_meta(tmp_path, monkeypatch):
    res, box, _ = _generate_breakout(tmp_path, monkeypatch)
    assert res["ok"] is True
    stem = ls._stem(res["rel_path"])

    # 突破单图人像图层落盘。
    assert ls.breakout_single_path("acme", stem).exists()
    assert not ls.breakout_model_path("acme", stem).exists()

    # meta.breakout 记录几何，供 recompose 读回。
    meta = ls.load_meta("acme", stem)
    bo = meta.get("breakout")
    assert bo is not None
    assert bo["kind"] == "single"
    assert tuple(bo["box_px"]) == box
    assert tuple(bo["shot_size"]) == (1179, 2556)
    assert "overshoot" in bo and "h_align" in bo and "scale_mul" in bo


def test_recompose_reattaches_breakout(tmp_path, monkeypatch):
    res, box, _ = _generate_breakout(tmp_path, monkeypatch)
    stem = ls._stem(res["rel_path"])

    # recompose 全程不得触达 AI client。
    def _boom(*a, **k):
        raise AssertionError("recompose 不得触达 AI client")
    monkeypatch.setattr(orch.config, "get_client", _boom)

    # 捕获 _finalize_composite 收到的突破参数（证明重贴，而非丢弃）。
    seen = {}
    real_finalize = orch._finalize_composite

    def spy_finalize(*a, **k):
        seen["breakout_single_path"] = k.get("breakout_single_path")
        seen["breakout_model_path"] = k.get("breakout_model_path")
        seen["breakout_box_px"] = k.get("breakout_box_px")
        seen["breakout_shot_size"] = k.get("breakout_shot_size")
        return real_finalize(*a, **k)

    monkeypatch.setattr(orch, "_finalize_composite", spy_finalize)

    out = orch.recompose_single(res["rel_path"], "acme", {"title": "Changed"})
    assert out["ok"] is True, out

    # 突破图层被读回并透传（单图路径），几何一致。
    assert seen["breakout_single_path"] == str(ls.breakout_single_path("acme", stem))
    assert seen["breakout_model_path"] is None
    assert tuple(seen["breakout_box_px"]) == box
    assert tuple(seen["breakout_shot_size"]) == (1179, 2556)

    # meta.breakout 在重合成后仍保留（下次编辑不丢突破）。
    meta = ls.load_meta("acme", stem)
    assert meta.get("breakout") is not None


def test_clear_layers_removes_breakout(tmp_path, monkeypatch):
    res, _, _ = _generate_breakout(tmp_path, monkeypatch)
    stem = ls._stem(res["rel_path"])
    assert ls.breakout_single_path("acme", stem).exists()

    ls.clear_layers("acme", stem)
    assert not ls.breakout_single_path("acme", stem).exists()
    assert not ls.breakout_model_path("acme", stem).exists()
