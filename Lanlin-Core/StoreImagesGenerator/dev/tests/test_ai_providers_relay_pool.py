"""core/ai_providers/relay_pool.py 的骨架行为测试。"""
import pytest

from core.ai_providers.errors import AIGenerationError, ModerationBlocked
from core.ai_providers.relay_pool import (
    RelayCredential,
    RelayPool,
    is_fatal_relay_error,
    is_rate_limit_error,
    load_credentials_from_env,
    normalize_gemini_base_url,
)


# ---------------------------------------------------------------------------
# load_credentials_from_env
# ---------------------------------------------------------------------------


def test_load_credentials_all_three_pairs(monkeypatch):
    monkeypatch.setenv("FOO_API_KEY", "k1")
    monkeypatch.setenv("FOO_API_BASE", "https://base1")
    monkeypatch.setenv("FOO_API_KEY_2", "k2")
    monkeypatch.setenv("FOO_API_BASE_2", "https://base2")
    monkeypatch.setenv("FOO_API_KEY_3", "k3")
    monkeypatch.delenv("FOO_API_BASE_3", raising=False)

    creds = load_credentials_from_env("FOO")
    assert [c.api_key for c in creds] == ["k1", "k2", "k3"]
    assert creds[0].api_base == "https://base1"
    assert creds[1].api_base == "https://base2"
    # 第 3 对未配 BASE_3，沿用第 1 对 base
    assert creds[2].api_base == "https://base1"
    assert creds[0].label == "凭据1/3"
    assert creds[2].label == "凭据3/3"


def test_load_credentials_missing_key1_returns_empty(monkeypatch):
    monkeypatch.delenv("BAR_API_KEY", raising=False)
    monkeypatch.setenv("BAR_API_KEY_2", "k2")
    assert load_credentials_from_env("BAR") == []


def test_load_credentials_key2_key3_absent(monkeypatch):
    monkeypatch.setenv("BAZ_API_KEY", "k1")
    monkeypatch.setenv("BAZ_API_BASE", "https://base1")
    monkeypatch.delenv("BAZ_API_KEY_2", raising=False)
    monkeypatch.delenv("BAZ_API_KEY_3", raising=False)
    creds = load_credentials_from_env("BAZ")
    assert len(creds) == 1
    assert creds[0].label == "凭据1/1"


# ---------------------------------------------------------------------------
# RelayPool.run
# ---------------------------------------------------------------------------


def _cred(n=1):
    return [RelayCredential(api_key=f"k{i}", api_base="https://base") for i in range(1, n + 1)]


def test_single_credential_success():
    pool = RelayPool(_cred(1), max_retries=0)
    assert pool.run(lambda c: "ok:" + c.api_key) == "ok:k1"


def test_retry_within_single_credential_then_success():
    calls = {"n": 0}

    def attempt(cred):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("transient")
        return "ok"

    pool = RelayPool(_cred(1), max_retries=2, backoff_base=0.001)
    assert pool.run(attempt) == "ok"
    assert calls["n"] == 3


def test_first_credential_exhausted_switch_to_second():
    def attempt(cred):
        if cred.api_key == "k1":
            raise RuntimeError("always fails on k1")
        return "ok:" + cred.api_key

    pool = RelayPool(_cred(2), max_retries=1, backoff_base=0.001)
    assert pool.run(attempt) == "ok:k2"


def test_all_credentials_exhausted_raises_generation_error():
    def attempt(cred):
        raise RuntimeError(f"boom on {cred.api_key}")

    pool = RelayPool(_cred(2), max_retries=1, backoff_base=0.001)
    with pytest.raises(AIGenerationError):
        pool.run(attempt)


