"""core/text_palette.py 的纯函数单测（无外部 IO，无网络）。"""

from __future__ import annotations

import dataclasses
import io
import json

from PIL import Image

from core import text_palette
from core.text_palette import (
    TextPalette,
    contrast_ratio,
    derive_banner_fill,
    derive_text_palette,
    enforce_contrast,
    relative_luminance,
    resolve_page_palette,
    sample_bg_dominant,
)
from core.text_style import TextStyle


def _png_bytes(img: Image.Image) -> bytes:
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


# ---- [1] TextPalette.to_style_overrides() -------------------------------------

def test_model_overrides_with_sub_stroke():
    p = TextPalette(
        main_fill=((255, 0, 0), (200, 0, 0)),
        main_stroke_rgba=(255, 255, 255, 255),
        sub_color_rgb=(10, 20, 30),
        sub_stroke_rgba=(0, 0, 0, 255),
    )
    ov = p.to_style_overrides()
    assert ov["main_fill_gradient"] == ((255, 0, 0), (200, 0, 0))
    assert ov["main_stroke_rgba"] == (255, 255, 255, 255)
    assert ov["sub_color_rgb"] == (10, 20, 30)
    assert ov["sub_stroke_rgba"] == (0, 0, 0, 255)
    # 配色只给描边「颜色」，绝不产出描边「宽度」——宽度由模板 sub_stroke_frac 提供。
    assert "sub_stroke_frac" not in ov


def test_model_overrides_without_sub_stroke_omits_stroke_color():
    p = TextPalette(
        main_fill=((1, 2, 3), (1, 2, 3)),
        main_stroke_rgba=(0, 0, 0, 200),
        sub_color_rgb=(9, 9, 9),
        sub_stroke_rgba=None,
    )
    ov = p.to_style_overrides()
    assert "sub_stroke_rgba" not in ov
    assert "sub_stroke_frac" not in ov
    assert set(ov) == {"main_fill_gradient", "main_stroke_rgba", "sub_color_rgb"}


def test_model_override_keys_are_valid_textstyle_fields():
    p = TextPalette(
        main_fill=((1, 2, 3), (4, 5, 6)),
        main_stroke_rgba=(0, 0, 0, 255),
        sub_color_rgb=(7, 8, 9),
        sub_stroke_rgba=(0, 0, 0, 255),
    )
    valid = {f.name for f in dataclasses.fields(TextStyle)}
    assert set(p.to_style_overrides()).issubset(valid)
    # replace 能直接吃（不抛 TypeError）
    dataclasses.replace(TextStyle(), **p.to_style_overrides())


# ---- [2] sample_bg_dominant ---------------------------------------------------

def test_sample_solid_color():
    img = Image.new("RGB", (50, 50), (200, 30, 40))
    rgb = sample_bg_dominant(img)
    assert all(abs(a - b) <= 3 for a, b in zip(rgb, (200, 30, 40)))


def test_sample_gradient_returns_midrange():
    img = Image.new("RGB", (256, 8))
    for x in range(256):
        for y in range(8):
            img.putpixel((x, y), (x, x, x))
    rgb = sample_bg_dominant(img)
    # 0..255 线性灰阶平均约 127
    assert 110 <= rgb[0] <= 145
    assert rgb[0] == rgb[1] == rgb[2]


def test_sample_fully_transparent_returns_neutral():
    img = Image.new("RGBA", (40, 40), (255, 0, 0, 0))
    rgb = sample_bg_dominant(img)
    assert rgb == (128, 128, 128)


def test_sample_alpha_weighted_ignores_transparent():
    # 左半透明红、右不透明蓝 → 主色应趋蓝（透明红不计权）
    img = Image.new("RGBA", (40, 40), (0, 0, 0, 0))
    for x in range(20, 40):
        for y in range(40):
            img.putpixel((x, y), (0, 0, 255, 255))
    rgb = sample_bg_dominant(img)
    assert rgb[2] > 200 and rgb[0] < 30


def test_sample_from_bytes():
    img = Image.new("RGB", (30, 30), (12, 200, 60))
    rgb = sample_bg_dominant(_png_bytes(img))
    assert all(abs(a - b) <= 3 for a, b in zip(rgb, (12, 200, 60)))


def test_sample_bad_input_does_not_raise():
    assert sample_bg_dominant(b"not an image") == (128, 128, 128)
    assert sample_bg_dominant(12345) == (128, 128, 128)


# ---- [3] contrast / luminance -------------------------------------------------

def test_contrast_black_white_is_21():
    assert round(contrast_ratio((0, 0, 0), (255, 255, 255)), 1) == 21.0


