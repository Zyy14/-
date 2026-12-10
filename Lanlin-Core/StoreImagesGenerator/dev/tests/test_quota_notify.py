"""额度不足时的飞书通知：只认额度错误，冷却，失败不影响换站。"""
import pytest

from core.ai_providers.errors import AIGenerationError
from core.ai_providers.relay_pool import RelayCredential, RelayPool, is_quota_exhausted


@pytest.fixture
def notify(monkeypatch):
    import core.ai_providers.quota_notify as qn

    qn.reset_for_tests()
    clock = {"t": 1_000.0}
    monkeypatch.setattr(qn.time, "monotonic", lambda: clock["t"])
    sent = []

    def _send(text):
        sent.append(text)

    qn.set_sender_for_tests(_send)
    yield qn, sent, clock
    qn.reset_for_tests()


def _quota_pool():
    return RelayPool(
        [
            RelayCredential("sk-secret-ab12", "https://relay.example", "凭据1/2"),
            RelayCredential("k2", "https://backup.example", "凭据2/2"),
        ],
        max_retries=0,
        pool_label="Gemini 生图",
    )


def test_is_quota_exhausted_matches_known_phrases():
    assert is_quota_exhausted("insufficient_user_quota")
    assert is_quota_exhausted("用户额度不足, 剩余额度: ＄-0.48")
    assert not is_quota_exhausted("400 INVALID_ARGUMENT")
    assert not is_quota_exhausted("HTTP 403 invalid api key")


def test_quota_notifies_once_within_cooldown_then_again_after(notify):
    qn, sent, clock = notify

    def attempt(cred):
        if cred.api_key.startswith("sk-"):
            raise RuntimeError(
                'HTTP 403 {"error":{"code":"insufficient_user_quota","message":"用户额度不足"}}'
            )
        return "ok:" + cred.api_key

    pool = _quota_pool()
    assert pool.run(attempt) == "ok:k2"
    assert len(sent) == 1
    assert "Gemini 生图" in sent[0]
    assert "https://relay.example" in sent[0]
    assert "ab12" in sent[0]
    assert "sk-secret" not in sent[0]
    assert "凭据1/2" in sent[0]

    assert pool.run(attempt) == "ok:k2"
    assert len(sent) == 1

    clock["t"] += qn.COOLDOWN_SECONDS + 1
    assert pool.run(attempt) == "ok:k2"
    assert len(sent) == 2


def test_protocol_400_and_auth_403_do_not_notify(notify):
    _qn, sent, _clock = notify

    def attempt_400(cred):
        if cred.api_key.startswith("sk-"):
            raise RuntimeError("400 INVALID_ARGUMENT safety_settings")
        return "ok"

    assert _quota_pool().run(attempt_400) == "ok"
    assert sent == []

    def attempt_403(cred):
        if cred.api_key.startswith("sk-"):
            raise RuntimeError("HTTP 403 invalid api key")
        return "ok"

    assert _quota_pool().run(attempt_403) == "ok"
    assert sent == []


def test_sender_error_still_switches_credential(notify):
    qn, _sent, _clock = notify

    def boom(_text):
        raise RuntimeError("feishu down")

    qn.set_sender_for_tests(boom)

    def attempt(cred):
        if cred.api_key.startswith("sk-"):
            raise RuntimeError("insufficient_user_quota 用户额度不足")
        return "ok:" + cred.api_key

    assert _quota_pool().run(attempt) == "ok:k2"


def test_sender_error_on_last_credential_still_raises(notify):
    qn, _sent, _clock = notify

    def boom(_text):
        raise RuntimeError("feishu down")

    qn.set_sender_for_tests(boom)
    pool = RelayPool(
        [RelayCredential("sk-only-zzzz", "https://relay.example", "凭据1/1")],
        max_retries=0,
        pool_label="OpenAI 文本",
    )

    def attempt(_cred):
        raise RuntimeError("用户额度不足")

    with pytest.raises(AIGenerationError):
        pool.run(attempt)


def test_provider_pools_carry_labels():
    from core.ai_providers.gemini_image import _pool as gemini_image_pool
    from core.ai_providers.gemini_text import _pool as gemini_text_pool
    from core.ai_providers.openai_image import _pool as openai_image_pool
    from core.ai_providers.openai_text import _pool as openai_text_pool

    assert gemini_image_pool().pool_label == "Gemini 生图"
    assert openai_image_pool("1k").pool_label == "OpenAI 生图 1K"
    assert openai_image_pool("hd").pool_label == "OpenAI 生图 HD"
    assert gemini_text_pool().pool_label == "Gemini 文本"
    assert openai_text_pool().pool_label == "OpenAI 文本"


def test_summary_drops_full_key_and_truncates(notify):
    _qn, sent, _clock = notify
    secret = "sk-secret-ab12"
    pool = RelayPool(
        [RelayCredential(secret, "https://relay.example", "凭据1/1")],
        max_retries=0,
        pool_label="Gemini 文本",
    )

    def attempt(_cred):
        raise RuntimeError("用户额度不足 " + secret + " " + ("x" * 400))

    with pytest.raises(AIGenerationError):
        pool.run(attempt)
    assert secret not in sent[0]
    assert len(sent[0]) < 800


def test_short_key_does_not_print_hint(notify):
    _qn, sent, _clock = notify
    pool = RelayPool(
        [RelayCredential("ab", "https://relay.example", "凭据1/1")],
        max_retries=0,
        pool_label="Gemini 文本",
    )

    def attempt(_cred):
        raise RuntimeError("用户额度不足")

    with pytest.raises(AIGenerationError):
        pool.run(attempt)
    assert "（已配置）" in sent[0]
    assert "ab" not in sent[0].split("凭据：", 1)[-1].split("\n", 1)[0]
