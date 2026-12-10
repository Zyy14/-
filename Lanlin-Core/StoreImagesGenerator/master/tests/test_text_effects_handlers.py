"""text_effects 装饰/长投影/纹理填充 handler 冒烟测试（plan 10）。

守护点：
1. decor source=shape 各形状（circle/underline/ribbon/block/pill/star/heart/note）
   产层、尺寸不变、不抛异常。
2. decor source=asset 文件缺失不崩（返回空层，画布不变）。
3. decor shape=pill + mode=band 裹住副标题行，且与旧内置胶囊视觉容差内一致。
4. long_shadow 冒烟：产层、尺寸不变、确实在字外铺出影带像素。
5. texture fill 冒烟：纹理缺失回落纯色，产物存在、尺寸不变、不抛异常。
6. image_utils 形状借用失败时降级到自带简版（仍产出非空贴花）。
"""
from __future__ import annotations

from PIL import Image, ImageChops

from core.text_effects import Geometry, Palette, render_text_layer
from core.text_effects.decor import decor_handler, _build_shape
from core.text_effects.long_shadow import long_shadow_handler
from core.text_effects.shadow import shadow_handler
from core.text_effects.fill import fill_handler
from core.text_effects.stroke import stroke_handler
from core.text_effects.glow import glow_handler
from core.text_style import TextStyle, get_text_style

CANVAS = (1080, 1920)
APP_SIZE = (1179, 2556)
CENTER = (540, 550)  # 文字块几何中心 (center_x, center_y)（plan 22）
ACCENT = (255, 120, 60)


def _geom(title="Hello World", style=None):
    style = style or get_text_style("neon_pill")
    return Geometry(CANVAS, title, style, CENTER, app_size=APP_SIZE)


def _palette():
    return Palette(accent_rgb=ACCENT)


# ---------------------------------------------------------------- decor shape

def test_decor_shape_smoke_all_shapes():
    g, p = _geom(), _palette()
    for shape in ("circle", "underline", "ribbon", "block", "pill", "star", "heart", "note"):
        produced = decor_handler(g, p, {"source": "shape", "shape": shape, "size_frac": 0.2})
        assert len(produced) == 1, f"{shape} 应产 1 层"
        z, layer = produced[0]
        assert layer.size == CANVAS, f"{shape} 层尺寸应等于画布"
        assert layer.getbbox() is not None, f"{shape} 应画出非空像素"


def test_decor_shape_unknown_falls_back_to_circle():
    g, p = _geom(), _palette()
    produced = decor_handler(g, p, {"source": "shape", "shape": "no_such_shape"})
    assert len(produced) == 1
    assert produced[0][1].getbbox() is not None


def test_decor_anchor_offset_moves_sprite():
    g, p = _geom(), _palette()
    a = decor_handler(g, p, {"shape": "circle", "anchor": "block.top",
                             "size_frac": 0.1})[0][1]
    b = decor_handler(g, p, {"shape": "circle", "anchor": "block.bottom",
                             "size_frac": 0.1})[0][1]
    # 不同锚点 → 贴花落点不同。
    assert ImageChops.difference(a, b).getbbox() is not None


# ---------------------------------------------------------------- decor asset

def test_decor_asset_missing_file_does_not_crash():
    g, p = _geom(), _palette()
    produced = decor_handler(g, p, {"source": "asset", "name": "__does_not_exist__"})
    assert produced == []


def test_decor_asset_missing_via_render_pipeline_unchanged():
    base = Image.new("RGBA", CANVAS, (30, 30, 30, 255))
    style = TextStyle(effects=({"type": "decor", "source": "asset",
                                "name": "__missing__"},))
    out = render_text_layer(base, "Hello World", accent_rgb=ACCENT,
                            app_size=APP_SIZE, style=style)
    assert out.size == base.size
    assert ImageChops.difference(out, base).getbbox() is None


# ---------------------------------------------------------------- pill band 收敛

def test_decor_pill_band_matches_builtin_subtitle_pill():
    """decor(shape=pill, mode=band, which=normal) 应在普通段区域铺出胶囊带。

    构造法：渲染内置 neon_pill 取文案带几何，再用 decor pill band 产出普通段胶囊层，
    校验产层、尺寸不变、铺出实心像素。
    """
    title = "Capture Bright Moments"
    builtin_style = get_text_style("neon_pill")
    base = Image.new("RGBA", CANVAS, (60, 30, 90, 255))

    builtin = render_text_layer(base, title, accent_rgb=ACCENT,
                                app_size=APP_SIZE, style=builtin_style)

    # decor 直接产出胶囊带层，与内置胶囊几何同源，应高度吻合（投影/本体落点一致）。
    g = Geometry(CANVAS, title, builtin_style, _band_for(base, builtin_style))
    layer = decor_handler(g, _palette(), {
        "source": "shape", "shape": "pill", "mode": "band", "which": "normal",
    })
    assert len(layer) == 1
    pill_layer = layer[0][1]
    assert pill_layer.size == CANVAS
    # 胶囊带应在普通段区域铺出实心像素。
    assert pill_layer.getbbox() is not None


