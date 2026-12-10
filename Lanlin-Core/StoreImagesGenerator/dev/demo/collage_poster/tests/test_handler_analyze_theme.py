"""analyze_theme handler 单测：正常透传/规整、失败降级、prompt 带 app_desc、截图张数正确。

全部 monkeypatch ctx.ai.analyze_images，不打真实 AI。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_analyze_theme.py
"""
from __future__ import annotations

import colorsys

import pytest

from demo.collage_poster.ai_client import AIClientError, AIGenerationError
from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers import analyze_theme as at
from demo.collage_poster.handlers.analyze_theme import handle_analyze_theme


def _shared(app_desc="一款约会社交App") -> ProjectInput:
    return ProjectInput(
        project_name="Meet", app_desc=app_desc, slogan="遇见对的人",
        screenshots=("s.png",), canvas=Canvas(1290, 2796),
    )


class _AI:
    """记录 analyze_images 入参，按预设返回 dict 或抛异常。"""

    def __init__(self, ret=None, exc=None):
        self._ret = ret
        self._exc = exc
        self.calls: list[dict] = []

    def analyze_images(self, images, prompt, response_schema, *, model=None):
        self.calls.append(
            {"images": images, "prompt": prompt, "schema": response_schema}
        )
        if self._exc is not None:
            raise self._exc
        return self._ret


def _ctx(ai, shared=None) -> Context:
    return Context(shared=shared or _shared(), ai=ai,
                   resolve_asset=lambda r: r, seed=1)


# ---- 正常路径：透传/规整为字段齐全的主题 dict ----

def test_normal_returns_full_theme_dict():
    ai = _AI(ret={
        "primary_color": "#FF6B9D",
        "accent_color": "#FFD93D",
        "title_text_color": "#2D2D2D",
        "font_style": "圆润无衬线",
        "icon_motif": "心形",
        "vibe_words": ["温暖", "浪漫", "心动"],
    })
    out = handle_analyze_theme(_ctx(ai), ["<img1>", "<img2>"], {})

    assert out["primary_color"] == "#FF6B9D"
    assert out["accent_color"] == "#FFD93D"
    assert out["title_text_color"] == "#2D2D2D"
    assert out["font_style"] == "圆润无衬线"
    assert out["icon_motif"] == "心形"
    assert out["vibe_words"] == ["温暖", "浪漫", "心动"]
    assert out["_fallback"] is False


def test_prompt_contains_app_desc_and_passes_all_images():
    ai = _AI(ret={
        "primary_color": "#1", "accent_color": "#2", "title_text_color": "#3",
        "font_style": "无衬线", "icon_motif": "星光", "vibe_words": ["a"],
    })
    handle_analyze_theme(
        _ctx(ai, _shared(app_desc="正能量成就追踪工具")), ["i1", "i2", "i3"], {}
    )
    call = ai.calls[0]
    assert "正能量成就追踪工具" in call["prompt"]
    assert call["images"] == ["i1", "i2", "i3"]  # 全部截图按序传入


def test_single_image_normalized_to_list():
    ai = _AI(ret={
        "primary_color": "#1", "accent_color": "#2", "title_text_color": "#3",
        "font_style": "无衬线", "icon_motif": "母题", "vibe_words": ["a"],
    })
    handle_analyze_theme(_ctx(ai), "single_img", {})
    assert ai.calls[0]["images"] == ["single_img"]


def test_missing_fields_filled_with_neutral_defaults():
    # LLM 只给了部分字段：缺的用中性默认补齐，非 _fallback（成功调用）
    ai = _AI(ret={"primary_color": "#ABCDEF"})
    out = handle_analyze_theme(_ctx(ai), ["i"], {})
    assert out["primary_color"] == "#ABCDEF"
    assert out["icon_motif"] == ""  # 缺 → 中性默认
    assert out["vibe_words"] == ["简约", "清新", "现代"]
    assert out["_fallback"] is False


# ---- 降级：分析失败返回兜底 dict 且标 _fallback ----

