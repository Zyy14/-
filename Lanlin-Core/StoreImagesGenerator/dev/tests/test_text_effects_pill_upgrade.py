"""胶囊/描边增量能力测试（plan 122）。

守护点：
1. 新参数全部默认关闭时，_draw_pill 与旧行为逐像素一致（回归门槛的单元版）。
2. alpha_gradient：开启后胶囊左右两端 alpha 明显不同（左透右实）。
3. edge_blur：开启后边缘出现半透明过渡带（羽化）。
4. corner_radii：左角=直角、右角=圆角时，左上角像素实心、右上角圆角处透明。
5. 渐变描边：stroke gradient 开启后描边上下颜色不同；纯色路径不变。
6. list 颜色（JSON 反序列化形态）不再让 _draw_pill 抛 TypeError（bug 修复）。
"""
from __future__ import annotations

from types import SimpleNamespace

from PIL import Image, ImageChops, ImageDraw

from core.text_effects import Geometry, Palette
from core.text_effects.base import _draw_pill
from core.text_effects.stroke import stroke_handler
from core.text_style import get_text_style

CANVAS = (600, 300)
BOX = (100, 110, 500, 190)  # px0,py0,px1,py1
RADIUS = 40


def _blank():
    return Image.new("RGBA", CANVAS, (0, 0, 0, 0))


def _draw(pill):
    layer = _blank()
    shadow = _blank()
    _draw_pill(layer, ImageDraw.Draw(shadow), BOX, RADIUS, pill)
    return layer


def _base_pill(**kw):
    defaults = dict(
        fill_rgba=(255, 200, 100, 255),
        fill_gradient=None,
        bevel_highlight_rgba=None,
        shadow_alpha=80,
    )
    defaults.update(kw)
    return SimpleNamespace(**defaults)


# ---------------------------------------------------------------- 1. 默认关闭=旧行为
def test_defaults_off_matches_legacy_solid():
    """新字段全不传（getattr 回落）时，纯色胶囊应与只带旧字段的输出逐像素一致。"""
    legacy = SimpleNamespace(
        fill_rgba=(255, 200, 100, 255), fill_gradient=None,
        bevel_highlight_rgba=None, shadow_alpha=80,
    )
    advanced_off = _base_pill(alpha_gradient=None, edge_blur=0, corner_radii=None)
    a = _draw(legacy)
    b = _draw(advanced_off)
    assert ImageChops.difference(a, b).getbbox() is None


def test_defaults_off_matches_legacy_gradient():
    """竖直 RGB 渐变 + 新字段全关，应与旧渐变路径逐像素一致。"""
    legacy = SimpleNamespace(
        fill_rgba=(255, 255, 255, 255),
        fill_gradient=((150, 102, 240), (92, 50, 178)),
        bevel_highlight_rgba=None, shadow_alpha=90,
    )
    advanced_off = _base_pill(
        fill_rgba=(255, 255, 255, 255),
        fill_gradient=((150, 102, 240), (92, 50, 178)),
        shadow_alpha=90, alpha_gradient=None, edge_blur=0, corner_radii=None,
    )
    assert ImageChops.difference(_draw(legacy), _draw(advanced_off)).getbbox() is None


# ---------------------------------------------------------------- 2. alpha 渐变
def test_alpha_gradient_left_transparent_right_opaque():
    pill = _base_pill(alpha_gradient={"start": 0, "end": 255, "angle": "horizontal"})
    layer = _draw(pill)
    ymid = (BOX[1] + BOX[3]) // 2
    left_a = layer.getpixel((BOX[0] + 20, ymid))[3]
    right_a = layer.getpixel((BOX[2] - 20, ymid))[3]
    assert left_a < 60, f"左端应接近透明，实际 {left_a}"
    assert right_a > 200, f"右端应接近不透明，实际 {right_a}"


# ---------------------------------------------------------------- 3. 边缘羽化
def test_edge_blur_produces_soft_edge():
    hard = _draw(_base_pill())
    soft = _draw(_base_pill(edge_blur=8))
    # 羽化后本体外缘应出现硬边版没有的半透明像素（差异非空）。
    assert ImageChops.difference(hard, soft).getbbox() is not None
    # 顶边缘外一点：硬边为 0，羽化后 >0。
    x = (BOX[0] + BOX[2]) // 2
    y_edge = BOX[1] - 2
    assert hard.getpixel((x, y_edge))[3] == 0
    assert soft.getpixel((x, y_edge))[3] > 0