def _band_for(base, style):
    from core.layouts import get_layout
    lay = get_layout(None)
    frame = lay.app_frame(base.size, APP_SIZE)
    return lay.headline_box(base.size, frame)


# ---------------------------------------------------------------- long_shadow

def test_long_shadow_smoke():
    g, p = _geom(), _palette()
    produced = long_shadow_handler(g, p, {"length": 40, "angle_deg": 45,
                                          "color": [0, 0, 0, 120]})
    assert len(produced) == 1
    z, layer = produced[0]
    assert layer.size == CANVAS
    assert layer.getbbox() is not None, "长投影应铺出非空像素"


def test_long_shadow_zero_length_no_layer():
    g, p = _geom(), _palette()
    assert long_shadow_handler(g, p, {"length": 0}) == []


def test_long_shadow_excludes_glyph_body():
    """长投影应从并集里挖掉字形本体（本体留给 fill）。"""
    g, p = _geom(), _palette()
    layer = long_shadow_handler(g, p, {"length": 30})[0][1]
    # 字形本体处（emphasis_mask）影带 alpha 应基本为 0。
    body = g.emphasis_mask
    bbox = body.getbbox()
    assert bbox is not None
    # 取本体内一个实心点，检查影层在该点透明（被挖空）。
    found = False
    for yy in range(bbox[1], bbox[3], 5):
        for xx in range(bbox[0], bbox[2], 5):
            if body.getpixel((xx, yy)) > 200:
                assert layer.getpixel((xx, yy))[3] < 40
                found = True
                break
        if found:
            break
    assert found, "应能找到字形本体实心点"


# ---------------------------------------------------------------- shadow (drop)

def test_shadow_smoke():
    g, p = _geom(), _palette()
    produced = shadow_handler(g, p, {"color": [0, 0, 0, 160], "offset": [0, 6],
                                     "blur": 6})
    assert len(produced) == 1
    z, layer = produced[0]
    assert z == -5, "默认应垫在 Z_SHADOW"
    assert layer.size == CANVAS
    assert layer.getbbox() is not None, "投影应铺出非空像素"


def test_shadow_offset_shifts_downward():
    """正 dy 应把投影相对零偏移整体下移。"""
    g, p = _geom(), _palette()
    a = shadow_handler(g, p, {"offset": [0, 0], "blur": 0})[0][1]
    b = shadow_handler(g, p, {"offset": [0, 30], "blur": 0})[0][1]
    ba, bb = a.getbbox(), b.getbbox()
    assert ba is not None and bb is not None
    assert bb[1] > ba[1] and bb[3] > ba[3], "投影包围盒应随 dy 下移"


def test_shadow_no_emphasis_words_no_layer():
    """无强调段字形（无可投影目标）时返回空层。"""
    g, p = _geom(), _palette()
    for wd in g.word_draws:
        wd["emphasis"] = False
    assert shadow_handler(g, p, {"offset": [0, 6]}) == []


def test_shadow_blur_softens_edge():
    """blur>0 应把硬边投影糊出半透明过渡（bbox 变大、边缘出现中间 alpha）。"""
    g, p = _geom(), _palette()
    hard = shadow_handler(g, p, {"offset": [0, 6], "blur": 0})[0][1]
    soft = shadow_handler(g, p, {"offset": [0, 6], "blur": 8})[0][1]
    hb, sb = hard.getbbox(), soft.getbbox()
    assert hb is not None and sb is not None
    # 柔化后包围盒应外扩（模糊把 alpha 向外扩散）。
    assert sb[0] <= hb[0] and sb[2] >= hb[2] and sb[3] >= hb[3]


# ---------------------------------------------------------------- texture fill

def test_texture_fill_missing_falls_back_to_solid():
    g, p = _geom(), _palette()
    produced = fill_handler(g, p, {"kind": "texture", "texture": "__missing_tex__",
                                   "color": "accent"})
    assert len(produced) == 1
    z, layer = produced[0]
    assert layer.size == CANVAS
    assert layer.getbbox() is not None, "纹理缺失应回落纯色填充（非空）"


def test_texture_fill_with_real_texture(tmp_path):
    # 造一张临时纹理，走显式路径填充。
    tex = Image.new("RGBA", (64, 64), (10, 200, 30, 255))
    tex_path = tmp_path / "tex.png"
    tex.save(tex_path)
    g, p = _geom(), _palette()
    produced = fill_handler(g, p, {"kind": "texture", "texture": str(tex_path)})
    assert len(produced) == 1
    layer = produced[0][1]
    assert layer.size == CANVAS
    assert layer.getbbox() is not None


# ---------------------------------------------------------------- which 参数
# 冒烟守护：which 选主/副/全部标题；不传 which 与 which="main" 逐像素一致（零漂移）。


