"""Prompt 文案归一：字符串原样保留，对象只取 prompt 正文。"""
from __future__ import annotations

import pytest

from core.designer.prompt_text import as_prompt_text


def test_as_prompt_text_keeps_string_unchanged():
    """字符串原样返回，不去掉首尾空白。"""
    assert as_prompt_text("Create a premium portrait") == "Create a premium portrait"
    assert as_prompt_text("  正文  ") == "  正文  "
    assert as_prompt_text("") == ""


def test_as_prompt_text_uses_only_prompt_field_from_object():
    """对象只取 prompt 字符串。size、negative_prompt、background 不拼进去。"""
    assert as_prompt_text({
        "prompt": "正文",
        "size": "1290x2796",
        "negative_prompt": "no logo",
        "background": "pink blocks",
    }) == "正文"


@pytest.mark.parametrize("value", [
    None,
    1290,
    ["正文"],
    {"size": "1290x2796"},
    {"prompt": None},
    {"prompt": {"prompt": "正文", "size": "1290x2796"}},
    {"prompt": ""},
])
def test_as_prompt_text_returns_empty_when_there_is_no_text(value):
    """没有可用正文时返回空字符串。内层 prompt 本身是空字符串时保留空字符串。"""
    assert as_prompt_text(value) == ""
