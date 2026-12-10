"""gen_title handler 单测（PIL 引擎）：落点取 geom、配色被派生并传入、失败降级不丢标题。

内核（`text_overlay.add_headline_im`）与配色（`text_palette.derive_text_palette`）都被
monkeypatch 成探针——**本文件不打真实出图、不调任何网络**，只验证「本 handler 把什么
喂给了内核」这条契约。真实像素效果由主工具既有的 text_overlay / text_effects 测试守护。

艺术字（ai_artword）同样全程桩：`title_gen.generate_title_bytes` / `derive_main_color`
被 monkeypatch，**不打真实出图、不调网络**，只验证「分派对不对、贴回中心对不对、
硬失败是否回退 PIL」。

覆盖：
- engine 缺省 / "pil" / 未知值 → 都走 add_headline_im
- engine "ai_artword" → 走 title_gen，贴回中心 == geom.headline_center，内核不被调
- 艺术字硬失败（返回 None/空字节/抛错/贴回炸）→ 回退 PIL（add_headline_im 被调、仍出图）
- 贴字中心 == geom.headline_center（折成 text_pos 后经 layouts.text_pos_to_xy 逐值折返）
- 配色确实被派生（sample_bg_dominant 吃到 base、derive 吃到 bg 主色 + mood）且结果传进内核
- 配色失败（derive 抛错 / 返回 None）→ 回落预设默认，标题照出、不炸
- effects 模板与 builtin 预设的注入口径不同（前者只作渲染入参、不 replace 进 TextStyle）
- inputs 契约（缺 geom / 非图 base / geom 无 headline_center）当场点名报错

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_title.py
"""
from __future__ import annotations

import dataclasses
import io

import pytest
from PIL import Image, ImageChops

from core import layouts, text_palette, text_style, title_gen
from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers import gen_title
from demo.collage_poster.handlers.gen_title import handle_gen_title
from demo.collage_poster.handlers.resolve_layout import handle_resolve_layout

CANVAS = (1284, 2778)
SLOGAN = "Track Your Glow Up"

# 假艺术字图层：尺寸小于画布（不触发缩入），纯色便于用 diff bbox 定位贴回中心。
_ARTWORD_SIZE = (600, 200)
_ARTWORD_RGBA = (255, 0, 0, 255)
# derive_main_color 的桩返回值（可辨识、非中性兜底色）。
_MAIN_COLOR = (12, 34, 56)


def _shared(slogan=SLOGAN) -> ProjectInput:
    return ProjectInput(
        project_name="Glow", app_desc="一款记录心情的 App", slogan=slogan,
        screenshots=("s.png",), canvas=Canvas(*CANVAS),
    )


def _ctx(slogan=SLOGAN) -> Context:
    return Context(shared=_shared(slogan), ai=object(),
                   resolve_asset=lambda r: r, seed=1)


def _base(w=CANVAS[0], h=CANVAS[1], color=(250, 246, 238, 255)):
    return Image.new("RGBA", (w, h), color)


def _shot(w=1080, h=2340):
    return Image.new("RGBA", (w, h), (232, 236, 244, 255))


def _geom(layout_id="centered_top"):
    """走真实 resolve_layout 拿 geom（不手搓字典），保证测的是端到端同一份几何。"""
    return handle_resolve_layout(_ctx(), [_shot()], {"layout_id": layout_id})


class _KernelSpy:
    """add_headline_im 探针：记录每次调用的全部入参，返回一张可辨识的新图。"""

    def __init__(self):
        self.calls = []

    def __call__(self, base, title, **kw):
        self.calls.append({"base": base, "title": title, **kw})
        return Image.new("RGBA", base.size, (1, 2, 3, 255))

    @property
    def last(self) -> dict:
        assert self.calls, "add_headline_im 未被调用"
        return self.calls[-1]


class _PaletteSpy:
    """derive_text_palette 探针：记录 (bg_rgb, mood, client)，按 result 决定行为。"""

    def __init__(self, result):
        self.result = result
        self.calls = []

    def __call__(self, bg_rgb, mood_tone, client=None):
        self.calls.append({"bg_rgb": bg_rgb, "mood_tone": mood_tone, "client": client})
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def _a_palette() -> text_palette.TextPalette:
    """一套可辨识的具体配色（用非默认色值，便于断言「确实是它被传下去」）。"""
    return text_palette.TextPalette(
        main_fill=((11, 22, 33), (44, 55, 66)),
        main_stroke_rgba=(7, 8, 9, 200),
        sub_color_rgb=(77, 88, 99),
    )


class _ArtwordSpy:
    """generate_title_bytes 探针：记录入参，按 result 决定产出。

    result 可为 (w, h) → 造该尺寸的红色透明 PNG 字节；None/b"" → 模拟硬失败；
    Exception 实例 → 抛出。**永不联网**。
    """

    def __init__(self, result=_ARTWORD_SIZE):
        self.result = result
        self.calls = []

    def __call__(self, title, sub="", **kw):
        self.calls.append({"title": title, "sub": sub, **kw})
        if isinstance(self.result, Exception):
            raise self.result
        if not isinstance(self.result, tuple):
            return self.result
        buf = io.BytesIO()
        Image.new("RGBA", self.result, _ARTWORD_RGBA).save(buf, format="PNG")
        return buf.getvalue()

    @property
    def last(self) -> dict:
        assert self.calls, "generate_title_bytes 未被调用"
        return self.calls[-1]


