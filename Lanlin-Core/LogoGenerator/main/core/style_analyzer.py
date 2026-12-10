"""多模态视觉分析：从参考图提取风格描述文字。

协议：OpenAI 兼容 chat/completions + image_url（与文本 LLM 共用同一渠道/模型），
不再绑定 Gemini v1beta generateContent。
"""
from __future__ import annotations

import base64
from typing import Any

import httpx

from config.settings import Settings
from core.providers.contracts import ImageInput
from utils.logger import logger


class StyleAnalyzer:
    def __init__(self, settings: Settings) -> None:
        self._base_url = settings.STYLE_ANALYZER_API_BASE.rstrip("/")
        self._api_key = settings.STYLE_ANALYZER_API_KEY or settings.IMAGE_API_KEY
        self._model = settings.STYLE_ANALYZER_MODEL

    def analyze(
        self,
        images: list[ImageInput],
        prompt: str = "请详细分析这张图片的视觉风格，包括色调、光影、笔触/质感、构图特点、氛围感。要求描述精确到可以用于复现该风格的程度，输出纯文字，不超过200字。",
    ) -> str:
        """
        接受一到多张图片，返回风格描述文字。
        走 OpenAI 兼容视觉协议（chat/completions，content 混排 image_url + text）。
        """
        if not images:
            raise ValueError("至少需要一张图片")

        url = f"{self._base_url}/v1/chat/completions"
        content: list[dict[str, Any]] = []
        for img in images:
            b64 = base64.b64encode(img.image_bytes).decode("ascii")
            content.append(
                {
                    "type": "image_url",
                    "image_url": {"url": f"data:{img.media_type};base64,{b64}"},
                }
            )
        content.append({"type": "text", "text": prompt})

        body: dict[str, Any] = {
            "model": self._model,
            "messages": [{"role": "user", "content": content}],
            "max_tokens": 2048,
        }

        prompt_preview = prompt[:80]
        logger.info(
            f"[style_analyzer] model={self._model}, images={len(images)}, "
            f"prompt={prompt_preview}"
        )

        headers = {
            "Authorization": f"Bearer {self._api_key}",
            "Content-Type": "application/json",
        }

        try:
            with httpx.Client(timeout=httpx.Timeout(60.0)) as client:
                resp = client.post(url, headers=headers, json=body)
        except httpx.TimeoutException:
            raise RuntimeError("风格分析超时") from None
        except httpx.ConnectError:
            raise RuntimeError(f"无法连接到 {self._base_url}") from None

        if resp.status_code != 200:
            raise RuntimeError(
                f"API 返回错误 (HTTP {resp.status_code}): {resp.text[:300]}"
            )

        data = resp.json()
        text = self._extract_text(data)
        if not text:
            snippet = str(data)[:500]
            raise RuntimeError(f"响应中无文本: {snippet}")

        logger.info(f"[style_analyzer] result={text[:100]}")
        return text

    @staticmethod
    def _extract_text(data: dict[str, Any]) -> str:
        try:
            choice = data["choices"][0]
            t = (choice["message"].get("content") or "").strip()
            return t if isinstance(t, str) else ""
        except (KeyError, IndexError, TypeError):
            pass
        return ""


def get_style_analyzer(settings: Settings) -> StyleAnalyzer:
    return StyleAnalyzer(settings)
