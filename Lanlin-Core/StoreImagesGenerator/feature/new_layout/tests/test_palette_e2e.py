"""配色子系统端到端验收闸门（plan 75）。

覆盖 73（渲染接通）+ 74（本地库 + 选择器）横跨「数据 / 选择 / 渲染」三层的整体行为，
守住后续迭代（换选择器实现、调库配色）不悄悄破坏：

- [1] 生成期按背景色选到「对比达标」的一套（主/副标题达 core.text_palette 的可读性阈值）；
- [2] 带彩色投影的配色，渲染后投影区域采到接近库中 shadow 值（而非黑），填充/描边同时正确；
- [3] 无 palette 路径（开关关 / allow_derive=False / 无 existing）渲染逐像素零漂移；
- [4] recompose / 预览路径零 AI（monkeypatch pick_palette 断言零调用），复用 meta.text_palette
      得到与首次生成一致的像素。

关键架构事实（决定断言口径）：本地库 assets/text_palettes.json 全部是「浅填充 + 深描边 +
彩色投影」——在深/中/高饱和背景上可读性主要由浅填充提供，在亮背景（黄/白）上则由深描边
提供。故「对比达标」断言取『填充 vs 背景』与『描边 vs 背景』二者的较大值 ≥ 阈值（描边是
字形的外圈实体轮廓，同样承担可读性），而非只看填充——否则会误判亮底上的合法配色为失败。
"""

from __future__ import annotations

import dataclasses
import io
import json

import pytest
from PIL import Image, ImageChops

import config
import text_overlay
from core import orchestrator as orch
from core import text_palette
from core.text_palette import (
    _MAIN_MIN_CONTRAST,
    _SUB_MIN_CONTRAST,
    contrast_ratio,
    sample_bg_dominant,
)
from core.text_palette_library import get_palette
from core.text_style import get_text_style

CANVAS = (1080, 1920)
APP_SIZE = (1179, 2556)
TITLE = "Capture Color Anchors"
ACCENT = (255, 238, 88)

# 代表性背景：深色 / 中调 / 高饱和撞色 / 亮黄 / 近白。覆盖库选择器的明暗二分与撞色路径。
REPRESENTATIVE_BGS = {
    "dark_navy": (20, 24, 40),
    "mid_teal": (0, 90, 110),
    "hot_pink": (230, 40, 120),
    "bright_yellow": (255, 238, 88),
    "near_white": (245, 245, 245),
}


def _bg_bytes(color, size=(64, 64)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _render(style, bg_color) -> "Image.Image":
    base = Image.new("RGBA", CANVAS, tuple(bg_color) + (255,))
    return text_overlay.add_headline_im(
        base, TITLE, accent_rgb=ACCENT, app_size=APP_SIZE, style=style,
    )


def _legible_contrast(fill_rgb, stroke_rgb, bg_rgb) -> float:
    """可读性对比 = max(填充 vs 背景, 描边 vs 背景)。见模块 docstring 口径说明。"""
    return max(contrast_ratio(fill_rgb, bg_rgb), contrast_ratio(stroke_rgb[:3], bg_rgb))


@pytest.fixture(autouse=True)
def _clear_pick_cache():
    """每个用例前后清选择器缓存，避免跨用例 cache_key 串味。"""
    text_palette._PICK_CACHE.clear()
    yield
    text_palette._PICK_CACHE.clear()


# ---------- [1] 生成期选到对比达标的一套 ----------

@pytest.mark.parametrize("label,bg", list(REPRESENTATIVE_BGS.items()))
def test_generation_picks_contrast_ok_palette(label, bg, monkeypatch):
    """生成主链路（allow_derive=True + 有背景）：选到的一套主/副标题对背景对比达标。

    关掉 LLM 开关走确定性选择器（免网络、可复现），断言选中套的可读性对比 ≥ 阈值。
    """
    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)
    style, overrides = orch._apply_text_palette(
        get_text_style("plain_white"), ai_theme={"mood_tone": label},
        bg_ref=_bg_bytes(bg), cache_key=None, allow_derive=True,
    )
    assert overrides is not None, f"{label}: 应选到一套配色"
    assert "palette_lib_index" in overrides

    dom = sample_bg_dominant(_bg_bytes(bg))
    main_top, main_bottom = style.main_fill_gradient
    stroke = style.main_stroke_rgba
    c_main = min(
        _legible_contrast(main_top, stroke, dom),
        _legible_contrast(main_bottom, stroke, dom),
    )
    assert c_main >= _MAIN_MIN_CONTRAST, (
        f"{label}: 主标题可读对比 {c_main:.2f} < {_MAIN_MIN_CONTRAST}"
    )

    sub_stroke = style.sub_stroke_rgba or stroke
    c_sub = _legible_contrast(style.sub_color_rgb, sub_stroke, dom)
    assert c_sub >= _SUB_MIN_CONTRAST, (
        f"{label}: 副标题可读对比 {c_sub:.2f} < {_SUB_MIN_CONTRAST}"
    )