@pytest.fixture
def spy(monkeypatch):
    """默认桩：内核被探针替换，配色派生成功返回 _a_palette()。"""
    kernel = _KernelSpy()
    palette = _PaletteSpy(_a_palette())
    monkeypatch.setattr(gen_title.text_overlay, "add_headline_im", kernel)
    monkeypatch.setattr(gen_title.text_palette, "derive_text_palette", palette)
    return kernel, palette


@pytest.fixture
def artword(monkeypatch):
    """艺术字桩：generate_title_bytes 出固定尺寸透明 PNG，derive_main_color 出定值。

    两者都替换掉 → 艺术字通路全程离线。返回 _ArtwordSpy，测试可改其 .result 造失败。
    """
    spy_gen = _ArtwordSpy()
    monkeypatch.setattr(gen_title.title_gen, "generate_title_bytes", spy_gen)
    monkeypatch.setattr(gen_title.title_gen, "derive_main_color",
                        lambda *a, **k: _MAIN_COLOR)
    return spy_gen


# ---- engine 分派 ----

@pytest.mark.parametrize("params", [
    {"engine": "pil"},
    {},                      # 缺省
    {"engine": None},
    {"engine": "PIL"},       # 大小写不敏感
    {"engine": "  pil  "},
])
def test_pil_engine_calls_add_headline(spy, params):
    kernel, _pal = spy
    out = handle_gen_title(_ctx(), [_base(), _geom()], params)
    assert len(kernel.calls) == 1
    assert kernel.last["title"] == SLOGAN
    assert out.size == CANVAS and out.mode == "RGBA"


def test_unknown_engine_falls_back_to_pil(spy):
    kernel, _pal = spy
    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "no_such_engine"})
    assert len(kernel.calls) == 1


def test_layer_mode_renders_at_layer_center_and_keeps_fixed_size(spy):
    kernel, _pal = spy
    out = handle_gen_title(
        _ctx(), [_base(), _geom()],
        {"engine": "pil", "layer_size": [1290, 399], "rotation_deg": 4},
    )
    assert out.size == (1290, 399)
    assert layouts.text_pos_to_xy(kernel.last["text_pos"], out.size) == (645, 199)


def test_layer_mode_does_not_apply_wide_canvas_tile_scaling(spy):
    """局部标题层的字号只按 layer_size 算，不能因最终画布有五格而再缩小。"""
    kernel, _pal = spy
    ctx = _wide_ctx()
    handle_gen_title(
        ctx, [_base(TILE_W * WIDE_TILES, TILE_H), _wide_geom(ctx)],
        {"engine": "pil", "layer_size": [1290, 399]},
    )
    preset = text_style.get_text_style(None)
    assert _kernel_sizes(kernel.last["style"], 1290) == _kernel_sizes(preset, 1290)


@pytest.mark.parametrize("params", [
    {"layer_size": [0, 399]},
    {"layer_size": [1290]},
    {"layer_size": [1290, "bad"]},
    {"layer_size": [1290, 399], "rotation_deg": "bad"},
])
def test_layer_mode_rejects_malformed_geometry(spy, params):
    with pytest.raises(ValueError):
        handle_gen_title(_ctx(), [_base(), _geom()], params)


def test_ai_artword_engine_goes_to_title_gen_not_pil(spy, artword):
    """engine=ai_artword 成功时走艺术字通路，PIL 内核一次都不被调。"""
    kernel, _pal = spy
    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})
    assert len(artword.calls) == 1
    assert kernel.calls == []
    assert out.size == CANVAS and out.mode == "RGBA"


# ---- 落点：贴字中心 == geom.headline_center ----

def test_text_center_is_geom_headline_center(spy):
    kernel, _pal = spy
    geom = _geom()
    handle_gen_title(_ctx(), [_base(), geom], {"engine": "pil"})

    text_pos = kernel.last["text_pos"]
    # 折成 text_pos 后，经内核实际使用的 layouts.text_pos_to_xy 折返回同一像素中心。
    assert layouts.text_pos_to_xy(text_pos, CANVAS) == tuple(geom["headline_center"])


def test_different_layout_gives_different_center(spy):
    kernel, _pal = spy
    for lid in ("centered_top", "phone_bottom"):
        geom = _geom(lid)
        handle_gen_title(_ctx(), [_base(), geom], {"engine": "pil"})
        assert (layouts.text_pos_to_xy(kernel.last["text_pos"], CANVAS)
                == tuple(geom["headline_center"]))
        # layout 对象也按 geom.layout_id 传下去（内核据它算 frame）。
        assert kernel.last["layout_obj"] is layouts.get_layout(lid)
    a, b = kernel.calls[0]["text_pos"], kernel.calls[1]["text_pos"]
    assert a != b


def test_base_passed_through_as_rgba(spy):
    kernel, _pal = spy
    base = Image.new("RGB", CANVAS, (250, 246, 238))
    handle_gen_title(_ctx(), [base, _geom()], {"engine": "pil"})
    assert kernel.last["base"].mode == "RGBA"
    assert kernel.last["base"].size == CANVAS


# ---- 配色：被派生 + 结果传进内核 ----

def test_palette_derived_from_base_bg_and_passed_in(spy, monkeypatch):
    kernel, palette = spy
    sampled = []
    real_sample = text_palette.sample_bg_dominant

    def spy_sample(img):
        sampled.append(img)
        return real_sample(img)

    monkeypatch.setattr(gen_title.text_palette, "sample_bg_dominant", spy_sample)

    base = _base(color=(200, 40, 60, 255))
    handle_gen_title(_ctx(), [base, _geom()], {"engine": "pil"})

    # 采样确实吃的是 base 底图，派生确实吃的是采样出的主色。
    assert sampled and sampled[0] is base
    assert len(palette.calls) == 1
    assert palette.calls[0]["bg_rgb"] == real_sample(base) == (200, 40, 60)
    # 派生结果（默认 big_first 无 effects）→ replace 进 TextStyle 的颜色字段。
    style = kernel.last["style"]
    assert style.main_fill_gradient == ((11, 22, 33), (44, 55, 66))
    assert style.main_stroke_rgba == (7, 8, 9, 200)
    assert style.sub_color_rgb == (77, 88, 99)


