"""把设计台里当作文案使用的 Prompt 收成字符串。"""
from __future__ import annotations


def as_prompt_text(value) -> str:
    """字符串原样返回。对象只取其中的 prompt 正文，其余情况返回空字符串。

    size、negative_prompt、background 这类伴随字段不拼进文案。
    """
    if isinstance(value, str):
        return value
    if isinstance(value, dict):
        text = value.get("prompt")
        if isinstance(text, str):
            return text
    return ""


def has_full_image_direction(ai_prompt, bg_prompt) -> bool:
    """整图生产放行：整图 Prompt 或背景 Prompt 去掉空白后，有一个即可。"""
    return bool(as_prompt_text(ai_prompt).strip() or as_prompt_text(bg_prompt).strip())