# ---------------------------------------------------------------- 4. 非对称圆角
def test_corner_radii_left_square_right_round():
    # 左角 frac=0（直角），右角 frac=0.5（圆角）。
    pill = _base_pill(corner_radii=(0.0, 0.5, 0.5, 0.0))
    layer = _draw(pill)
    # 左上角像素应实心（直角），右上角同偏移处应透明（被圆角切掉）。
    tl = layer.getpixel((BOX[0] + 1, BOX[1] + 1))[3]
    tr = layer.getpixel((BOX[2] - 1, BOX[1] + 1))[3]
    assert tl > 200, f"左上角应实心（直角），实际 alpha={tl}"
    assert tr < 60, f"右上角应被圆角切掉，实际 alpha={tr}"


# ---------------------------------------------------------------- 5. list 颜色不崩
def test_list_color_does_not_crash():
    """JSON 反序列化出的颜色是 list，_draw_pill 应能正常绘制（bug 修复）。"""
    pill = SimpleNamespace(
        fill_rgba=[255, 200, 100, 255],
        fill_gradient=None,
        bevel_highlight_rgba=[255, 240, 210, 220],
        shadow_alpha=80,
    )
    layer = _draw(pill)  # 不应抛 TypeError
    assert layer.getbbox() is not None


# ---------------------------------------------------------------- 6. 渐变描边
def _geom(title="Sort"):
    style = get_text_style("neon_pill")
    return Geometry(CANVAS, title, style, (300, 150), app_size=(1179, 2556))


def test_stroke_gradient_top_bottom_differ():
    g, p = _geom(), Palette(accent_rgb=(255, 200, 90))
    produced = stroke_handler(g, p, {
        "width_frac": 0.08,
        "gradient": {"colors": [[220, 40, 40], [40, 40, 220]]},
    })
    assert len(produced) == 1
    layer = produced[0][1]
    bbox = layer.getbbox()
    assert bbox is not None
    # 顶部偏红、底部偏蓝：扫整条 bbox 宽找该行首个非透明像素比较。
    def _sample(yfrac):
        y = int(bbox[1] + (bbox[3] - bbox[1]) * yfrac)
        for xx in range(bbox[0], bbox[2]):
            px = layer.getpixel((xx, y))
            if px[3] > 100:
                return px
        return None
    top = _sample(0.08)
    bot = _sample(0.92)
    assert top is not None and bot is not None
    assert top[0] > top[2], f"顶部应偏红，实际 {top}"
    assert bot[2] > bot[0], f"底部应偏蓝，实际 {bot}"


def test_stroke_solid_unchanged_without_gradient():
    """不传 gradient 时描边应为纯色（各非透明像素 RGB 一致）。"""
    g, p = _geom(), Palette(accent_rgb=(255, 200, 90))
    produced = stroke_handler(g, p, {"width_frac": 0.06, "color": [200, 90, 30, 255]})
    layer = produced[0][1]
    bbox = layer.getbbox()
    assert bbox is not None
    # 纯色描边：主体像素应恒为目标色，抗锯齿边缘只在其邻近浅化，不应出现异色（如渐变的蓝端）。
    counts = {}
    for y in range(bbox[1], bbox[3]):
        for x in range(bbox[0], bbox[2]):
            px = layer.getpixel((x, y))
            if px[3] > 200:
                counts[px[:3]] = counts.get(px[:3], 0) + 1
    assert counts, "应有实心描边像素"
    dominant = max(counts, key=counts.get)
    assert dominant == (200, 90, 30), f"主体色应为目标纯色，实际 {dominant}"
    # 所有实心像素都应是该色的深浅变体（R>G>B、且接近），不得出现蓝多于红这种异色。
    for (r, g, b) in counts:
        assert r >= g >= b, f"纯色描边不应出现异色像素 {(r, g, b)}"