def test_mood_tone_prefers_theme_vibe_words(spy):
    _kernel, palette = spy
    theme = {"primary_color": "#FF6B9D", "vibe_words": ["温暖", "正能量"]}
    handle_gen_title(_ctx(), [_base(), _geom(), theme], {"engine": "pil"})
    assert palette.calls[0]["mood_tone"] == "温暖、正能量"


def test_theme_title_text_color_locks_pil_title_without_dynamic_palette(spy):
    """显式锁主题标题色时，不能再按每张合成底图分别动态取色。"""
    kernel, palette = spy
    theme = {
        "title_text_color": "#1B1713",
        "accent_color": "#E34A78",
        "primary_color": "#F6D7B8",
        "vibe_words": ["现代"],
    }

    handle_gen_title(
        _ctx(), [_base(), _geom(), theme],
        {"engine": "pil", "color_mode": "theme_title_text_color"},
    )

    assert palette.calls == []
    style = kernel.last["style"]
    assert style.main_fill_gradient == ((27, 23, 19), (27, 23, 19))
    assert style.main_stroke_rgba == (227, 74, 120, 255)
    assert style.shadow_rgb == (246, 215, 184)


def test_style_palette_preserves_selected_preset_colors_without_dynamic_palette(spy):
    """显式选预设原生配色时，不采背景，也不覆盖该预设的颜色字段。"""
    kernel, palette = spy
    preset = text_style.get_text_style("name_serif_outline")

    handle_gen_title(
        _ctx(), [_base(), _geom()],
        {"engine": "pil", "text_style_id": "name_serif_outline",
         "color_mode": "style_palette"},
    )

    assert palette.calls == []
    style = kernel.last["style"]
    assert style == preset


def test_big_first_crisp_keeps_big_first_theme_color_roles(spy):
    """pink-journal 的 crisp 变体仍使用 big_first 的 accent/title/stroke 角色。"""
    kernel, palette = spy
    theme = {
        "title_text_color": "#22090C",
        "accent_color": "#FF1E56",
        "primary_color": "#D81E31",
    }

    handle_gen_title(
        _ctx(), [_base(), _geom(), theme],
        {"engine": "pil", "text_style_id": "big_first_crisp", "color_mode": "theme_style_palette"},
    )

    assert palette.calls == []
    style = kernel.last["style"]
    assert style.main_fill_gradient == ((255, 30, 86), (255, 30, 86))
    assert style.main_stroke_rgba == (34, 9, 12, 255)


def test_fixed_white_locks_three_color_pil_title_without_theme_or_dynamic_palette(spy):
    """模板可要求白填充+深蓝描边+金色阴影，不受主题或单图背景取色影响。"""
    kernel, palette = spy
    theme = {"title_text_color": "#121212"}

    handle_gen_title(
        _ctx(), [_base(), _geom(), theme],
        {"engine": "pil", "color_mode": "fixed_white"},
    )

    assert palette.calls == []
    style = kernel.last["style"]
    assert style.main_fill_gradient == ((255, 255, 255), (255, 255, 255))
    assert style.main_stroke_rgba == (17, 43, 69, 255)
    assert style.shadow_rgb == (196, 126, 48)


def test_mood_tone_neutral_default_without_theme(spy):
    _kernel, palette = spy
    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "pil"})
    assert palette.calls[0]["mood_tone"] == gen_title._NEUTRAL_MOOD


def test_ctx_ai_not_passed_as_palette_client(spy):
    """配色走 core 的文本模型 client，不把 demo 的出图适配层塞进去（形状不同、必失败）。"""
    _kernel, palette = spy
    ctx = _ctx()
    handle_gen_title(ctx, [_base(), _geom()], {"engine": "pil"})
    assert palette.calls[0]["client"] is None


def test_text_style_id_selects_preset(spy):
    kernel, _pal = spy
    handle_gen_title(_ctx(), [_base(), _geom()],
                     {"engine": "pil", "text_style_id": "big_first"})
    got = kernel.last["style"]
    ref = text_style.get_text_style("big_first")
    # 非颜色字段（字号等几何量）仍来自预设，只有颜色被配色覆盖。
    assert got.main_size_frac == ref.main_size_frac
    assert got.emphasis_mode == ref.emphasis_mode


def test_unknown_text_style_id_falls_back_to_default(spy):
    kernel, _pal = spy
    handle_gen_title(_ctx(), [_base(), _geom()],
                     {"engine": "pil", "text_style_id": "no_such_style"})
    ref = text_style.get_text_style(None)
    assert kernel.last["style"].main_size_frac == ref.main_size_frac


def test_palette_never_overrides_sub_stroke_frac(spy, monkeypatch):
    """描边宽是几何量、归模板；配色层即便带 sub_stroke_frac 也不得覆盖它。"""
    kernel, _pal = spy
    base_style = text_style.get_text_style(None)
    tainted = dict(_a_palette().to_style_overrides())
    tainted["sub_stroke_frac"] = 0.99
    monkeypatch.setattr(
        gen_title.text_palette, "derive_text_palette",
        lambda *a, **k: _FakePalette(tainted),
    )
    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "pil"})
    assert kernel.last["style"].sub_stroke_frac == base_style.sub_stroke_frac


