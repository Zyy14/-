"""plan 99：突破式内嵌「单图路径」的串联 + 兜底单测。

只验证 generate_single 里 breakout 分支按 breakout_mode 分叉的串联与失败回退，
不触发真实生图 / VLM / 合成落盘：
  - mock 掉 _finalize_composite（捕获 person_mode / force_corner_overlay + breakout_* 参）
  - mock 掉 locate_largest_embedded_photo / fill_scene_in_box /
    generate_breakout_model / generate_breakout_scene_model
  - shot / model_ref 用真实 tmp 文件（breakout 分支要求它们存在）

覆盖验收 (a)~(e)：
  (a) breakout=True 默认（breakout_mode 不传）→ 单图路径：不调 fill_scene_in_box、
      调 generate_breakout_scene_model、_finalize_composite 收到 breakout_single_path、
      app_layer_path 仍为原截图（未被回填替换）。
  (b) breakout=True, breakout_mode="two_image" → 旧路径：调 fill_scene_in_box +
      generate_breakout_model（不调单图函数）。
  (c) 单图路径人像生成失败 → 无 breakout_single_path、不抛、保留原截图。
  (d) 定位失败 → 回退 OVERLAY（两种 mode 都不叠加）。
  (e) breakout=False → 不进突破分支（单图/两图函数均不调，零回归）。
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
        seen["breakout_single_path"] = k.get("breakout_single_path")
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


def test_single_default_path_overlays_scene_model(tmp_path, monkeypatch):
    """(a) breakout=True 默认单图路径：不调 fill、调单图人像、app 层仍为原截图。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: {"box_px": box, "area_frac": 0.9, "label": "cozy room"},
    )
    fill_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "fill_scene_in_box",
        lambda *a, **k: fill_calls.__setitem__("n", fill_calls["n"] + 1),
    )
    b_model_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "generate_breakout_model",
        lambda *a, **k: b_model_calls.__setitem__("n", b_model_calls["n"] + 1),
    )
    b_single = _make_png(tmp_path / "bsingle.png")
    single_calls = {"n": 0}

    def fake_single(*a, **k):
        single_calls["n"] += 1
        return b_single

    monkeypatch.setattr(orch, "generate_breakout_scene_model", fake_single)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260708_000000000021",
            breakout=True,  # breakout_mode 不传 → 默认 single
        )
    except Exception:
        pass

    assert fill_calls["n"] == 0  # 单图路径不回填
    assert b_model_calls["n"] == 0  # 不调两图人像
    assert single_calls["n"] == 1  # 调单图人像
    assert seen.get("breakout_single_path") == b_single
    assert seen.get("breakout_box_px") == box
    assert seen.get("breakout_shot_size") is not None
    assert seen.get("app_layer_path") == shot  # app 层仍为原截图（未被回填替换）
    assert seen.get("breakout_model_path") is None  # 两图路径未走
    assert seen.get("force_corner_overlay") is False


def test_two_image_mode_uses_old_path(tmp_path, monkeypatch):
    """(b) breakout_mode="two_image"：走旧路径（fill + 两图人像），不调单图函数。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: {"box_px": box, "area_frac": 0.9, "label": "cozy room"},
    )
    filled = _make_png(tmp_path / "filled.png")
    fill_calls = {"n": 0}

    def fake_fill(*a, **k):
        fill_calls["n"] += 1
        return filled

    monkeypatch.setattr(orch, "fill_scene_in_box", fake_fill)
    b_model = _make_png(tmp_path / "bmodel.png")
    b_model_calls = {"n": 0}

    def fake_two(*a, **k):
        b_model_calls["n"] += 1
        return b_model

    monkeypatch.setattr(orch, "generate_breakout_model", fake_two)
    single_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "generate_breakout_scene_model",
        lambda *a, **k: single_calls.__setitem__("n", single_calls["n"] + 1),
    )

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260708_000000000022",
            breakout=True, breakout_mode="two_image",
        )
    except Exception:
        pass

    assert fill_calls["n"] == 1  # 旧路径回填
    assert b_model_calls["n"] == 1  # 旧路径两图人像
    assert single_calls["n"] == 0  # 不调单图函数
    assert seen.get("breakout_model_path") == b_model
    assert seen.get("breakout_single_path") is None
    assert seen.get("app_layer_path") == filled  # app 层替换为回填文件


def test_single_model_fail_keeps_screenshot(tmp_path, monkeypatch):
    """(c) 单图人像生成失败：无 breakout_single_path、不抛、保留原截图。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: {"box_px": box, "area_frac": 0.9, "label": "cozy room"},
    )
    monkeypatch.setattr(orch, "fill_scene_in_box", lambda *a, **k: None)
    monkeypatch.setattr(orch, "generate_breakout_scene_model", lambda *a, **k: None)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260708_000000000023",
            breakout=True,
        )
    except Exception:
        pass

    assert seen.get("breakout_single_path") is None  # 不叠人像
    assert seen.get("app_layer_path") == shot  # 保留原截图
    assert seen.get("force_corner_overlay") is False


