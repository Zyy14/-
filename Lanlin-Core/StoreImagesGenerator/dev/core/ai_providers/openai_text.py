"""OpenAI 文本/视觉理解统一入口：对外契约与 `gemini_text.analyze` 完全一致
（`analyze(images, prompt, response_schema, *, model=None) -> dict`），内部用 OpenAI
Chat Completions 的 Structured Outputs 承接同一份 Gemini 风格 `response_schema`，
需要一层 schema 转译（`_translate_schema`）与图片→data URL 转译
（`_image_to_data_url`）。
"""
from __future__ import annotations

import base64
import io
import json

import httpx
from PIL import Image

import config
from core.ai_providers.errors import AIGenerationError, ModerationBlocked
from core.ai_providers.relay_pool import RelayCredential, RelayPool, load_credentials_from_env

_CONNECT_TIMEOUT = 180.0


def _request_timeout() -> httpx.Timeout:
    """读超时跟 `config.OPENAI_TIMEOUT`；connect 封顶 180s。"""
    total = float(getattr(config, "OPENAI_TIMEOUT", 600.0) or 600.0)
    return httpx.Timeout(total, connect=min(_CONNECT_TIMEOUT, total))


def _translate_schema(schema: dict) -> dict:
    """把 Gemini 风格（`type` 大写如 `OBJECT`/`STRING`/`ARRAY`）递归转成 OpenAI JSON
    Schema 风格（小写），`properties`/`required`/`items` 字段名不变、递归处理嵌套。

    未知 `type` 值原样小写透传（容错，不因新类型中断）。

    OpenAI Structured Outputs 的 `strict: true` 模式要求**每一层** object 都显式带
    `additionalProperties: false`（否则 400 `invalid_request_schema`），Gemini 的
    `response_schema` 里通常没有这个字段，这里递归补全（已显式设置的不覆盖）。
    """
    if not isinstance(schema, dict):
        return schema
    out: dict = {}
    for key, value in schema.items():
        if key == "type" and isinstance(value, str):
            out[key] = value.lower()
        elif key == "properties" and isinstance(value, dict):
            out[key] = {k: _translate_schema(v) for k, v in value.items()}
        elif key == "items" and isinstance(value, dict):
            out[key] = _translate_schema(value)
        else:
            out[key] = value
    if out.get("type") == "object" and "additionalProperties" not in out:
        out["additionalProperties"] = False
    return out


def _is_open_object_schema(schema: dict) -> bool:
    """无 properties 的裸 object。OpenAI strict json_schema 要求显式枚举字段，否则 400。"""
    if not isinstance(schema, dict):
        return False
    if str(schema.get("type") or "").lower() != "object":
        return False
    props = schema.get("properties")
    return not props


def _response_format_for(schema: dict) -> dict:
    if _is_open_object_schema(schema):
        return {"type": "json_object"}
    return {
        "type": "json_schema",
        "json_schema": {
            "name": "result",
            "schema": _translate_schema(schema),
            "strict": True,
        },
    }


def _image_to_data_url(im: Image.Image) -> str:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="JPEG", quality=90)
    return f"data:image/jpeg;base64,{base64.b64encode(buf.getvalue()).decode('ascii')}"


def _is_moderation_blocked(err: str) -> bool:
    e = err.lower()
    return "moderation_blocked" in e or "safety system" in e or "safety_violations" in e


def _pool() -> RelayPool:
    return RelayPool(load_credentials_from_env("OPENAI_TEXT"), pool_label="OpenAI 文本")


def _request_once(
    cred: RelayCredential,
    prompt: str,
    images: list[Image.Image],
    response_schema: dict,
    model: str,
) -> dict:
    content: list[dict] = [{"type": "text", "text": prompt}]
    for im in images:
        content.append({"type": "image_url", "image_url": {"url": _image_to_data_url(im)}})
    messages = [{"role": "user", "content": content}]
    body = {
        "model": model,
        "messages": messages,
        "response_format": _response_format_for(response_schema),
    }
    base = (cred.api_base or "").rstrip("/")
    headers = {"Authorization": f"Bearer {cred.api_key}"}
    with httpx.Client(timeout=_request_timeout()) as client:
        resp = client.post(f"{base}/chat/completions", headers=headers, json=body)
    if resp.status_code != 200:
        err = f"HTTP {resp.status_code}: {resp.text[:300]}"
        if _is_moderation_blocked(err):
            raise ModerationBlocked(f"AI 分析被内容安全策略拦截：{err}")
        raise RuntimeError(err)
    try:
        text = resp.json()["choices"][0]["message"]["content"]
        data = json.loads(text)
    except (KeyError, IndexError, ValueError, TypeError) as e:
        raise AIGenerationError(f"AI 分析返回结构异常：{e}") from e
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
    """`analyze` 契约与 `gemini_text.analyze` 一致，供跨供应商退化互换使用。"""
    use_model = model or config.OPENAI_TEXT_MODEL
    if not use_model:
        raise AIGenerationError("未配置 OPENAI_TEXT_MODEL")
    imgs: list[Image.Image] = (
        [] if images is None else ([images] if isinstance(images, Image.Image) else list(images))
    )
    return _pool().run(lambda cred: _request_once(cred, prompt, imgs, response_schema, use_model))
