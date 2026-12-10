"""胶囊带 quad_offsets 不规则四边形能力测试（plan 126）。

守护点：
1. 带 quad_offsets 的最小 style 走 render_text_layer 不抛异常、产物尺寸不变。
2. 零漂移：不传 quad_offsets 时仍走老的 rounded_rectangle 路径，产物非全透明。
3. 四边形生效：_draw_pill 含 quad_offsets vs 不含 → 逐像素不同；左高右低时左侧顶部
   有实心像素、右侧对应位置透明；投影层非空。
"""
from __future__ import annotations

from types import SimpleNamespace

from PIL import Image, ImageChops, ImageDraw

from core.text_effects import Geometry, Palette, render_text_layer
from core.text_effects.base import _draw_pill
from core.text_style import TextStyle

CANVAS = (600, 300)
APP_SIZE = (1179, 2556)
BOX = (100, 110, 500, 190)  # px0,py0,px1,py1
RADIUS = 40

# 左高右低：左两角上抬（负 y）、右两角下压（正 y），角序 tl/tr/br/bl。
QUAD_LEFT_HIGH = [[0, -0.4], [0, 0.3], [0, 0.3], [0, -0.4]]


def _blank():
    return Image.new("RGBA", CANVAS, (0, 0, 0, 0))


def _draw(pill):
    layer = _blank()
    shadow = _blank()
    _draw_pill(layer, ImageDraw.Draw(shadow), BOX, RADIUS, pill)
    return layer, shadow


def _base_pill(**kw):
    defaults = dict(
        fill_rgba=(38, 28, 120, 255),
        fill_gradient=None,
        bevel_highlight_rgba=None,
        shadow_alpha=255,
    )
    defaults.update(kw)
    return SimpleNamespace(**defaults)


# ---------------------------------------------------------------- 1. render 管线冒烟
def test_quad_pill_render_pipeline_smoke():
    base = Image.new("RGBA", CANVAS, (30, 30, 30, 255))
    style = TextStyle(
        main_size_frac=0.16,
        effects=(
            {
                "type": "decor", "source": "shape", "shape": "pill", "mode": "band",
                "which": "main", "z": -30,
                "fill": [38, 28, 120, 255],
                "quad_offsets": QUAD_LEFT_HIGH,
                "shadow_color": [255, 255, 255, 255],
                "shadow_offset": [8, 14],
                "shadow_blur": 0,
            },
        ),
    )
    out = render_text_layer(base, "Hello World", accent_rgb=(255, 120, 60),
                            app_size=APP_SIZE, style=style)
    assert out.size == base.size
    # 深底横幅应在画布上留下可见改动（比较 RGB，Pillow 12 的 getbbox 默认只看 alpha）。
    diff = ImageChops.difference(out.convert("RGB"), base.convert("RGB"))
    assert diff.getbbox() is not None


# ---------------------------------------------------------------- 2. 零漂移
def test_no_quad_offsets_uses_rounded_rect_path():
    """不传 quad_offsets（None）时仍走旧 rounded_rectangle 路径，产物非全透明。"""
    layer, _ = _draw(_base_pill(quad_offsets=None))
    assert layer.getbbox() is not None
    # 旧路径下四角落在 box 内：box 顶行中点应实心。
    xmid = (BOX[0] + BOX[2]) // 2
    assert layer.getpixel((xmid, BOX[1] + 2))[3] > 200


# ---------------------------------------------------------------- 3. 四边形生效
def test_quad_offsets_changes_pixels():
    plain, _ = _draw(_base_pill(quad_offsets=None))
    quad, _ = _draw(_base_pill(quad_offsets=QUAD_LEFT_HIGH))
    assert ImageChops.difference(plain, quad).getbbox() is not None


def test_quad_left_high_right_low_geometry():
    """左高右低：box 顶边上方一点，左侧应实心（角上抬进去了）、右侧应透明。"""
    layer, shadow = _draw(_base_pill(quad_offsets=QUAD_LEFT_HIGH))
    # 左角上抬 0.4*pill_h ≈ 32px：box 顶边上方 15px 处左侧已被四边形覆盖。
    y_above = BOX[1] - 15
    left_a = layer.getpixel((BOX[0] + 30, y_above))[3]
    right_a = layer.getpixel((BOX[2] - 30, y_above))[3]
    assert left_a > 200, f"左侧顶部应实心（左角上抬），实际 alpha={left_a}"
    assert right_a < 60, f"右侧顶部对应位置应透明（右角下压），实际 alpha={right_a}"
    # 投影层非空。
    assert shadow.getbbox() is not None