@pytest.mark.parametrize("exc", [
    AIClientError("boom"),
    AIGenerationError("gateway"),
    RuntimeError("unexpected"),
])
def test_analyze_failure_falls_back(exc):
    ai = _AI(exc=exc)
    out = handle_analyze_theme(_ctx(ai), ["i"], {})
    assert out["_fallback"] is True
    # 兜底仍字段齐全，下游 decorate 能拼词
    for key in ("primary_color", "accent_color", "title_text_color",
                "font_style", "icon_motif", "vibe_words"):
        assert key in out


def test_non_dict_return_falls_back():
    ai = _AI(ret=[1, 2, 3])
    out = handle_analyze_theme(_ctx(ai), ["i"], {})
    assert out["_fallback"] is True


# ---- override：模板钉死若干字段，覆盖发生在 AI 派生 / 兜底之后 ----

def test_override_pins_fields_over_ai_result():
    ai = _AI(ret={
        "primary_color": "#2B2B45", "accent_color": "#6C4BE8",
        "title_text_color": "#FFFFFF", "font_style": "现代无衬线",
        "icon_motif": "卡片", "vibe_words": ["清爽", "高效"],
    })
    override = {"primary_color": "#7C3AED", "accent_color": "#A78BFA",
                "title_text_color": "#FFB300"}
    out = handle_analyze_theme(_ctx(ai), ["i"], {"override": override})
    # 被钉的三项取 override 值
    assert out["primary_color"] == "#7C3AED"
    assert out["accent_color"] == "#A78BFA"
    assert out["title_text_color"] == "#FFB300"
    # 未钉的字段仍随 AI 派生
    assert out["icon_motif"] == "卡片"
    assert out["font_style"] == "现代无衬线"


def test_override_applies_even_on_ai_failure():
    ai = _AI(exc=AIClientError("boom"))
    out = handle_analyze_theme(
        _ctx(ai), ["i"], {"override": {"primary_color": "#7C3AED"}}
    )
    assert out["_fallback"] is True
    assert out["primary_color"] == "#7C3AED"  # 覆盖发生在兜底之后


def test_override_ignores_empty_or_non_dict():
    ai = _AI(ret={
        "primary_color": "#2B2B45", "accent_color": "#6C4BE8",
        "title_text_color": "#FFFFFF", "font_style": "现代无衬线",
        "icon_motif": "卡片", "vibe_words": ["清爽", "高效"],
    })
    # 空串 / 非 dict override 一律忽略，行为与不传一致
    out = handle_analyze_theme(
        _ctx(ai), ["i"], {"override": {"primary_color": "  ", "accent_color": None}}
    )
    assert out["primary_color"] == "#2B2B45"
    assert out["accent_color"] == "#6C4BE8"
    out2 = handle_analyze_theme(_ctx(ai), ["i"], {"override": "nope"})
    assert out2["primary_color"] == "#2B2B45"


# ---- derive：模板声明的派生字段动态并入 schema + prompt，兜底不含派生字段 ----

def test_derive_fields_added_to_schema_and_output():
    ai = _AI(ret={
        "primary_color": "#FF6B9D", "accent_color": "#FFD93D",
        "title_text_color": "#2D2D2D", "font_style": "圆润无衬线",
        "icon_motif": "心形", "vibe_words": ["温暖"],
        "background_style": "傍晚咖啡馆暖光木桌场景",
    })
    out = handle_analyze_theme(
        _ctx(ai), ["i"], {"derive": {"background_style": "背景场景环境"}}
    )
    assert out["background_style"] == "傍晚咖啡馆暖光木桌场景"
    # schema 的 required 动态含派生字段
    assert "background_style" in ai.calls[0]["schema"]["required"]
    assert ai.calls[0]["schema"]["properties"]["background_style"] == {"type": "STRING"}
    # prompt 追加了角色句
    assert "背景场景环境" in ai.calls[0]["prompt"]


def test_derive_missing_field_coerced_to_empty():
    # 模型漏给 background_style → 产物里为空串（而非 KeyError）
    ai = _AI(ret={
        "primary_color": "#FF6B9D", "accent_color": "#FFD93D",
        "title_text_color": "#2D2D2D", "font_style": "圆润无衬线",
        "icon_motif": "心形", "vibe_words": ["温暖"],
    })
    out = handle_analyze_theme(
        _ctx(ai), ["i"], {"derive": {"background_style": "背景场景环境"}}
    )
    assert out["background_style"] == ""


