"""text_effects 内核地基测试。

守护四件事：
1. Geometry 排版与锚点几何：块局部 9 锚点 + 由 band 平移到画布绝对坐标正确。
2. resolve_color 三种取值（accent / readable_on_white / [r,g,b]）。
3. 空 effects 的 render_text_layer 产出尺寸不变、像素不变的图（骨架行为）。
4. 未知 type 不抛异常（跳过 + warning）。
"""

from __future__ import annotations

import inspect
from dataclasses import replace

import pytest
from PIL import Image, ImageChops

import text_overlay
from core.text_effects import Geometry, Palette, render_text_layer, register, resolve_color
from core.text_style import DEFAULT_TEXT_STYLE, TextStyle, readable_on_white


CANVAS = (1080, 1920)
APP_SIZE = (1179, 2556)
# 文字块几何中心 (center_x, center_y)（plan 22：中心点居中语义）。
CENTER = (540, 550)


# ---------------------------------------------------------------- Geometry

def test_geometry_block_anchors_centered_on_point():
    g = Geometry(CANVAS, "Hello World", DEFAULT_TEXT_STYLE, CENTER, app_size=APP_SIZE)
    center_x, center_y = CENTER

    assert g.glyphs, "应至少有字形"
    assert g.total_h > 0

    # 文字块几何中心对齐 center（垂直中心 = center_y，水平中心 = center_x）。
    bx0, by0, bx1, by1 = g.block_box
    assert abs((by0 + by1) // 2 - center_y) <= 1
    assert abs((bx0 + bx1) // 2 - center_x) <= 1

    # 9 锚点齐全且自洽。
    a = g.anchors
    for suffix in (
        "top_left", "top", "top_right",
        "left", "center", "right",
        "bottom_left", "bottom", "bottom_right",
    ):
        assert f"block.{suffix}" in a
    assert a["block.top_left"] == (bx0, by0)
    assert a["block.bottom_right"] == (bx1, by1)
    assert a["block.center"] == ((bx0 + bx1) // 2, (by0 + by1) // 2)
    # center_x 落在块水平范围内。
    assert bx0 <= center_x <= bx1


def test_geometry_main_sub_and_glyph_anchors():
    g = Geometry(CANVAS, "Hello there friend", DEFAULT_TEXT_STYLE, CENTER, app_size=APP_SIZE)
    a = g.anchors
    # 首单词模式：有主标题行与副标题行。
    assert "main.center" in a
    assert "sub.center" in a
    # 主标题在副标题之上。
    assert a["main.bottom"][1] <= a["sub.top"][1]
    # glyph 首末锚点存在且首字形不晚于末字形（按阅读序）。
    assert "glyph.first" in a and "glyph.last" in a
    assert a["glyph.first"][0] <= a["glyph.last"][0] or \
        a["glyph.first"][1] <= a["glyph.last"][1]


def test_geometry_block_vertically_centered():
    # 中心点定位：文字块顶 = center_y - total_h/2（无上界钳制）。
    center = (540, 300)
    g = Geometry(CANVAS, "Big Headline Words", DEFAULT_TEXT_STYLE, center, app_size=APP_SIZE)
    assert g.card_y == int(round(300 - g.total_h / 2.0))


def test_geometry_empty_title_no_glyphs():
    g = Geometry(CANVAS, "   ", DEFAULT_TEXT_STYLE, CENTER, app_size=APP_SIZE)
    assert g.glyphs == []
    assert g.anchors == {}


# ---------------------------------------------------------------- 调色板

def test_resolve_color_accent():
    accent = (12, 34, 56)
    assert resolve_color("accent", accent) == (12, 34, 56)


def test_resolve_color_readable_on_white():
    accent = (255, 240, 80)  # 高亮黄，会被压暗
    assert resolve_color("readable_on_white", accent) == tuple(readable_on_white(accent))


def test_resolve_color_rgb_literal():
    assert resolve_color([10, 20, 30], (0, 0, 0)) == (10, 20, 30)
    assert resolve_color((1, 2, 3, 255), (0, 0, 0)) == (1, 2, 3)


def test_palette_resolve_delegates():
    p = Palette(accent_rgb=(9, 8, 7))
    assert p.resolve("accent") == (9, 8, 7)
    assert p.resolve([1, 2, 3]) == (1, 2, 3)


# ---------------------------------------------------------------- 渲染管线

def test_render_empty_effects_pixels_unchanged():
    base = Image.new("RGBA", CANVAS, (123, 200, 50, 255))
    style = TextStyle(effects=())  # 空效果 → 透明层 → 画布不变
    out = render_text_layer(
        base, "Hello World", accent_rgb=(255, 0, 0),
        app_size=APP_SIZE, style=style,
    )
    assert out.size == base.size
    diff = ImageChops.difference(out, base)
    assert diff.getbbox() is None, "空 effects 不应改动任何像素"


def test_render_empty_title_returns_same_size():
    base = Image.new("RGBA", CANVAS, (0, 0, 0, 255))
    out = render_text_layer(base, "", app_size=APP_SIZE, style=DEFAULT_TEXT_STYLE)
    assert out.size == base.size


def test_render_unknown_effect_type_does_not_raise():
    base = Image.new("RGBA", CANVAS, (255, 255, 255, 255))
    style = TextStyle(effects=({"type": "no_such_effect", "foo": 1},))
    out = render_text_layer(base, "Hello", app_size=APP_SIZE, style=style)
    # 未知 type 被跳过，画布不变。
    assert out.size == base.size
    assert ImageChops.difference(out, base).getbbox() is None


def test_register_and_dispatch_collects_layers_by_z():
    # 注册一个临时效果，验证 handler 被调用且层按 z 合成。
    @register("__test_fill_red__")
    def _red(geometry, palette, params):
        layer = Image.new("RGBA", geometry.base_size, (255, 0, 0, 255))
        return [(20, layer)]

    base = Image.new("RGBA", CANVAS, (0, 0, 0, 255))
    style = TextStyle(effects=({"type": "__test_fill_red__"},))
    out = render_text_layer(base, "Hi", app_size=APP_SIZE, style=style)
    assert out.getpixel((10, 10)) == (255, 0, 0, 255)


# ---------------------------------------------------------------- 分段强调（plan 19）

def test_emphasis_first_word_matches_legacy_split():
    # emphasis_mode=first_word / n=1：强调段=首词、普通段=其余（等价历史首词大字分段）。
    style = replace(DEFAULT_TEXT_STYLE, emphasis_mode="first_word", emphasis_n=1)
    g = Geometry(CANVAS, "Capture Color Anchors", style, CENTER, app_size=APP_SIZE)

    emphasis = [wd for wd in g.word_draws if wd["is_main"]]
    normal = [wd for wd in g.word_draws if not wd["is_main"]]

    assert [wd["word"] for wd in emphasis] == ["Capture"]
    assert [wd["word"] for wd in normal] == ["Color", "Anchors"]
    # 强调段字号大于普通段。
    assert emphasis[0]["size"] > normal[0]["size"]


def test_emphasis_first_n_two_words():
    # first_n / n=2：前两词进强调段，其余普通段。
    style = replace(DEFAULT_TEXT_STYLE, emphasis_mode="first_n", emphasis_n=2)
    g = Geometry(CANVAS, "One Two Three Four", style, CENTER, app_size=APP_SIZE)

    emphasis = [wd["word"] for wd in g.word_draws if wd["is_main"]]
    normal = [wd["word"] for wd in g.word_draws if not wd["is_main"]]

    assert emphasis == ["One", "Two"]
    assert normal == ["Three", "Four"]


def test_emphasis_n_clamped_to_word_count():
    # emphasis_n 超过词数时被钳到词数：全部进强调段、无普通段。
    style = replace(DEFAULT_TEXT_STYLE, emphasis_mode="first_n", emphasis_n=9)
    g = Geometry(CANVAS, "Just Two", style, CENTER, app_size=APP_SIZE)

    assert all(wd["is_main"] for wd in g.word_draws)
    assert [wd["word"] for wd in g.word_draws] == ["Just", "Two"]


def test_emphasis_uniform_all_equal_size_and_can_wrap():
    # uniform：全句等大、无强调段，且超宽长句能多行换行。
    style = replace(DEFAULT_TEXT_STYLE, emphasis_mode="uniform")
    long_title = "Capture Color Anchors Across Every Single Screen Today Now"
    g = Geometry(CANVAS, long_title, style, CENTER, app_size=APP_SIZE)

    sizes = {wd["size"] for wd in g.word_draws}
    assert len(sizes) == 1, "uniform 应整句等大"
    # 长句应折成多行。
    assert len(g.lines) > 1


def test_geometry_no_longer_accepts_show_subtitle():
    # show_subtitle 入参已移除：作为关键字传入应 TypeError。
    with pytest.raises(TypeError):
        Geometry(
            CANVAS, "Hello World", DEFAULT_TEXT_STYLE, CENTER,
            app_size=APP_SIZE, show_subtitle=False,
        )


def test_add_headline_signature_drops_show_subtitle():
    # text_overlay.add_headline / add_headline_im 签名不再含 show_subtitle。
    assert "show_subtitle" not in inspect.signature(text_overlay.add_headline).parameters
    assert "show_subtitle" not in inspect.signature(text_overlay.add_headline_im).parameters


# ---------------------------------------------------- plan 73：新颜色字段渲染接通

def _channel_present(img, target_rgb, tol=40):
    """画布中是否存在接近 target_rgb 的像素（用于粗略断言某色被画出）。"""
    px = img.convert("RGB").load()
    W, H = img.size
    tr, tg, tb = target_rgb
    for y in range(0, H, 3):
        for x in range(0, W, 3):
            r, g, b = px[x, y]
            if abs(r - tr) <= tol and abs(g - tg) <= tol and abs(b - tb) <= tol:
                return True
    return False


def test_sub_color_rgb_rendered():
    """sub_color_rgb 非空时副标题（普通段）确以该色画出。"""
    base = Image.new("RGBA", CANVAS, (20, 20, 20, 255))
    style = TextStyle(sub_color_rgb=(0, 200, 255), emphasis_mode="first_n", emphasis_n=1)
    out = render_text_layer(base, "Hello Bright World", app_size=APP_SIZE, style=style)
    assert _channel_present(out, (0, 200, 255)), "副标题应以 sub_color_rgb 画出"


def test_sub_stroke_rgba_rendered():
    """sub_stroke_rgba 非空时副标题带该色描边（描边色出现在画布）。"""
    base = Image.new("RGBA", CANVAS, (255, 255, 255, 255))
    style = TextStyle(
        sub_color_rgb=(255, 255, 255),
        sub_stroke_rgba=(220, 0, 120, 255),
        sub_stroke_frac=0.08,
        emphasis_mode="first_n", emphasis_n=1,
    )
    out = render_text_layer(base, "Hello Vivid World", app_size=APP_SIZE, style=style)
    assert _channel_present(out, (220, 0, 120)), "副标题应带 sub_stroke_rgba 描边"


def test_shadow_rgb_colored_shadow_rendered():
    """shadow_rgb 非空时投影为该彩色（而非黑色）。"""
    base = Image.new("RGBA", CANVAS, (255, 255, 255, 255))
    style = TextStyle(shadow_rgb=(255, 0, 0), shadow_alpha=255, shadow_blur=0)
    out = render_text_layer(base, "Shadow Test", app_size=APP_SIZE, style=style)
    assert _channel_present(out, (255, 0, 0), tol=60), "投影应为指定彩色（红）"


def test_new_color_fields_none_zero_drift():
    """三新字段全 None（默认）时与不设它们逐像素一致（零漂移）。"""
    base = Image.new("RGBA", CANVAS, (80, 120, 200, 255))
    s_default = TextStyle()
    s_explicit_none = TextStyle(
        sub_stroke_rgba=None, sub_stroke_frac=0.0, shadow_rgb=None,
    )
    a = render_text_layer(base, "Hello World", app_size=APP_SIZE, style=s_default)
    b = render_text_layer(base, "Hello World", app_size=APP_SIZE, style=s_explicit_none)
    assert ImageChops.difference(a, b).getbbox() is None, "默认新字段不应改动像素"
