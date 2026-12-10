"""top_fade handler 单测：验证顶部 alpha 渐变（顶透明→下不透明）。

top_fade 让生活照等图层与背景自然融合：顶部虚化淡出、底部保持完全不透明。
纯 PIL 确定性，不调 AI。
"""
from __future__ import annotations

from PIL import Image

from demo.collage_poster.handlers.top_fade import handle_top_fade


class _Ctx:
    """占位 ctx（top_fade 不读 ctx，给个空壳即可）。"""


def _solid(w: int, h: int) -> Image.Image:
    """一张全不透明的纯色图（alpha=255）。"""
    return Image.new("RGBA", (w, h), (100, 150, 200, 255))


def test_top_is_transparent_bottom_is_opaque():
    """顶行 alpha 接近 0（透明），底行 alpha=255（不透明）。"""
    im = _solid(200, 400)
    out = handle_top_fade(_Ctx(), [im], {"height_frac": 0.25})
    assert out.size == (200, 400)
    a = out.getchannel("A")
    # 顶行透明
    assert a.getpixel((100, 0)) <= 5, f"顶行应接近透明，实际 {a.getpixel((100, 0))}"
    # 底行不透明
    assert a.getpixel((100, 399)) == 255, "底行应完全不透明"


def test_gradient_is_monotonic_in_band():
    """渐变带内 alpha 单调递增（从顶到下越来越不透明）。"""
    im = _solid(50, 400)
    out = handle_top_fade(_Ctx(), [im], {"height_frac": 0.5})
    a = out.getchannel("A")
    band_h = int(round(400 * 0.5))
    prev = -1
    for y in range(0, band_h, 20):
        cur = a.getpixel((25, y))
        assert cur >= prev, f"渐变应单调递增，y={y} 处 {cur} < 前值 {prev}"
        prev = cur


def test_below_band_stays_fully_opaque():
    """渐变带以下区域保持完全不透明（原 alpha 不变）。"""
    im = _solid(50, 400)
    out = handle_top_fade(_Ctx(), [im], {"height_frac": 0.25})
    a = out.getchannel("A")
    band_h = int(round(400 * 0.25))
    # 带下方随机取几行，都应是 255
    for y in (band_h + 10, 250, 399):
        assert a.getpixel((25, y)) == 255, f"带下方 y={y} 应完全不透明"


def test_rgb_pixels_unchanged():
    """只改 alpha，RGB 像素不动。"""
    im = _solid(30, 100)
    out = handle_top_fade(_Ctx(), [im], {"height_frac": 0.3})
    # 顶行虽透明，但 RGB 仍是原色
    assert out.convert("RGB").getpixel((15, 0)) == (100, 150, 200)
    assert out.convert("RGB").getpixel((15, 99)) == (100, 150, 200)


def test_default_height_frac():
    """缺省 height_frac=0.25，不给 params 也能跑。"""
    im = _solid(40, 200)
    out = handle_top_fade(_Ctx(), im, {})
    assert out.size == (40, 200)
    a = out.getchannel("A")
    assert a.getpixel((20, 0)) <= 5
    assert a.getpixel((20, 199)) == 255


def test_missing_image_raises():
    """无图输入当场点名报错。"""
    import pytest
    with pytest.raises(ValueError, match="缺少图层"):
        handle_top_fade(_Ctx(), ["not an image"], {})