class _FakePalette:
    """只需 to_style_overrides 的最小配色替身（覆盖 overrides 内容用）。"""

    def __init__(self, overrides):
        self._o = overrides

    def to_style_overrides(self):
        return dict(self._o)


def test_effects_template_gets_palette_as_render_arg_not_replaced(spy, monkeypatch):
    """effects 模板不读 TextStyle 颜色字段：配色只作渲染入参，绝不 replace 进样式。"""
    kernel, _pal = spy
    effects_style = dataclasses.replace(
        text_style.get_text_style(None),
        effects=({"type": "fill", "color": "palette.main_fill"},),
    )
    monkeypatch.setattr(gen_title.text_style, "get_text_style",
                        lambda sid: effects_style)

    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "pil"})

    assert kernel.last["style"] is effects_style          # 未被 replace
    got = kernel.last["text_palette"]
    assert got["main_fill_gradient"] == ((11, 22, 33), (44, 55, 66))


# ---- 配色失败降级：标题照出，不炸 ----

@pytest.mark.parametrize("result", [
    None,                          # derive 返回 None
    RuntimeError("LLM 挂了"),      # derive 抛错
])
def test_palette_failure_degrades_to_preset_default(monkeypatch, result):
    kernel = _KernelSpy()
    palette = _PaletteSpy(result)
    monkeypatch.setattr(gen_title.text_overlay, "add_headline_im", kernel)
    monkeypatch.setattr(gen_title.text_palette, "derive_text_palette", palette)

    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "pil"})

    # 标题仍产出，且样式就是预设原件、渲染入参无配色。
    assert out.size == CANVAS
    assert len(kernel.calls) == 1
    assert kernel.last["title"] == SLOGAN
    assert kernel.last["style"] is text_style.get_text_style(None)
    assert kernel.last["text_palette"] is None


def test_bg_sampling_failure_degrades(monkeypatch):
    """采样环节抛错（不只是 derive）同样降级，标题照出。"""
    kernel = _KernelSpy()
    monkeypatch.setattr(gen_title.text_overlay, "add_headline_im", kernel)
    monkeypatch.setattr(gen_title.text_palette, "sample_bg_dominant",
                        lambda img: (_ for _ in ()).throw(RuntimeError("采样炸了")))

    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "pil"})
    assert out.size == CANVAS
    assert kernel.last["style"] is text_style.get_text_style(None)
    assert kernel.last["text_palette"] is None


# ---- 真实 PIL 内核一条（纯 PIL、零 AI、零网络）：字确实画在 geom 中心附近 ----

def test_real_pil_kernel_paints_around_geom_center(monkeypatch):
    """不 patch 内核，只 patch 配色（避免任何网络），验证像素改动包住 geom 标题中心。

    只做「有界」断言（改动区包含中心、纵向不越出中心上下各 12% 画布高），不钉死具体
    像素——字形随系统字体不同，钉死会脆。
    """
    monkeypatch.setattr(gen_title.text_palette, "derive_text_palette",
                        lambda *a, **k: None)
    base = _base()
    geom = _geom()
    out = handle_gen_title(_ctx(), [base, geom], {"engine": "pil"})

    assert out.mode == "RGBA" and out.size == CANVAS
    diff = ImageChops.difference(out.convert("RGB"), base.convert("RGB")).getbbox()
    assert diff is not None, "标题未画上（画面无任何改动）"
    x0, y0, x1, y1 = diff
    cx, cy = geom["headline_center"]
    assert x0 < cx < x1 and y0 < cy < y1
    margin = 0.12 * CANVAS[1]
    assert cy - margin < y0 and y1 < cy + margin


# ---- 宽画布字号：tiles>1 时把 4 个 frac 缩到单格口径 ----

# 单格 1290×2796、tiles=4 → 整幅 5160（design §四 表格的口径）。刻意不用文件顶部的
# 1284 CANVAS：那张表的 148/67/1136 是按 1290 实测的。
TILE_W, TILE_H = 1290, 2796
WIDE_TILES = 4


def _wide_ctx(tiles=WIDE_TILES, w=TILE_W, h=TILE_H) -> Context:
    """tiles 可调的 ctx（canvas.w 仍是单格宽，full_w = w*tiles）。"""
    shared = ProjectInput(
        project_name="Glow", app_desc="一款记录心情的 App", slogan=SLOGAN,
        screenshots=("s.png",), canvas=Canvas(w, h, tiles),
    )
    return Context(shared=shared, ai=object(), resolve_asset=lambda r: r, seed=1)


def _wide_geom(ctx, tile=0, layout_id="centered_top"):
    """宽画布几何：走真实 resolve_layout（按单格算完再平移 tile*w）。"""
    return handle_resolve_layout(ctx, [_shot()], {"layout_id": layout_id, "tile": tile})


def _kernel_sizes(style, W: int) -> tuple[int, int, int]:
    """按 `core/text_effects/base.py` 的三条公式算内核会用的字号与折行宽。

    逐字复现 :725 / :726 / :729——本组用例验的是「内核收到的 style 在各自底图宽下派生
    出同一组像素量」，故按公式算而**不做像素比对**（字形随系统字体，钉像素会脆）。
    """
    main = max(style.min_main, int(W * style.main_size_frac))
    sub = max(style.min_sub, int(W * style.sub_size_frac))
    max_text_w = W - int(W * style.side_margin_frac)
    return main, sub, max_text_w