def test_contrast_same_color_is_1():
    assert contrast_ratio((123, 45, 67), (123, 45, 67)) == 1.0


def test_contrast_symmetric():
    a = contrast_ratio((10, 20, 30), (240, 240, 240))
    b = contrast_ratio((240, 240, 240), (10, 20, 30))
    assert a == b


def test_luminance_bounds():
    assert relative_luminance((0, 0, 0)) == 0.0
    assert round(relative_luminance((255, 255, 255)), 4) == 1.0


# ---- [4] enforce_contrast -----------------------------------------------------

def test_enforce_pushes_low_contrast_main():
    # 白底上的浅黄主标题（低对比）→ 应被推到更深
    bg = (255, 255, 255)
    p = TextPalette(
        main_fill=((255, 250, 180), (255, 250, 180)),
        main_stroke_rgba=(255, 255, 255, 255),
        sub_color_rgb=(255, 250, 180),
    )
    out = enforce_contrast(p, bg)
    top, _ = out.main_fill
    assert contrast_ratio(top, bg) >= 2.5
    assert contrast_ratio(out.sub_color_rgb, bg) >= 3.0
    # 描边被推暗
    assert out.main_stroke_rgba[0] < 255


def test_enforce_idempotent_on_ok_palette():
    # 白底上的纯黑配色，已远超阈值 → 原样返回
    bg = (255, 255, 255)
    p = TextPalette(
        main_fill=((0, 0, 0), (10, 10, 10)),
        main_stroke_rgba=(20, 20, 20, 255),
        sub_color_rgb=(0, 0, 0),
        sub_stroke_rgba=(255, 255, 255, 255),
    )
    out = enforce_contrast(p, bg)
    assert out == p
    # 二次幂等
    assert enforce_contrast(out, bg) == out


def test_enforce_returns_new_frozen_instance():
    bg = (255, 255, 255)
    p = TextPalette(
        main_fill=((250, 250, 250), (250, 250, 250)),
        main_stroke_rgba=(255, 255, 255, 255),
        sub_color_rgb=(250, 250, 250),
    )
    out = enforce_contrast(p, bg)
    assert isinstance(out, TextPalette)
    assert out is not p


# ---- derive_banner_fill（横幅底色派生：白字可读的深底）-------------------------

def test_banner_fill_readable_against_white():
    # 鲜亮主色（shadow_rgb）压暗后 vs 白字对比 >= 4.5，且带 alpha。
    p = TextPalette(
        main_fill=((255, 255, 255), (255, 240, 232)),
        main_stroke_rgba=(58, 21, 0, 255),
        sub_color_rgb=(255, 255, 255),
        shadow_rgb=(255, 107, 53),  # 珊瑚橙，过亮，须压暗
    )
    banner = derive_banner_fill(p)
    assert len(banner) == 4 and banner[3] == 255
    assert contrast_ratio(banner[:3], (255, 255, 255)) >= 4.5


def test_banner_fill_alpha_and_shadow_fallback_to_stroke():
    # shadow_rgb 缺省时回落 main_stroke 前三位；alpha 参数透传。
    p = TextPalette(
        main_fill=((255, 255, 255), (255, 255, 255)),
        main_stroke_rgba=(40, 20, 10, 255),
        sub_color_rgb=(255, 255, 255),
        shadow_rgb=None,
    )
    banner = derive_banner_fill(p, alpha=200)
    assert banner[3] == 200
    assert contrast_ratio(banner[:3], (255, 255, 255)) >= 4.5


def test_banner_fill_never_raises_on_bad_input():
    # 非法配色也不抛，回落安全深色。
    bad = TextPalette.__new__(TextPalette)  # 绕过 __init__，字段全缺
    banner = derive_banner_fill(bad)
    assert len(banner) == 4


# ---------- derive_text_palette / resolve_page_palette ----------
# 193 迁移：derive_text_palette/pick_palette 底层改走
# core.ai_providers.fallback.analyze_with_fallback（不再自己持有 google-genai
# client），故以下测试改为 monkeypatch text_palette.analyze_with_fallback，
# 不再构造假 client/_StubModels。


def _fake_analyze(payload=None, raise_exc=None):
    """构造一个可 monkeypatch 到 text_palette.analyze_with_fallback 的假实现。

    payload：成功时返回的 dict；raise_exc：非 None 时改为抛该异常实例。
    """
    def _fn(*a, **k):
        if raise_exc is not None:
            raise raise_exc
        return payload

    return _fn


