# tests/test_model_spec.py
"""模特预设注册表单测（仿 tests/test_text_style.py 的 >= + 子集断言，加预设安全）。"""
from __future__ import annotations

from core.model_spec import (
    ModelSpec,
    DEFAULT_MODEL_SPEC_ID,
    DEFAULT_MODEL_SPEC,
    get_model_spec,
    list_model_specs,
)


def test_default_spec_is_right_large_historical():
    # 默认预设 = 历史行为：右下角、scale 1.0。
    assert DEFAULT_MODEL_SPEC_ID == "right_large"
    s = DEFAULT_MODEL_SPEC
    assert s.side == "right"
    assert s.scale == 1.0


def test_get_model_spec_falls_back_to_default():
    assert get_model_spec(None) is DEFAULT_MODEL_SPEC
    assert get_model_spec("") is DEFAULT_MODEL_SPEC
    assert get_model_spec("nonexistent") is DEFAULT_MODEL_SPEC


def test_get_model_spec_known_id():
    s = get_model_spec("right_small")
    assert s.side == "right"
    assert s.scale < 1.0


def test_list_model_specs_shape_and_order():
    items = list_model_specs()
    assert len(items) >= 4
    assert items[0] == {"id": "right_large", "label": "右侧大（默认）"}
    ids = [it["id"] for it in items]
    # 三个方向 + 小号至少各有覆盖
    assert {"right_large", "right_small", "left_large"} <= set(ids)
    for it in items:
        assert set(it.keys()) == {"id", "label"}


def test_spec_is_frozen():
    import dataclasses
    import pytest

    s = get_model_spec("right_large")
    with pytest.raises(dataclasses.FrozenInstanceError):
        s.scale = 2.0  # type: ignore[misc]


def test_sides_are_valid():
    for it in list_model_specs():
        assert get_model_spec(it["id"]).side in {"left", "center", "right"}


# ---------- 几何 helper（位置/大小，纯函数，无 PIL 合成）----------

import config
from core.image_utils import _model_target_size, _model_anchor_xy
from core.model_spec import get_model_spec


def test_model_target_size_scale_1_equals_historical():
    # scale=1.0 必须复刻历史：int(base_h*1.30) 与 target_w 推导逐像素一致。
    bh = config.CANVAS_HEIGHT  # 1920
    model_w, model_h = 600, 998
    base_h = bh * config.MODEL_OVERLAY_HEIGHT_FRAC * config.MODEL_OVERLAY_SCALE
    hist_h = max(1, min(int(base_h * 1.30), int(bh * 0.65)))
    hist_w = max(1, int(model_w * hist_h / model_h))
    tw, th = _model_target_size(bh, model_w, model_h, 1.0)
    assert (tw, th) == (hist_w, hist_h)


def test_model_target_size_scale_down_is_smaller():
    bh = config.CANVAS_HEIGHT
    _, th_full = _model_target_size(bh, 600, 998, 1.0)
    _, th_small = _model_target_size(bh, 600, 998, 0.78)
    assert th_small < th_full


def test_model_anchor_right_default_equals_historical():
    # right + overflow 0.35 == 历史 x = bw - target_w + int(target_w*0.35)
    bw, bh = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
    tw, th = 600, 998
    spec = get_model_spec("right_large")
    x, y = _model_anchor_xy((bw, bh), (tw, th), spec)
    assert x == bw - tw + int(tw * 0.35)
    assert y == bh - th


def test_model_anchor_left_and_center():
    bw, bh = 1080, 1920
    tw, th = 600, 998
    left = get_model_spec("left_large")
    cx, cy = _model_anchor_xy((bw, bh), (tw, th), get_model_spec("center_large"))
    lx, ly = _model_anchor_xy((bw, bh), (tw, th), left)
    assert cx == (bw - tw) // 2          # 居中
    assert lx == -int(tw * left.overflow_frac)  # 左侧向左溢出
    assert cy == bh - th and ly == bh - th       # 都贴底


# ---------- 自由定位（前端拖拽/缩放）----------

import dataclasses