def _style_seen(kernel, ctx, base_w, tile=0):
    """跑一次 handler，返回内核实际收到的 style。"""
    geom = _wide_geom(ctx, tile=tile)
    handle_gen_title(ctx, [_base(base_w, TILE_H), geom], {"engine": "pil"})
    return kernel.last["style"]


def test_wide_canvas_font_size_equals_single_tile(spy, monkeypatch):
    """design §四 表格：tiles=4@5160 与 tiles=1@1290 的字号/折行宽**逐值相等**。

    钉死 148/67/1136 —— 这三个值按 TextStyle 的字段缺省实测得出，故这里显式喂原始
    TextStyle()（注册表里的 big_first 被外置 JSON 覆盖成 0.16/0.1 → 206/129，同样等价，
    由下一条用例守护）。
    """
    kernel, _pal = spy
    raw = text_style.TextStyle()
    monkeypatch.setattr(gen_title.text_style, "get_text_style", lambda sid: raw)

    single = _style_seen(kernel, _wide_ctx(tiles=1), TILE_W)
    wide = _style_seen(kernel, _wide_ctx(tiles=WIDE_TILES), TILE_W * WIDE_TILES)

    assert _kernel_sizes(single, TILE_W) == (148, 67, 1136)
    assert _kernel_sizes(wide, TILE_W * WIDE_TILES) == (148, 67, 1136)


@pytest.mark.parametrize("tiles", [2, 3, 4, 8])
def test_wide_canvas_font_size_equivalence_for_registered_preset(spy, tiles):
    """真实注册预设（可被外置 JSON 改 frac）在任意 tiles 下同样逐值等价。

    不钉具体像素值——预设的 frac 归模板所有；钉的是「宽画布与单格派生出同一组量」。
    """
    kernel, _pal = spy
    single = _style_seen(kernel, _wide_ctx(tiles=1), TILE_W)
    wide = _style_seen(kernel, _wide_ctx(tiles=tiles), TILE_W * tiles)
    assert _kernel_sizes(wide, TILE_W * tiles) == _kernel_sizes(single, TILE_W)


def test_side_margin_frac_is_converted_not_divided(spy):
    """`side_margin_frac` 是留白占比：走 `1-(1-f)/tiles`，直接除会把可用宽放成近全宽。"""
    kernel, _pal = spy
    preset = text_style.get_text_style(None)
    f = preset.side_margin_frac

    wide = _style_seen(kernel, _wide_ctx(tiles=WIDE_TILES), TILE_W * WIDE_TILES)

    assert wide.side_margin_frac == pytest.approx(1.0 - (1.0 - f) / WIDE_TILES)
    # 反面钉死：不是直接除。
    assert wide.side_margin_frac != pytest.approx(f / WIDE_TILES)


def test_sub_offset_x_frac_is_scaled(spy, monkeypatch):
    """副标题横向偏移也按画布宽算（base.py:801），缩后像素偏移与单格相等。"""
    kernel, _pal = spy
    styled = dataclasses.replace(text_style.get_text_style(None), sub_offset_x_frac=0.08)
    monkeypatch.setattr(gen_title.text_style, "get_text_style", lambda sid: styled)

    single = _style_seen(kernel, _wide_ctx(tiles=1), TILE_W)
    wide = _style_seen(kernel, _wide_ctx(tiles=WIDE_TILES), TILE_W * WIDE_TILES)

    px = lambda s, W: int(round(W * s.sub_offset_x_frac))   # noqa: E731 — 复现 base.py:801
    assert px(wide, TILE_W * WIDE_TILES) == px(single, TILE_W) == 103


def test_min_sizes_are_not_scaled(spy):
    """`min_main` / `min_sub` 是绝对像素下限、与画布宽无关，不参与缩放。"""
    kernel, _pal = spy
    preset = text_style.get_text_style(None)
    wide = _style_seen(kernel, _wide_ctx(tiles=WIDE_TILES), TILE_W * WIDE_TILES)
    assert (wide.min_main, wide.min_sub) == (preset.min_main, preset.min_sub)


def test_tiles_default_is_zero_drift(spy):
    """零漂移：不写 tiles（=1）时内核收到的 style 与「只做配色注入」的结果**逐字段相同**。

    期望值取 `_inject_palette` 的产物（配色注入是本 handler 早就有的行为，与本 plan 无关），
    故这条断言等价于「缩放这一步在 tiles=1 时什么也没改」。
    """
    kernel, _pal = spy
    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "pil"})
    got = kernel.last["style"]

    preset = text_style.get_text_style(None)
    expect, _ = gen_title._inject_palette(preset, dict(_a_palette().to_style_overrides()))
    for f in dataclasses.fields(preset):
        assert getattr(got, f.name) == getattr(expect, f.name), f.name


def test_tiles_default_passes_preset_object_through_untouched(monkeypatch):
    """配色也不介入时（派生返回 None），内核收到的就是预设**同一对象**——零新造 dataclass。"""
    kernel = _KernelSpy()
    monkeypatch.setattr(gen_title.text_overlay, "add_headline_im", kernel)
    monkeypatch.setattr(gen_title.text_palette, "derive_text_palette", lambda *a, **k: None)

    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "pil"})
    assert kernel.last["style"] is text_style.get_text_style(None)


@pytest.mark.parametrize("tiles", [1, 0, -3, None, "4", 1.0, 4.0, True])
def test_scale_style_returns_same_object_when_no_scaling_needed(tiles):
    """tiles<=1 或非整数 → 原样返回同一对象（不新造 dataclass，杜绝任何漂移）。

    `"4"` / `4.0` 刻意**不**被 int() 强转：Canvas 构造期已拒非正整数 tiles，这里若强转
    反而会让「本该报错的画布」悄悄按 4 格缩字号。bool 也归非整数（与 Canvas 校验同源）。
    """
    preset = text_style.get_text_style(None)
    assert gen_title._scale_style_for_tiles(preset, tiles) is preset


