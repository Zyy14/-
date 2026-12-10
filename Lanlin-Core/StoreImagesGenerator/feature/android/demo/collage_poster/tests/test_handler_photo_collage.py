"""photo_collage handler 单测：纯 PIL 确定性验证，不打 AI。

覆盖：
  - 产物尺寸 = 画布；同一批照片 + 同主题 → 像素级一致（可复现、四套不漂移）。
  - 照片不足网格格数时循环复用不报错（4 张铺 12 格）；照片列表为空报错。
  - 撞色取色优先级：theme[accent] > theme[primary] > params.wash_color > 兜底。
  - 底衬默认白（缝隙/末行渐隐融进白底）；bg_color 可覆盖。
  - 撞色蒙版顶部更浓、底部更淡（默认 0.8→0.4，方向正确）。
  - 宽画布：产物宽 == `canvas.full_w`（整幅底图，不是单格）；不写 tiles 时宽 == 单格宽（零漂移）。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_photo_collage.py
"""
from __future__ import annotations

import pytest
from PIL import Image, ImageStat

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.photo_collage import handle_photo_collage, _parse_color


def _ctx(canvas: Canvas = Canvas(300, 600)) -> Context:
    shared = ProjectInput(project_name="P", app_desc="d", slogan="s",
                          screenshots=("s.png",), canvas=canvas)
    return Context(shared=shared, ai=None, resolve_asset=lambda r: r, seed=1)


def _photos(n: int) -> list[Image.Image]:
    # 每张给不同的纯色，便于确定性对比（内容确定 → 输出确定）。
    cols = [(i * 20 % 256, 100, 200) for i in range(n)]
    return [Image.new("RGBA", (128, 128), (*c, 255)) for c in cols]


def test_size_matches_canvas():
    out = handle_photo_collage(_ctx(), [_photos(12)], {})
    assert out.size == (300, 600)
    assert out.mode == "RGBA"


def test_size_matches_full_w_on_wide_canvas():
    """tiles=4 时产物是整幅宽（4 格拼一张底图），不是单格宽。"""
    canvas = Canvas(300, 600, tiles=4)
    assert (canvas.w, canvas.full_w) == (300, 1200)  # 钉住前提，免得看错断言在测什么
    out = handle_photo_collage(_ctx(canvas), [_photos(12)], {})
    assert out.size == (1200, 600)
    assert out.mode == "RGBA"


def test_default_tiles_keeps_single_tile_width():
    """不写 tiles → 宽仍为单格宽（逐值钉死零漂移）。"""
    canvas = Canvas(300, 600)
    assert canvas.full_w == canvas.w == 300
    assert handle_photo_collage(_ctx(canvas), [_photos(12)], {}).size == (300, 600)


def test_deterministic_same_inputs():
    a = handle_photo_collage(_ctx(), [_photos(12)], {"wash_color": "80,60,140"})
    b = handle_photo_collage(_ctx(), [_photos(12)], {"wash_color": "80,60,140"})
    assert a.tobytes() == b.tobytes()  # 同批同参 → 像素级一致


def test_fewer_photos_than_cells_cycles():
    # 网格 4×3=12 格，只给 4 张（主题模式单请求的实得张数）：应循环补满、不报错。
    out = handle_photo_collage(_ctx(), [_photos(4)], {})
    assert out.size == (300, 600)


def test_empty_photo_list_raises():
    with pytest.raises(ValueError, match="非空照片列表"):
        handle_photo_collage(_ctx(), [[]], {})


def test_wash_color_priority_accent_over_primary():
    theme = {"accent_color": "#0000FF", "primary_color": "#00FF00"}
    out = handle_photo_collage(
        _ctx(), [_photos(4), theme],
        # 照片全透（base 只剩白底）+ 蒙版底部不透明 → 底边应是纯 accent 蓝而非 primary 绿。
        {"photo_alpha_top": 0.0, "photo_alpha_bottom": 0.0, "wash_alpha_bottom": 1.0},
    )
    r, g, b, _ = out.getpixel((150, 599))
    assert (r, g, b) == (0, 0, 255)


def _band_mean(im: Image.Image, y0: int, y1: int) -> float:
    """取 [y0,y1) 横带的平均灰度（整行取样，避开单像素落在缝隙上的偶然性）。"""
    band = im.convert("RGB").crop((0, y0, im.width, y1)).convert("L")
    return ImageStat.Stat(band).mean[0]


def test_wash_gradient_top_stronger_than_bottom():
    # 纯黑照片铺满 + 亮撞色蒙版：顶部蒙版更浓（更亮），底部更淡（更接近黑照片）。
    black = [Image.new("RGBA", (128, 128), (0, 0, 0, 255)) for _ in range(4)]
    out = handle_photo_collage(
        _ctx(), [black],
        {"photo_alpha_top": 1.0, "photo_alpha_bottom": 1.0,
         "wash_color": "255,255,255", "wash_alpha_top": 1.0, "wash_alpha_bottom": 0.0},
    )
    assert _band_mean(out, 0, 20) > _band_mean(out, 580, 600)


def test_base_is_white_by_default():
    """底衬默认白：照片与蒙版都设成全透明时，整幅应是纯白（缝隙与渐隐都融进白底）。"""
    out = handle_photo_collage(
        _ctx(), [_photos(4)],
        {"photo_alpha_top": 0.0, "photo_alpha_bottom": 0.0,
         "wash_alpha_top": 0.0, "wash_alpha_bottom": 0.0},
    )
    assert out.convert("RGB").getcolors() == [(300 * 600, (255, 255, 255))]


def test_bg_color_override():
    out = handle_photo_collage(
        _ctx(), [_photos(4)],
        {"bg_color": "0,0,0", "photo_alpha_top": 0.0, "photo_alpha_bottom": 0.0,
         "wash_alpha_top": 0.0, "wash_alpha_bottom": 0.0},
    )
    assert out.convert("RGB").getcolors() == [(300 * 600, (0, 0, 0))]


def test_parse_color_forms():
    assert _parse_color("#FF0000") == (255, 0, 0)
    assert _parse_color("00FF00") == (0, 255, 0)
    assert _parse_color("10,20,30") == (10, 20, 30)
    assert _parse_color("nope") is None
    assert _parse_color("") is None
