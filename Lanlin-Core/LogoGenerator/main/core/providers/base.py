"""图片生成供应商抽象基类。"""
from __future__ import annotations

from abc import ABC, abstractmethod

from core.providers.contracts import GenerateContext


class ImageGenerationProvider(ABC):
    """可插拔的图片生成后端（co.yes.vg Responses、DMX Images API 等）。"""

    @property
    @abstractmethod
    def name(self) -> str:
        """供日志展示的稳定标识。"""

    @abstractmethod
    def supports_reference_images(self) -> bool:
        """是否支持在请求中附带参考图（input_image / 多模态）。"""

    @abstractmethod
    def generate_images(self, ctx: GenerateContext) -> list[bytes]:
        """调用上游并返回解码后的图片字节列表（至少 1 张）。"""