def _good_payload():
    return {
        "main_fill": [[255, 240, 120], [255, 200, 60]],
        "main_stroke": [20, 20, 20, 255],
        "sub_fill": [255, 255, 255],
        "sub_stroke": [10, 10, 10, 255],
    }


def test_derive_parses_full_palette(monkeypatch):
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(_good_payload()))
    p = derive_text_palette((40, 40, 40), "playful candy pink")
    assert isinstance(p, TextPalette)
    assert p.main_fill == ((255, 240, 120), (255, 200, 60))
    assert p.main_stroke_rgba == (20, 20, 20, 255)
    assert p.sub_color_rgb == (255, 255, 255)
    assert p.sub_stroke_rgba == (10, 10, 10, 255)


def test_derive_calls_analyze_with_fallback_text_only_prefer_gemini(monkeypatch):
    captured = {}

    def fake(images, prompt, schema, *, prefer=None, **_k):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["prefer"] = prefer
        return _good_payload()

    monkeypatch.setattr(text_palette, "analyze_with_fallback", fake)
    derive_text_palette((40, 40, 40), "playful candy pink")
    assert captured["images"] is None  # 纯文本理解，不喂图
    assert "(40, 40, 40)" in captured["prompt"]
    assert captured["prefer"] == "gemini"
    assert captured["schema"]["required"] == ["main_fill", "main_stroke", "sub_fill"]


def test_derive_solid_fill_single_color(monkeypatch):
    payload = _good_payload()
    payload["main_fill"] = [[200, 30, 30]]  # 只给一色 → 上下同色
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(payload))
    p = derive_text_palette((255, 255, 255), "")
    assert p is not None
    assert p.main_fill == ((200, 30, 30), (200, 30, 30))


def test_derive_null_sub_stroke_omits_stroke_color(monkeypatch):
    payload = _good_payload()
    payload["sub_stroke"] = None
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(payload))
    p = derive_text_palette((255, 255, 255), "")
    assert p is not None
    assert p.sub_stroke_rgba is None


def test_derive_returns_none_on_exception(monkeypatch):
    from core.ai_providers.errors import AIGenerationError

    monkeypatch.setattr(
        text_palette, "analyze_with_fallback",
        _fake_analyze(raise_exc=AIGenerationError("全部中转站均失败")),
    )
    assert derive_text_palette((0, 0, 0), "x") is None


def test_derive_returns_none_on_bad_main_fill(monkeypatch):
    payload = _good_payload()
    payload["main_fill"] = []
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(payload))
    assert derive_text_palette((0, 0, 0), "x") is None


def test_resolve_returns_none_when_disabled(monkeypatch):
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(_good_payload()))
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    assert resolve_page_palette(img, "tone", cache_key=None) is None


def test_resolve_success_returns_textstyle_aligned_dict(monkeypatch):
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PALETTE_CACHE.clear()
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(_good_payload()))
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    out = resolve_page_palette(img, "vibrant", cache_key=None)
    assert isinstance(out, dict)
    # 键名全部对齐 TextStyle 颜色字段，可直接喂 replace
    valid = {f.name for f in dataclasses.fields(TextStyle)}
    assert set(out).issubset(valid)
    assert "main_fill_gradient" in out
    assert "main_stroke_rgba" in out
    assert "sub_color_rgb" in out
    dataclasses.replace(TextStyle(), **out)  # 不抛即证明可吃


def test_resolve_caches_by_key(monkeypatch):
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PALETTE_CACHE.clear()

    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        return _good_payload()

    monkeypatch.setattr(text_palette, "analyze_with_fallback", fake)

    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    out1 = resolve_page_palette(img, "t", cache_key="k1")
    out2 = resolve_page_palette(img, "t", cache_key="k1")
    assert out1 == out2
    assert calls["n"] == 1  # 第二次命中缓存，未再调 LLM


def test_resolve_returns_none_on_llm_failure(monkeypatch):
    import config
    from core.ai_providers.errors import AIGenerationError

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PALETTE_CACHE.clear()
    monkeypatch.setattr(
        text_palette, "analyze_with_fallback",
        _fake_analyze(raise_exc=AIGenerationError("全部中转站均失败")),
    )
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    assert resolve_page_palette(img, "t", cache_key=None) is None


# ---------- 端到端：对比度兜底串联（derive → enforce）-----------------------
# plan 59 [1]：构造「LLM 给了与背景过近的低对比配色」，enforce_contrast 后亮度差达标。