# ---------- [2] 彩色投影渲染断言 ----------

def test_colored_shadow_renders_toward_library_hue(monkeypatch):
    """带彩色投影的配色渲染后：投影区域相对『黑投影基线』的增量偏向库中 shadow 色相，
    且填充（浅）/描边（深）像素同时可辨。"""
    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)
    # coral_pop（index 0）：白填充 + 深棕描边 + 暖橙投影 (255,107,53)。
    coral = get_palette(0)
    assert coral.shadow_rgb is not None and coral.shadow_rgb[0] > coral.shadow_rgb[2], (
        "前置：coral shadow 应为暖色（R>B）"
    )

    base_style = get_text_style("plain_white")
    common = dict(
        main_fill_gradient=coral.main_fill,
        main_stroke_rgba=coral.main_stroke_rgba,
    )
    style_colored = dataclasses.replace(base_style, shadow_rgb=coral.shadow_rgb, **common)
    style_black = dataclasses.replace(base_style, shadow_rgb=None, **common)

    bg = (18, 18, 22)
    img_c = _render(style_colored, bg).convert("RGB")
    img_b = _render(style_black, bg).convert("RGB")

    # 差异区（彩色投影相对黑投影的增量）应偏暖：红增量 > 蓝增量。
    diff = ImageChops.difference(img_c, img_b)
    dbbox = diff.getbbox()
    assert dbbox is not None, "彩色投影应与黑投影产生像素差异"
    px = list(img_c.crop(dbbox).getdata())
    pb = list(img_b.crop(dbbox).getdata())
    dr = dg = db = 0
    n = 0
    for (r, g, b), (r0, g0, b0) in zip(px, pb):
        if abs(r - r0) + abs(g - g0) + abs(b - b0) > 15:
            dr += r - r0
            dg += g - g0
            db += b - b0
            n += 1
    assert n > 0, "应有可见的投影增量像素"
    assert dr / n > db / n, (
        f"彩色投影应偏暖：红增量 {dr / n:.1f} 应 > 蓝增量 {db / n:.1f}"
    )

    # 填充（浅白）与描边（深棕）在彩色投影图里都应出现，证明三者同时正确。
    data = list(img_c.getdata())
    light = sum(1 for r, g, b in data if r > 235 and g > 225 and b > 210)
    dark = sum(1 for r, g, b in data if r < 90 and g < 60 and b < 45)
    assert light > 2000, f"浅填充像素过少：{light}"
    assert dark > 5000, f"深描边像素过少：{dark}"


# ---------- [3] 无 palette 路径逐像素零漂移 ----------

