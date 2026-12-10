"""根据配置实例化并缓存图片生成供应商。"""
from __future__ import annotations

from typing import Optional

from config.settings import Settings
from core.providers.base import ImageGenerationProvider
from core.providers.http_utils import mask_bearer_token
from core.providers.openai_images_edits_provider import OpenAIImagesEditsProvider
from core.providers.openai_images_provider import OpenAIImagesProvider
from core.providers.openai_official_provider import OpenAIOfficialProvider
from core.providers.responses_provider import ResponsesImageProvider
from utils.logger import logger

# 规范别名 → 核心名称
_ALIASES: dict[str, str] = {
    "responses": "responses",
    "response": "responses",
    "openai_responses": "responses",
    "openai_images": "openai_images",
    "images": "openai_images",
    "dmx": "openai_images",
    "dmx_images": "openai_images",
    "gpt_image": "openai_images",
    "openai_images_edits": "openai_images_edits",
    "images_edits": "openai_images_edits",
    "dmx_edits": "openai_images_edits",
    "dmx_image_edits": "openai_images_edits",
    "gpt_image_edits": "openai_images_edits",
    "openai_official": "openai_official",
    "official": "openai_official",
    "openai": "openai_official",
    "gemini": "gemini",
    "nano_banana": "gemini",
    "vertex": "gemini",
}


def _normalize(key: Optional[str]) -> str:
    """将别名归一化为核心名称之一；无效则抛 ValueError。"""
    k = (key or "responses").strip().lower()
    canonical = _ALIASES.get(k)
    if canonical is None:
        raise ValueError(
            f"未知的供应商名称 {key!r}，"
            "可用：responses | openai_images | openai_images_edits | openai_official | gemini"
        )
    return canonical


def _build_provider(canonical: str, settings: Settings) -> ImageGenerationProvider:
    """按规范名称创建一个供应商实例，每个供应商使用各自独立凭证（fallback 到通用）。"""
    if canonical == "responses":
        return ResponsesImageProvider(
            settings.responses_api_base,
            settings.responses_api_key,
        )
    if canonical == "openai_images":
        return OpenAIImagesProvider(settings)
    if canonical == "openai_images_edits":
        return OpenAIImagesEditsProvider(settings)
    if canonical == "openai_official":
        return OpenAIOfficialProvider(settings)
    if canonical == "gemini":
        from core.providers.gemini_provider import GeminiImageProvider
        return GeminiImageProvider(settings)
    raise ValueError(canonical)


def _provider_base(canonical: str, settings: Settings) -> str:
    """返回供应商实际使用的 base_url（用于日志）。"""
    if canonical == "responses":
        return settings.responses_api_base
    if canonical == "openai_images":
        return settings.openai_images_api_base
    if canonical == "openai_images_edits":
        return settings.openai_images_edits_api_base
    if canonical == "openai_official":
        return settings.IMAGE_OPENAI_OFFICIAL_API_BASE or "https://api.openai.com/v1"
    if canonical == "gemini":
        return f"vertex://{settings.gemini_gcp_project_id or '<未配置>'}/{settings.gemini_gcp_location}"
    return settings.IMAGE_API_BASE


def _provider_key(canonical: str, settings: Settings) -> str:
    """返回供应商实际使用的 API Key（用于日志脱敏）。"""
    if canonical == "responses":
        return settings.responses_api_key
    if canonical == "openai_images":
        return settings.openai_images_api_key
    if canonical == "openai_images_edits":
        return settings.openai_images_edits_api_key
    if canonical == "openai_official":
        return settings.IMAGE_OPENAI_OFFICIAL_API_KEY or settings.IMAGE_API_KEY
    if canonical == "gemini":
        # Vertex 用服务账号而非 bearer key；返回凭证路径或空占位
        return settings.gemini_credentials_path or "<服务账号/ADC>"
    return settings.IMAGE_API_KEY


class ProviderRegistry:
    """
    启动时预创建所有已配置的供应商，缓存在内存中。

    用法::

        registry = ProviderRegistry(settings)
        provider = registry.get()                         # 默认供应商
        provider = registry.get("openai_images_edits")   # 按名称
        provider = registry.get("dmx_edits")             # 别名同样有效

    ``settings.IMAGE_PROVIDER`` 决定默认供应商。
    全部供应商预创建，各自使用独立凭证（fallback 到通用 IMAGE_API_KEY / IMAGE_API_BASE）。
    """

    _ALL_CANONICAL = ("responses", "openai_images", "openai_images_edits", "openai_official", "gemini")

    def __init__(self, settings: Settings) -> None:
        self._default = _normalize(settings.IMAGE_PROVIDER)
        self._providers: dict[str, ImageGenerationProvider] = {}

        for canonical in self._ALL_CANONICAL:
            self._providers[canonical] = _build_provider(canonical, settings)
            base = _provider_base(canonical, settings)
            key = _provider_key(canonical, settings)
            logger.info(
                f"  [{canonical}] base={base}  key={mask_bearer_token(key)}"
            )

        logger.info(
            f"ProviderRegistry 初始化完成：默认={self._default}，"
            f"已注册={list(self._providers)}"
        )

    @property
    def default_name(self) -> str:
        return self._default

    def get(self, name: Optional[str] = None) -> ImageGenerationProvider:
        """
        返回指定供应商实例。

        :param name: 供应商名称或别名；None 则返回默认供应商。
        :raises KeyError: 若请求的供应商不在预创建集合中。
        """
        canonical = _normalize(name) if name else self._default
        provider = self._providers.get(canonical)
        if provider is None:
            raise KeyError(
                f"供应商 {canonical!r} 未预创建，"
                f"已初始化的有：{list(self._providers)}"
            )
        return provider

    def names(self) -> list[str]:
        """返回已预创建的供应商规范名称列表。"""
        return list(self._providers)


def get_image_provider(settings: Settings) -> ImageGenerationProvider:
    """向后兼容的快捷函数；返回 settings.IMAGE_PROVIDER 对应的实例。"""
    return _build_provider(_normalize(settings.IMAGE_PROVIDER), settings)
