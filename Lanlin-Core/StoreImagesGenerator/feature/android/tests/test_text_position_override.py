"""文字位置覆盖（text_pos）回归测试。

验证 plan 12 + plan 22（中心点语义）：
- 有覆盖 → 文字块几何中心按相对整画布的绝对位置定位。
- 无覆盖 → 走 layout 默认 title_center（中心点）。
- 换行基准恒定 = 画布宽 - 10% 居中，拖动只平移不重排（同标题在不同位置换行结果一致）。
"""

from __future__ import annotations

import config
from core.layouts import get_layout, text_pos_to_xy
from core.text_effects.base import Geometry
from core.text_style import DEFAULT_TEXT_STYLE


GOLDEN_CANVAS = (1080, 1920)


# ---------- text_pos_to_xy ----------

def test_text_pos_to_xy_parses_fraction():
    assert text_pos_to_xy({"x_frac": 0.5, "y_frac": 0.3}, (1080, 1920)) == (540, 576)


def test_text_pos_to_xy_clamps_out_of_range():
    assert text_pos_to_xy({"x_frac": 1.5, "y_frac": -0.2}, (1080, 1920)) == (1080, 0)


def test_text_pos_to_xy_none_on_missing_keys():
    assert text_pos_to_xy({"x_frac": 0.5}, (1080, 1920)) is None
    assert text_pos_to_xy(None, (1080, 1920)) is None
    assert text_pos_to_xy({"x_frac": "bad", "y_frac": 0.2}, (1080, 1920)) is None
    assert text_pos_to_xy("nope", (1080, 1920)) is None


# ---------- headline_box: 无覆盖走默认 title_center ----------

def test_headline_box_no_override_unchanged():
    """text_pos=None 时与不传参完全一致（默认中心点零漂移）。"""
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    assert lay.headline_box(GOLDEN_CANVAS, frame) == lay.headline_box(
        GOLDEN_CANVAS, frame, text_pos=None
    )


def test_headline_box_no_override_uses_title_center():
    # 无覆盖/无 block_h：centered_top frame=(170,278,739,1603) 上带 254 > 下带 15，
    # 落上带中点 127（空位带选点，替代旧 title_center 直折算）。
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    center_x, center_y = lay.headline_box(GOLDEN_CANVAS, frame, text_pos=None)
    assert (center_x, center_y) == (540, 127)


# ---------- headline_box: 有覆盖按绝对中心 ----------

def test_headline_box_override_uses_absolute_position():
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    center_x, center_y = lay.headline_box(
        GOLDEN_CANVAS, frame, text_pos={"x_frac": 0.5, "y_frac": 0.3}
    )
    # 文字块几何中心落在 (0.5W, 0.3H)。
    assert (center_x, center_y) == (540, 576)


def test_headline_box_override_independent_of_frame():
    """覆盖路径不读 frame：换 frame 结果不变。"""
    lay = get_layout("centered_top")
    tp = {"x_frac": 0.4, "y_frac": 0.6}
    a = lay.headline_box(GOLDEN_CANVAS, (170, 278, 739, 1603), text_pos=tp)
    b = lay.headline_box(GOLDEN_CANVAS, (0, 0, 100, 100), text_pos=tp)
    assert a == b == (432, 1152)


def test_headline_box_override_on_bottom_anchor_layout():
    """文案在下布局同样被覆盖路径短路（与默认中心无关）。"""
    lay = get_layout("centered_top_overflow_text_bottom")
    frame = (170, 278, 739, 1603)
    center_x, center_y = lay.headline_box(
        GOLDEN_CANVAS, frame, text_pos={"x_frac": 0.5, "y_frac": 0.5}
    )
    assert (center_x, center_y) == (540, 960)


# ---------- 换行基准不随位置变 ----------

def _wrap_signature(geometry: Geometry):
    """提取与「换行/排版」相关、与平移无关的特征：每行词序列 + 字号。"""
    return [(tuple(l["words"]), l["size"]) for l in geometry.lines]


def test_wrapping_invariant_across_positions():
    """同标题在不同 text_pos 下，换行结果（每行词 + 字号）完全一致——只平移不重排。"""
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    title = "Discover the calm focus mindful breathing routine today"

    signatures = []
    block_widths = []
    for tp in [
        {"x_frac": 0.2, "y_frac": 0.2},
        {"x_frac": 0.5, "y_frac": 0.5},
        {"x_frac": 0.8, "y_frac": 0.9},
    ]:
        center = lay.headline_box(GOLDEN_CANVAS, frame, text_pos=tp)
        g = Geometry(
            base_size=GOLDEN_CANVAS, title=title, style=DEFAULT_TEXT_STYLE, center=center,
        )
        signatures.append(_wrap_signature(g))
        bx0, by0, bx1, by1 = g.block_box
        block_widths.append(bx1 - bx0)

    # 换行结构完全一致（词分行 + 字号不随位置变）。
    assert signatures[0] == signatures[1] == signatures[2]
    # 文字块宽度也一致（重排会改宽度，平移不会）。
    assert block_widths[0] == block_widths[1] == block_widths[2]


def test_wrapping_matches_default_center():
    """覆盖路径换行基准 == 默认中心换行基准（max_text_w 只取决于 W 与 style）。"""
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    title = "Discover the calm focus mindful breathing routine today"

    g_default = Geometry(
        base_size=GOLDEN_CANVAS, title=title, style=DEFAULT_TEXT_STYLE,
        center=lay.headline_box(GOLDEN_CANVAS, frame),
    )
    g_override = Geometry(
        base_size=GOLDEN_CANVAS, title=title, style=DEFAULT_TEXT_STYLE,
        center=lay.headline_box(GOLDEN_CANVAS, frame, text_pos={"x_frac": 0.5, "y_frac": 0.5}),
    )
    assert _wrap_signature(g_default) == _wrap_signature(g_override)


# ---------- 平移：覆盖点确实把文字块中心移到该点 ----------

def test_override_centers_block_on_point():
    """有覆盖时，文字块几何中心落在覆盖点（中心点居中）。"""
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    title = "Hello mindful world"
    cy_px = int(0.4 * GOLDEN_CANVAS[1])
    center = lay.headline_box(GOLDEN_CANVAS, frame, text_pos={"x_frac": 0.5, "y_frac": 0.4})
    g = Geometry(
        base_size=GOLDEN_CANVAS, title=title, style=DEFAULT_TEXT_STYLE, center=center,
    )
    # 文字块垂直中心 = card_y + total_h/2 落在覆盖点 y。
    block_mid = g.card_y + g.total_h / 2.0
    assert abs(block_mid - cy_px) <= 1
