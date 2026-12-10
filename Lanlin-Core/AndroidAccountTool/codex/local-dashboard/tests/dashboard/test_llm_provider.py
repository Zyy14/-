import pytest

from android_dashboard.llm_provider import (
    AnthropicProvider,
    DeepSeekProvider,
    FakeLLMProvider,
    OpenAIProvider,
    create_llm_provider,
)


def test_fake_provider_returns_fixed_response():
    provider = FakeLLMProvider("主题: 你好\n正文: 测试内容")
    result = provider.generate("system", "user")
    assert result == "主题: 你好\n正文: 测试内容"


def test_fake_provider_tracks_calls():
    provider = FakeLLMProvider("ok")
    provider.generate("sys1", "usr1", temperature=0.5)
    provider.generate("sys2", "usr2")
    assert len(provider.calls) == 2
    assert provider.calls[0] == {
        "system_prompt": "sys1",
        "user_prompt": "usr1",
        "temperature": 0.5,
        "max_tokens": 500,
    }


def test_create_llm_provider_deepseek():
    provider = create_llm_provider("deepseek", "sk-test")
    assert isinstance(provider, DeepSeekProvider)


def test_create_llm_provider_openai():
    provider = create_llm_provider("openai", "sk-test")
    assert isinstance(provider, OpenAIProvider)


def test_create_llm_provider_anthropic():
    provider = create_llm_provider("anthropic", "sk-test")
    assert isinstance(provider, AnthropicProvider)


def test_create_llm_provider_unknown_raises():
    with pytest.raises(ValueError, match="不支持的 LLM provider"):
        create_llm_provider("unknown", "sk-test")


def test_create_llm_provider_empty_key_raises():
    with pytest.raises(ValueError, match="API key"):
        create_llm_provider("deepseek", "")
