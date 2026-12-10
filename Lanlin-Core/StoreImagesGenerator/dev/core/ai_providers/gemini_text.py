"""Gemini 文本/视觉理解统一入口：喂图（可选）+ prompt + `response_schema` → 结构化
`dict`。走中转站（`RelayPool`），构造方式与 `gemini_image._client_for` 相同。
"""
from __future__ import annotations

import json

from PIL import Image
from google.genai import types

import config
from core.ai_providers.errors import AIGenerationError, ModerationBlocked
from core.ai_providers.relay_pool import (
    RelayCredential,
    RelayPool,
    load_credentials_from_env,
    normalize_gemini_base_url,
)


def _client_for(cred: RelayCredential):
    from google import genai

    return genai.Client(
        api_key=cred.api_key,
        http_options=types.HttpOptions(
            base_url=normalize_gemini_base_url(cred.api_base),
            timeout=int(config.GEMINI_TIMEOUT * 1000),
        ),
    )


def _pool() -> RelayPool:
    return RelayPool(load_credentials_from_env("GEMINI_TEXT"), pool_label="Gemini 文本")


def _is_moderation_blocked(err: str) -> bool:
    e = err.lower()
    return "moderation_blocked" in e or "safety system" in e or "safety_violations" in e


def _thinking_config_for(model: str) -> types.ThinkingConfig:
    """按模型族选择 thinking 参数：2.5 只认 thinking_budget，带 thinking_level 会 400。"""
    name = (model or "").lower()
    if "2.5" in name:
        return types.ThinkingConfig(thinking_budget=1024)
    return types.ThinkingConfig(thinking_level="low")


def _attempt(
    cred: RelayCredential,
    contents: list,
    response_schema: dict,
    model: str,
) -> dict:
    client = _client_for(cred)
    try:
        resp = client.models.generate_content(
            model=model,
            contents=contents,
            config=types.GenerateContentConfig(
                thinking_config=_thinking_config_for(model),
                response_mime_type="application/json",
                response_schema=response_schema,
            ),
        )
    except Exception as e:  # noqa: BLE001 — 统一收窄成字符串判 moderation
        err = f"{type(e).__name__}: {str(e)[:200]}"
        if _is_moderation_blocked(err):
            raise ModerationBlocked(f"AI 分析被内容安全策略拦截：{err}") from e
        raise

    text = getattr(resp, "text", None)
    if not text:
        raise AIGenerationError("AI 分析无有效返回（可能被安全策略拦截）")
    try:
        data = json.loads(text)
    except (ValueError, TypeError) as e:
        raise AIGenerationError(f"AI 分析返回非合法 JSON：{e}") from e
    if not isinstance(data, dict):
        raise AIGenerationError("AI 分析返回结构异常（非 JSON 对象）")
    return data


def analyze(
    images: Image.Image | list[Image.Image] | None,
    prompt: str,
    response_schema: dict,
    *,
    model: str | None = None,
) -> dict:
    """喂图（可选）+ prompt + `response_schema` → 结构化 `dict`。

    `images` 为 `None`/单图/图片列表均可；内部统一转成 `[prompt, *imgs]` 传给
    Gemini（纯文本场景 `images=None` 时 `contents=[prompt]`）。
    """
    imgs: list[Image.Image] = (
        [] if images is None else ([images] if isinstance(images, Image.Image) else list(images))
    )
    rgb_imgs = [im.convert("RGB") for im in imgs]
    contents = [prompt, *rgb_imgs]
    use_model = model or config.GEMINI_TEXT_MODEL
    return _pool().run(lambda cred: _attempt(cred, contents, response_schema, use_model))