def test_scaled_style_only_touches_the_four_fracs():
    """只改这 4 个字段，其余字段（含配色/描边/effects）一字不动。"""
    preset = text_style.get_text_style(None)
    scaled = gen_title._scale_style_for_tiles(preset, WIDE_TILES)
    changed = {f.name for f in dataclasses.fields(preset)
               if getattr(scaled, f.name) != getattr(preset, f.name)}
    # sub_offset_x_frac 缺省 0.0，缩放后仍 0.0 → 不出现在差集里，故用子集判定。
    assert changed <= {"main_size_frac", "sub_size_frac",
                       "side_margin_frac", "sub_offset_x_frac"}
    assert {"main_size_frac", "sub_size_frac", "side_margin_frac"} <= changed


def test_scaling_applied_after_palette_injection(spy):
    """缩放在配色注入之后：配色改的颜色字段与缩放改的 frac 同时生效、互不覆盖。"""
    kernel, _pal = spy
    ctx = _wide_ctx()
    got = _style_seen(kernel, ctx, TILE_W * WIDE_TILES)
    ov = _a_palette().to_style_overrides()

    assert got.main_stroke_rgba == ov["main_stroke_rgba"]      # 配色没被缩放覆盖掉
    preset = text_style.get_text_style(None)
    assert got.main_size_frac == pytest.approx(preset.main_size_frac / WIDE_TILES)


def test_artword_fallback_also_gets_scaled_style(spy, artword):
    """艺术字硬失败回退 PIL 时也经同一处缩放（回退走的就是 _render_pil）。"""
    kernel, _pal = spy
    artword.result = None                      # 硬失败 → 回退 PIL
    ctx = _wide_ctx()
    geom = _wide_geom(ctx)
    handle_gen_title(ctx, [_base(TILE_W * WIDE_TILES, TILE_H), geom],
                     {"engine": "ai_artword"})

    assert len(kernel.calls) == 1
    single_ref = text_style.get_text_style(None)
    assert (_kernel_sizes(kernel.last["style"], TILE_W * WIDE_TILES)
            == _kernel_sizes(single_ref, TILE_W))


def test_wide_canvas_center_follows_tile_offset(spy):
    """顺带钉住落点：宽画布上第 tile 格的标题中心仍逐值折返（缩字号不影响落点）。"""
    kernel, _pal = spy
    ctx = _wide_ctx()
    full = (TILE_W * WIDE_TILES, TILE_H)
    for tile in range(WIDE_TILES):
        geom = _wide_geom(ctx, tile=tile)
        handle_gen_title(ctx, [_base(*full), geom], {"engine": "pil"})
        assert layouts.text_pos_to_xy(kernel.last["text_pos"], full) == \
            tuple(geom["headline_center"])


def test_effects_template_scaled_without_losing_render_palette(spy, monkeypatch):
    """effects 模板：配色只作渲染入参（不 replace），frac 仍被缩。两条路子不打架。"""
    kernel, _pal = spy
    effects_style = dataclasses.replace(
        text_style.get_text_style(None),
        effects=({"type": "fill", "color": "palette.main_fill"},),
    )
    monkeypatch.setattr(gen_title.text_style, "get_text_style", lambda sid: effects_style)

    got = _style_seen(kernel, _wide_ctx(), TILE_W * WIDE_TILES)

    assert got is not effects_style                      # 缩放确实 replace 了一次
    assert got.effects == effects_style.effects          # effects 原样带下去
    assert kernel.last["text_palette"] is not None       # 配色仍作渲染入参
    assert (_kernel_sizes(got, TILE_W * WIDE_TILES)
            == _kernel_sizes(effects_style, TILE_W))


# ---- ai_artword：贴回中心 == geom.headline_center ----

def _artword_bbox(out: Image.Image, base: Image.Image):
    """艺术字层是纯红块，用与原底图的 diff bbox 反推它落在哪。"""
    bbox = ImageChops.difference(out.convert("RGB"), base.convert("RGB")).getbbox()
    assert bbox is not None, "艺术字未贴上（画面无任何改动）"
    return bbox


@pytest.mark.parametrize("layout_id", ["centered_top", "phone_bottom"])
def test_artword_pasted_centered_on_geom_center(spy, artword, layout_id):
    base, geom = _base(), _geom(layout_id)
    out = handle_gen_title(_ctx(), [base, geom], {"engine": "ai_artword"})

    x0, y0, x1, y1 = _artword_bbox(out, base)
    cx, cy = geom["headline_center"]
    # bbox 是半开区间 → 中心 = (x0+x1)/2；贴回用 int(round(...)) 故允许 ±1 像素取整差。
    assert abs((x0 + x1) / 2 - cx) <= 1
    assert abs((y0 + y1) / 2 - cy) <= 1
    # 图层未被缩放（小于画布）：尺寸就是桩给的固定宽高。
    assert (x1 - x0, y1 - y0) == _ARTWORD_SIZE


