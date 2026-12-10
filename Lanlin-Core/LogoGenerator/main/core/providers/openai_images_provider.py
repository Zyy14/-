"""
OpenAI Images API 文生图（``POST /v1/images/generations``）。

兼容 [DMXAPI gpt-image-2 文生图](https://doc.dmxapi.cn/gpt-image-2-text-to-image.html) 等同类网关：
``model``、``prompt``、``n``、``size``、``output_format``、``quality``、``moderation``。

说明：该协议为**纯文生图**；带参考图时请使用 ``IMAGE_PROVIDER=openai_images_edits`` 或 ``responses``。
"""
from __future__ import annotations

import json

import httpx

from config.settings import Settings
from core.providers.base import ImageGenerationProvider
from core.providers.contracts import GenerateContext
from core.providers.http_utils import mask_bearer_token
from core.providers.openai_images_common import (
    parse_images_response_to_bytes,
    sanitize_images_response_for_log,
)
from utils.logger import logger


class OpenAIImagesProvider(ImageGenerationProvider):
    """
    ``POST {base}/images/generations``，Bearer 鉴权，JSON 非流式响应。
    """

    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.openai_images_api_base.rstrip("/")
        self._api_key = settings.openai_images_api_key
        self._quality = settings.IMAGE_OPENAI_IMAGES_QUALITY
        self._moderation = settings.IMAGE_OPENAI_IMAGES_MODERATION
        self._output_format = settings.IMAGE_OPENAI_IMAGES_OUTPUT_FORMAT

    @property
    def name(self) -> str:
        return "openai_images"

    def supports_reference_images(self) -> bool:
        return False

    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        if ctx.reference_images:
            raise RuntimeError(
                f"当前供应商 [{self.name}] 为纯文生图；带参考图请设置 "
                "IMAGE_PROVIDER=openai_images_edits（DMX /images/edits）或 IMAGE_PROVIDER=responses。"
            )

        url = f"{self._base_url}/images/generations"
        payload = {
            "model": ctx.model_name,
            "prompt": ctx.prompt,
            "n": min(max(ctx.n, 1), 10),
            "size": ctx.api_size_key,
            "output_format": self._output_format,
            "quality": self._quality,
            "moderation": self._moderation,
        }
        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }
        logger.info(
            f"─── API 请求详情 [openai_images] ───────────────────────────\n"
            f"POST {url}\n\nHeaders:\n"
            f"  Authorization     : Bearer {mask_bearer_token(self._api_key)}\n"
            f"  Content-Type      : application/json\n\n"
            f"Body:\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n"
            f"────────────────────────────────────────────────────────────"
        )
        logger.info(
            f"[{self.name}] model={ctx.model_name}, size={ctx.api_size_key}, "
            f"n={payload['n']}, prompt={ctx.prompt[:120]}"
        )

        try:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=180.0)) as client:
                resp = client.post(url, headers=headers, json=payload)
        except httpx.TimeoutException:
            raise RuntimeError("API 请求超时，请稍后重试") from None
        except httpx.ConnectError:
            raise RuntimeError(
                f"无法连接到 {self._base_url}，请检查网络或 API 地址"
            ) from None

        if resp.status_code != 200:
            raise RuntimeError(
                f"API 返回错误 (HTTP {resp.status_code}): {resp.text[:800]}"
            )

        data = resp.json()
        logger.info(
            f"─── API 响应详情 [openai_images] ─────────────────────────\n"
            f"{json.dumps(sanitize_images_response_for_log(data), ensure_ascii=False, indent=2)}\n"
            f"────────────────────────────────────────────────────────────"
        )

        out = parse_images_response_to_bytes(data)
        if not out:
            raise RuntimeError(f"响应中无图片数据: {str(data)[:500]}")
        logger.info(f"[{self.name}] 成功: {len(out)} 张")
        return out
