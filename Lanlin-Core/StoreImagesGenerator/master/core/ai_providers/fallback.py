"""跨供应商退化编排：业务代码只调本模块暴露的函数，不自己 try/except 串两个 provider。

- 生图：`generate_image_with_fallback`（182）。
- 文本/视觉理解：`analyze_with_fallback`（185）。

两者都遵循同一条规则：`prefer` 指定的首选供应商全站失败（`AIGenerationError`）才转向
另一供应商；`ModerationBlocked` 是确定性失败，任何时候都不触发退化，直接向上抛。
"""
from __future__ import annotations

from typing import Callable

from core.ai_providers import gemini_image, gemini_text, openai_image, openai_text
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


def generate_image_with_fallback(
    prompt: str,
    target_wh: tuple[int, int],
    *,
    ref_images=None,
    ref_bg=None,
    n: int = 1,
    temperature: float | None = None,
    prefer: str = "gemini",
    model: str | None = None,
    on_wire_request: Callable[..., None] | None = None,
    fit: str = "stretch",
) -> list[bytes]:
    """按 `prefer` 选首选生图供应商；首选全站失败（非 moderation）时转向另一供应商。

    `prefer == "gemini"`：先试 `gemini_image`，`AIGenerationError` 时退到
    `openai_image`（忽略 `temperature`，openai 无此参数）。
    `prefer == "openai"`：只走 `openai_image`，不退化（openai 生图目前没有更上游的
    供应商可退）。

    `on_wire_request`（191 追加，可选）：只透传给 `openai_image.generate_many`——
    gemini 分支走 google-genai SDK 客户端，没有本模块能观测的「wire 级」HTTP 请求可报告；
    `demo/collage_poster` 的调试追踪（`record_provider_wire_request`）借此钩子接线。
    缺省 `None` 不改变任何行为。
    """
    if prefer == "gemini":
        try:
            return gemini_image.generate_many(
                prompt, target_wh, ref_images=ref_images, ref_bg=ref_bg, n=n,
                temperature=temperature, model=model, fit=fit,
            )
        except ModerationBlocked:
            raise
        except AIGenerationError:
            return openai_image.generate_many(
                prompt, target_wh, ref_images=ref_images, ref_bg=ref_bg, n=n,
                on_wire_request=on_wire_request, fit=fit,
            )
    if prefer == "openai":
        return openai_image.generate_many(
            prompt, target_wh, ref_images=ref_images, ref_bg=ref_bg, n=n,
            on_wire_request=on_wire_request, fit=fit,
        )
    raise ValueError(f"未知 prefer: {prefer}")


def analyze_with_fallback(
    images,
    prompt: str,
    response_schema: dict,
    *,
    model: str | None = None,
    prefer: str = "gemini",
) -> dict:
    """按 `prefer` 选首选文本/视觉理解供应商；首选全站失败（非 moderation）时转向
    另一供应商。

    `prefer == "gemini"`：先试 `gemini_text.analyze`，`AIGenerationError` 时退到
    `openai_text.analyze`——**不透传 `model`**（两供应商模型名不通用，透传会导致
    openai 侧收到无效模型名，故显式传 `model=None` 走 openai 缺省
    `config.OPENAI_TEXT_MODEL`）。
    `prefer == "openai"`：只走 `openai_text.analyze`，不退化。
    """
    if prefer == "gemini":
        try:
            return gemini_text.analyze(images, prompt, response_schema, model=model)
        except ModerationBlocked:
            raise
        except AIGenerationError:
            return openai_text.analyze(images, prompt, response_schema, model=None)
    if prefer == "openai":
        return openai_text.analyze(images, prompt, response_schema, model=model)
    raise ValueError(f"未知 prefer: {prefer}")
