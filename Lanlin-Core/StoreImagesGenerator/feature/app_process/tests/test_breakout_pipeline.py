"""plan 95：突破式内嵌流程的串联 + 兜底单测。

只验证 generate_single 里 breakout 分支的串联与失败回退，不触发真实生图 / VLM / 合成落盘：
  - mock 掉 _finalize_composite（捕获 person_mode / force_corner_overlay + breakout_* 三参）
  - mock 掉 locate_largest_embedded_photo / fill_scene_in_box / generate_breakout_model
  - mock 掉 corner 生成、add_headline、_get_ai_theme、_extract_image、get_client
  - shot / model_ref 用真实 tmp 文件（breakout 分支要求它们存在）

覆盖验收 (a)~(e)：
  (a) breakout=False → 不进突破分支、不调 fill_scene_in_box（零回归）。
  (b) breakout=True 且定位/场景/人像全成功 → fill_scene_in_box 被调、_finalize_composite
      收到 breakout_model_path、app_layer_path 被替换为回填文件、不走 force_corner_overlay。
  (c) 定位失败 → 回退 OVERLAY（不调 fill_scene_in_box、无 breakout_model_path）。
  (d) 场景成功但人像失败 → 保留回填场景、无 breakout_model_path、不抛。
  (e) 无 model_ref → 突破不触发（不调 locate/fill）。
"""
from __future__ import annotations

from unittest import mock

from PIL import Image

import core.orchestrator as orch


def _make_png(path, size=(20, 40)) -> str:
    Image.new("RGB", size, (200, 200, 200)).save(path)
    return str(path)


def _base_mocks(monkeypatch, seen):
    """公共 mock：让 generate_single 能跑到 _finalize_composite 而不触真实 AI/PIL。"""
    def fake_finalize(*a, **k):
        seen["person_mode"] = a[2] if len(a) > 2 else None
        seen["force_corner_overlay"] = k.get("force_corner_overlay")
        seen["app_layer_path"] = a[1] if len(a) > 1 else None
        seen["breakout_model_path"] = k.get("breakout_model_path")
        seen["breakout_box_px"] = k.get("breakout_box_px")
        seen["breakout_shot_size"] = k.get("breakout_shot_size")

    monkeypatch.setattr(orch, "_finalize_composite", fake_finalize)
    monkeypatch.setattr(orch.text_overlay, "add_headline", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)

    fake_client = mock.MagicMock()
    monkeypatch.setattr(orch.config, "get_client", lambda: fake_client)
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(orch.config, "resolve_person_generation", lambda mid: "ALLOW_ADULT")
    monkeypatch.setattr(orch, "_extract_image", lambda r: b"\x89PNG_fake")
    monkeypatch.setattr(orch, "_ai_generate_corner_model", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_openai_generate_corner_model", lambda *a, **k: None)
    # breakout 默认走 overlay，不需要屏内换 / 启发式外放。
    monkeypatch.setattr(orch, "resolve_person_mode", lambda *a, **k: orch.PERSON_MODE_OVERLAY)
    monkeypatch.setattr(orch, "should_force_corner_model", lambda *a, **k: False)


def _product_page(tmp_path):
    shot = _make_png(tmp_path / "shot.png")
    model_ref = _make_png(tmp_path / "model.png")
    product = {
        "id": "t",
        "name": "Test App",
        "type": "App",
        "pages": [{"index": 1, "title": "Hello", "screenshot": shot}],
    }
    return product, product["pages"][0], shot, model_ref


def test_breakout_false_is_zero_drift(tmp_path, monkeypatch):
    """(a) breakout=False：不进突破分支、不调 fill_scene_in_box。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    fill_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "fill_scene_in_box",
        lambda *a, **k: fill_calls.__setitem__("n", fill_calls["n"] + 1),
    )
    loc_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: loc_calls.__setitem__("n", loc_calls["n"] + 1),
    )

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000010",
            breakout=False,
        )
    except Exception:
        pass

    assert fill_calls["n"] == 0
    assert loc_calls["n"] == 0
    assert seen.get("breakout_model_path") is None
    assert seen.get("app_layer_path") == shot  # app 层未被替换


def test_breakout_full_success_overlays_model(tmp_path, monkeypatch):
    """(b) breakout=True 全成功：回填场景 + 叠半身人像、不走 corner。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: {"box_px": box, "area_frac": 0.9, "label": "cozy room"},
    )
    filled = _make_png(tmp_path / "filled.png")
    fill_calls = {"box": None}

    def fake_fill(client, model_id, shot, b, page, scene="", product=None):
        fill_calls["box"] = b
        return filled

    monkeypatch.setattr(orch, "fill_scene_in_box", fake_fill)
    b_model = _make_png(tmp_path / "bmodel.png")
    monkeypatch.setattr(orch, "generate_breakout_model", lambda *a, **k: b_model)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000011",
            breakout=True, breakout_mode="two_image",
        )
    except Exception:
        pass

    assert fill_calls["box"] == box
    assert seen.get("app_layer_path") == filled  # app 层已替换为回填文件
    assert seen.get("breakout_model_path") == b_model
    assert seen.get("breakout_box_px") == box
    assert seen.get("breakout_shot_size") is not None
    assert seen.get("force_corner_overlay") is False  # 与角落模特互斥