def test_derive_then_enforce_lifts_low_contrast_on_white_bg(monkeypatch):
    """LLM 在白底上给了接近白的浅色主标题（低对比）→ 经 enforce 后对比达标、描边变暗。"""
    bg = (255, 255, 255)
    payload = {
        # 浅色填充，几乎贴着白底 → 主标题对比远低于阈值
        "main_fill": [[250, 248, 240], [248, 246, 238]],
        "main_stroke": [255, 255, 255, 255],  # 描边也是白，无层次
        "sub_fill": [252, 252, 250],
        "sub_stroke": None,
    }
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(payload))
    raw = derive_text_palette(bg, "soft pastel")
    assert raw is not None
    # 原始配色确实低对比（证明构造有效）
    assert contrast_ratio(raw.main_fill[0], bg) < 2.5
    out = enforce_contrast(raw, bg)
    # 兜底后主标题上下两色、副标题均达标
    assert contrast_ratio(out.main_fill[0], bg) >= 2.5
    assert contrast_ratio(out.main_fill[1], bg) >= 2.5
    assert contrast_ratio(out.sub_color_rgb, bg) >= 3.0
    # 描边被推暗（与提亮后的填充拉开层次）
    assert out.main_stroke_rgba[0] < 255


# ---------- 端到端：_apply_text_palette 注入（orchestrator 渲染接入点）---------
# plan 59 [1]：注入后 TextStyle 对应字段确被替换；为 None 时原样返回（不 replace）。

def _palette_overrides_dict():
    """一份对齐 TextStyle 字段名的配色覆盖 dict（仿 resolve_page_palette 产物）。"""
    return TextPalette(
        main_fill=((255, 240, 120), (255, 200, 60)),
        main_stroke_rgba=(20, 20, 20, 255),
        sub_color_rgb=(255, 255, 255),
        sub_stroke_rgba=(10, 10, 10, 255),
    ).to_style_overrides()


def test_apply_text_palette_injects_fields():
    """existing 配色注入后，TextStyle 的颜色字段确被替换为配色值。"""
    from core.orchestrator import _apply_text_palette

    base_style = TextStyle()
    overrides = _palette_overrides_dict()
    out_style, returned = _apply_text_palette(
        base_style, ai_theme=None, bg_ref=None,
        existing=overrides, allow_derive=False,
    )
    assert out_style is not base_style
    assert out_style.main_fill_gradient == ((255, 240, 120), (255, 200, 60))
    assert out_style.main_stroke_rgba == (20, 20, 20, 255)
    assert out_style.sub_color_rgb == (255, 255, 255)
    assert out_style.sub_stroke_rgba == (10, 10, 10, 255)
    # overrides 原样回传，供上游落 meta
    assert returned == overrides


def test_apply_text_palette_none_returns_unchanged():
    """无配色（existing None + 不允许现算）→ 原样返回，不 replace，零漂移。"""
    from core.orchestrator import _apply_text_palette

    base_style = TextStyle()
    out_style, returned = _apply_text_palette(
        base_style, ai_theme=None, bg_ref=None,
        existing=None, allow_derive=False,
    )
    assert out_style is base_style
    assert returned is None


def test_apply_text_palette_skips_effects_style():
    """effects 非空模板走 handler 管线、不消费颜色字段 → 跳过注入，省一次 LLM。"""
    from core.orchestrator import _apply_text_palette

    style = dataclasses.replace(TextStyle(), effects=({"type": "fill"},))
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    out_style, returned = _apply_text_palette(
        style, ai_theme={"mood_tone": "x"}, bg_ref=img,
        existing=_palette_overrides_dict(), allow_derive=True,
    )
    assert out_style is style
    assert returned is None


def test_apply_text_palette_no_ai_when_allow_derive_false():
    """allow_derive=False（recompose/预览硬约束）→ 即便有背景也不调 LLM，回落原样。"""
    from core.orchestrator import _apply_text_palette

    base_style = TextStyle()
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    out_style, returned = _apply_text_palette(
        base_style, ai_theme={"mood_tone": "vibrant"}, bg_ref=img,
        existing=None, allow_derive=False,
    )
    assert out_style is base_style
    assert returned is None


