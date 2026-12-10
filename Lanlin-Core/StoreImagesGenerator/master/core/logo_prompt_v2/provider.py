from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Sequence

from PIL import Image

from core.ai_providers import openai_image
from core.ai_providers.errors import AIClientError


@dataclass(frozen=True)
class GeneratedImage:
    data: bytes
    provider: str = "chatgpt_image"
    model: str = "configured"


def _parse_size(size: str) -> tuple[int, int]:
    """把 "WxH" 字符串解析成像素元组。

    190 迁移：统一入口（core.ai_providers.openai_image）按目标像素自动路由 1K/HD 池，
    不再要求调用方只能传官方三档字符串——因此这里放开了旧版
    `size not in {"1024x1024", "1024x1536", "1536x1024"}` 的硬性白名单校验，只要
    是合法的 "WxH" 格式即可；仍然是错误格式（如非数字）时才拒绝，报错文案沿用
    "unsupported size" 保持对外契约不变。
    """
    try:
        w_str, h_str = size.lower().split("x")
        return int(w_str), int(h_str)
    except (AttributeError, ValueError) as exc:
        raise ValueError("unsupported size") from exc


class OpenAILogoProvider:
    def generate(self, prompt: str, reference_paths: Sequence[Path], size: str, count: int) -> list[GeneratedImage]:
        """按 count 张循环出图，返回 GeneratedImage 列表。

        190 迁移：底层生成改走 core.ai_providers.openai_image.generate（180 的
        1K/HD 池路由，凭据轮换/重试都在 provider 层完成），取代原
        core.openai_image_client._request_with_retry 直连。对外方法签名与
        GeneratedImage.provider/model 字段值均不变（"chatgpt_image"/"configured"）。
        """
        if not 1 <= count <= 8:
            raise ValueError("count must be between 1 and 8")
        target_wh = _parse_size(size)

        ref_images = []
        for path in reference_paths:
            with Image.open(path) as im:
                ref_images.append(im.convert("RGB"))

        output: list[GeneratedImage] = []
        for _ in range(count):
            try:
                data = openai_image.generate(prompt, target_wh, ref_images=ref_images or None)
            except AIClientError as exc:
                raise RuntimeError(f"image provider returned no image: {exc}") from exc
            if not data:
                raise RuntimeError("image provider returned no image")
            try:
                with Image.open(BytesIO(data)) as decoded:
                    decoded.verify()
            except Exception as exc:  # noqa: BLE001 - provider payloads need one public error
                raise ValueError("invalid image payload") from exc
            output.append(GeneratedImage(data))
        return output
