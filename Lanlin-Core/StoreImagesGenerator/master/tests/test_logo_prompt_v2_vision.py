"""196 迁移：GeminiLogoVisionAnalyzer.analyze 改走
core.ai_providers.fallback.analyze_with_fallback，不再接受依赖注入的假 client
（该注入点已随迁移失效）——mock 改为直接 monkeypatch
core.logo_prompt_v2.vision.analyze_with_fallback。

原「网络瞬断重试后成功」/「重试耗尽仍失败」两个用例覆盖的是旧实现自己维护的
重试循环；196 迁移后重试已下沉到 provider/RelayPool 层（有独立测试覆盖，见
tests/test_ai_providers_relay_pool.py），vision.py 不再自己重试，故删除。
"""
import pytest
from io import BytesIO

from PIL import Image

import core.logo_prompt_v2.vision as vision
from core.ai_providers.errors import AIGenerationError
from core.logo_prompt_v2.vision import GeminiLogoVisionAnalyzer


def _png_bytes():
    stream = BytesIO()
    Image.new("RGB", (4, 4), "white").save(stream, format="PNG")
    return stream.getvalue()


def test_analyze_parses_dimensions_and_forwards_instruction(monkeypatch):
    captured = {}

    def fake(images, prompt, schema, *, prefer=None):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["prefer"] = prefer
        return {"dimensions": [{
            "id": "text_form", "name_zh": "文字造型", "observation_zh": "边角圆润",
            "prompt_fragment": "rounded lettering", "visible_evidence": "字角没有直角",
            "confidence": 0.9,
        }]}

    monkeypatch.setattr(vision, "analyze_with_fallback", fake)
    analyzer = GeminiLogoVisionAnalyzer()

    result = analyzer.analyze(_png_bytes(), "rediscover the dimensions")

    assert result["dimensions"][0]["id"] == "text_form"
    assert captured["prompt"] == "rediscover the dimensions"
    assert isinstance(captured["images"], Image.Image)
    assert captured["schema"] == vision._RESPONSE_SCHEMA
    assert captured["prefer"] == "gemini"


def test_analyze_raises_runtime_error_on_backend_failure(monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("AI 分析无有效返回（可能被安全策略拦截）")

    monkeypatch.setattr(vision, "analyze_with_fallback", _boom)
    analyzer = GeminiLogoVisionAnalyzer()
    with pytest.raises(RuntimeError, match="调用失败"):
        analyzer.analyze(_png_bytes(), "instruction")


def test_analyze_raises_runtime_error_on_missing_dimensions_key(monkeypatch):
    monkeypatch.setattr(vision, "analyze_with_fallback", lambda *a, **k: {"foo": "bar"})
    analyzer = GeminiLogoVisionAnalyzer()
    with pytest.raises(RuntimeError, match="结构异常"):
        analyzer.analyze(_png_bytes(), "instruction")
