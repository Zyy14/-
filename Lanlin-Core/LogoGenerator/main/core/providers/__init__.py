"""图片生成供应商插件包。"""

from core.providers.contracts import GenerateContext, ImageInput
from core.providers.factory import get_image_provider

__all__ = ["GenerateContext", "ImageInput", "get_image_provider"]