def test_apply_text_palette_meta_roundtrip_consistent():
    """meta 回读一致性：颜色被 JSON 序列化退化成 list 后，两次注入结果逐字段一致。"""
    from core.orchestrator import _apply_text_palette

    # 模拟 meta 经 json.dumps/loads 往返：所有元组退化成 list（含嵌套渐变两色）。
    meta_overrides = json.loads(json.dumps(_palette_overrides_dict()))
    assert isinstance(meta_overrides["main_fill_gradient"], list)  # 确已退化

    s1, _ = _apply_text_palette(
        TextStyle(), ai_theme=None, bg_ref=None,
        existing=meta_overrides, allow_derive=False,
    )
    s2, _ = _apply_text_palette(
        TextStyle(), ai_theme=None, bg_ref=None,
        existing=meta_overrides, allow_derive=False,
    )
    # 两次注入逐字段一致，且 list 已被规整回元组（可逐像素复现）。
    assert s1.main_fill_gradient == s2.main_fill_gradient == ((255, 240, 120), (255, 200, 60))
    assert s1.main_stroke_rgba == s2.main_stroke_rgba == (20, 20, 20, 255)
    assert s1.sub_color_rgb == s2.sub_color_rgb == (255, 255, 255)
    assert s1.sub_stroke_rgba == s2.sub_stroke_rgba == (10, 10, 10, 255)
    assert isinstance(s1.main_fill_gradient, tuple)
    assert isinstance(s1.main_fill_gradient[0], tuple)


# ---------- 开启抽查：代表背景下兜底确实生效（contrast 标签）---------------------
# plan 59 [3]：对亮黄/深色/撞色三类代表背景跑 derive→enforce，断言主标题填充与背景
# 亮度差达标、描边比填充更暗（增厚重感的设计规范）。LLM 概率性产物，故用 stub 给一份
# 「贴近背景的低对比配色」稳定触发兜底，验证「兜底闸门」对各类背景都收敛到可读。

def _low_contrast_payload_near(bg):
    """构造一份「主/副填充几乎贴着背景、描边也贴着背景」的低对比配色 payload。"""
    r, g, b = bg
    near = [min(255, r + 6), min(255, g + 6), min(255, b + 6)]
    return {
        "main_fill": [list(near), list(near)],
        "main_stroke": list(near) + [255],
        "sub_fill": list(near),
        "sub_stroke": None,
    }


def test_contrast_enforced_across_representative_backgrounds(monkeypatch):
    """亮黄 / 深色 / 撞色三类背景：兜底后主标题与背景对比达标、描边比填充更暗。"""
    backgrounds = {
        "bright_yellow": (255, 235, 60),
        "deep_dark": (18, 20, 28),
        "clash_magenta": (220, 30, 140),
    }
    for label, bg in backgrounds.items():
        monkeypatch.setattr(
            text_palette, "analyze_with_fallback",
            _fake_analyze(_low_contrast_payload_near(bg)),
        )
        raw = derive_text_palette(bg, label)
        assert raw is not None, f"{label}: derive 应成功"
        # 构造保证原始低对比（证明这是有效的「需兜底」场景）
        assert contrast_ratio(raw.main_fill[0], bg) < 2.5, f"{label}: 原始应低对比"

        out = enforce_contrast(raw, bg)
        # 【硬断言】兜底闸门真正保证的可读性底线：主标题上下两色 + 副标题 vs 背景对比达标。
        assert contrast_ratio(out.main_fill[0], bg) >= 2.5, f"{label}: 主标题上色对比应达标"
        assert contrast_ratio(out.main_fill[1], bg) >= 2.5, f"{label}: 主标题下色对比应达标"
        assert contrast_ratio(out.sub_color_rgb, bg) >= 3.0, f"{label}: 副标题对比应达标"

        # 【非阻塞提示】「描边比填充更暗」是「亮填充 + 暗描边增厚重感」的设计倾向，仅在填充
        # 被推向亮端时成立；撞色/深色背景下填充可能被推向黑端（黑 vs 该背景对比更高），此时
        # 描边相对更亮属合理结果。plan 59 [3] 明确该项失败只作提示、不阻塞（LLM 概率产物 +
        # 兜底已保住可读性底线），故这里只打印不 assert。
        fill_lum = relative_luminance(out.main_fill[0])
        stroke_lum = relative_luminance(out.main_stroke_rgba[:3])
        if stroke_lum > fill_lum:
            print(f"[可读性提示] {label}: 填充被推向暗端，描边相对更亮"
                  f"（fill_lum={fill_lum:.3f} stroke_lum={stroke_lum:.3f}）——非阻塞")


# ---------- plan 73：注入防御网 + 未知键不崩塌 --------------------------------