@pytest.mark.parametrize("style_id", ["plain_white", "neon_pill", "big_first", "dark_sub"])
def test_no_palette_path_zero_drift(style_id, monkeypatch):
    """无 palette（allow_derive=False + 无 existing）注入后 TextStyle 原样返回，
    渲染与直接用原 style 逐像素一致——73/74 未改变旧路径观感。"""
    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)
    orig = get_text_style(style_id)
    injected, returned = orch._apply_text_palette(
        orig, ai_theme={"mood_tone": "x"}, bg_ref=None,
        existing=None, allow_derive=False,
    )
    assert injected is orig
    assert returned is None

    bg = (60, 30, 90)
    a = _render(orig, bg).convert("RGB")
    b = _render(injected, bg).convert("RGB")
    assert ImageChops.difference(a, b).getbbox() is None, f"{style_id} 无 palette 路径应零漂移"


def test_switch_off_derive_is_noop(monkeypatch):
    """开关关：生成路径（allow_derive=True）也走确定性选择器；本用例进一步核对
    『开关关时不触达任何 LLM client』——pick_palette 内部走确定性 index，不调 client。"""
    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)

    def _boom_client():
        raise AssertionError("开关关时不得取 AI client")

    monkeypatch.setattr(config, "get_client", _boom_client)
    style, overrides = orch._apply_text_palette(
        get_text_style("plain_white"), ai_theme={"mood_tone": "vibrant"},
        bg_ref=_bg_bytes((20, 24, 40)), allow_derive=True,
    )
    # 仍选到一套（确定性 index），只是没走 LLM。
    assert overrides is not None and "palette_lib_index" in overrides


# ---------- [4] recompose / 预览零 AI + 复用 meta 像素一致 ----------

def test_recompose_reuse_matches_generation_pixels(monkeypatch):
    """首次生成注入 → meta JSON 往返 → recompose 复用 existing 注入，两者渲染逐像素一致，
    且 recompose 路径不调 pick_palette（零 AI）。"""
    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)
    bg = (20, 24, 40)

    # 1) 首次生成：allow_derive=True 选一套并注入。
    gen_style, overrides = orch._apply_text_palette(
        get_text_style("plain_white"), ai_theme={"mood_tone": "warm"},
        bg_ref=_bg_bytes(bg), allow_derive=True,
    )
    assert overrides is not None

    # 2) 落 meta 并 JSON 往返（元组退化成 list）。
    meta_palette = json.loads(json.dumps(overrides))

    # 3) recompose：allow_derive=False + existing，断言不调 pick_palette。
    def _boom_pick(*a, **k):
        raise AssertionError("recompose 不得调 pick_palette")

    monkeypatch.setattr(text_palette, "pick_palette", _boom_pick)
    reuse_style, reused = orch._apply_text_palette(
        get_text_style("plain_white"), ai_theme=None, bg_ref=None,
        existing=meta_palette, allow_derive=False,
    )
    assert reused is meta_palette

    # 4) 两条路径渲染逐像素一致。
    a = _render(gen_style, bg).convert("RGB")
    b = _render(reuse_style, bg).convert("RGB")
    assert ImageChops.difference(a, b).getbbox() is None, "生成与 recompose 复用应逐像素一致"


def test_preview_path_reuses_meta_no_ai(monkeypatch):
    """预览路径同 recompose：existing 复用、不调 pick_palette，注入字段被替换。"""
    def _boom_pick(*a, **k):
        raise AssertionError("预览不得调 pick_palette")

    monkeypatch.setattr(text_palette, "pick_palette", _boom_pick)
    existing = get_palette(0).to_style_overrides()
    existing = json.loads(json.dumps(existing))  # meta 往返
    style, returned = orch._apply_text_palette(
        get_text_style("plain_white"), ai_theme={"mood_tone": "x"}, bg_ref=None,
        existing=existing, allow_derive=True,  # 预览允许现算但无 bg_ref → 只复用 existing
    )
    assert returned is existing
    # 复用 meta：元组规整后注入生效。
    assert style.main_fill_gradient == get_palette(0).main_fill
