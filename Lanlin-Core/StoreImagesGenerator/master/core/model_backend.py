"""模特生成后端：右下角真人模特「由谁生成」的命名维度，独立于 model_spec（摆位/大小）。

与 core/model_spec.py / core/text_style.py / core/layouts 同构：frozen dataclass +
预设字典 + get_/list_ 查找。加后端 = 字典加一行数据，前端下拉自动带出。

约定：
- kind: 分发用的稳定标识。"chatgpt_image" = core.ai_providers.openai_image（gpt-image-2，
  透明背景人像，当前默认）；"gemini" = core.ai_providers.gemini_image（走中转站，非官方
  Vertex 直连）。
- 199 清理：两个 kind 现在只决定「这张模特图默认走哪个供应商」，对应
  `core.ai_providers.fallback.generate_image_with_fallback(prefer=...)` 的 `prefer`
  参数（"chatgpt_image" → prefer="openai"，"gemini" → prefer="gemini"）；不再决定
  OpenAI 侧的 1K/HD 池——那由 `openai_image.generate()` 内部按目标像素自动路由，
  与本模块的 kind 选择正交。
- 本模块只依赖标准库，不 import 任何生图客户端，保持纯数据抽象。
- 后端是「用哪个引擎生成模特图」的全局选择，非每页视觉显隐开关——显隐仍由
  override 的 corner_model(auto/on/off) 控制，不在此处。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelBackend:
    """右下角模特图的生成后端。"""

    id: str
    label: str
    kind: str  # gemini / chatgpt_image —— generate_image_with_fallback(prefer=...) 的首选供应商


# ---- 命名预设：加后端只改这一个 dict（key=id）。顺序即前端下拉顺序，第一项默认。----
_MODEL_BACKENDS: dict[str, ModelBackend] = {
    "chatgpt_image": ModelBackend(
        id="chatgpt_image",
        label="ChatGPT Image（透明背景，默认）",
        kind="chatgpt_image",
    ),
    "gemini": ModelBackend(
        id="gemini",
        label="Gemini 原生",
        kind="gemini",
    ),
}

DEFAULT_MODEL_BACKEND_ID = "chatgpt_image"
# 向后兼容别名：等于默认后端。
DEFAULT_MODEL_BACKEND = _MODEL_BACKENDS[DEFAULT_MODEL_BACKEND_ID]


def get_model_backend(backend_id: str | None) -> ModelBackend:
    """按 id 取后端；None / 空 / 未知一律回退默认（仿 model_spec.get_model_spec）。"""
    bid = (backend_id or "").strip() or DEFAULT_MODEL_BACKEND_ID
    return _MODEL_BACKENDS.get(bid, _MODEL_BACKENDS[DEFAULT_MODEL_BACKEND_ID])


def list_model_backends() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，顺序即注册顺序，第一项为默认。"""
    return [{"id": b.id, "label": b.label} for b in _MODEL_BACKENDS.values()]