def test_apply_text_palette_unknown_key_does_not_crash():
    """含未知键的 overrides 注入不抛 TypeError，合法字段（含深色描边）仍生效。

    plan 73 白描边根因：未知键让 dataclasses.replace 抛 TypeError 被吞掉、整份配色
    崩塌回落白描边。防御网按字段名过滤后，最坏是「未知键不生效」而非整份丢弃。
    """
    from core.orchestrator import _apply_text_palette

    overrides = {
        "main_fill_gradient": ((255, 240, 120), (255, 200, 60)),
        "main_stroke_rgba": (20, 20, 20, 255),   # 深色描边——必须生效
        "sub_color_rgb": (255, 255, 255),
        "sub_stroke_rgba": (10, 10, 10, 255),
        "sub_stroke_frac": 0.04,                 # 旧 meta 残留：应被剔除，不覆盖模板
        "not_a_real_field": 123,                 # TextStyle 无此字段
    }
    base = TextStyle(sub_stroke_frac=0.10)       # 模板给的描边宽
    out_style, returned = _apply_text_palette(
        base, ai_theme=None, bg_ref=None,
        existing=overrides, allow_derive=False,
    )
    # 未崩溃、深色描边生效（不是回落默认白 (255,255,255,255)）。
    assert out_style is not TextStyle()
    assert out_style.main_stroke_rgba == (20, 20, 20, 255)
    assert out_style.sub_stroke_rgba == (10, 10, 10, 255)
    # 描边宽由模板决定，旧 meta 的 sub_stroke_frac 不覆盖它。
    assert out_style.sub_stroke_frac == 0.10
    assert not hasattr(out_style, "not_a_real_field")


# ---------- plan 74：可插拔选择器 pick_palette --------------------------------

def _idx_payload(idx: int):
    return {"index": idx, "reason": "harmonizes"}


def test_pick_palette_returns_llm_index(monkeypatch):
    """选择器调 LLM 返回合法 index 时原样采用。"""
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PICK_CACHE.clear()
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(_idx_payload(2)))
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    assert text_palette.pick_palette(img, "t", cache_key=None) == 2


def test_pick_palette_calls_analyze_with_fallback_text_only_prefer_gemini(monkeypatch):
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PICK_CACHE.clear()
    captured = {}

    def fake(images, prompt, schema, *, prefer=None, **_k):
        captured["images"] = images
        captured["prefer"] = prefer
        captured["schema"] = schema
        return _idx_payload(0)

    monkeypatch.setattr(text_palette, "analyze_with_fallback", fake)
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    text_palette.pick_palette(img, "t", cache_key=None)
    assert captured["images"] is None
    assert captured["prefer"] == "gemini"
    assert captured["schema"]["required"] == ["index"]


def test_pick_palette_out_of_range_falls_back(monkeypatch):
    """LLM 返回越界 index → 回落按背景明暗的确定性默认（不抛）。"""
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PICK_CACHE.clear()
    monkeypatch.setattr(text_palette, "analyze_with_fallback", _fake_analyze(_idx_payload(9999)))
    img = Image.new("RGBA", (8, 8), (10, 10, 10, 255))
    idx = text_palette.pick_palette(img, "t", cache_key=None)
    assert idx == text_palette._default_index_for_bg((10, 10, 10))


def test_pick_palette_llm_failure_falls_back(monkeypatch):
    """LLM 调用抛异常 → 回落确定性默认，不抛。"""
    import config
    from core.ai_providers.errors import AIGenerationError

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PICK_CACHE.clear()
    monkeypatch.setattr(
        text_palette, "analyze_with_fallback",
        _fake_analyze(raise_exc=AIGenerationError("全部中转站均失败")),
    )
    img = Image.new("RGBA", (8, 8), (240, 240, 240, 255))
    idx = text_palette.pick_palette(img, "t", cache_key=None)
    assert 0 <= idx < __import__("core.text_palette_library", fromlist=["palette_count"]).palette_count()


def test_pick_palette_switch_off_no_ai(monkeypatch):
    """开关关 → 不触达 analyze_with_fallback（一被调用就炸），回落确定性默认。"""
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)
    text_palette._PICK_CACHE.clear()

    def _boom(*a, **k):
        raise AssertionError("开关关时不得调 analyze_with_fallback")

    monkeypatch.setattr(text_palette, "analyze_with_fallback", _boom)
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    idx = text_palette.pick_palette(img, "t", cache_key=None)
    assert idx == text_palette._default_index_for_bg((30, 30, 30))


def test_pick_palette_caches_by_key(monkeypatch):
    """命中 cache_key → 复用 index，不重复调 LLM。"""
    import config

    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", True)
    text_palette._PICK_CACHE.clear()
    calls = {"n": 0}

    def fake(*a, **k):
        calls["n"] += 1
        return _idx_payload(1)

    monkeypatch.setattr(text_palette, "analyze_with_fallback", fake)
    img = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    a = text_palette.pick_palette(img, "t", cache_key="pk")
    b = text_palette.pick_palette(img, "t", cache_key="pk")
    assert a == b == 1
    assert calls["n"] == 1