def test_derive_fallback_omits_derived_fields():
    # AI 抛错 → 中性兜底，不含派生字段键
    ai = _AI(exc=AIClientError("boom"))
    out = handle_analyze_theme(
        _ctx(ai), ["i"], {"derive": {"background_style": "背景场景环境"}}
    )
    assert out["_fallback"] is True
    assert "background_style" not in out


def test_no_derive_is_backward_compatible():
    ret = {
        "primary_color": "#FF6B9D", "accent_color": "#FFD93D",
        "title_text_color": "#2D2D2D", "font_style": "圆润无衬线",
        "icon_motif": "心形", "vibe_words": ["温暖"],
    }
    ai = _AI(ret=dict(ret))
    out = handle_analyze_theme(_ctx(ai), ["i"], {})
    # schema 就是基础 6 字段
    assert ai.calls[0]["schema"] == at._build_schema(None)
    assert set(ai.calls[0]["schema"]["required"]) == set(at._BASE_REQUIRED)
    # 产物只含 6 基础字段 + _fallback
    assert set(out.keys()) == {
        "primary_color", "accent_color", "title_text_color",
        "font_style", "icon_motif", "vibe_words", "_fallback",
    }


def test_high_saturation_policy_is_prompted_and_enforced():
    ai = _AI(ret={
        "primary_color": "#A08080", "accent_color": "#809090",
        "title_text_color": "#2D2D2D", "font_style": "圆润无衬线",
        "icon_motif": "心形", "vibe_words": ["温暖"],
    })
    out = handle_analyze_theme(_ctx(ai), ["i"], {"color_saturation": "high"})
    assert "HSV 饱和度必须至少为 70%" in ai.calls[0]["prompt"]
    for key, minimum in (("primary_color", 0.70), ("accent_color", 0.78)):
        raw = out[key].lstrip("#")
        rgb = tuple(int(raw[i:i + 2], 16) / 255 for i in (0, 2, 4))
        assert colorsys.rgb_to_hsv(*rgb)[1] >= minimum - 0.01


def test_contrast_pair_keeps_valid_llm_palette():
    ai = _AI(ret={
        "primary_color": "#467A25", "accent_color": "#FF3873",
        "title_text_color": "#2A3622", "font_style": "圆润无衬线",
        "icon_motif": "绿芽", "vibe_words": ["清新"],
        "torn_paper_color": "#174C3C", "torn_paper_text_color": "#FFF4D6",
    })
    params = {
        "derive": {"torn_paper_color": "撕纸色", "torn_paper_text_color": "撕纸文字色"},
        "contrast_pairs": [{
            "background": "torn_paper_color", "foreground": "torn_paper_text_color",
            "min_ratio": 4.5,
        }],
    }
    out = handle_analyze_theme(_ctx(ai), ["i"], params)
    assert out["torn_paper_color"] == "#174C3C"
    assert out["torn_paper_text_color"] == "#FFF4D6"


def test_contrast_pair_replaces_low_contrast_text_deterministically():
    ai = _AI(ret={
        "primary_color": "#467A25", "accent_color": "#FF3873",
        "title_text_color": "#2A3622", "font_style": "圆润无衬线",
        "icon_motif": "绿芽", "vibe_words": ["清新"],
        "torn_paper_color": "#467A25", "torn_paper_text_color": "#3F7420",
    })
    params = {
        "derive": {"torn_paper_color": "撕纸色", "torn_paper_text_color": "撕纸文字色"},
        "contrast_pairs": [{
            "background": "torn_paper_color", "foreground": "torn_paper_text_color",
            "min_ratio": 4.5,
        }],
    }
    out = handle_analyze_theme(_ctx(ai), ["i"], params)
    assert out["torn_paper_text_color"] == "#FFFFFF"
    assert at._contrast_ratio(out["torn_paper_color"], out["torn_paper_text_color"]) >= 4.5
