# tests/test_frame_style.py
"""截图边框样式注册表 + 机身绘制单测（仿 tests/test_model_spec.py 范式）。

覆盖三层：
1. 注册表：默认/回退/列表形状（加预设安全，与其它命名维度同构）。
2. 机身绘制：width_scale 影响机身外扩厚度、body_rgba 影响机身颜色，
   且截图屏区位置不随倍率漂移（位置真源仍是布局几何）。
"""
from __future__ import annotations

import dataclasses

import pytest
from PIL import Image

from core.frame_style import (
    FrameStyle,
    DEFAULT_FRAME_STYLE_ID,
    DEFAULT_FRAME_STYLE,
    AUTO_FRAME_STYLE_ID,
    get_frame_style,
    list_frame_styles,
    pick_frame_style_id_by_bg,
)


# ---------- 注册表 ----------
def test_default_is_black_thin():
    assert DEFAULT_FRAME_STYLE_ID == "black_thin"
    fs = DEFAULT_FRAME_STYLE
    assert fs.body_rgba == (8, 8, 10, 255)
    # 细边框 = 历史厚度的 2/3。
    assert fs.width_scale == pytest.approx(2.0 / 3.0)


def test_get_frame_style_falls_back_to_default():
    assert get_frame_style(None) is DEFAULT_FRAME_STYLE
    assert get_frame_style("") is DEFAULT_FRAME_STYLE
    assert get_frame_style("   ") is DEFAULT_FRAME_STYLE
    assert get_frame_style("nonexistent") is DEFAULT_FRAME_STYLE


def test_get_frame_style_known_id():
    fs = get_frame_style("white")
    assert fs.body_rgba[:3] == (250, 250, 250)
    assert fs.width_scale == pytest.approx(1.0)


def test_list_frame_styles_shape_and_order():
    items = list_frame_styles()
    assert len(items) >= 3
    # 首项为「自动（跟随背景）」，其后紧跟默认黑色细边框。
    assert items[0] == {"id": AUTO_FRAME_STYLE_ID, "label": "自动（跟随背景）"}
    assert items[1] == {"id": "black_thin", "label": "黑色细边框（默认）"}
    ids = [it["id"] for it in items]
    assert {"auto", "black_thin", "white"} <= set(ids)
    for it in items:
        assert set(it.keys()) == {"id", "label"}


def test_get_frame_style_auto_falls_back_without_context():
    """get_frame_style 无背景上下文，"auto" 与未知 id 一样回退默认（真正解析在合成期）。"""
    assert get_frame_style(AUTO_FRAME_STYLE_ID) is DEFAULT_FRAME_STYLE


def test_frame_style_is_frozen():
    fs = get_frame_style("black_thin")
    with pytest.raises(dataclasses.FrozenInstanceError):
        fs.width_scale = 2.0  # type: ignore[misc]


# ---------- 机身绘制（_composite_app_layer_im 消费 frame_style）----------
def _solid_canvas_and_app():
    from config import CANVAS_WIDTH, CANVAS_HEIGHT
    canvas = Image.new("RGBA", (CANVAS_WIDTH, CANVAS_HEIGHT), (200, 200, 200, 255))
    # 截图层：纯色，便于区分机身（黑/白）与屏区。
    app = Image.new("RGBA", (600, 1300), (10, 200, 30, 255))
    return canvas, app


def test_width_scale_changes_phone_body_extent():
    """更大的 width_scale → 机身往外扩更多（外框总宽更大）。"""
    from core.image_utils import _composite_app_layer_im

    canvas_thin, app1 = _solid_canvas_and_app()
    thin = FrameStyle(body_rgba=(8, 8, 10, 255), width_scale=2.0 / 3.0)
    out_thin, box_thin = _composite_app_layer_im(canvas_thin, app1, frame_style=thin)

    canvas_wide, app2 = _solid_canvas_and_app()
    wide = FrameStyle(body_rgba=(8, 8, 10, 255), width_scale=2.0)
    out_wide, box_wide = _composite_app_layer_im(canvas_wide, app2, frame_style=wide)

    # 返回的截图屏区 box（位置真源，布局几何）应一致——倍率只影响机身绘制，不漂移屏区。
    assert box_thin == box_wide
    assert box_thin is not None
    x0, y0, x1, y1 = box_thin
    ymid = (y0 + y1) // 2

    # 沿穿过屏区中线的整行统计「近黑机身」像素数：机身往外扩更多 → 深色像素更多。
    def _dark_count(im):
        n = 0
        for px in range(im.width):
            r, g, b = im.getpixel((px, ymid))[:3]
            if r < 60 and g < 60 and b < 60:
                n += 1
        return n

    assert _dark_count(out_wide) > _dark_count(out_thin)


