"""
图片生成入口：尺寸策略 + 可插拔供应商（``core.providers``）。

供应商：
  - ``responses``：OpenAI Responses API（``POST /v1/responses``，流式），支持参考图。
  - ``openai_images``：``POST /v1/images/generations``（DMX 文生图），仅文生图。
  - ``openai_images_edits``：``POST /v1/images/edits``（DMX 图片编辑），multipart 上传参考图，**必须**带参考图。
  - ``openai_official``：``POST https://api.openai.com/v1/images/generations``（直连官方），仅文生图。

启动时各供应商全部预创建并缓存在内存中。调用 ``generate()`` 时可通过 ``provider=``
参数指定（别名同样有效），不传则使用 ``settings.IMAGE_PROVIDER`` 对应的默认供应商。

自定义尺寸：先按标准尺寸调用上游，再用 Pillow 缩放到目标尺寸。
"""
from __future__ import annotations

import io
import math
from dataclasses import dataclass, field
from typing import Optional

from PIL import Image as PILImage

from config.settings import STANDARD_SIZES, SIZE_TO_MODEL, settings
from core.providers.contracts import GenerateContext, ImageInput
from core.providers.factory import ProviderRegistry
from utils.logger import logger

# 供飞书等模块继续 ``from core.image_generator import ImageInput``
__all__ = ["ImageGenerator", "ImageResult", "ImageInput"]


@dataclass
class ImageResult:
    """图片生成结果（可含多张；兼容旧代码用 ``image_bytes`` 取第一张）。"""

    images: list[bytes] = field(default_factory=list)
    format: str = "png"
    original_size: str = ""
    target_size: str = ""

    @property
    def image_bytes(self) -> bytes:
        return self.images[0] if self.images else b""


