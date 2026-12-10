"""plan 28：字体注入语义单测。

验证 generate_single / recompose_single 共用的「非空才覆盖」注入语义：
  font_id 非空 → dataclasses.replace(style, font_id=...) 命中、其余字段不变；
  font_id 为 None / 空 → 原 TextStyle 完全不变（像素零漂移的数据层前提）。

注入只是 orchestrator 里的一行 `dataclasses.replace`，故这里直接对 TextStyle
做同样的 replace 来锁住语义，无需起 AI / 渲染链路。
"""
import dataclasses

from core.text_style import TextStyle, get_text_style


def _apply_font_id(style: TextStyle, font_id: str | None) -> TextStyle:
    """复刻 orchestrator 注入点的语义：非空才 replace，为空原样返回。"""
    if font_id:
        return dataclasses.replace(style, font_id=font_id)
    return style


def test_inject_nonempty_hits_and_keeps_other_fields():
    style = get_text_style(None)
    out = _apply_font_id(style, "my_font")
    assert out.font_id == "my_font"
    # 其余字段逐一不变（除 font_id 外完全相等）。
    base = dataclasses.replace(style, font_id="my_font")
    assert out == base
    # 原对象未被原地改动（frozen + replace 产新对象）。
    assert style.font_id != "my_font" or style.font_id is None


def test_inject_none_is_zero_drift():
    style = get_text_style(None)
    out = _apply_font_id(style, None)
    assert out is style
    assert out == style


def test_inject_empty_string_is_zero_drift():
    style = get_text_style(None)
    out = _apply_font_id(style, "")
    assert out is style
    assert out == style


def test_inject_overrides_template_font_id():
    # 模板自带 font_id 时，选出新 font_id 应覆盖。
    style = dataclasses.replace(get_text_style(None), font_id="template_font")
    out = _apply_font_id(style, "picked_font")
    assert out.font_id == "picked_font"


def test_inject_none_preserves_template_font_id():
    # 本次没选出字体（None）→ 模板写死的 font_id 被保留。
    style = dataclasses.replace(get_text_style(None), font_id="template_font")
    out = _apply_font_id(style, None)
    assert out.font_id == "template_font"