def test_locate_fail_falls_back_overlay_both_modes(tmp_path, monkeypatch):
    """(d) 定位失败：回退 OVERLAY，两种 mode 都不叠加。"""
    for mode in ("single", "two_image"):
        seen = {}
        _base_mocks(monkeypatch, seen)
        monkeypatch.setattr(orch, "locate_largest_embedded_photo", lambda *a, **k: None)
        fill_calls = {"n": 0}
        monkeypatch.setattr(
            orch, "fill_scene_in_box",
            lambda *a, **k: fill_calls.__setitem__("n", fill_calls["n"] + 1),
        )
        single_calls = {"n": 0}
        monkeypatch.setattr(
            orch, "generate_breakout_scene_model",
            lambda *a, **k: single_calls.__setitem__("n", single_calls["n"] + 1),
        )

        product, page, shot, model_ref = _product_page(tmp_path)
        try:
            orch.generate_single(
                product, page, variant=0,
                overrides={"stickers": "off", "headline": "off"},
                model_ref_override=model_ref,
                batch_stamp="20260708_00000000002" + ("4" if mode == "single" else "5"),
                breakout=True, breakout_mode=mode,
            )
        except Exception:
            pass

        assert fill_calls["n"] == 0, mode
        assert single_calls["n"] == 0, mode
        assert seen.get("breakout_single_path") is None, mode
        assert seen.get("breakout_model_path") is None, mode
        assert seen.get("person_mode") == orch.PERSON_MODE_OVERLAY, mode
        assert seen.get("app_layer_path") == shot, mode  # 原图未被替换


def test_breakout_false_zero_drift(tmp_path, monkeypatch):
    """(e) breakout=False：不进突破分支（单图/两图函数均不调）。"""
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
    single_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "generate_breakout_scene_model",
        lambda *a, **k: single_calls.__setitem__("n", single_calls["n"] + 1),
    )

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260708_000000000026",
            breakout=False,
        )
    except Exception:
        pass

    assert loc_calls["n"] == 0
    assert fill_calls["n"] == 0
    assert single_calls["n"] == 0
    assert seen.get("breakout_single_path") is None
    assert seen.get("breakout_model_path") is None
    assert seen.get("app_layer_path") == shot


# —— plan 103：planner replace_style==breakout 走突破式单图路径 ——

from core.grade_planner import PagePlan  # noqa: E402


def test_planner_breakout_reuses_box_no_reprobe(tmp_path, monkeypatch):
    """replace_style=breakout：走突破式单图路径，复用 planner 框、不调
    locate_largest_embedded_photo 重探。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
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
    b_single = _make_png(tmp_path / "bsingle.png")
    single_calls = {"n": 0}

    def fake_single(*a, **k):
        single_calls["n"] += 1
        return b_single

    monkeypatch.setattr(orch, "generate_breakout_scene_model", fake_single)

    product, page, shot, model_ref = _product_page(tmp_path)
    plan = PagePlan("replace", box, "7级:内嵌换人(有框,breakout)", replace_style="breakout")
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260708_000000000031",
            page_plan=plan,
        )
    except Exception:
        pass

    assert loc_calls["n"] == 0  # 复用 planner 框，不重探
    assert fill_calls["n"] == 0  # 单图路径不回填
    assert single_calls["n"] == 1  # 调单图人像
    assert seen.get("breakout_single_path") == b_single
    assert seen.get("breakout_box_px") == box
    assert seen.get("app_layer_path") == shot  # app 层仍为原截图
    assert seen.get("force_corner_overlay") is False


def test_planner_in_frame_uses_old_replace(tmp_path, monkeypatch):
    """replace_style=in_frame：走旧 REPLACE 段（调 replace_photo_in_box），
    不进突破式单图路径。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: {"box_px": box, "area_frac": 0.9, "label": "cozy room"},
    )
    replaced = _make_png(tmp_path / "replaced.png")
    replace_calls = {"n": 0}

    def fake_replace(*a, **k):
        replace_calls["n"] += 1
        return replaced

    monkeypatch.setattr(orch, "replace_photo_in_box", fake_replace)
    single_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "generate_breakout_scene_model",
        lambda *a, **k: single_calls.__setitem__("n", single_calls["n"] + 1),
    )

    product, page, shot, model_ref = _product_page(tmp_path)
    plan = PagePlan("replace", box, "6级:内嵌换人(有框,in_frame)", replace_style="in_frame")
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260708_000000000032",
            page_plan=plan,
        )
    except Exception:
        pass

    assert replace_calls["n"] == 1  # 走旧屏内换人
    assert single_calls["n"] == 0  # 不进突破式单图路径
    assert seen.get("breakout_single_path") is None
    assert seen.get("app_layer_path") == replaced  # app 层替换为屏内换人结果


def test_planner_breakout_gen_fail_keeps_screenshot(tmp_path, monkeypatch):
    """replace_style=breakout 但单图人像生成失败：不抛、保留原截图、不叠人像。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    box = (10, 20, 100, 200)
    monkeypatch.setattr(orch, "locate_largest_embedded_photo", lambda *a, **k: None)
    monkeypatch.setattr(orch, "generate_breakout_scene_model", lambda *a, **k: None)

    product, page, shot, model_ref = _product_page(tmp_path)
    plan = PagePlan("replace", box, "7级:内嵌换人(有框,breakout)", replace_style="breakout")
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260708_000000000033",
            page_plan=plan,
        )
    except Exception:
        pass

    assert seen.get("breakout_single_path") is None  # 不叠人像
    assert seen.get("app_layer_path") == shot  # 保留原截图
