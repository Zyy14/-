# tests/test_corner_model_theme.py
"""项目级主题描述：_build_corner_model_prompt 的主题优先分支单测。

覆盖：
- theme 非空 → 原样作为场景段，且完全替代关键词派生的英文场景；
- theme 为空 → 回退原有关键词链（美妆关键词仍命中），向后兼容；
- 性别铁律不受主题影响（图4 仍为 man，图1~3 仍为 woman）。
"""
from __future__ import annotations

from core.prompt_builder import _build_corner_model_prompt


# 美妆关键词派生场景里的英文特征串（theme 命中时应被完全替代、不出现）。
_BEAUTY_MARKER = "luxury lipstick near her face"


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "MyApp", "type": "App", "intro": ""}
    base.update(kw)
    return base


def _page(index: int = 1) -> dict:
    return {"index": index, "page": f"图{index}", "title": ""}


def test_custom_theme_used_verbatim():
    theme = "她优雅地拿着口红靠近脸庞，精致妆容，美妆杂志大片风。"
    prompt = _build_corner_model_prompt(_product(theme=theme), _page(1))
    assert theme in prompt


def test_custom_theme_fully_replaces_keyword_scene():
    # 即便 intro 含美妆关键词，theme 非空也应完全替代，不再注入关键词派生英文场景。
    theme = "她站在霓虹灯下，手持荧光棒，赛博朋克夜景风。"
    prompt = _build_corner_model_prompt(
        _product(theme=theme, intro="美妆 口红 lipstick beauty"), _page(1)
    )
    assert theme in prompt
    assert _BEAUTY_MARKER not in prompt


def test_empty_theme_falls_back_to_keyword_scene():
    # theme 为空 + 美妆关键词 → 仍命中原有美妆场景（向后兼容）。
    prompt = _build_corner_model_prompt(
        _product(theme="", intro="美妆 口红 lipstick beauty"), _page(1)
    )
    assert _BEAUTY_MARKER in prompt


def test_missing_theme_key_falls_back():
    # 完全没有 theme 键（Excel 内置产品）→ 等价于空，回退关键词链。
    prompt = _build_corner_model_prompt(
        _product(intro="美妆 口红 lipstick beauty"), _page(1)
    )
    assert _BEAUTY_MARKER in prompt


def test_theme_does_not_break_gender_for_page4():
    # 图4 必须男性，主题只换场景，不动性别铁律。
    theme = "他在咖啡馆里看书，温暖午后光线。"
    prompt = _build_corner_model_prompt(_product(theme=theme), _page(4))
    assert "young adult man" in prompt
    assert theme in prompt


def test_theme_keeps_woman_for_page1():
    theme = "她在花园里浇花，清新自然风。"
    prompt = _build_corner_model_prompt(_product(theme=theme), _page(1))
    assert "young adult woman" in prompt