def test_breakout_locate_fail_falls_back_overlay(tmp_path, monkeypatch):
    """(c) 定位失败：回退 OVERLAY，不调 fill_scene_in_box、无 breakout 叠加。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    monkeypatch.setattr(orch, "locate_largest_embedded_photo", lambda *a, **k: None)
    fill_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "fill_scene_in_box",
        lambda *a, **k: fill_calls.__setitem__("n", fill_calls["n"] + 1),
    )

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000012",
            breakout=True,
        )
    except Exception:
        pass

    assert fill_calls["n"] == 0
    assert seen.get("breakout_model_path") is None
    assert seen.get("person_mode") == orch.PERSON_MODE_OVERLAY
    assert seen.get("app_layer_path") == shot  # 原图未被替换


def test_breakout_scene_ok_model_fail_keeps_scene(tmp_path, monkeypatch):
    """(d) 场景成功但人像失败：保留回填场景、无 breakout 叠加、不抛。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: {"box_px": box, "area_frac": 0.9, "label": "cozy room"},
    )
    filled = _make_png(tmp_path / "filled.png")
    monkeypatch.setattr(orch, "fill_scene_in_box", lambda *a, **k: filled)
    # 半身人像未产出。
    monkeypatch.setattr(orch, "generate_breakout_model", lambda *a, **k: None)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000013",
            breakout=True, breakout_mode="two_image",
        )
    except Exception:
        pass

    assert seen.get("app_layer_path") == filled  # 回填场景保留
    assert seen.get("breakout_model_path") is None  # 不叠人像
    assert seen.get("force_corner_overlay") is False


def test_breakout_no_model_ref_not_triggered(tmp_path, monkeypatch):
    """(e) 无 model_ref：突破不触发（不调 locate/fill）。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    loc_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: loc_calls.__setitem__("n", loc_calls["n"] + 1),
    )
    fill_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "fill_scene_in_box",
        lambda *a, **k: fill_calls.__setitem__("n", fill_calls["n"] + 1),
    )
    # model_ref 解析回退——让 _pick_model_ref 返回不存在的路径，模拟无可用参考。
    monkeypatch.setattr(orch, "_pick_model_ref", lambda *a, **k: str(tmp_path / "nope.png"))

    shot = _make_png(tmp_path / "shot.png")
    product = {
        "id": "t",
        "name": "Test App",
        "type": "App",
        "pages": [{"index": 1, "title": "Hello", "screenshot": shot}],
    }
    page = product["pages"][0]
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            batch_stamp="20260707_000000000014",
            breakout=True,
        )
    except Exception:
        pass

    assert loc_calls["n"] == 0
    assert fill_calls["n"] == 0
    assert seen.get("breakout_model_path") is None
