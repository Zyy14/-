"""core/ai_providers/gemini_text.py 的多模态 JSON 分析测试。"""
import pytest

from core.ai_providers import gemini_text as gt
from core.ai_providers import relay_pool as rp
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch):
    monkeypatch.setattr(rp.time, "sleep", lambda *_a, **_k: None)


def _setup_creds(monkeypatch, n=1):
    for i in range(1, n + 1):
        suffix = "" if i == 1 else f"_{i}"
        monkeypatch.setenv(f"GEMINI_TEXT_API_KEY{suffix}", f"key-{i}")
        monkeypatch.setenv(f"GEMINI_TEXT_API_BASE{suffix}", f"https://relay-{i}.example")


class _FakeModels:
    def __init__(self, resp_text=None, raise_exc=None):
        self._resp_text = resp_text
        self._raise_exc = raise_exc
        self.calls = 0

    def generate_content(self, **kwargs):
        self.calls += 1
        if self._raise_exc is not None:
            raise self._raise_exc
        return type("Resp", (), {"text": self._resp_text})()


class _FakeClient:
    def __init__(self, models):
        self.models = models


def test_analyze_success(monkeypatch):
    _setup_creds(monkeypatch)
    models = _FakeModels(resp_text='{"a": 1}')
    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(models))

    result = gt.analyze(None, "prompt", {"type": "OBJECT"})
    assert result == {"a": 1}


def test_analyze_no_text_raises_generation_error(monkeypatch):
    _setup_creds(monkeypatch)
    models = _FakeModels(resp_text=None)
    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(models))

    with pytest.raises(AIGenerationError):
        gt.analyze(None, "prompt", {"type": "OBJECT"})


def test_analyze_invalid_json_raises_generation_error(monkeypatch):
    _setup_creds(monkeypatch)
    models = _FakeModels(resp_text="not json")
    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(models))

    with pytest.raises(AIGenerationError):
        gt.analyze(None, "prompt", {"type": "OBJECT"})


def test_analyze_moderation_blocked(monkeypatch):
    _setup_creds(monkeypatch)
    models = _FakeModels(raise_exc=RuntimeError("blocked by safety system"))
    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(models))

    with pytest.raises(ModerationBlocked):
        gt.analyze(None, "prompt", {"type": "OBJECT"})


def test_analyze_credential_rotation(monkeypatch):
    _setup_creds(monkeypatch, n=2)
    calls = {"n": 0}

    class SwitchingModels:
        def generate_content(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("timeout on relay 1")
            return type("Resp", (), {"text": '{"ok": true}'})()

    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(SwitchingModels()))

    result = gt.analyze(None, "prompt", {"type": "OBJECT"})
    assert result == {"ok": True}
    assert calls["n"] == 2


def test_analyze_model_override(monkeypatch):
    _setup_creds(monkeypatch)
    captured = {}

    class RecordingModels:
        def generate_content(self, **kwargs):
            captured["model"] = kwargs.get("model")
            return type("Resp", (), {"text": '{"a": 1}'})()

    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(RecordingModels()))

    gt.analyze(None, "prompt", {"type": "OBJECT"}, model="custom-model")
    assert captured["model"] == "custom-model"


def test_gemini_25_model_uses_thinking_budget_not_level(monkeypatch):
    """gemini-2.5-* 不支持 thinking_level，带上会让中转站直接 400。"""
    _setup_creds(monkeypatch)
    captured = {}

    class RecordingModels:
        def generate_content(self, **kwargs):
            captured["config"] = kwargs.get("config")
            return type("Resp", (), {"text": '{"a": 1}'})()

    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(RecordingModels()))
    gt.analyze(None, "prompt", {"type": "OBJECT"}, model="gemini-2.5-flash")

    thinking = captured["config"].thinking_config
    assert thinking.thinking_level is None
    assert thinking.thinking_budget == 1024


def test_gemini_3_model_keeps_thinking_level_low(monkeypatch):
    """Gemini 3.x 继续用 thinking_level=low，且不能同时带 thinking_budget。"""
    _setup_creds(monkeypatch)
    captured = {}

    class RecordingModels:
        def generate_content(self, **kwargs):
            captured["config"] = kwargs.get("config")
            return type("Resp", (), {"text": '{"a": 1}'})()

    monkeypatch.setattr(gt, "_client_for", lambda cred: _FakeClient(RecordingModels()))
    gt.analyze(None, "prompt", {"type": "OBJECT"}, model="gemini-3.5-flash")

    thinking = captured["config"].thinking_config
    level = getattr(thinking.thinking_level, "value", thinking.thinking_level)
    assert str(level).upper() == "LOW"
    assert thinking.thinking_budget is None
