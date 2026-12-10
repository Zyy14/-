"""
OpenAI 官方原生 Images API。

- 无参考图：``POST {base}/images/generations``（JSON）
- 有参考图：``POST {base}/images/edits``（multipart/form-data）

直连 api.openai.com，无需中间代理，支持 gpt-image-1 / gpt-image-2 等官方模型。
两种模式均支持 n 多张。
"""
from __future__ import annotations

import json
from typing import Any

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

_DEFAULT_BASE = "https://api.openai.com/v1"

_MIME_TO_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


class OpenAIOfficialProvider(ImageGenerationProvider):
    """
    直连 OpenAI 官方 Images API，自动按是否有参考图选择端点：
    - 无参考图 -> /images/generations（JSON）
    - 有参考图 -> /images/edits（multipart）
    """

    def __init__(self, settings: Settings) -> None:
        self._base_url = (settings.IMAGE_OPENAI_OFFICIAL_API_BASE or _DEFAULT_BASE).rstrip("/")
        self._api_key = settings.IMAGE_OPENAI_OFFICIAL_API_KEY or settings.IMAGE_API_KEY
        self._quality = settings.IMAGE_OPENAI_IMAGES_QUALITY
        self._output_format = settings.IMAGE_OPENAI_IMAGES_OUTPUT_FORMAT
        self._moderation = settings.IMAGE_OPENAI_IMAGES_MODERATION
        self._background = settings.IMAGE_OPENAI_IMAGES_EDITS_BACKGROUND
        self._output_compression = settings.IMAGE_OPENAI_IMAGES_EDITS_OUTPUT_COMPRESSION

    @property
    def name(self) -> str:
        return "openai_official"

    def supports_reference_images(self) -> bool:
        return True

    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        if ctx.reference_images:
            return self._generate_with_edits(ctx)
        return self._generate_text_to_image(ctx)

    # ── 纯文生图 ──────────────────────────────────────────────────────────────

    def _generate_text_to_image(self, ctx: GenerateContext) -> list[bytes]:
        url = f"{self._base_url}/images/generations"
        n = min(max(ctx.n, 1), 10)
        payload = {
            "model": ctx.model_name,
            "prompt": ctx.prompt,
            "n": n,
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
            f"─── API 请求详情 [openai_official/generations] ──────────────\n"
            f"POST {url}\n\nHeaders:\n"
            f"  Authorization : Bearer {mask_bearer_token(self._api_key)}\n"
            f"  Content-Type  : application/json\n\n"
            f"Body:\n{json.dumps(payload, ensure_ascii=False, indent=2)}\n"
            f"─────────────────────────────────────────────────────────────"
        )
        logger.info(
            f"[{self.name}] generations: model={ctx.model_name}, size={ctx.api_size_key}, "
            f"n={n}, prompt={ctx.prompt[:120]}"
        )
        return self._post_and_parse(url, headers=headers, json_payload=payload)

    # ── 参考图编辑 ────────────────────────────────────────────────────────────

    def _generate_with_edits(self, ctx: GenerateContext) -> list[bytes]:
        url = f"{self._base_url}/images/edits"
        n = min(max(ctx.n, 1), 10)
        data_fields: dict[str, str] = {
            "model": ctx.model_name,
            "prompt": ctx.prompt,
            "size": ctx.api_size_key,
            "n": str(n),
            "output_format": self._output_format,
            "quality": self._quality,
            "background": self._background,
            "output_compression": str(self._output_compression),
        }
        files: list[tuple[str, tuple[str, bytes, str]]] = []
        for i, img in enumerate(ctx.reference_images or []):
            ext = _MIME_TO_EXT.get(img.media_type.lower(), "png")
            files.append((f"image[]", (f"ref_{i}.{ext}", img.image_bytes, img.media_type)))

        headers = {"Authorization": f"Bearer {self._api_key}"}
        log_body: dict[str, Any] = {**data_fields, "_files": [f[1][0] for f in files]}
        logger.info(
            f"─── API 请求详情 [openai_official/edits] ────────────────────\n"
            f"POST {url} (multipart/form-data)\n\nHeaders:\n"
            f"  Authorization : Bearer {mask_bearer_token(self._api_key)}\n\n"
            f"Data fields:\n{json.dumps(log_body, ensure_ascii=False, indent=2)}\n"
            f"─────────────────────────────────────────────────────────────"
        )
        logger.info(
            f"[{self.name}] edits: model={ctx.model_name}, size={ctx.api_size_key}, "
            f"n={n}, ref_images={len(files)}, prompt={ctx.prompt[:120]}"
        )
        return self._post_and_parse(url, headers=headers, data_fields=data_fields, files=files)

    # ── 公共 HTTP 逻辑 ────────────────────────────────────────────────────────

    def _post_and_parse(
        self,
        url: str,
        *,
        headers: dict,
        json_payload: dict | None = None,
        data_fields: dict | None = None,
        files: list | None = None,
    ) -> list[bytes]:
        try:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=180.0)) as client:
                if json_payload is not None:
                    resp = client.post(url, headers=headers, json=json_payload)
                else:
                    resp = client.post(url, headers=headers, data=data_fields, files=files)
        except httpx.TimeoutException:
            raise RuntimeError("OpenAI 官方 API 请求超时，请稍后重试") from None
        except httpx.ConnectError:
            raise RuntimeError(
                f"无法连接到 {self._base_url}，请检查网络或代理设置"
            ) from None

        if resp.status_code != 200:
            raise RuntimeError(
                f"OpenAI 官方 API 返回错误 (HTTP {resp.status_code}): {resp.text[:800]}"
            )

        data = resp.json()
        logger.info(
            f"─── API 响应详情 [openai_official] ──────────────────────────\n"
            f"{json.dumps(sanitize_images_response_for_log(data), ensure_ascii=False, indent=2)}\n"
            f"─────────────────────────────────────────────────────────────"
        )
        out = parse_images_response_to_bytes(data)
        if not out:
            raise RuntimeError(f"响应中无图片数据: {str(data)[:500]}")
        logger.info(f"[{self.name}] 成功: {len(out)} 张")
        return out