def test_artword_layer_larger_than_canvas_is_scaled_in(spy, artword):
    """超画布 → 等比缩入并仍居中，不越界、不拉伸。

    图层选「宽超画布 2 倍、缩后高仍装得下」的形状（2568×400 → 缩 0.5 → 1284×200），
    这样 bbox 就是图层本身而非被画布边裁掉的一角，宽高比断言才成立。
    """
    artword.result = (CANVAS[0] * 2, 400)
    base, geom = _base(), _geom()
    out = handle_gen_title(_ctx(), [base, geom], {"engine": "ai_artword"})

    x0, y0, x1, y1 = _artword_bbox(out, base)
    assert (x0, x1) == (0, CANVAS[0])                  # 缩到正好贴满画布宽
    ratio_in = artword.result[0] / artword.result[1]
    assert abs((x1 - x0) / (y1 - y0) - ratio_in) < 0.02   # 宽高比守住（等比）
    assert abs((y0 + y1) / 2 - geom["headline_center"][1]) <= 1
    assert 0 < y0 and y1 < CANVAS[1]                   # 纵向未越界（确实缩进来了）


def test_artword_receives_main_color_and_palette_derived_colors(spy, artword):
    """主色来自 derive_main_color，描边/辅色/阴影沿用已派生的配色 overrides。"""
    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})
    got = artword.last
    assert got["main_color"] == _MAIN_COLOR
    ov = _a_palette().to_style_overrides()
    assert got["stroke"] == ov["main_stroke_rgba"]
    assert got["sub_color"] == ov["sub_color_rgb"]


def test_artword_splits_title_into_main_and_sub(spy, artword):
    """整条标题被外部预切成 (主, 副) 两段喂 prompt（艺术字口径）。"""
    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})
    got = artword.last
    # 两段拼回去就是原标题，且都非空（默认风格 main_words=2，标题 4 词）。
    assert f"{got['title']} {got['sub']}".strip() == SLOGAN
    assert got["title"] and got["sub"]


def test_artword_split_follows_style_main_words(spy, artword):
    """风格声明 main_words 时按它拆，优先于文字模板的 emphasis。"""
    sid = title_gen.style_default()
    n = title_gen.style_main_words(sid)
    if n is None:
        pytest.skip(f"默认风格 {sid} 未声明 main_words，本断言无从验证")
    handle_gen_title(_ctx(), [_base(), _geom()],
                     {"engine": "ai_artword", "style_id": sid})
    assert artword.last["title"] == " ".join(SLOGAN.split()[:n])


def test_artword_style_id_passed_through(spy, artword):
    ids = title_gen.valid_style_ids()
    pick = next((i for i in ids if i != title_gen.style_default()), ids[0])
    handle_gen_title(_ctx(), [_base(), _geom()],
                     {"engine": "ai_artword", "style_id": pick})
    assert artword.last["style_id"] == pick


def test_artword_unknown_style_id_falls_back_to_library_default(spy, artword):
    handle_gen_title(_ctx(), [_base(), _geom()],
                     {"engine": "ai_artword", "style_id": "no_such_style"})
    assert artword.last["style_id"] == title_gen.style_default()


def test_artword_does_not_pass_demo_image_adapter_as_client(spy, artword):
    """ctx.ai 是出图适配层、没有 .models → 不塞给 title_gen（否则每次白失败一轮）。"""
    handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})
    assert artword.last["client"] is None


def test_artword_uses_ctx_ai_when_shape_matches(spy, artword):
    """ctx.ai 若真暴露 .models（genai 形状）→ 走注入的口子1，不落回 config 默认。"""
    fake_ai = type("GenaiLike", (), {"models": object()})()
    ctx = Context(shared=_shared(), ai=fake_ai, resolve_asset=lambda r: r, seed=1)
    handle_gen_title(ctx, [_base(), _geom()], {"engine": "ai_artword"})
    assert artword.last["client"] is fake_ai


# ---- ai_artword 硬失败 → 回退 PIL（标题必出）----

@pytest.mark.parametrize("result", [
    None,                              # 无图 / 安全拦截 / 抠图后全透明（title_gen 约定返回 None）
    b"",                               # 空字节
    b"not-a-png",                      # 损坏数据，贴回时解码抛错
    RuntimeError("出图挂了"),          # 生成期异常
])
def test_artword_hard_failure_falls_back_to_pil(spy, artword, result):
    kernel, _pal = spy
    artword.result = result

    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})

    # 艺术字试过了，失败后 PIL 内核补上，标题照出。
    assert len(artword.calls) == 1
    assert len(kernel.calls) == 1
    assert kernel.last["title"] == SLOGAN
    assert out.size == CANVAS and out.mode == "RGBA"


def test_artword_fallback_keeps_geom_center_and_palette(spy, artword):
    """回退 PIL 后落点与配色不打折：仍是 geom 中心 + 同一套已派生配色。"""
    kernel, palette = spy
    artword.result = None
    geom = _geom()

    handle_gen_title(_ctx(), [_base(), geom], {"engine": "ai_artword"})

    assert layouts.text_pos_to_xy(kernel.last["text_pos"], CANVAS) == tuple(
        geom["headline_center"])
    # 配色只派生一次（艺术字与回退 PIL 共用），且确实注入了样式。
    assert len(palette.calls) == 1
    assert kernel.last["style"].main_stroke_rgba == (7, 8, 9, 200)


def test_artword_fallback_survives_palette_failure(monkeypatch, artword):
    """配色派生失败 + 艺术字失败 双重降级，标题仍必出（预设自带配色）。"""
    kernel = _KernelSpy()
    monkeypatch.setattr(gen_title.text_overlay, "add_headline_im", kernel)
    monkeypatch.setattr(gen_title.text_palette, "derive_text_palette",
                        _PaletteSpy(RuntimeError("配色挂了")))
    artword.result = None

    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})

    assert out.size == CANVAS
    assert kernel.last["style"] is text_style.get_text_style(None)
    assert kernel.last["text_palette"] is None


