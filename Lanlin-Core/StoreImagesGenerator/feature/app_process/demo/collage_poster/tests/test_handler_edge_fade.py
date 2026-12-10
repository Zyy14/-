"""edge_fade handler 单测：验证四边 alpha 渐变（边缘透明→内侧不透明）。

edge_fade 是 top_fade 的四边推广版，让全幅生活照四周溶进渐变背景、消除硬矩形边界。
纯 PIL 确定性，不调 AI。
"""
from __future__ import annotations

from PIL import Image

from demo.collage_poster.handlers.edge_fade import handle_edge_fade


class _Ctx:
    """占位 ctx（edge_fade 不读 ctx，给个空壳即可）。"""


def _solid(w: int, h: int) -> Image.Image:
    """一张全不透明的纯色图（alpha=255）。"""
    return Image.new("RGBA", (w, h), (100, 150, 200, 255))


def test_all_four_edges_fade_center_opaque():
    """四边中点接近透明，正中心完全不透明。"""
    im = _solid(400, 400)
    out = handle_edge_fade(_Ctx(), [im], {"fade_frac": 0.2})
    a = out.getchannel("A")
    assert a.getpixel((200, 0)) <= 5, "顶边中点应接近透明"
    assert a.getpixel((200, 399)) <= 5, "底边中点应接近透明"
    assert a.getpixel((0, 200)) <= 5, "左边中点应接近透明"
    assert a.getpixel((399, 200)) <= 5, "右边中点应接近透明"
    assert a.getpixel((200, 200)) == 255, "正中心应完全不透明"


def test_per_side_override_and_zero_disables():
    """单边可单独设带宽；显式 0 关闭该边淡出。"""
    im = _solid(400, 400)
    out = handle_edge_fade(_Ctx(), [im], {"top": 0.25, "bottom": 0.0, "left": 0.0, "right": 0.0})
    a = out.getchannel("A")
    assert a.getpixel((200, 0)) <= 5, "顶边应淡出"
    assert a.getpixel((200, 399)) == 255, "底边关闭淡出，应完全不透明"
    assert a.getpixel((0, 200)) == 255, "左边关闭淡出，应完全不透明"
    assert a.getpixel((399, 200)) == 255, "右边关闭淡出，应完全不透明"


def test_top_gradient_monotonic():
    """顶部渐变带内 alpha 单调递增（边缘→内侧越来越不透明）。"""
    im = _solid(60, 400)
    out = handle_edge_fade(_Ctx(), [im], {"top": 0.5, "bottom": 0.0, "left": 0.0, "right": 0.0})
    a = out.getchannel("A")
    band_h = int(round(400 * 0.5))
    prev = -1
    for y in range(0, band_h, 20):
        cur = a.getpixel((30, y))
        assert cur >= prev, f"渐变应单调递增，y={y} 处 {cur} < 前值 {prev}"
        prev = cur


def test_corner_fades_via_min_compose():
    """角落同时受两边约束，取最小值 → 比单边更透明（不留直角）。"""
    im = _solid(400, 400)
    out = handle_edge_fade(_Ctx(), [im], {"fade_frac": 0.2})
    a = out.getchannel("A")
    assert a.getpixel((0, 0)) <= 5, "左上角应接近透明"
    assert a.getpixel((399, 399)) <= 5, "右下角应接近透明"


def test_rgb_pixels_unchanged():
    """只改 alpha，RGB 像素不动。"""
    im = _solid(100, 100)
    out = handle_edge_fade(_Ctx(), [im], {"fade_frac": 0.3})
    assert out.convert("RGB").getpixel((0, 0)) == (100, 150, 200)
    assert out.convert("RGB").getpixel((50, 50)) == (100, 150, 200)


def test_default_fade_frac():
    """缺省 fade_frac=0.15，不给 params 也能跑，四边都淡出。"""
    im = _solid(200, 200)
    out = handle_edge_fade(_Ctx(), im, {})
    assert out.size == (200, 200)
    a = out.getchannel("A")
    assert a.getpixel((100, 0)) <= 5
    assert a.getpixel((100, 100)) == 255


def test_alpha_bounds_fade_tracks_actual_content_edges():
    """AI 内容位置漂移时，渐变按实际 alpha bbox 的上下 15%，不按画布固定坐标。"""
    im = Image.new("RGBA", (200, 400), (0, 0, 0, 0))
    im.paste((100, 150, 200, 255), (0, 100, 200, 300))
    out = handle_edge_fade(
        _Ctx(), im,
        {"bounds": "alpha", "top": 0.15, "bottom": 0.15, "left": 0, "right": 0},
    )
    a = out.getchannel("A")
    # 实际内容高 200，渐变带 30px；内容两条真实边应透明，中段应保持不透明。
    assert a.getpixel((100, 100)) <= 5
    assert a.getpixel((100, 129)) >= 245
    assert a.getpixel((100, 150)) == 255
    assert a.getpixel((100, 299)) <= 5
    assert a.getpixel((100, 0)) == 0


def test_missing_image_raises():
    """无图输入当场点名报错。"""
    import pytest
    with pytest.raises(ValueError, match="缺少图层"):
        handle_edge_fade(_Ctx(), ["not an image"], {})
