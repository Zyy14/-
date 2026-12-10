"""背景图 → {label, fragment} 的多模态反推。

只负责「喂一张背景图样本、出一段可复用的英文背景描述片段」，不碰池子存储
（存储交给 core.bg_prompt.add_user_bg_prompt）。复用 orchestrator._get_ai_theme
已验证的 gemini-3.5-flash + response_mime_type=application/json + response_schema
模式，但喂的是图片而非纯文字。

关键语义：上传的背景图是「风格样本」不是「成品」——反推产生的 fragment 会进池，
下拉选中后仍由图像生成模型据片段重新生成背景，与 background_source=upload（上传图
直接当背景成品贴底）是两条不同链路。fragment 只负责第 1 段「颜色/渐变基调」——
空间感与装饰由 build_background_prompt 里常驻的固定段落统管，故此处只反推配色，
不描述装饰，并显式排除手机、UI、文字、人物。
"""

from __future__ import annotations

import json
import logging

from PIL import Image
from google.genai import types

import config

logger = logging.getLogger(__name__)

_INFER_MODEL = "gemini-3.5-flash"

# 反推提示词：钉死「样本而非成品」「只描述配色基调」两条铁律。
_INFER_PROMPT = """\
You are given ONE image that is a SAMPLE of an App Store marketing background plate \
(a style reference, NOT a finished screenshot). Analyze ONLY its color scheme: the \
color palette / hue family, gradient direction, and overall lighting mood.

Produce a JSON object with two fields:
1. "label": a short Chinese style name, at most 12 characters (e.g. "暖粉星芒", "冷调极简").
2. "fragment": an English background-description fragment that can be fed to an image \
generation model to recreate this COLOR STYLE. Describe ONLY the color family / hue \
combination, the gradient style, and the overall lighting mood.

STRICT RULES for "fragment":
- Describe COLOR ONLY. Do NOT describe sparkles, stars, bokeh, glowing dots, geometric \
panels, or any decorative / floating elements — those are added separately by fixed \
rules downstream, so mentioning them here causes duplication.
- Do NOT describe or mention any smartphone, phone mockup, device, UI, screenshot, status \
bar, app interface, buttons, text, letters, typography, logos, watermarks, faces, people, \
or hands. Those are composited separately by code — your fragment is the abstract color backdrop only.
- Keep it vivid, premium, social-media aesthetic; avoid dull/muddy/low-contrast wording.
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


def infer_bg_prompt(image_path: str, client=None) -> dict:
    """喂背景图样本，反推出 {"label": str, "fragment": str}。

    成功返回 {"label", "fragment"}（均已去空白、非空）。
    失败（拦截 / 无返回 / JSON 解析失败 / 字段缺失）抛 RuntimeError，
    由 app.py 转 4xx/5xx。
    """
    if client is None:
        client = config.get_client()

    try:
        with Image.open(image_path) as im:
            img = im.convert("RGB")
            resp = client.models.generate_content(
                model=_INFER_MODEL,
                contents=[_INFER_PROMPT, img],
                config=types.GenerateContentConfig(
                    thinking_config=types.ThinkingConfig(thinking_level="low"),
                    response_mime_type="application/json",
                    response_schema=_RESPONSE_SCHEMA,
                ),
            )
    except Exception as e:  # noqa: BLE001
        raise RuntimeError(f"背景图反推调用失败: {type(e).__name__}: {e}") from e

    text = getattr(resp, "text", None)
    if not text:
        raise RuntimeError("背景图反推无有效返回（可能被安全策略拦截）")

    try:
        data = json.loads(text)
    except (ValueError, TypeError) as e:
        raise RuntimeError(f"背景图反推返回非合法 JSON: {e}") from e

    if not isinstance(data, dict):
        raise RuntimeError("背景图反推返回结构异常")

    label = str(data.get("label") or "").strip()
    fragment = str(data.get("fragment") or "").strip()
    if not label or not fragment:
        raise RuntimeError("背景图反推缺少 label 或 fragment")

    logger.info(f"背景图反推成功: label={label} fragment={fragment[:60]}...")
    return {"label": label, "fragment": fragment}
