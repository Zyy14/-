"""core/ai_providers/errors.py 的异常类基础契约测试。"""
import pytest

from core.ai_providers.errors import AIClientError, ModerationBlocked, AIGenerationError


def test_inheritance():
    assert issubclass(AIClientError, RuntimeError)
    assert issubclass(ModerationBlocked, AIClientError)
    assert issubclass(AIGenerationError, AIClientError)


def test_moderation_blocked_raise_and_catch():
    with pytest.raises(AIClientError):
        raise ModerationBlocked("blocked by safety policy")
    with pytest.raises(ModerationBlocked):
        raise ModerationBlocked("blocked by safety policy")


def test_ai_generation_error_raise_and_catch():
    with pytest.raises(AIClientError):
        raise AIGenerationError("all relays exhausted")
    with pytest.raises(AIGenerationError):
        raise AIGenerationError("all relays exhausted")


def test_distinct_subclasses_not_interchangeable():
    assert not issubclass(ModerationBlocked, AIGenerationError)
    assert not issubclass(AIGenerationError, ModerationBlocked)
