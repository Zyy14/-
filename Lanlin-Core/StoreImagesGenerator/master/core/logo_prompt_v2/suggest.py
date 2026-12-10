"""LLM 驱动的维度推荐服务。

给定主题名称和已有维度，使用 LLM 推荐新的维度和选项，
输出格式与 dimension_templates.py 一致，可直接添加到工作区。

196 迁移：三个类（DimensionSuggester/FragmentRefiner）不再自己持有
config.get_client()，统一改走 core.ai_providers.fallback.analyze_with_fallback
（先 Gemini 中转站，全站失败退化到 OpenAI 文本模型）。
"""

from __future__ import annotations

import logging
from io import BytesIO

from PIL import Image

from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import analyze_with_fallback

logger = logging.getLogger(__name__)

_RESPONSE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        dimensions=dict(
            type="ARRAY",
            items=dict(
                type="OBJECT",
                properties=dict(
                    id=dict(type="STRING"),
                    name_zh=dict(type="STRING"),
                    description_zh=dict(type="STRING"),
                    options=dict(
                        type="ARRAY",
                        items=dict(
                            type="OBJECT",
                            properties=dict(
                                id=dict(type="STRING"),
                                name_zh=dict(type="STRING"),
                                prompt_fragment=dict(type="STRING"),
                            ),
                            required=["id", "name_zh", "prompt_fragment"],
                        ),
                    ),
                ),
                required=["id", "name_zh", "description_zh", "options"],
            ),
        ),
    ),
    required=["dimensions"],
)


def _build_prompt(theme: str, existing_ids: list[str], count: int,
                  has_image: bool = False) -> str:
    existing_part = ""
    if existing_ids:
        existing_part = (
            f"\n\nThe theme already has these dimensions (DO NOT repeat them): "
            f"[{', '.join(existing_ids)}]"
        )

    image_part = ""
    if has_image:
        image_part = (
            "\n\nIMPORTANT: A reference image is provided. Analyze its visual characteristics "
            "carefully — colors, shapes, typography, decorative elements, lighting, mood, "
            "composition — and base your dimension suggestions on what you observe. "
            "Each dimension should capture a variable aspect that could be changed to create "
            "diverse variations of this style."
        )

    return f"""You are an expert logo designer and prompt engineer.

Given the theme "{theme}" for app logo design, suggest {count} NEW visual design dimensions.{image_part}

Each dimension represents one independent visual axis (e.g., color palette, typography style, 
background treatment, decorative elements, lighting mood, etc.).

For each dimension, provide:
- id: lowercase_snake_case identifier (e.g., "shadow_style", "gradient_type")
- name_zh: Chinese name (e.g., "阴影风格", "渐变类型")  
- description_zh: Chinese description of what this dimension controls
- options: 3-5 concrete options, each with:
  - id: lowercase_snake_case (e.g., "soft_drop", "hard_cast")
  - name_zh: Chinese label (e.g., "柔和投影", "硬朗投射")
  - prompt_fragment: English description for image generation prompt (1-2 sentences, vivid and specific)

Rules:
- Each dimension must be INDEPENDENT from others (orthogonal axes of variation)
- Options within a dimension should be meaningfully different from each other
- prompt_fragment must be specific enough to guide an AI image generator
- All IDs must be lowercase_snake_case
- Think about what makes logos in this theme category visually distinct{existing_part}"""


class DimensionSuggester:
    """使用 LLM 为主题推荐新的设计维度。

    196 迁移：`client` 形参保留但已弃用（`analyze_with_fallback` 不接受外部
    client，注入点已失效；`web/logo_prompt_v2.py` 仍可能传入，值被忽略）。
    """

    def __init__(self, client=None) -> None:
        self._client = client

    def suggest(self, theme: str, existing_ids: list[str] | None = None,
                count: int = 3, image_bytes: bytes | None = None,
                max_retries: int = 2) -> list[dict]:
        """推荐 count 个新维度。若提供 image_bytes 则基于图片视觉特征推荐。

        196 迁移：底层改走 `analyze_with_fallback`；`max_retries` 形参保留但已
        弃用（重试下沉到 provider/RelayPool 层）。
        """
        has_image = image_bytes is not None
        prompt = _build_prompt(theme, existing_ids or [], count, has_image=has_image)

        image = None
        if image_bytes:
            with Image.open(BytesIO(image_bytes)) as im:
                image = im.convert("RGB")

        try:
            data = analyze_with_fallback(image, prompt, _RESPONSE_SCHEMA, prefer="gemini")
        except AIClientError as exc:
            raise RuntimeError(f"维度推荐调用失败: {type(exc).__name__}: {exc}") from exc

        dims = data.get("dimensions", [])
        if not isinstance(dims, list):
            raise RuntimeError("维度推荐返回结构异常")

        # 过滤掉和已有维度重复的
        existing_set = set(existing_ids or [])
        result = [d for d in dims if d.get("id") not in existing_set]

        logger.info(f"维度推荐成功: 主题={theme}, 推荐 {len(result)} 个维度")
        return result


# ── Prompt 片段优化 + 翻译 ──

_REFINE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        prompt_fragment=dict(type="STRING"),
        name_zh=dict(type="STRING"),
    ),
    required=["prompt_fragment", "name_zh"],
)

_TRANSLATE_SCHEMA = dict(
    type="OBJECT",
    properties=dict(
        translation=dict(type="STRING"),
    ),
    required=["translation"],
)


class FragmentRefiner:
    """把设计师的简单描述优化为高质量英文 prompt 片段。

    196 迁移：`client` 形参保留但已弃用（同 `DimensionSuggester`）。
    """

    def __init__(self, client=None) -> None:
        self._client = client

    def refine(self, raw_input: str, dimension_name: str = "",
               theme: str = "", max_retries: int = 2) -> dict:
        """将简单描述优化为结构化的 prompt_fragment + name_zh。

        raw_input 可以是中文、英文或混合。返回:
        {"prompt_fragment": "优化后的英文片段", "name_zh": "中文标签"}
        """
        prompt = f"""You are an expert prompt engineer for AI logo image generation.

A designer wants to add a new option to the dimension "{dimension_name}" 
(theme: "{theme}") and described it simply as:

"{raw_input}"

Your job:
1. Rewrite this into a polished English prompt_fragment (1-2 vivid sentences) 
   suitable for guiding an AI image generator to produce that specific visual effect.
   - Be specific about colors, shapes, textures, and visual qualities
   - Use professional design/art terminology
   - Keep it concise but descriptive
2. Provide a short Chinese label (name_zh, 2-6 characters) summarizing this option.

Return the result as JSON."""

        return self._call(prompt, _REFINE_SCHEMA)

    def translate(self, prompt_fragment: str, max_retries: int = 2) -> str:
        """将英文 prompt_fragment 翻译为简洁的中文描述。"""
        prompt = (
            f'Translate this AI image generation prompt fragment to concise Chinese '
            f'(设计术语, 1-2 句话):\n\n"{prompt_fragment}"'
        )
        result = self._call(prompt, _TRANSLATE_SCHEMA)
        return result.get("translation", prompt_fragment)

    def _call(self, prompt: str, schema: dict) -> dict:
        """196 迁移：底层改走 `analyze_with_fallback`；不再自己维护重试循环
        （下沉到 provider/RelayPool 层）。"""
        try:
            return analyze_with_fallback(None, prompt, schema, prefer="gemini")
        except AIClientError as exc:
            raise RuntimeError(f"调用失败: {type(exc).__name__}: {exc}") from exc
