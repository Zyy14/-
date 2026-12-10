"""LLM provider abstraction for scenario-based email generation.

All providers use synchronous HTTP calls (httpx.Client) and run inside
the existing daemon-thread architecture of ForwardTaskService.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Protocol


class LLMProvider(Protocol):
    """Synchronous LLM text generation interface."""

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str: ...


@dataclass
class FakeLLMProvider:
    """Testing stub that returns a fixed response and records calls."""

    response: str
    calls: list[dict[str, Any]] = field(default_factory=list)

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        self.calls.append({
            "system_prompt": system_prompt,
            "user_prompt": user_prompt,
            "temperature": temperature,
            "max_tokens": max_tokens,
        })
        return self.response


def _openai_compatible_generate(
    *,
    base_url: str,
    api_key: str,
    model: str,
    system_prompt: str,
    user_prompt: str,
    temperature: float,
    max_tokens: int,
    timeout: float,
    extra_payload: dict[str, Any] | None = None,
) -> str:
    import httpx

    payload: dict[str, Any] = {
        "model": model,
        "messages": [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_prompt},
        ],
        "temperature": temperature,
        "max_tokens": max_tokens,
    }
    if extra_payload:
        payload.update(extra_payload)
    response = httpx.post(
        f"{base_url.rstrip('/')}/chat/completions",
        headers={"Authorization": f"Bearer {api_key}", "Content-Type": "application/json"},
        json=payload,
        timeout=timeout,
    )
    response.raise_for_status()
    data = response.json()
    return str(data["choices"][0]["message"]["content"]).strip()


@dataclass
class DeepSeekProvider:
    """DeepSeek provider.

    As of 2026-07-24 the legacy ``deepseek-chat``/``deepseek-reasoner`` model
    names were retired; the current lineup (``deepseek-flash``,
    ``deepseek-v4-pro``) defaults to "thinking" (reasoning) mode on every
    request, which consumes part of ``max_tokens`` on a hidden
    ``reasoning_content`` field before producing the final ``content``.
    For short scenario-email generation we don't need the reasoning trace,
    so thinking is disabled by default here to avoid burning the token
    budget on reasoning and returning an empty ``content``. Set
    ``thinking=True`` to re-enable it (and raise ``max_tokens`` accordingly).
    """

    api_key: str
    model: str = "deepseek-flash"
    base_url: str = "https://api.deepseek.com/v1"
    timeout: float = 60.0
    thinking: bool = False

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        return _openai_compatible_generate(
            base_url=self.base_url,
            api_key=self.api_key,
            model=self.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=self.timeout,
            extra_payload={"thinking": {"type": "enabled" if self.thinking else "disabled"}},
        )


@dataclass
class OpenAIProvider:
    api_key: str
    model: str = "gpt-4o-mini"
    base_url: str = "https://api.openai.com/v1"
    timeout: float = 60.0

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        return _openai_compatible_generate(
            base_url=self.base_url,
            api_key=self.api_key,
            model=self.model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            max_tokens=max_tokens,
            timeout=self.timeout,
        )


@dataclass
class AnthropicProvider:
    api_key: str
    model: str = "claude-sonnet-4-20250514"
    timeout: float = 60.0

    def generate(
        self,
        system_prompt: str,
        user_prompt: str,
        *,
        temperature: float = 0.8,
        max_tokens: int = 500,
    ) -> str:
        import httpx

        response = httpx.post(
            "https://api.anthropic.com/v1/messages",
            headers={
                "x-api-key": self.api_key,
                "anthropic-version": "2023-06-01",
                "Content-Type": "application/json",
            },
            json={
                "model": self.model,
                "system": system_prompt,
                "messages": [{"role": "user", "content": user_prompt}],
                "temperature": temperature,
                "max_tokens": max_tokens,
            },
            timeout=self.timeout,
        )
        response.raise_for_status()
        data = response.json()
        return str(data["content"][0]["text"]).strip()


_PROVIDERS = {
    "deepseek": DeepSeekProvider,
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
}


def create_llm_provider(
    provider: str,
    api_key: str,
    *,
    model: str | None = None,
    base_url: str | None = None,
    timeout: float = 60.0,
) -> LLMProvider:
    if not api_key or not api_key.strip():
        raise ValueError("LLM API key 不能为空")
    provider_lower = provider.strip().lower()
    cls = _PROVIDERS.get(provider_lower)
    if cls is None:
        raise ValueError(f"不支持的 LLM provider: {provider}")
    kwargs: dict[str, Any] = {"api_key": api_key.strip(), "timeout": timeout}
    if model:
        kwargs["model"] = model
    if base_url and hasattr(cls, "base_url"):
        kwargs["base_url"] = base_url
    return cls(**kwargs)