def test_body_rgba_changes_phone_color():
    """白色机身 vs 黑色机身：同位置（屏区外一像素带）机身颜色不同。"""
    from core.image_utils import _composite_app_layer_im

    canvas_b, app1 = _solid_canvas_and_app()
    black = FrameStyle(body_rgba=(8, 8, 10, 255), width_scale=2.0)
    out_b, box = _composite_app_layer_im(canvas_b, app1, frame_style=black)

    canvas_w, app2 = _solid_canvas_and_app()
    white = FrameStyle(body_rgba=(250, 250, 250, 255), width_scale=2.0)
    out_w, _ = _composite_app_layer_im(canvas_w, app2, frame_style=white)

    assert box is not None
    x0, y0, x1, y1 = box
    ymid = (y0 + y1) // 2
    probe_x = max(0, x0 - 6)
    black_px = out_b.getpixel((probe_x, ymid))
    white_px = out_w.getpixel((probe_x, ymid))
    assert black_px[0] < 60  # 深色机身
    assert white_px[0] > 200  # 浅色机身


def test_gradient_presets_registered():
    """渐变预设已注册，且携带 body_gradient；前端下拉（list_frame_styles）能带出。"""
    fs = get_frame_style("grad_blue_violet")
    assert fs.body_gradient == ((50, 130, 255), (81, 0, 255))
    # body_rgba 是渐变缺省兜底 / auto 同系代表色，必填。
    assert fs.body_rgba[:3] == (65, 65, 230)
    ids = [it["id"] for it in list_frame_styles()]
    assert "grad_blue_violet" in ids
    assert "grad_pink_orange" in ids
    assert "grad_mint_cyan" in ids


def test_default_presets_have_no_gradient():
    """非渐变预设 body_gradient/border_gradient 皆 None → 走历史单色分支，像素不变。"""
    for sid in ("black_thin", "white", "pink", "amber_yellow"):
        fs = get_frame_style(sid)
        assert fs.body_gradient is None
        assert fs.border_gradient is None


def test_body_gradient_renders_top_to_bottom():
    """机身竖直渐变：屏区外机身带上下两端颜色不同，且分别贴近渐变顶/底色。"""
    from core.image_utils import _composite_app_layer_im

    canvas, app = _solid_canvas_and_app()
    # 顶红→底蓝的机身渐变，白描边，加厚机身便于采样到机身带。
    grad = FrameStyle(
        body_rgba=(128, 0, 128, 255), width_scale=2.0,
        body_gradient=((255, 0, 0), (0, 0, 255)),
    )
    out, box = _composite_app_layer_im(canvas, app, frame_style=grad)
    assert box is not None
    x0, y0, x1, y1 = box
    # 屏区外一像素带（机身），分别在靠上 1/4 与靠下 1/4 采样。
    probe_x = max(0, x0 - 6)
    y_top = y0 + (y1 - y0) // 4
    y_bot = y1 - (y1 - y0) // 4
    top_px = out.getpixel((probe_x, y_top))
    bot_px = out.getpixel((probe_x, y_bot))
    # 顶端偏红（R>B），底端偏蓝（B>R）——竖直渐变方向正确。
    assert top_px[0] > top_px[2]
    assert bot_px[2] > bot_px[0]


def test_paint_rounded_rect_gradient_vs_solid():
    """_paint_rounded_rect：gradient=None 走单色（顶=底同色）；给竖直渐变则顶偏红、底偏蓝。

    描边带很薄、按画布像素采样不稳，故直接单测绘制 helper，覆盖机身/描边共用的渐变分支。
    """
    from core.image_utils import _paint_rounded_rect

    # 单色分支：整块同色。
    solid = Image.new("RGBA", (60, 200), (0, 0, 0, 0))
    _paint_rounded_rect(solid, (0, 0, 60, 200), radius=10, solid_rgba=(20, 200, 40, 255), gradient=None)
    assert solid.getpixel((30, 20))[:3] == (20, 200, 40)
    assert solid.getpixel((30, 180))[:3] == (20, 200, 40)

    # 渐变分支：顶红→底蓝，竖直方向。
    grad = Image.new("RGBA", (60, 200), (0, 0, 0, 0))
    _paint_rounded_rect(grad, (0, 0, 60, 200), radius=10, solid_rgba=(0, 0, 0, 255),
                        gradient=((255, 0, 0), (0, 0, 255)))
    top = grad.getpixel((30, 8))
    bot = grad.getpixel((30, 192))
    assert top[0] > top[2]   # 顶偏红
    assert bot[2] > bot[0]   # 底偏蓝