# ---------- plan 74：生成期选中套的颜色（含 shadow_rgb）进入 TextStyle ----------

def test_apply_text_palette_generation_injects_library_colors(monkeypatch):
    """生成期（allow_derive=True + 有 bg_ref）：pick_palette 选 index → get_palette
    → 库里那套的填充/描边/彩色投影全部进入 TextStyle（含 shadow_rgb）。"""
    from core import orchestrator as orch
    from core import text_palette_library as lib

    monkeypatch.setattr(text_palette, "pick_palette", lambda *a, **k: 0)
    expected = lib.get_palette(0)

    bg = Image.new("RGBA", (8, 8), (30, 30, 30, 255))
    buf = io.BytesIO()
    bg.convert("RGB").save(buf, format="PNG")

    out_style, overrides = orch._apply_text_palette(
        TextStyle(), ai_theme={"mood_tone": "warm"}, bg_ref=buf.getvalue(),
        cache_key=None, allow_derive=True,
    )
    # 颜色确实进入 TextStyle（含彩色投影）。
    assert out_style.main_fill_gradient == expected.main_fill
    assert out_style.main_stroke_rgba == expected.main_stroke_rgba
    assert out_style.shadow_rgb == expected.shadow_rgb
    # overrides 带 palette_lib_index（供 meta 溯源），注入时被字段过滤网忽略。
    assert overrides["palette_lib_index"] == 0
    assert not hasattr(out_style, "palette_lib_index")


def test_apply_text_palette_recompose_reuses_meta_no_pick(monkeypatch):
    """recompose（allow_derive=False + existing）：复用 meta.text_palette，
    绝不调 pick_palette（monkeypatch 断言零调用）。"""
    from core import orchestrator as orch

    def _boom_pick(*a, **k):
        raise AssertionError("recompose 不得调 pick_palette")

    monkeypatch.setattr(text_palette, "pick_palette", _boom_pick)

    existing = {
        "main_fill_gradient": [[255, 255, 255], [240, 240, 240]],
        "main_stroke_rgba": [10, 10, 10, 255],
        "sub_color_rgb": [255, 255, 255],
        "shadow_rgb": [255, 107, 53],
        "palette_lib_index": 3,
    }
    out_style, overrides = orch._apply_text_palette(
        TextStyle(), ai_theme=None, bg_ref=None,
        existing=existing, allow_derive=False,
    )
    # meta 往返的 list 被规整回元组注入。
    assert out_style.main_fill_gradient == ((255, 255, 255), (240, 240, 240))
    assert out_style.shadow_rgb == (255, 107, 53)
    assert overrides is existing


# ---- [7] palette.* 语义键解析（resolve_color / Palette / _uses_palette_semantic） --

def _sample_resolved():
    """一套典型的选中配色 overrides（键同 TextPalette.to_style_overrides()）。"""
    return {
        "main_fill_gradient": ((255, 100, 50), (200, 60, 30)),
        "main_stroke_rgba": (40, 20, 10, 255),
        "sub_color_rgb": (250, 250, 250),
        "sub_stroke_rgba": (0, 0, 0, 200),
        "shadow_rgb": (12, 34, 56),
    }


def test_resolve_color_palette_semantic_keys():
    """给定 resolved dict 时，各 palette.* 键解析到对应色。"""
    from core.text_effects.base import resolve_color

    accent = (1, 2, 3)
    r = _sample_resolved()
    assert resolve_color("palette.main_fill_top", accent, r) == (255, 100, 50)
    assert resolve_color("palette.main_fill_bottom", accent, r) == (200, 60, 30)
    assert resolve_color("palette.sub_color", accent, r) == (250, 250, 250)
    # RGBA 键保留第 4 位 alpha。
    assert resolve_color("palette.main_stroke", accent, r) == (40, 20, 10, 255)
    assert resolve_color("palette.sub_stroke", accent, r) == (0, 0, 0, 200)
    # shadow 是 RGB 三元组。
    assert resolve_color("palette.shadow", accent, r) == (12, 34, 56)


