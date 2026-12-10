"""build_background_prompt 的「装饰双层叠加」防护测试。

背景片段分两类：
- 纯配色片段（不含装饰词）→ 注入常驻 rule2（空间感）+ rule3（装饰菜单）补足层次。
- 自带装饰片段（含 star/dot/beam 等）→ 跳过常驻 rule2/rule3，只用片段自身，
  避免装饰双层叠加过密。

本测试固化 fragment_has_decor 的判定与两条分支的注入结果。
"""
from __future__ import annotations

from core.prompt_builder import build_background_prompt, fragment_has_decor

_PRODUCT = {"name": "DemoApp--x", "type": "social app", "intro": ""}
_PAGE = {"page": "首页", "index": 1, "title": "欢迎"}

_PLAIN = (
    "A smooth vertical gradient from vibrant sky blue to rich purple-violet, "
    "clean modern minimalist."
)
_DECOR = (
    "Vibrant purple to magenta gradient with scattered glowing white "
    "four-point star sparkles."
)


def test_fragment_has_decor_detects_keywords():
    assert fragment_has_decor(_DECOR) is True
    assert fragment_has_decor("Vibrant coral-red gradient with a diagonal light beam") is True
    assert fragment_has_decor("subtle halftone dot pattern at the top") is True


def test_fragment_has_decor_false_for_plain_color():
    assert fragment_has_decor(_PLAIN) is False
    assert fragment_has_decor("A clean minimalist orange to golden yellow gradient") is False
    assert fragment_has_decor("") is False
    assert fragment_has_decor(None) is False


def test_plain_fragment_injects_space_and_decoration_rules():
    prompt = build_background_prompt(_PRODUCT, _PAGE, bg_fragment=_PLAIN)
    assert "2. SPACE & DEPTH" in prompt
    assert "3. DECORATIONS" in prompt


def test_decor_fragment_skips_standing_rules():
    prompt = build_background_prompt(_PRODUCT, _PAGE, bg_fragment=_DECOR)
    # 自带装饰：不注入常驻 rule2/rule3，只保留一条克制的渐变+装饰提醒。
    assert "2. SPACE & DEPTH" not in prompt
    assert "3. DECORATIONS" not in prompt
    assert "include the decorative elements it describes" in prompt


def test_both_branches_keep_core_constraints():
    # 无论哪条分支，文字禁令与「不画占位框」铁律都必须在。
    for frag in (_PLAIN, _DECOR):
        prompt = build_background_prompt(_PRODUCT, _PAGE, bg_fragment=frag)
        assert "NO typography, text, or letters anywhere" in prompt
        assert "placeholder" in prompt.lower()