class ImageGenerator:
    """
    根据配置选择供应商，完成生图与后处理缩放。

    启动时预创建所有供应商；调用时可通过 ``provider=`` 参数临时切换。
    """

    def __init__(self) -> None:
        self._registry = ProviderRegistry(settings)
        logger.info(
            f"ImageGenerator 初始化完成："
            f"默认供应商={self._registry.default_name}，"
            f"已预创建={self._registry.names()}，"
            f"base_url={settings.IMAGE_API_BASE.rstrip('/')}，"
            f"IMAGE_MODEL={settings.IMAGE_MODEL}"
        )

    def generate(
        self,
        prompt: str,
        *,
        size: Optional[str] = None,
        n: int = 1,
        provider: Optional[str] = None,
        reference_image: Optional[ImageInput] = None,
        reference_images: Optional[list[ImageInput]] = None,
    ) -> ImageResult:
        """
        生成图片。

        :param provider: 供应商名称或别名（None 使用默认）。
                         可用：responses / openai_images / openai_images_edits / openai_official（及各别名）。
        """
        if n < 1:
            raise ValueError("n 必须 >= 1")
        if n > 10:
            raise ValueError("n 最大为 10")

        ref_list = _merge_images(reference_image, reference_images)

        # 未指定 provider 时，按参考图数量自动选择
        if provider is None:
            if not ref_list:
                provider = "openai_images"
            elif len(ref_list) == 1:
                provider = "openai_images_edits"
            else:
                provider = "openai_official"

        _provider = self._registry.get(provider)
        if _provider.name == "openai_images_edits" and not ref_list:
            raise RuntimeError(
                "供应商 openai_images_edits（DMX /images/edits）必须提供至少一张参考图；"
                "纯文生图请使用 provider='openai_images'。"
            )
        if ref_list and not _provider.supports_reference_images():
            raise RuntimeError(
                f"供应商 [{_provider.name}] 不支持参考图；"
                "请使用 provider='responses' 或 provider='openai_images_edits'。"
            )

        target_size_str = size or settings.image_size
        target_w, target_h = self._parse_size(target_size_str)

        if _provider.name in ("openai_images", "openai_images_edits"):
            # gpt-image-2 要求：宽高都是 16 的倍数，且总像素 >= MIN_PIXEL_BUDGET
            _MIN_PIXEL_BUDGET = 1024 * 1024  # 约 100 万像素
            aligned_w = self._round_up_to_multiple(target_w, 16)
            aligned_h = self._round_up_to_multiple(target_h, 16)
            if aligned_w * aligned_h < _MIN_PIXEL_BUDGET:
                # 按比例放大到满足预算，保持 16 倍数对齐
                scale = math.sqrt(_MIN_PIXEL_BUDGET / (aligned_w * aligned_h))
                aligned_w = self._round_up_to_multiple(math.ceil(aligned_w * scale), 16)
                aligned_h = self._round_up_to_multiple(math.ceil(aligned_h * scale), 16)
            if (aligned_w, aligned_h) != (target_w, target_h):
                api_size_str = f"{aligned_w}x{aligned_h}"
                logger.info(
                    f"目标尺寸 {target_size_str} 需调整（16倍数+像素预算），"
                    f"实际请求 {api_size_str}，生成后缩放回 {target_size_str}"
                )
            else:
                api_size_str = target_size_str
            model_for_api = settings.IMAGE_MODEL
        elif _provider.name == "openai_official":
            api_size_str = target_size_str
            model_for_api = settings.openai_official_model
        elif _provider.name == "gemini":
            # Gemini 只认三档就近尺寸（映射为 aspect_ratio），最终由下方缩放回目标
            api_size_str = self._best_standard_size(target_w, target_h)
            model_for_api = settings.gemini_model
        else:
            api_size_str = self._best_standard_size(target_w, target_h)
            model_for_api = SIZE_TO_MODEL.get(api_size_str, settings.IMAGE_MODEL)

        ctx = GenerateContext(
            prompt=prompt,
            n=n,
            model_name=model_for_api,
            api_size_key=api_size_str,
            reference_images=ref_list,
        )
        try:
            raw_list = _provider.generate_images(ctx)
        except RuntimeError as primary_err:
            # 主供应商失败（超并发/上游错误等）→ 自动切换备用供应商重试一次
            fallback_name = (settings.IMAGE_FALLBACK_PROVIDER or "").strip()
            fallback = self._registry.get(fallback_name) if fallback_name else None
            if fallback is not None and fallback.name != _provider.name:
                logger.warning(
                    f"主供应商 [{_provider.name}] 失败：{primary_err}；"
                    f"自动切换备用供应商 [{fallback.name}] 重试"
                )
                raw_list = fallback.generate_images(ctx)
            else:
                raise

        api_w, api_h = self._parse_size(api_size_str)
        need_resize = (target_w, target_h) != (api_w, api_h)
        if need_resize:
            logger.info(f"缩放到目标尺寸 {target_w}x{target_h}（原始 {api_size_str}）")
        final_images: list[bytes] = []
        for image_bytes in raw_list:
            if need_resize:
                final_images.append(self._resize_image(image_bytes, target_w, target_h))
            else:
                final_images.append(image_bytes)

        return ImageResult(
            images=final_images,
            format="png",
            original_size=api_size_str,
            target_size=target_size_str,
        )

    def generate_to_bytesio(
        self,
        prompt: str,
        *,
        size: Optional[str] = None,
        n: int = 1,
        provider: Optional[str] = None,
        reference_image: Optional[ImageInput] = None,
        reference_images: Optional[list[ImageInput]] = None,
    ) -> io.BytesIO:
        """飞书上传用；若 n>1 仅封装第一张。"""
        result = self.generate(
            prompt,
            size=size,
            n=n,
            provider=provider,
            reference_image=reference_image,
            reference_images=reference_images,
        )
        bio = io.BytesIO(result.image_bytes)
        bio.name = f"generated.{result.format}"
        return bio

    @staticmethod
    def _parse_size(size_str: str) -> tuple[int, int]:
        parts = size_str.lower().split("x")
        if len(parts) != 2:
            raise ValueError(f"无效的尺寸格式: {size_str}，应为 WxH 如 1024x768")
        try:
            w, h = int(parts[0]), int(parts[1])
        except ValueError as exc:
            raise ValueError(f"尺寸包含非数字: {size_str}") from exc
        if w < 64 or h < 64 or w > 4096 or h > 4096:
            raise ValueError(f"尺寸超出范围 (64~4096): {size_str}")
        return w, h

    @staticmethod
    def _best_standard_size(target_w: int, target_h: int) -> str:
        target_area = target_w * target_h
        best = None
        best_area_diff = float("inf")
        for sw, sh, skey in STANDARD_SIZES:
            area = sw * sh
            if area >= target_area:
                diff = area - target_area
                if diff < best_area_diff:
                    best_area_diff = diff
                    best = skey
        if best is None:
            best = max(STANDARD_SIZES, key=lambda x: x[0] * x[1])[2]
        logger.info(f"目标尺寸 {target_w}x{target_h} → 选择标准尺寸 {best}")
        return best

    @staticmethod
    def _resize_image(image_bytes: bytes, target_w: int, target_h: int) -> bytes:
        img = PILImage.open(io.BytesIO(image_bytes))
        img = img.convert("RGB")
        resized = img.resize((target_w, target_h), PILImage.LANCZOS)
        buf = io.BytesIO()
        resized.save(buf, format="PNG")
        return buf.getvalue()

    @staticmethod
    def _center_crop(image_bytes: bytes, target_w: int, target_h: int) -> bytes:
        img = PILImage.open(io.BytesIO(image_bytes))
        img = img.convert("RGB")
        src_w, src_h = img.size
        left = (src_w - target_w) // 2
        top = (src_h - target_h) // 2
        cropped = img.crop((left, top, left + target_w, top + target_h))
        buf = io.BytesIO()
        cropped.save(buf, format="PNG")
        return buf.getvalue()

    @staticmethod
    def _round_up_to_multiple(value: int, multiple: int) -> int:
        return ((value + multiple - 1) // multiple) * multiple


def _merge_images(
    single: Optional[ImageInput],
    multi: Optional[list[ImageInput]],
) -> Optional[list[ImageInput]]:
    result: list[ImageInput] = []
    if single is not None:
        result.append(single)
    if multi:
        result.extend(multi)
    return result if result else None
