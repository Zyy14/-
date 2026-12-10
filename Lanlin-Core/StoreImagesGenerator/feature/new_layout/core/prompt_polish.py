"""模特工坊 prompt 润色（Gemini 文本，Vertex）。

两种润色：
- polish_theme：把用户填的中文/口语主题，润色成一段干净、完整、可直接拼到基底后面的
  英文 prompt 片段（只描述「这一组模特图想要的场景/服装/光感/氛围」，不重复基底里
  已有的人像/绿幕约束）。
- polish_base：对整段默认基底模板做语言优化（更清晰、更具体、更利于出图），保持其
  原有意图与关键约束（绿幕、保留五官、商业目录风等）不丢。

文本模型来自 config.PROMPT_POLISH_MODEL，复用 config.get_client()（与图像生成同一套
GCP/Vertex 凭证）。未配置 GCP_PROJECT_ID 时抛 PolishUnavailable，由上游转成 400。
"""
from __future__ import annotations

import logging

logger = logging.getLogger(__name__)


class PolishUnavailable(RuntimeError):
    """润色后端不可用（多为未配置 GCP_PROJECT_ID）。"""


_THEME_SYSTEM = (
    "You are a senior prompt engineer for a fashion e-commerce model-photo generator. "
    "The user gives a short, possibly casual theme (often in Chinese). Rewrite it into ONE "
    "polished English prompt fragment that will be APPENDED after a fixed base prompt. The "
    "base prompt already covers: a young woman, front-facing, bright smile, photorealistic, "
    "chroma-key green background, keep facial features. So do NOT repeat those. Focus ONLY on "
    "the scene, outfit, styling, lighting mood, season, and atmosphere implied by the theme. "
    "Keep it vivid but concise (one to three sentences), commercial and tasteful, no green "
    "clothing. Output ONLY the fragment text — no quotes, no labels, no explanation."
)

_BASE_SYSTEM = (
    "You are a senior prompt engineer. Improve the following base prompt for a fashion model "
    "photo generator so it is clearer, more specific, and more reliable for image generation. "
    "You MUST preserve every hard constraint it already expresses (front-facing young woman, "
    "bright genuine smile, photorealistic, KEEP the subject's facial features and style, the "
    "PLAIN PURE CHROMA-KEY GREEN background requirement with no green on the subject, no ground "
    "shadows). Keep it a single coherent paragraph in English. Output ONLY the improved prompt "
    "text — no quotes, no labels, no explanation."
)

_BASE_EDIT_SYSTEM = (
    "You are a senior prompt engineer editing the base prompt of a fashion model photo "
    "generator. You will be given the CURRENT base prompt and the user's requested change "
    "(often in Chinese). Rewrite the base prompt so it incorporates the user's request, while "
    "keeping it clear, specific, and reliable for image generation. You MUST still preserve "
    "these hard constraints UNLESS the user explicitly asks to change them: front-facing young "
    "woman, bright genuine smile, photorealistic, KEEP the subject's facial features and style, "
    "the PLAIN PURE CHROMA-KEY GREEN background requirement with no green on the subject, no "
    "ground shadows. Keep it a single coherent paragraph in English. Output ONLY the rewritten "
    "prompt text — no quotes, no labels, no explanation."
)

# 上架图右下角模特：把项目级 App 主题扩写成「她在做什么 + 主题相关道具/元素」的场景片段。
# 与 polish_theme 不同：这里产物会填进 SCENE & POSE 的 theme_desc 一行，需要同时描述
# 动作与该 App 主题相关的手持/周边道具，且不得引入手机/屏幕/App 界面（兜底基底已禁）。
_SCENE_FROM_THEME_SYSTEM = (
    "You are a senior prompt engineer for a fashion e-commerce model-photo generator. "
    "You are given an app/product theme (name and intro, often in Chinese). Write ONE concise "
    "English fragment (one to two sentences) describing what a lifestyle model is DOING that "
    "evokes this theme, and the themed PROPS or elements she naturally holds or interacts with "
    "(for example: a fitness app -> holding a dumbbell or a sports water bottle; a recipe app -> "
    "holding fresh ingredients or a cooking utensil), presented facing the viewer. Do NOT mention any smartphone, "
    "phone, tablet, screen, or app interface. Do NOT describe the woman's body, face, smile, "
    "background, or lighting (those are fixed elsewhere). Keep it commercial and tasteful. "
    "Output ONLY the fragment text — no quotes, no labels, no explanation."
)


def _generate_text(system: str, user: str, max_retries: int = 1) -> str:
    """调一次 Gemini 文本生成，返回纯文本。失败抛异常交上游处理。"""
    import config

    if not config.GCP_PROJECT_ID:
        raise PolishUnavailable("未配置 GCP_PROJECT_ID，AI 润色不可用")

    from google.genai import types
    from core.prompt_builder import _loosest_safety_settings

    client = config.get_client()
    model_id = config.PROMPT_POLISH_MODEL
    cfg = types.GenerateContentConfig(
        response_modalities=["TEXT"],
        temperature=0.7,
        system_instruction=system,
        safety_settings=_loosest_safety_settings(),
    )

    last_err: Exception | None = None
    for attempt in range(max_retries + 1):
        try:
            resp = client.models.generate_content(
                model=model_id, contents=[user], config=cfg,
            )
            text = (getattr(resp, "text", None) or "").strip()
            if text:
                return text
            logger.warning(
                f"[prompt_polish] 第 {attempt + 1} 次未返回文本（model={model_id}）"
            )
        except Exception as e:  # noqa: BLE001
            last_err = e
            logger.warning(
                f"[prompt_polish] 调用失败 (attempt {attempt + 1}): {type(e).__name__}: {e}"
            )
    if last_err is not None:
        raise RuntimeError(f"AI 润色失败：{type(last_err).__name__}: {last_err}")
    raise RuntimeError("AI 润色失败：模型未返回文本")


def polish_theme(theme: str) -> str:
    """把用户主题润色成可拼接的英文 prompt 片段。空输入抛 ValueError。"""
    theme = (theme or "").strip()
    if not theme:
        raise ValueError("请先填写主题再润色")
    return _generate_text(_THEME_SYSTEM, theme)


def polish_base(base: str, instruction: str | None = None) -> str:
    """改写整段基底模板。空 base 抛 ValueError。

    - instruction 非空：按用户的中文修改要求重写模板（指令驱动），硬约束默认保留。
    - instruction 为空：仅做语言优化（盲目润色措辞）。
    """
    base = (base or "").strip()
    if not base:
        raise ValueError("基底模板为空，无法润色")
    instruction = (instruction or "").strip()
    if instruction:
        user = (
            f"CURRENT BASE PROMPT:\n{base}\n\n"
            f"USER'S REQUESTED CHANGE:\n{instruction}"
        )
        return _generate_text(_BASE_EDIT_SYSTEM, user)
    return _generate_text(_BASE_SYSTEM, base)


def expand_scene_from_theme(theme: str) -> str:
    """把项目级 App 主题扩写成模特「动作 + 主题相关道具元素」的英文场景片段。

    专供上架图右下角模特的 theme_desc 一行使用：产物描述模特在做什么以及与该 App
    主题相关的手持/周边道具，正面呈现、不含手机/屏幕。空输入抛 ValueError；后端不可用
    或调用失败时由上游捕获并回落到原样主题（见 model_prompt._resolve_theme_desc）。
    """
    theme = (theme or "").strip()
    if not theme:
        raise ValueError("主题为空，无法扩写")
    return _generate_text(_SCENE_FROM_THEME_SYSTEM, theme)

