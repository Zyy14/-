"""core/ai_providers/fallback.py 的跨供应商退化编排测试（生图 182 + 文本 185）。"""
import pytest

from core.ai_providers import fallback
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


# ---------------------------------------------------------------------------
# 生图退化：generate_image_with_fallback（182）
# ---------------------------------------------------------------------------


def test_prefer_gemini_success_only_calls_gemini(monkeypatch):
    called = {"gemini": 0, "openai": 0}
    monkeypatch.setattr(
        fallback.gemini_image, "generate_many",
        lambda *a, **k: (called.__setitem__("gemini", called["gemini"] + 1), [b"g"])[1],
    )
    monkeypatch.setattr(
        fallback.openai_image, "generate_many",
        lambda *a, **k: (called.__setitem__("openai", called["openai"] + 1), [b"o"])[1],
    )

    result = fallback.generate_image_with_fallback("p", (64, 64), prefer="gemini")
    assert result == [b"g"]
    assert called == {"gemini": 1, "openai": 0}


def test_gemini_generation_error_falls_back_to_openai(monkeypatch):
    def gemini_fail(*a, **k):
        raise AIGenerationError("gemini all relays down")

    monkeypatch.setattr(fallback.gemini_image, "generate_many", gemini_fail)
    monkeypatch.setattr(fallback.openai_image, "generate_many", lambda *a, **k: [b"o"])

    result = fallback.generate_image_with_fallback("p", (64, 64), prefer="gemini")
    assert result == [b"o"]


def test_gemini_moderation_blocked_no_fallback(monkeypatch):
    called = {"openai": 0}

    def gemini_blocked(*a, **k):
        raise ModerationBlocked("blocked")

    monkeypatch.setattr(fallback.gemini_image, "generate_many", gemini_blocked)
    monkeypatch.setattr(
        fallback.openai_image, "generate_many",
        lambda *a, **k: called.__setitem__("openai", called["openai"] + 1),
    )

    with pytest.raises(ModerationBlocked):
        fallback.generate_image_with_fallback("p", (64, 64), prefer="gemini")
    assert called["openai"] == 0


def test_prefer_openai_direct_no_gemini(monkeypatch):
    called = {"gemini": 0}
    monkeypatch.setattr(
        fallback.gemini_image, "generate_many",
        lambda *a, **k: called.__setitem__("gemini", called["gemini"] + 1),
    )
    monkeypatch.setattr(fallback.openai_image, "generate_many", lambda *a, **k: [b"o"])

    result = fallback.generate_image_with_fallback("p", (64, 64), prefer="openai")
    assert result == [b"o"]
    assert called["gemini"] == 0


def test_unknown_prefer_raises_value_error():
    with pytest.raises(ValueError):
        fallback.generate_image_with_fallback("p", (64, 64), prefer="bogus")


# ---------------------------------------------------------------------------
# 文本退化：analyze_with_fallback（185）
# ---------------------------------------------------------------------------


def test_text_prefer_gemini_success_only_calls_gemini(monkeypatch):
    called = {"gemini": 0, "openai": 0}
    monkeypatch.setattr(
        fallback.gemini_text, "analyze",
        lambda *a, **k: (called.__setitem__("gemini", called["gemini"] + 1), {"g": 1})[1],
    )
    monkeypatch.setattr(
        fallback.openai_text, "analyze",
        lambda *a, **k: (called.__setitem__("openai", called["openai"] + 1), {"o": 1})[1],
    )

    result = fallback.analyze_with_fallback(None, "p", {}, prefer="gemini")
    assert result == {"g": 1}
    assert called == {"gemini": 1, "openai": 0}


def test_text_gemini_generation_error_falls_back_to_openai_without_model(monkeypatch):
    captured = {}

    def gemini_fail(*a, **k):
        raise AIGenerationError("gemini text down")

    def openai_analyze(images, prompt, schema, *, model=None):
        captured["model"] = model
        return {"o": 1}

    monkeypatch.setattr(fallback.gemini_text, "analyze", gemini_fail)
    monkeypatch.setattr(fallback.openai_text, "analyze", openai_analyze)

    result = fallback.analyze_with_fallback(
        None, "p", {}, model="gemini-3.5-flash", prefer="gemini"
    )
    assert result == {"o": 1}
    assert captured["model"] is None  # 不透传 gemini 侧模型名


def test_text_gemini_moderation_blocked_no_fallback(monkeypatch):
    called = {"openai": 0}

    def gemini_blocked(*a, **k):
        raise ModerationBlocked("blocked")

    monkeypatch.setattr(fallback.gemini_text, "analyze", gemini_blocked)
    monkeypatch.setattr(
        fallback.openai_text, "analyze",
        lambda *a, **k: called.__setitem__("openai", called["openai"] + 1),
    )

    with pytest.raises(ModerationBlocked):
        fallback.analyze_with_fallback(None, "p", {}, prefer="gemini")
    assert called["openai"] == 0


def test_text_prefer_openai_direct_no_gemini(monkeypatch):
    called = {"gemini": 0}
    monkeypatch.setattr(
        fallback.gemini_text, "analyze",
        lambda *a, **k: called.__setitem__("gemini", called["gemini"] + 1),
    )
    monkeypatch.setattr(fallback.openai_text, "analyze", lambda *a, **k: {"o": 1})

    result = fallback.analyze_with_fallback(None, "p", {}, prefer="openai")
    assert result == {"o": 1}
    assert called["gemini"] == 0


def test_text_unknown_prefer_raises_value_error():
    with pytest.raises(ValueError):
        fallback.analyze_with_fallback(None, "p", {}, prefer="bogus")