def test_resolve_color_palette_semantic_fallback_accent():
    """resolved=None 或该键缺失时，palette.* 回落 accent。"""
    from core.text_effects.base import resolve_color

    accent = (7, 8, 9)
    # resolved 为 None → 全部回落 accent。
    assert resolve_color("palette.main_fill_top", accent, None) == (7, 8, 9)
    assert resolve_color("palette.main_stroke", accent, None) == (7, 8, 9)
    # resolved 缺该键 → 回落 accent（sub_stroke_rgba/shadow_rgb 常缺省）。
    partial = {"main_fill_gradient": ((10, 10, 10), (20, 20, 20))}
    assert resolve_color("palette.sub_stroke", accent, partial) == (7, 8, 9)
    assert resolve_color("palette.shadow", accent, partial) == (7, 8, 9)
    # 命中的键仍正常解析。
    assert resolve_color("palette.main_fill_top", accent, partial) == (10, 10, 10)


def test_palette_dataclass_resolve_semantic():
    """Palette 携带 resolved 时，.resolve() 透传解析 palette.*；无 resolved 回落 accent。"""
    from core.text_effects.base import Palette

    p = Palette(accent_rgb=(1, 2, 3), resolved=_sample_resolved())
    assert p.resolve("palette.main_fill_top") == (255, 100, 50)
    assert p.resolve("palette.sub_stroke") == (0, 0, 0, 200)
    # 非 palette.* 值不受影响。
    assert p.resolve("accent") == (1, 2, 3)
    assert p.resolve([9, 9, 9]) == (9, 9, 9)

    p_none = Palette(accent_rgb=(1, 2, 3))
    assert p_none.resolved is None
    assert p_none.resolve("palette.shadow") == (1, 2, 3)


def test_uses_palette_semantic_detection():
    """_uses_palette_semantic 对用/不用 palette.* 的 effects 分别返回 True/False。"""
    from core.orchestrator import _uses_palette_semantic

    # 不用 palette.*：纯色 / accent → False。
    plain = (
        {"type": "fill", "color": "accent"},
        {"type": "stroke", "color": [255, 255, 255, 255]},
    )
    assert _uses_palette_semantic(plain) is False
    assert _uses_palette_semantic(()) is False
    assert _uses_palette_semantic(None) is False

    # 顶层字符串值命中。
    assert _uses_palette_semantic(
        ({"type": "fill", "which": "sub", "color": "palette.sub_color"},)
    ) is True
    # 嵌套 gradient.colors 里命中。
    assert _uses_palette_semantic(
        ({"type": "fill", "kind": "gradient",
          "colors": ["palette.main_fill_top", "palette.main_fill_bottom"]},)
    ) is True


def test_apply_text_palette_effects_no_semantic_skips_pick(monkeypatch):
    """effects 模板未用 palette.*：不选色、不调 pick_palette，返回 overrides=None。"""
    from core import orchestrator as orch

    def _boom_pick(*a, **k):
        raise AssertionError("未用 palette.* 的 effects 不得调 pick_palette")

    monkeypatch.setattr(text_palette, "pick_palette", _boom_pick)

    style = TextStyle(effects=({"type": "fill", "color": "accent"},))
    img = Image.new("RGB", (16, 16), (128, 128, 128))
    out_style, overrides = orch._apply_text_palette(
        style, ai_theme=None, bg_ref=_png_bytes(img), allow_derive=True,
    )
    assert overrides is None
    # effects 模板 style 不被 replace 改动（颜色字段不动）。
    assert out_style is style


def test_apply_text_palette_effects_with_semantic_returns_overrides(monkeypatch):
    """effects 模板用了 palette.*：走选色，overrides 透出但不 replace 进 TextStyle。"""
    from core import orchestrator as orch
    from core.text_palette_library import TextPalette as LibTextPalette

    monkeypatch.setattr(text_palette, "pick_palette", lambda *a, **k: 0)
    fake = LibTextPalette(
        main_fill=((255, 100, 50), (200, 60, 30)),
        main_stroke_rgba=(40, 20, 10, 255),
        sub_color_rgb=(250, 250, 250),
    )
    monkeypatch.setattr(
        "core.text_palette_library.get_palette", lambda idx: fake,
    )

    orig_fill = ((0, 0, 0), (0, 0, 0))
    style = TextStyle(
        effects=({"type": "fill", "color": "palette.main_fill_top"},),
        main_fill_gradient=orig_fill,
    )
    img = Image.new("RGB", (16, 16), (128, 128, 128))
    out_style, overrides = orch._apply_text_palette(
        style, ai_theme=None, bg_ref=_png_bytes(img), allow_derive=True,
    )
    assert overrides is not None
    assert overrides["main_fill_gradient"] == ((255, 100, 50), (200, 60, 30))
    # 不 replace 进 TextStyle：颜色字段保持模板原值。
    assert out_style.main_fill_gradient == orig_fill
