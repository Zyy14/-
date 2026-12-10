"""图片生成供应商共用的请求/输入类型。"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class ImageInput:
    """用户上传的参考图片。"""

    image_bytes: bytes
    media_type: str = "image/jpeg"


@dataclass
class GenerateContext:
    """
    一次生成任务的上下文（与具体供应商无关）。

    - ``model_name``：写入上游请求的模型字段（各供应商语义不同）。
    - ``api_size_key``：逻辑上的生图尺寸，如 ``1024x1024``（OpenAI Images API 作 ``size``）。
    """

    prompt: str
    n: int
    model_name: str
    api_size_key: str
    reference_images: Optional[list[ImageInput]] = None
