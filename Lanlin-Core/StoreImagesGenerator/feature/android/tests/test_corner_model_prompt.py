# tests/test_corner_model_prompt.py
"""角落模特 prompt 净化回归（plan 77）。

背景：女性 style_details 堆积身材/胸部强调词 + 季节锁定，配合真人参考图触发
OpenAI /images/edits 的 moderation_blocked / sexual 审核。本测试锁死净化后的
prompt 文本：不再含身材曲线雷区词与季节字样，同时保留性别铁律与半身构图约束。
"""
from __future__ import annotations

from core.prompt_builder import _build_corner_model_prompt


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "MyApp", "type": "App", "intro": ""}
    base.update(kw)
    return base


def _page(index: int = 1) -> dict:
    return {"index": index, "page": f"图{index}", "title": ""}


# 应被净化掉的身材/胸部强调词与季节字样（大小写不敏感）。
_BANNED = [
    "voluptuous",
    "hourglass",
    "prominent bust",
    "accentuates the chest",
    "bust-to-waist",
    "summer",
]


def test_female_prompt_no_banned_words():
    prompt = _build_corner_model_prompt(_product(), _page(1)).lower()
    for w in _BANNED:
        assert w not in prompt, f"净化后的女性 prompt 不应含雷区词: {w}"


def test_male_prompt_no_summer():
    prompt = _build_corner_model_prompt(_product(), _page(4)).lower()
    assert "summer" not in prompt, "男性 prompt 不应含季节字样 summer"


def test_female_prompt_keeps_gender_and_composition():
    prompt = _build_corner_model_prompt(_product(), _page(1))
    # 性别铁律：图1~3 为女性。
    assert "woman" in prompt.lower()
    # 半身构图约束保留。
    lower = prompt.lower()
    assert "upper-body" in lower or "half-body" in lower
    # 不露下半身的约束保留。
    assert "do not show hips" in lower


def test_female_negative_still_guards():
    # 防护性负面词不受净化影响。
    prompt = _build_corner_model_prompt(_product(), _page(1)).lower()
    for guard in ("nudity", "nsfw", "underage"):
        assert guard in prompt, f"负面防护词应保留: {guard}"


def test_female_prompt_keeps_neutral_build():
    # 净化后应保留中性体态描述与 beauty portrait 气质。
    prompt = _build_corner_model_prompt(_product(), _page(1)).lower()
    assert "natural, healthy, fit build" in prompt
    assert "beauty campaign" in prompt