def test_quad_offsets_gradient_fill():
    """竖直渐变 + quad_offsets：产物非空、不抛异常。"""
    layer, _ = _draw(_base_pill(
        fill_gradient=((150, 102, 240), (92, 50, 178)),
        quad_offsets=QUAD_LEFT_HIGH,
    ))
    assert layer.getbbox() is not None


# ---------------------------------------------------------------- 6. fill_gradient_angle 水平渐变（plan 128）
# 用零位移四边形 + 强对比左右两色，便于沿 x 轴取样验证方向。
GRAD_LR = ((255, 0, 0), (0, 0, 255))  # 左红右蓝


def _row_colors(layer, y):
    """取 box 内左/中/右三点的 RGB（避开圆角/边缘）。"""
    xl = BOX[0] + 20
    xr = BOX[2] - 20
    return (
        layer.getpixel((xl, y))[:3],
        layer.getpixel(((BOX[0] + BOX[2]) // 2, y))[:3],
        layer.getpixel((xr, y))[:3],
    )


def test_fill_gradient_angle_default_is_vertical():
    """不传 fill_gradient_angle → 与显式 'vertical' 逐像素一致（零漂移）。"""
    none_, _ = _draw(_base_pill(quad_offsets=QUAD_ZERO, fill_gradient=GRAD_LR))
    vert, _ = _draw(_base_pill(
        quad_offsets=QUAD_ZERO, fill_gradient=GRAD_LR, fill_gradient_angle="vertical",
    ))
    assert ImageChops.difference(none_, vert).getbbox() is None


def test_fill_gradient_horizontal_polygon_branch():
    """polygon 分支水平渐变：同一行内左偏红、右偏蓝（R 递减、B 递增）。"""
    layer, _ = _draw(_base_pill(
        quad_offsets=QUAD_ZERO, fill_gradient=GRAD_LR, fill_gradient_angle="horizontal",
    ))
    ymid = (BOX[1] + BOX[3]) // 2
    (rl, gl, bl), _mid, (rr, gr, br) = _row_colors(layer, ymid)
    assert rl > rr, f"左侧 R 应更大（偏红），左R={rl} 右R={rr}"
    assert br > bl, f"右侧 B 应更大（偏蓝），左B={bl} 右B={br}"


def test_fill_gradient_horizontal_vs_vertical_differ():
    """同一填充色，水平 vs 竖直 → 逐像素不同。"""
    horiz, _ = _draw(_base_pill(
        quad_offsets=QUAD_ZERO, fill_gradient=GRAD_LR, fill_gradient_angle="horizontal",
    ))
    vert, _ = _draw(_base_pill(
        quad_offsets=QUAD_ZERO, fill_gradient=GRAD_LR, fill_gradient_angle="vertical",
    ))
    # 比较 RGB：两者 alpha 相同（都在盒内实心），Pillow 12 的 getbbox 默认只看 alpha。
    diff = ImageChops.difference(horiz.convert("RGB"), vert.convert("RGB"))
    assert diff.getbbox() is not None


def test_fill_gradient_horizontal_rounded_rect_path():
    """旧 rounded_rect 路径（无 quad_offsets）也遵从水平方向：左偏红右偏蓝。"""
    layer, _ = _draw(_base_pill(fill_gradient=GRAD_LR, fill_gradient_angle="horizontal"))
    ymid = (BOX[1] + BOX[3]) // 2
    (rl, _gl, bl), _mid, (rr, _gr, br) = _row_colors(layer, ymid)
    assert rl > rr and br > bl


def test_fill_gradient_horizontal_advanced_path_with_edge_blur():
    """增量路径（edge_blur>0）水平渐变不抛异常、方向正确、pad 区无灰黑影。"""
    layer, _ = _draw(_base_pill(
        fill_gradient=GRAD_LR, fill_gradient_angle="horizontal", edge_blur=5,
    ))
    assert layer.getbbox() is not None
    ymid = (BOX[1] + BOX[3]) // 2
    (rl, _gl, bl), _mid, (rr, _gr, br) = _row_colors(layer, ymid)
    assert rl > rr and br > bl


# ---------------------------------------------------------------- 4. corner_radii 叠加倒圆（plan 127）
# 零位移四边形 → verts 就是 BOX 四角，便于精确定位角落像素。
QUAD_ZERO = [[0, 0], [0, 0], [0, 0], [0, 0]]
# 靠近左上角 (px0,py0)=(100,110) 内侧一点：不倒圆时实心，倒圆后被切成透明。
CORNER_PT = (BOX[0] + 3, BOX[1] + 3)
CENTER_PT = ((BOX[0] + BOX[2]) // 2, (BOX[1] + BOX[3]) // 2)


def test_corner_radii_rounds_quad_corners():
    """同一 quad_offsets：带 corner_radii vs 不带 → 逐像素不同，且左上角由实心变透明。"""
    sharp, _ = _draw(_base_pill(quad_offsets=QUAD_ZERO))
    round_, _ = _draw(_base_pill(
        quad_offsets=QUAD_ZERO, corner_radii=[0.35, 0.35, 0.35, 0.35],
    ))
    assert ImageChops.difference(sharp, round_).getbbox() is not None
    # 尖角时角落内侧实心；倒圆后该处被圆弧切掉 → 透明。中心两者都实心。
    assert sharp.getpixel(CORNER_PT)[3] > 200
    assert round_.getpixel(CORNER_PT)[3] < 60
    assert round_.getpixel(CENTER_PT)[3] > 200


def test_corner_radii_shadow_same_shape_rounded():
    """投影层随本体同形倒圆：角落处投影也由实心变透明。"""
    # shadow_offset=[0,0] 让投影与本体同位，角落像素口径与本体一致。
    _, sharp_sh = _draw(_base_pill(quad_offsets=QUAD_ZERO, shadow_offset=[0, 0]))
    _, round_sh = _draw(_base_pill(
        quad_offsets=QUAD_ZERO, corner_radii=[0.35, 0.35, 0.35, 0.35],
        shadow_offset=[0, 0],
    ))
    assert sharp_sh.getpixel(CORNER_PT)[3] > 200
    assert round_sh.getpixel(CORNER_PT)[3] < 60


def test_corner_radii_empty_zero_drift():
    """quad_offsets 存在但 corner_radii 空/全 0 → 与尖角 polygon 逐像素一致。"""
    sharp, sharp_sh = _draw(_base_pill(quad_offsets=QUAD_LEFT_HIGH))
    none_, none_sh = _draw(_base_pill(quad_offsets=QUAD_LEFT_HIGH, corner_radii=None))
    zero_, zero_sh = _draw(_base_pill(
        quad_offsets=QUAD_LEFT_HIGH, corner_radii=[0, 0, 0, 0],
    ))
    assert ImageChops.difference(sharp, none_).getbbox() is None
    assert ImageChops.difference(sharp, zero_).getbbox() is None
    assert ImageChops.difference(sharp_sh, none_sh).getbbox() is None
    assert ImageChops.difference(sharp_sh, zero_sh).getbbox() is None


# ---------------------------------------------------------------- 5. _round_polygon 单测
def test_round_polygon_zero_radius_returns_verts():
    """半径全 0 → 返回坐标等于原 verts（守住退化路径）。"""
    from core.text_effects.base import _round_polygon

    verts = [(100.0, 110.0), (500.0, 110.0), (500.0, 190.0), (100.0, 190.0)]
    out = _round_polygon(verts, [0, 0, 0, 0])
    assert out == verts


def test_round_polygon_positive_radius_densifies_and_cuts_corner():
    """正半径 → 点数增多，且原尖角顶点不再出现在输出里（被圆弧替换）。"""
    from core.text_effects.base import _round_polygon

    verts = [(100.0, 110.0), (500.0, 110.0), (500.0, 190.0), (100.0, 190.0)]
    out = _round_polygon(verts, [28, 28, 28, 28])
    assert len(out) > len(verts)
    for v in verts:
        assert v not in out