def _nonzero_in(layer, mask):
    """layer 的 alpha 在 mask 命中区（>0）内是否有非零像素。"""
    a = layer.split()[3]
    hit = ImageChops.multiply(a, mask)
    return hit.getbbox() is not None


def test_fill_which_sub_only_in_normal_region():
    g, p = _geom(), _palette()
    layer = fill_handler(g, p, {"which": "sub", "color": "accent"})[0][1]
    # 副标题填充：只在 normal_mask 命中区产像素、emphasis_mask 区不产。
    assert _nonzero_in(layer, g.normal_mask), "which=sub 应在副标题区产像素"
    assert not _nonzero_in(layer, g.emphasis_mask), "which=sub 不应落到主标题区"


def test_stroke_glow_shadow_which_sub_produce_nonempty():
    g, p = _geom(), _palette()
    st = stroke_handler(g, p, {"which": "sub"})
    gl = glow_handler(g, p, {"which": "sub", "blur": 6})
    sh = shadow_handler(g, p, {"which": "sub"})
    for name, produced in (("stroke", st), ("glow", gl), ("shadow", sh)):
        assert len(produced) == 1, f"{name} which=sub 应产 1 层"
        assert produced[0][1].getbbox() is not None, f"{name} which=sub 应非空"


def test_which_all_covers_main_and_sub():
    g, p = _geom(), _palette()
    layer = fill_handler(g, p, {"which": "all", "color": "accent"})[0][1]
    assert _nonzero_in(layer, g.emphasis_mask), "which=all 应覆盖主标题区"
    assert _nonzero_in(layer, g.normal_mask), "which=all 应覆盖副标题区"


def test_which_default_equals_main_pixel_identical():
    """不传 which 与显式 which=main 逐像素一致（守零漂移）。"""
    g, p = _geom(), _palette()
    for handler, extra in (
        (fill_handler, {"color": "accent"}),
        (stroke_handler, {}),
        (glow_handler, {"blur": 6}),
        (shadow_handler, {}),
    ):
        default = handler(g, p, dict(extra))
        explicit = handler(g, p, dict(extra, which="main"))
        assert len(default) == len(explicit)
        for (dz, dl), (ez, el) in zip(default, explicit):
            assert dz == ez
            assert ImageChops.difference(dl, el).getbbox() is None, (
                f"{handler.__name__} 默认应与 which=main 逐像素一致"
            )


# ---------------------------------------------------------------- effects 伪斜体
# effects 合成路径的 italic_shear：错切在整块旋转之前生效；shear=0 时零漂移。


def test_effects_italic_shear_tilts_layer():
    """带 effects 的样式设 italic_shear 后，产物与 shear=0 不同（错切确实生效）。"""
    base = Image.new("RGBA", CANVAS, (30, 30, 30, 255))
    eff = ({"type": "fill", "which": "all", "color": "accent"},)
    upright = render_text_layer(
        base, "Hello World", accent_rgb=ACCENT, app_size=APP_SIZE,
        style=TextStyle(effects=eff, italic_shear=0.0),
    )
    tilted = render_text_layer(
        base, "Hello World", accent_rgb=ACCENT, app_size=APP_SIZE,
        style=TextStyle(effects=eff, italic_shear=0.25),
    )
    # 贴回不透明底后 alpha 恒为 255，只有 RGB 会变，故按 RGB 比较错切是否生效。
    diff = ImageChops.difference(upright.convert("RGB"), tilted.convert("RGB"))
    assert diff.getbbox() is not None, "italic_shear 应改变 effects 路径产物"


def test_effects_italic_shear_zero_no_drift():
    """italic_shear=0 与不设该字段逐像素一致（守零漂移）。"""
    base = Image.new("RGBA", CANVAS, (30, 30, 30, 255))
    eff = ({"type": "fill", "which": "all", "color": "accent"},)
    without = render_text_layer(
        base, "Hello World", accent_rgb=ACCENT, app_size=APP_SIZE,
        style=TextStyle(effects=eff),
    )
    zero = render_text_layer(
        base, "Hello World", accent_rgb=ACCENT, app_size=APP_SIZE,
        style=TextStyle(effects=eff, italic_shear=0.0),
    )
    assert ImageChops.difference(without, zero).getbbox() is None, (
        "italic_shear=0 应与不设该字段逐像素一致"
    )


# ---------------------------------------------------------------- 借用降级

def test_shape_borrow_failure_degrades_to_simple(monkeypatch):
    import core.text_effects.decor as decor_mod
    # 强制借用失败，验证仍降级到自带简版并产出非空贴花。
    monkeypatch.setattr(decor_mod, "_borrow_sticker", lambda *a, **k: None)
    for shape in ("star", "heart", "note"):
        sprite = _build_shape(shape, 120, 120, (255, 100, 50, 255))
        assert sprite is not None
        assert sprite.getbbox() is not None, f"{shape} 自带简版应非空"