def test_artword_zero_size_layer_falls_back(spy, artword, monkeypatch):
    """抠图后是 0 宽/0 高的退化图层 → 视作硬失败回退 PIL。"""
    kernel, _pal = spy
    buf = io.BytesIO()
    Image.new("RGBA", (1, 1), (0, 0, 0, 0)).save(buf, format="PNG")
    artword.result = buf.getvalue()
    # 让解码出来的图层「尺寸为 0」：直接桩掉贴回，模拟退化返回 None。
    monkeypatch.setattr(gen_title, "_paste_artword", lambda *a, **k: None)

    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})
    assert len(kernel.calls) == 1 and out.size == CANVAS


def test_artword_main_color_failure_falls_back(spy, monkeypatch):
    """反推主色抛错（未被 title_gen 内部兜住的极端情况）→ 回退 PIL，不炸。"""
    kernel, _pal = spy
    monkeypatch.setattr(gen_title.title_gen, "derive_main_color",
                        lambda *a, **k: (_ for _ in ()).throw(RuntimeError("采样炸了")))
    gen = _ArtwordSpy()
    monkeypatch.setattr(gen_title.title_gen, "generate_title_bytes", gen)

    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})
    assert gen.calls == []              # 主色都没拿到，没走到出图
    assert len(kernel.calls) == 1 and out.size == CANVAS


def test_artword_with_real_title_gen_but_no_client_falls_back(spy, monkeypatch):
    """走**真实** generate_title_bytes（不桩它），只掐掉底层生图入口 → 它返回 None →
    回退 PIL。

    这条验证的是与 core 的真实契约：统一生图入口全站失败时 title_gen 自己就软失败
    返回 None，本 handler 据此降级。掐 `generate_image_with_fallback`（188 迁移后
    title_gen 的底层依赖）同时保证**绝不联网、绝不真实出图**。
    """
    from core.ai_providers.errors import AIGenerationError

    kernel, _pal = spy

    def _boom(*a, **k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr(title_gen, "generate_image_with_fallback", _boom)

    out = handle_gen_title(_ctx(), [_base(), _geom()], {"engine": "ai_artword"})

    assert len(kernel.calls) == 1 and kernel.last["title"] == SLOGAN
    assert out.size == CANVAS and out.mode == "RGBA"


# ---- inputs 契约 ----

@pytest.mark.parametrize("bad", [
    None,
    [],
    [_base()],                     # 只给 base，缺 geom
])
def test_missing_inputs_raises(spy, bad):
    with pytest.raises(ValueError, match=r"\[base, geom\]"):
        handle_gen_title(_ctx(), bad, {"engine": "pil"})


def test_non_image_base_raises(spy):
    with pytest.raises(ValueError, match="必须是图片产物"):
        handle_gen_title(_ctx(), ["not-an-image", _geom()], {"engine": "pil"})


@pytest.mark.parametrize("bad_geom", [
    {"layout_id": "centered_top", "frame": (1, 2, 3, 4)},   # 没有 headline_center
    "not-a-dict",
])
def test_bad_geom_raises(spy, bad_geom):
    with pytest.raises(ValueError, match="headline_center"):
        handle_gen_title(_ctx(), [_base(), bad_geom], {"engine": "pil"})


def test_malformed_headline_center_raises(spy):
    with pytest.raises(ValueError, match="headline_center"):
        handle_gen_title(
            _ctx(), [_base(), {"headline_center": ("a", "b")}], {"engine": "pil"},
        )


# ---- 空标题不可达：shared 契约在构造期就挡住，故 handler 无需特判 ----

def test_shared_forbids_blank_slogan_so_title_is_never_empty():
    """ProjectInput 构造即校验 slogan 非空 → gen_title 拿到的 title 恒非空。

    这条钉住「为何 handler 不做空标题特判」：空 slogan 在黑板层就进不来。
    """
    with pytest.raises(ValueError, match="slogan"):
        ProjectInput(project_name="Glow", app_desc="d", slogan="   ",
                     screenshots=("s.png",), canvas=Canvas(*CANVAS))


# ---- params.text 覆盖 shared.slogan ----

def test_params_text_overrides_shared_slogan_pil(spy):
    """params.text 非空时覆盖 ctx.shared.slogan（PIL 引擎）。"""
    kernel, _pal = spy
    handle_gen_title(_ctx(slogan="Global Slogan"), [_base(), _geom()],
                     {"engine": "pil", "text": "Per-step Override"})
    assert kernel.last["title"] == "Per-step Override"


def test_params_text_overrides_shared_slogan_artword(spy, artword):
    """params.text 非空时覆盖 ctx.shared.slogan（艺术字引擎）。"""
    handle_gen_title(_ctx(slogan="Global Slogan"), [_base(), _geom()],
                     {"engine": "ai_artword", "text": "Per-step Override"})
    # 默认风格 main_words=2，"Per-step Override" 两词全归主段，副段空。
    assert artword.last["title"] == "Per-step Override"
    assert artword.last["sub"] == ""


def test_params_text_empty_falls_back_to_slogan(spy):
    """params.text 空串时回落 ctx.shared.slogan。"""
    kernel, _pal = spy
    handle_gen_title(_ctx(slogan="Global Slogan"), [_base(), _geom()],
                     {"engine": "pil", "text": "   "})
    assert kernel.last["title"] == "Global Slogan"


def test_params_text_omitted_uses_slogan(spy):
    """params 不含 text 时行为不变，沿用 ctx.shared.slogan（老模板零改动）。"""
    kernel, _pal = spy
    handle_gen_title(_ctx(slogan="Global Slogan"), [_base(), _geom()],
                     {"engine": "pil"})
    assert kernel.last["title"] == "Global Slogan"
