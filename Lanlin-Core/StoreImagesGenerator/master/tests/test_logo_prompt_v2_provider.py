from io import BytesIO

import pytest
from PIL import Image

from core.ai_providers import openai_image
from core.ai_providers.errors import AIGenerationError
from core.logo_prompt_v2.provider import OpenAILogoProvider


def _png_bytes(color="white"):
    stream = BytesIO()
    Image.new("RGB", (3, 3), color).save(stream, format="PNG")
    return stream.getvalue()


def test_provider_generates_requested_count_and_forwards_references(monkeypatch, tmp_path):
    calls = []

    def fake_generate(prompt, target_wh, *, ref_images=None, ref_bg=None):
        calls.append({"prompt": prompt, "target_wh": target_wh, "ref_images": ref_images})
        return _png_bytes()

    reference = tmp_path / "reference.png"
    reference.write_bytes(_png_bytes("red"))
    monkeypatch.setattr(openai_image, "generate", fake_generate)

    images = OpenAILogoProvider().generate("logo prompt", [reference], "1024x1024", 3)

    assert len(images) == 3
    assert all(image.provider == "chatgpt_image" for image in images)
    assert all(len(call["ref_images"]) == 1 for call in calls)
    assert all(call["target_wh"] == (1024, 1024) for call in calls)


def test_provider_rejects_non_image_payload(monkeypatch):
    monkeypatch.setattr(openai_image, "generate", lambda *a, **k: b"not an image")

    with pytest.raises(ValueError, match="invalid image payload"):
        OpenAILogoProvider().generate("logo prompt", [], "1024x1024", 1)


def test_provider_raises_runtime_error_when_provider_exhausted(monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr(openai_image, "generate", _boom)

    with pytest.raises(RuntimeError, match="no image"):
        OpenAILogoProvider().generate("prompt", [], "1024x1024", 1)


def test_provider_rejects_invalid_count():
    provider = OpenAILogoProvider()
    with pytest.raises(ValueError, match="count"):
        provider.generate("prompt", [], "1024x1024", 0)


def test_provider_rejects_malformed_size():
    """190 迁移：统一入口按像素自动路由，不再限定官方三档，但格式仍须是 "WxH"。"""
    provider = OpenAILogoProvider()
    with pytest.raises(ValueError, match="size"):
        provider.generate("prompt", [], "not-a-size", 1)


def test_provider_accepts_non_official_size(monkeypatch):
    """190 迁移：旧版白名单（仅三档官方尺寸）已放开，任意合法 "WxH" 都可用。"""
    calls = []

    def fake_generate(prompt, target_wh, *, ref_images=None, ref_bg=None):
        calls.append(target_wh)
        return _png_bytes()

    monkeypatch.setattr(openai_image, "generate", fake_generate)

    images = OpenAILogoProvider().generate("prompt", [], "512x512", 1)
    assert len(images) == 1
    assert calls == [(512, 512)]