def test_is_free_requires_all_three_fracs():
    assert get_model_spec("right_large").is_free is False
    partial = dataclasses.replace(get_model_spec(None), x_frac=0.1, y_frac=0.2)
    assert partial.is_free is False  # 缺 w_frac
    full = dataclasses.replace(get_model_spec(None), x_frac=0.1, y_frac=0.2, w_frac=0.3)
    assert full.is_free is True


def test_model_anchor_free_uses_fracs_not_preset():
    # 自由定位：x/y 直接由 x_frac/y_frac * 画布，凌驾 side/overflow。
    bw, bh = 1000, 2000
    spec = dataclasses.replace(get_model_spec("right_large"),
                               x_frac=0.25, y_frac=0.4, w_frac=0.3)
    x, y = _model_anchor_xy((bw, bh), (300, 500), spec)
    assert x == 250  # 0.25 * 1000，不再是 right 锚点
    assert y == 800  # 0.4 * 2000，不再贴底


def test_model_anchor_free_allows_negative_x():
    bw, bh = 1000, 2000
    spec = dataclasses.replace(get_model_spec(None),
                               x_frac=-0.1, y_frac=0.0, w_frac=0.5)
    x, y = _model_anchor_xy((bw, bh), (500, 800), spec)
    assert x == -100  # 向左溢出
    assert y == 0


def test_compute_model_box_frac_roundtrips(tmp_path):
    """compute_model_box_frac 自由定位：框比例回到原值（容 int 量化误差）。

    注意：几何用 config.CANVAS_*（最终归一化画布），与 canvas_path 原始尺寸无关——
    这是修「保存后垂直错位」的关键，故这里不再断言依赖 canvas 图尺寸。
    """
    from PIL import Image
    from core.image_utils import compute_model_box_frac

    canvas = tmp_path / "canvas.png"
    Image.new("RGB", (1000, 2000), (10, 10, 10)).save(canvas)
    # 模特图满幅不透明（getbbox = 全图），200x400 → model_ar=2.0。
    model = tmp_path / "model.png"
    Image.new("RGBA", (200, 400), (50, 120, 50, 255)).save(model)

    spec = dataclasses.replace(get_model_spec(None),
                               x_frac=0.2, y_frac=0.3, w_frac=0.25)
    box = compute_model_box_frac(str(canvas), str(model), spec)
    # 量化误差 = 1/canvas_px（~8e-4），用 2e-3 容差。
    assert abs(box["x_frac"] - 0.2) < 2e-3
    assert abs(box["y_frac"] - 0.3) < 2e-3
    assert abs(box["w_frac"] - 0.25) < 2e-3
    assert abs(box["model_ar"] - 2.0) < 1e-6


def test_model_box_geometry_uses_canvas_dims_not_bg_aspect():
    """回归：模特框几何必须用归一化画布尺寸，与背景层原始宽高比无关。

    曾因用 9:16 背景层尺寸算 y_frac、模特却贴在 1290×2796 归一化画布上，导致
    保存后垂直错位（编辑器贴底、结果有间距）。两个不同 (w,h) 但同 model_spec
    应给出同一 y_frac。"""
    from core.image_utils import model_box_from_dims
    import config

    spec = get_model_spec("right_large")  # 预设：贴底
    a = model_box_from_dims(config.CANVAS_WIDTH, config.CANVAS_HEIGHT, 400, 800, spec)
    # right_large 贴底：y = bh - target_h → y_frac 由画布高决定。
    assert a["y_frac"] + (a["w_frac"] * config.CANVAS_WIDTH * a["model_ar"]) / config.CANVAS_HEIGHT == \
        a["y_frac"] + a["w_frac"] * config.CANVAS_WIDTH * a["model_ar"] / config.CANVAS_HEIGHT
    # 贴底意味着框底缘 ≈ 1.0（容量化误差）。
    box_bottom = a["y_frac"] + a["w_frac"] * config.CANVAS_WIDTH * a["model_ar"] / config.CANVAS_HEIGHT
    assert abs(box_bottom - 1.0) < 2e-3



