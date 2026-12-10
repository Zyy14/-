"""艺术字参考图 → {label_cn, prompt_fragment} 的多模态反推。

只负责「喂一张标题风格样本、出一段可复用的英文风格描述」，不碰风格库存储
（存储交给 core.title_gen.add_style）。失败抛 RuntimeError，由路由转 4xx/5xx。
"""
from __future__ import annotations

import logging

from PIL import Image

from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import analyze_with_fallback

logger = logging.getLogger(__name__)

_INFER_PROMPT = """\
You are given ONE image that is a SAMPLE of stylized marketing lettering \
(an App Store screenshot headline lockup). Treat it as a STYLE REFERENCE, \
not finished product copy.

Produce a JSON object with two fields:
1. "label": a short Chinese style name, at most 12 characters \
(e.g. "粉泡字", "黑白波普").
2. "fragment": an English prompt fragment that tells an image model how to \
redraw NEW headline+subtitle text in this SAME lettering style.

STRICT RULES for "fragment":
- Describe letter shapes, fill, outline, banner/bubble/ribbon, glow, and \
decorative accents (stars, sparkles) visible in the sample.
- Do NOT copy or mention the actual words written in the sample.
- Do NOT describe phones, UI, screenshots, faces, or people.
- Start with "follow the reference image style exactly:" then the description.
- One or two sentences, concise.

Return raw JSON only, no markdown fences."""

_RESPONSE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        label=dict(type="STRING"),
        fragment=dict(type="STRING"),
    ),
    required=["label", "fragment"],
)


def infer_title_style(image_path: str) -> dict:
    """喂参考图，反推出 {"label_cn": str, "prompt_fragment": str}。"""
    try:
        with Image.open(image_path) as im:
            img = im.convert("RGB")
            data = analyze_with_fallback(
                img, _INFER_PROMPT, _RESPONSE_SCHEMA, prefer="gemini",
            )
    except AIClientError as e:
        raise RuntimeError(f"标题风格反推调用失败: {type(e).__name__}: {e}") from e

    label = str(data.get("label") or "").strip()
    fragment = str(data.get("fragment") or "").strip()
    if not label or not fragment:
        raise RuntimeError("标题风格反推缺少 label 或 fragment")

    logger.info(f"标题风格反推成功: label={label} fragment={fragment[:60]}...")
    return {"label_cn": label, "prompt_fragment": fragment}