def test_http_400_skips_same_credential_retries_and_switches():
    """协议 400（如 safety_settings 不兼容）同凭据重试无意义，应立刻切下一站。"""
    calls = []

    def attempt(cred):
        calls.append(cred.api_key)
        if cred.api_key == "k1":
            raise RuntimeError(
                "400 INVALID_ARGUMENT. Invalid value at 'safety_settings[4].category' "
                '(type.googleapis.com/google.rpc.BadRequest) "HARM_CATEGORY_IMAGE_HATE"'
            )
        return "ok:" + cred.api_key

    pool = RelayPool(_cred(2), max_retries=2, backoff_base=0.001)
    assert pool.run(attempt) == "ok:k2"
    assert calls == ["k1", "k2"]


def test_quota_403_skips_same_credential_retries_and_switches():
    """额度不足 403 睡再打同一 key 不会充值，应立刻切下一站。"""
    calls = []

    def attempt(cred):
        calls.append(cred.api_key)
        if cred.api_key == "k1":
            raise RuntimeError(
                'API 返回错误 (HTTP 403): {"error":{"message":"用户额度不足, '
                '剩余额度: ＄-0.48","code":"insufficient_user_quota"}}'
            )
        return "ok:" + cred.api_key

    pool = RelayPool(_cred(2), max_retries=2, backoff_base=0.001)
    assert pool.run(attempt) == "ok:k2"
    assert calls == ["k1", "k2"]


def test_429_still_retries_same_credential():
    """真 429 仍在同一凭据上快重试，再切站。"""
    calls = {"n": 0}

    def attempt(cred):
        calls["n"] += 1
        if calls["n"] < 3:
            raise RuntimeError("429 RESOURCE_EXHAUSTED")
        return "ok"

    pool = RelayPool(_cred(1), max_retries=2, backoff_base=0.001)
    assert pool.run(attempt) == "ok"
    assert calls["n"] == 3


def test_is_fatal_relay_error_detects_protocol_and_quota():
    assert is_fatal_relay_error(
        "400 INVALID_ARGUMENT Invalid value at 'safety_settings[4].category'"
    )
    assert is_fatal_relay_error(
        'HTTP 403: {"error":{"code":"insufficient_user_quota","message":"用户额度不足"}}'
    )
    assert not is_fatal_relay_error("429 RESOURCE_EXHAUSTED")
    assert not is_fatal_relay_error("连接超时")


def test_is_rate_limit_error_excludes_billing_quota():
    assert is_rate_limit_error("429 RESOURCE_EXHAUSTED")
    assert not is_rate_limit_error(
        'HTTP 403 insufficient_user_quota 用户额度不足 剩余额度: ＄-0.48'
    )
    assert not is_rate_limit_error(
        "400 Invalid value at 'safety_settings[4].category'"
    )


def test_moderation_blocked_short_circuits_immediately():
    calls = {"n": 0}

    def attempt(cred):
        calls["n"] += 1
        raise ModerationBlocked("blocked")

    pool = RelayPool(_cred(3), max_retries=2, backoff_base=0.001)
    with pytest.raises(ModerationBlocked):
        pool.run(attempt)
    assert calls["n"] == 1


def test_no_credentials_raises_generation_error():
    pool = RelayPool([])
    with pytest.raises(AIGenerationError):
        pool.run(lambda c: "unreachable")


# ---------------------------------------------------------------------------
# normalize_gemini_base_url
# ---------------------------------------------------------------------------


def test_normalize_gemini_base_url_strips_openai_v1_suffix():
    """google-genai 会再拼 /v1beta；OpenAI 风格的 /v1 必须去掉，否则变成 /v1/v1beta。"""
    assert (
        normalize_gemini_base_url("https://api.aaai.vip/v1")
        == "https://api.aaai.vip"
    )
    assert (
        normalize_gemini_base_url("https://api.aaai.vip/v1/")
        == "https://api.aaai.vip"
    )
    assert (
        normalize_gemini_base_url("https://www.dmxapi.com")
        == "https://www.dmxapi.com"
    )
    assert (
        normalize_gemini_base_url("https://relay.example/v1/gemini")
        == "https://relay.example/v1/gemini"
    )