def test_border_gradient_composites_without_error():
    """端到端：仅描边渐变时能正常合成、返回屏区 box，不报错（描边薄，不做像素断言）。"""
    from core.image_utils import _composite_app_layer_im

    canvas, app = _solid_canvas_and_app()
    grad = FrameStyle(
        body_rgba=(8, 8, 10, 255), width_scale=2.0,
        border_rgba=(255, 255, 255, 255),
        border_gradient=((255, 0, 0), (0, 0, 255)),
    )
    out, box = _composite_app_layer_im(canvas, app, frame_style=grad)
    assert out.size == canvas.size
    assert box is not None


def test_none_frame_style_falls_back_to_default():
    """不传 frame_style → 回退默认预设，不报错、能正常合成。"""
    from core.image_utils import _composite_app_layer_im

    canvas, app = _solid_canvas_and_app()
    out, box = _composite_app_layer_im(canvas, app)
    assert out.size == canvas.size
    assert box is not None


# ---------- 自动跟随背景：pick_frame_style_id_by_bg（和谐同系）----------
def test_pick_follows_hue_within_readable_contrast():
    """深蓝紫背景 → 选与之同系但明度拉开的彩色框（此处应命中蓝紫系高明度预设）。"""
    # 深蓝紫背景（低明度、蓝紫色相）。violet 机身(81,0,255) 明度高、同色相 → 期望同系命中。
    sid = pick_frame_style_id_by_bg((40, 0, 90))
    fs = get_frame_style(sid)
    import colorsys
    bh, _, bv = colorsys.rgb_to_hsv(40 / 255, 0 / 255, 90 / 255)
    fh, _, fv = colorsys.rgb_to_hsv(*[c / 255 for c in fs.body_rgba[:3]])
    # 明度差达底线（不糊在一起）。
    assert abs(fv - bv) >= 0.25
    # 同系：色相环距较小（不是撞到对补色）。
    d = abs(bh - fh) % 1.0
    assert min(d, 1.0 - d) <= 0.2


def test_pick_neutral_dark_bg_falls_back_to_white():
    """接近中性的深色背景（无同系彩色够对比）→ 回落白框。"""
    assert pick_frame_style_id_by_bg((20, 20, 22)) == "white"


def test_pick_neutral_light_bg_falls_back_to_black():
    """接近中性的浅色背景 → 回落黑框。"""
    assert pick_frame_style_id_by_bg((240, 240, 240)) == "black_thin"


def test_pick_is_deterministic():
    """同一背景色多次调用结果稳定（保证 recompose 复现一致）。"""
    rgb = (200, 120, 30)
    assert pick_frame_style_id_by_bg(rgb) == pick_frame_style_id_by_bg(rgb)


def test_auto_composite_picks_by_background():
    """端到端：canvas 为深色纯背景 + frame_style="auto" → 选出的机身明显亮于背景。"""
    from core.image_utils import _composite_app_layer_im
    from config import CANVAS_WIDTH, CANVAS_HEIGHT

    # 深色背景画布（暗），截图层纯绿。
    canvas = Image.new("RGBA", (CANVAS_WIDTH, CANVAS_HEIGHT), (20, 20, 24, 255))
    app = Image.new("RGBA", (600, 1300), (10, 200, 30, 255))
    out, box = _composite_app_layer_im(canvas, app, frame_style="auto")
    assert box is not None
    x0, y0, x1, y1 = box
    ymid = (y0 + y1) // 2
    probe_x = max(0, x0 - 6)  # 屏区外的机身带
    body_px = out.getpixel((probe_x, ymid))
    # 深背景应挑到明显更亮的机身（白/亮彩），与背景拉开明度。
    assert sum(body_px[:3]) > sum((20, 20, 24))
