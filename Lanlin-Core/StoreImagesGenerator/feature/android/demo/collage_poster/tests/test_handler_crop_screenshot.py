"""crop_screenshot handler 单测：纯 PIL、不碰 AI。三种 fit + 锚点各自钉死。

  - cover：等比铺满目标后按锚点裁切（不变形、不留空）——card-fan 套机模前统一比例用。
  - contain：等比放入目标、按锚点补边（不变形、不裁切）。
  - stretch：直接拉伸到目标（会变形）。
  - anchor：top/center/bottom × left/center/right 两维独立解析，决定裁切/补边落点。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_crop_screenshot.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.crop_screenshot import handle_crop_screenshot


def _ctx() -> Context:
    shared = ProjectInput(
        project_name="S", app_desc="d", slogan="s",
        screenshots=("s.png",), canvas=Canvas(1290, 2796),
    )
    # ai=None：本 handler 全程不该碰 AI，碰了当场 AttributeError。
    return Context(shared=shared, ai=None, resolve_asset=lambda r: r, seed=1)


def _tall(size=(1290, 2796)) -> Image.Image:
    """比目标更瘦高的源图（截图原始比例 0.46）：顶部一条红、底部一条蓝，用于验证锚点。"""
    im = Image.new("RGBA", size, (0, 200, 0, 255))
    im.paste((255, 0, 0, 255), (0, 0, size[0], 10))            # 顶边一条红
    im.paste((0, 0, 255, 255), (0, size[1] - 10, size[0], size[1]))  # 底边一条蓝
    return im


# —— 入参 / params 校验 ——

def test_needs_one_image():
    with pytest.raises(ValueError, match="需要 1 张 Image"):
        handle_crop_screenshot(_ctx(), [], {"target_size": [100, 100]})


def test_target_size_required():
    with pytest.raises(ValueError, match="target_size"):
        handle_crop_screenshot(_ctx(), [_tall()], {})


@pytest.mark.parametrize("bad", [[0, 100], [100, -1], [100]])
def test_bad_target_size_raises(bad):
    with pytest.raises(ValueError):
        handle_crop_screenshot(_ctx(), [_tall()], {"target_size": bad})


def test_bad_fit_raises():
    with pytest.raises(ValueError, match="fit"):
        handle_crop_screenshot(_ctx(), [_tall()], {"target_size": [100, 100], "fit": "zoom"})


def test_bad_anchor_raises():
    with pytest.raises(ValueError, match="anchor"):
        handle_crop_screenshot(
            _ctx(), [_tall()], {"target_size": [100, 100], "anchor": "diagonal"},
        )


# —— cover：铺满 + 锚点裁切 ——

def test_cover_returns_exact_target_size():
    out = handle_crop_screenshot(
        _ctx(), [_tall()], {"target_size": [867, 1601], "fit": "cover"},
    )
    assert out.size == (867, 1601)
    assert out.mode == "RGBA"


def test_cover_top_anchor_keeps_top_crops_bottom():
    """源比目标更瘦高：cover 等比放大到宽刚好盖住，纵向溢出。top 锚点 → 保住顶部、裁掉底部。"""
    out = handle_crop_screenshot(
        _ctx(), [_tall()], {"target_size": [867, 1601], "fit": "cover", "anchor": "top"},
    )
    # 顶部那条红仍在（顶边保留），底部那条蓝被裁掉（不在画面）。
    assert out.getpixel((out.size[0] // 2, 2)) == (255, 0, 0, 255)
    assert out.getpixel((out.size[0] // 2, out.size[1] - 2)) != (0, 0, 255, 255)


def test_cover_bottom_anchor_keeps_bottom():
    out = handle_crop_screenshot(
        _ctx(), [_tall()], {"target_size": [867, 1601], "fit": "cover", "anchor": "bottom"},
    )
    # bottom 锚点 → 保住底部那条蓝，裁掉顶部那条红。
    assert out.getpixel((out.size[0] // 2, out.size[1] - 2)) == (0, 0, 255, 255)
    assert out.getpixel((out.size[0] // 2, 2)) != (255, 0, 0, 255)


def test_cover_no_stretch_keeps_aspect():
    """cover 是等比缩放：绿色主体不变形（对角线两点仍是绿，非拉伸产生的杂色）。"""
    out = handle_crop_screenshot(
        _ctx(), [_tall()], {"target_size": [1125, 2143], "fit": "cover", "anchor": "center"},
    )
    assert out.getpixel((out.size[0] // 2, out.size[1] // 2)) == (0, 200, 0, 255)


# —— contain：放入 + 补边 ——

def test_contain_full_image_visible_with_pad():
    """contain：整图放入不裁切，顶红底蓝都在；不足处默认透明补边。"""
    out = handle_crop_screenshot(
        _ctx(), [_tall()], {"target_size": [900, 900], "fit": "contain", "anchor": "center"},
    )
    assert out.size == (900, 900)
    # 源瘦高 → 缩放后高占满、宽不足 → 左右透明补边；左边缘一列应透明。
    assert out.getpixel((0, 450))[3] == 0


def test_contain_pad_color():
    out = handle_crop_screenshot(
        _ctx(), [_tall()],
        {"target_size": [900, 900], "fit": "contain", "pad_color": [10, 20, 30]},
    )
    # 左边缘补边用了指定纯色（不透明）。
    assert out.getpixel((0, 450)) == (10, 20, 30, 255)


# —— stretch：拉伸变形 ——

def test_stretch_fills_target_exactly():
    out = handle_crop_screenshot(
        _ctx(), [_tall()], {"target_size": [400, 400], "fit": "stretch"},
    )
    assert out.size == (400, 400)
    # 拉伸铺满：中间仍是绿主体。
    assert out.getpixel((200, 200)) == (0, 200, 0, 255)


# —— 默认值 / 确定性 ——

def test_default_fit_is_cover():
    out = handle_crop_screenshot(_ctx(), [_tall()], {"target_size": [867, 1601]})
    assert out.size == (867, 1601)


def test_deterministic():
    im = _tall()
    p = {"target_size": [867, 1601], "fit": "cover", "anchor": "top"}
    a = handle_crop_screenshot(_ctx(), [im], p)
    b = handle_crop_screenshot(_ctx(), [im], p)
    assert a.tobytes() == b.tobytes()
