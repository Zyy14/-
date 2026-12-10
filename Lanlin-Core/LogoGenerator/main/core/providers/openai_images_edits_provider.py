"""
OpenAI Images API 图片编辑（``POST /v1/images/edits``，multipart）。

对齐 [DMXAPI gpt-image-2 图片编辑](https://doc.dmxapi.cn/gpt-image-2-image-edit.html)：
表单字段 ``model``、``prompt``、``size``、``n``、``output_format``、``quality``、
``background``、``output_compression``；文件字段 ``image`` 可重复多张。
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

_MIME_TO_EXT = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/jpg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


class OpenAIImagesEditsProvider(ImageGenerationProvider):
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.openai_images_edits_api_base.rstrip("/")
        self._api_key = settings.openai_images_edits_api_key
        self._quality = settings.IMAGE_OPENAI_IMAGES_QUALITY
        self._output_format = settings.IMAGE_OPENAI_IMAGES_OUTPUT_FORMAT
        self._background = settings.IMAGE_OPENAI_IMAGES_EDITS_BACKGROUND
        self._output_compression = settings.IMAGE_OPENAI_IMAGES_EDITS_OUTPUT_COMPRESSION

    @property
    def name(self) -> str:
        return "openai_images_edits"

    def supports_reference_images(self) -> bool:
        return True

    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        if not ctx.reference_images:
            raise RuntimeError(
                f"供应商 [{self.name}] 为图片编辑接口，必须上传至少一张参考图；"
                "纯文生图请使用 IMAGE_PROVIDER=openai_images。"
            )

        url = f"{self._base_url}/images/edits"
        data_fields: dict[str, str] = {
            "model": ctx.model_name,
            "prompt": ctx.prompt,
            "size": ctx.api_size_key,
            "n": str(min(max(ctx.n, 1), 10)),
            "output_format": self._output_format,
            "quality": self._quality,
            "background": self._background,
            "output_compression": str(self._output_compression),
        }
        files: list[tuple[str, tuple[str, bytes, str]]] = []
        for i, img in enumerate(ctx.reference_images):
            ext = _MIME_TO_EXT.get(img.media_type.lower(), "png")
            name = f"ref_{i}.{ext}"
            files.append(("image", (name, img.image_bytes, img.media_type)))

        headers = {"Authorization": f"Bearer {self._api_key}"}
        log_body: dict[str, Any] = {**data_fields, "_files": [f[1][0] for f in files]}
        logger.info(
            f"─── API 请求详情 [openai_images_edits] ─────────────────────\n"
            f"POST {url} (multipart/form-data)\n\nHeaders:\n"
            f"  Authorization     : Bearer {mask_bearer_token(self._api_key)}\n\n"
            f"Data fields:\n{json.dumps(log_body, ensure_ascii=False, indent=2)}\n"
            f"────────────────────────────────────────────────────────────"
        )
        logger.info(
            f"[{self.name}] model={ctx.model_name}, size={ctx.api_size_key}, "
            f"n={data_fields['n']}, images={len(files)}, prompt={ctx.prompt[:120]}"
        )

        try:
            with httpx.Client(timeout=httpx.Timeout(300.0, connect=180.0)) as client:
                resp = client.post(url, headers=headers, data=data_fields, files=files)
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
            f"─── API 响应详情 [openai_images_edits] ─────────────────────\n"
            f"{json.dumps(sanitize_images_response_for_log(data), ensure_ascii=False, indent=2)}\n"
            f"────────────────────────────────────────────────────────────"
        )
        out = parse_images_response_to_bytes(data)
        if not out:
            raise RuntimeError(f"响应中无图片数据: {str(data)[:500]}")
        logger.info(f"[{self.name}] 成功: {len(out)} 张")
        return out
