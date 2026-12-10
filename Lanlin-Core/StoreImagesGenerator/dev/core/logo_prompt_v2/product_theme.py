"""产品文档 → 主题摘要 → 生硬约束句 / LLM 改写 Prompt。

对齐 chatgpt-image 的「读飞书文档 → 提炼 theme/prop/mood → direct 硬接 /
llm 织入」；生产页仍用已发布 Prompt Package，不搬旧词库。
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import analyze_with_fallback
from core.feishu_import.client import (
    FeishuError,
    parse_docx_url,
    parse_wiki_url,
    read_docx as fetch_docx_blocks,
    resolve_wiki_node,
)
from core.feishu_import.doc_parser import _block_text
from core.logo_prompt_v2.compiler import uses_name_lock


class ProductDocError(RuntimeError):
    """产品文档读不到或提炼失败；调用方应跳过该 App，不产出通用图。"""


_DISTILL_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        theme=dict(type="STRING"),
        suggested_prop=dict(type="STRING"),
        mood=dict(type="STRING"),
    ),
    required=["theme", "suggested_prop", "mood"],
)

_REWRITE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(prompt=dict(type="STRING")),
    required=["prompt"],
)

AnalyzeFn = Callable[..., dict]


def product_clause(theme: str, product_theme: str) -> str:
    """生硬路径：把提炼摘要拼成强约束句。空摘要返回空串，调用方可跳过拼接。"""
    summary = (product_theme or "").strip()
    if not summary:
        return ""
    if theme == "beauty":
        return (
            " Tailor the scene to this product theme so the logo matches the app's subject: "
            f"{summary}. "
            "Weave the suggested prop into her hands or surroundings and steer the mood and "
            "background color toward the theme, while keeping her the alluring focal point. "
            "This product theme is a strong constraint on props, atmosphere and background color."
        )
    if theme == "cartoon":
        return (
            " Tailor the scene to this product theme so the icon matches the app's subject: "
            f"{summary}. "
            "Either let the mascot hold the suggested prop, or weave the motif into the scene "
            "as a surrounding element, and steer the mood and background color toward the "
            "theme, while keeping the mascot a warm, friendly social/chat focal point. "
            "This product theme is a strong constraint on props, atmosphere and background color."
        )
    return (
        f" Product theme: {summary}. "
        "Steer color, mood, and lettering atmosphere toward this theme so the logo feels "
        "native to the product, without adding unrelated handheld props."
    )


def _format_summary(parts: dict) -> str | None:
    theme = str(parts.get("theme") or "").strip()
    prop = str(parts.get("suggested_prop") or "").strip()
    mood = str(parts.get("mood") or "").strip()
    if not theme and not prop and not mood:
        return None
    return f"theme: {theme}; suggested prop: {prop}; mood: {mood}"


def _distill_instruction(theme: str) -> str:
    if theme == "cartoon":
        subject = (
            "You are helping design an app-store logo that features a friendly cartoon "
            "mascot (no real human). "
        )
        prop = (
            "suggested_prop: a concrete prop the mascot could hold or a motif woven into "
            "the scene, tied to the theme; "
        )
    elif theme == "beauty":
        subject = "You are helping design an app-store logo that features an attractive woman. "
        prop = (
            "suggested_prop: a concrete prop she could hold or that surrounds her, tied to the theme; "
        )
    else:
        subject = (
            f'You are helping design an app-store logo in the "{theme}" visual theme. '
        )
        prop = (
            "suggested_prop: a visual motif, color cue, or lettering atmosphere tied to the theme "
            "(not a handheld prop unless the theme is figurative); "
        )
    return (
        f"{subject}"
        "Read the following product document and distill it into structured English fields. "
        "The fields MUST be:\n"
        "  theme: core product theme keywords;\n"
        f"  {prop}\n"
        "  mood: atmosphere and background color tendency.\n"
        "Output only those fields.\n\n"
        "Product document:\n"
    )


def distill_product_theme(content: str, theme: str, *, analyzer: AnalyzeFn | None = None) -> str | None:
    """正文 → 一行 theme/prop/mood。空正文或模型空输出返回 None。"""
    body = (content or "").strip()
    if not body:
        return None
    analyze = analyzer or _default_analyze
    try:
        parts = analyze(None, _distill_instruction(theme) + body, _DISTILL_SCHEMA, prefer="gemini")
    except (AIClientError, RuntimeError, TypeError, ValueError):
        return None
    if not isinstance(parts, dict):
        return None
    return _format_summary(parts)


def looks_like_feishu_doc(url: str) -> bool:
    """只认飞书云文档 / 知识库链接，避免把任意 URL 当 document_id。"""
    text = (url or "").strip().lower()
    if "feishu.cn" not in text and "larksuite.com" not in text:
        return False
    return any(marker in text for marker in ("/wiki/", "/docx/", "/docs/"))


def _blocks_to_text(blocks: list) -> str:
    parts = []
    for block in blocks or []:
        text = _block_text(block).strip()
        if text:
            parts.append(text)
    return "\n".join(parts)


def read_product_doc_text(
    url: str,
    *,
    parse_wiki: Callable[[str], str] | None = None,
    resolve_wiki: Callable[[str], tuple[str, str]] | None = None,
    read_docx: Callable[[str], list] | None = None,
) -> str:
    """读飞书 wiki/docx 正文。URL 非法、读不到或正文为空都抛 ProductDocError。"""
    target = (url or "").strip()
    if not looks_like_feishu_doc(target):
        raise ProductDocError("产品文档必须是飞书云文档或知识库链接")
    wiki_fn = parse_wiki or parse_wiki_url
    resolve_fn = resolve_wiki or resolve_wiki_node
    docx_fn = read_docx or fetch_docx_blocks
    try:
        node_token = wiki_fn(target) if "/wiki/" in target.lower() else ""
        if node_token:
            obj_type, obj_token = resolve_fn(node_token)
            if obj_type and obj_type != "docx":
                raise ProductDocError(f"知识库节点不是云文档（{obj_type}）")
            docx_url = f"https://feishu.cn/docx/{obj_token}"
        else:
            document_id = parse_docx_url(target)
            if not document_id:
                raise ProductDocError("无法从链接解析飞书文档")
            docx_url = (
                target
                if "/docx/" in target.lower() or "/docs/" in target.lower()
                else f"https://feishu.cn/docx/{document_id}"
            )
        blocks = docx_fn(docx_url)
    except ProductDocError:
        raise
    except FeishuError as exc:
        raise ProductDocError(str(exc)) from exc
    text = _blocks_to_text(blocks)
    if not text.strip():
        raise ProductDocError("产品文档正文为空")
    return text


def rewrite_image_prompt(
    *,
    compiled_prompt: str,
    theme: str,
    app_name: str,
    product_theme: str = "",
    analyzer: AnalyzeFn | None = None,
) -> str:
    """LLM 路径：以编译结果为骨架，把产品主题织进最终生图 Prompt。"""
    analyze = analyzer or _default_analyze
    product_section = ""
    if (product_theme or "").strip():
        product_section = (
            "\n## Product theme (adapt the scene to match this app's real subject)\n"
            f"{product_theme.strip()}\n"
            "Treat this product theme as a strong creative constraint, but blend it in naturally.\n"
        )
    name_lock = ""
    if uses_name_lock(theme) and (app_name or "").strip():
        name = " ".join(app_name.replace('"', "'").split())
        name_lock = (
            f'The only lettering in the image must remain the app name "{name}". '
            "Keep its letter-by-letter spelling from the skeleton. "
            "Do not replace it with a style title, a numbered label, or any other word.\n"
        )
    instruction = (
        "You write the final English image-generation prompt for an app-store logo.\n"
        f"Theme: {theme}\n"
        f"App name: {app_name or '(none)'}\n"
        "The compiled skeleton below already contains the published visual direction. "
        "Rewrite it into one cohesive prompt. Keep the visual constraints. "
        "Do not add extra brand names.\n"
        f"{name_lock}"
        f"{product_section}\n"
        "## Compiled skeleton\n"
        f"{compiled_prompt}\n"
        "Output only the final prompt."
    )
    try:
        result = analyze(None, instruction, _REWRITE_SCHEMA, prefer="gemini")
    except (AIClientError, RuntimeError, TypeError, ValueError) as exc:
        raise RuntimeError(f"LLM 改写 Prompt 失败: {exc}") from exc
    prompt = str((result or {}).get("prompt") or "").strip()
    if not prompt:
        raise RuntimeError("LLM 改写 Prompt 返回为空")
    return prompt


def _default_analyze(images: Any, prompt: str, schema: dict, **kwargs) -> dict:
    return analyze_with_fallback(images, prompt, schema, prefer=kwargs.get("prefer") or "gemini")
