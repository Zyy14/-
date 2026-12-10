"""core/ai_providers/openai_text.py 的 schema 转译 / Structured Outputs 调用测试。"""
import httpx
import pytest
from PIL import Image

from core.ai_providers import openai_text as ot
from core.ai_providers import relay_pool as rp
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch):
    monkeypatch.setattr(rp.time, "sleep", lambda *_a, **_k: None)


def _setup_creds(monkeypatch):
    monkeypatch.setenv("OPENAI_TEXT_API_KEY", "text-key")
    monkeypatch.setenv("OPENAI_TEXT_API_BASE", "https://relay.example")
    monkeypatch.setattr(ot.config, "OPENAI_TEXT_MODEL", "gpt-4o-mini")


# ---------------------------------------------------------------------------
# _translate_schema
# ---------------------------------------------------------------------------


def test_translate_schema_basic_and_nested():
    schema = {
        "type": "OBJECT",
        "properties": {
            "x": {"type": "STRING"},
            "items": {"type": "ARRAY", "items": {"type": "NUMBER"}},
        },
        "required": ["x"],
    }
    translated = ot._translate_schema(schema)
    assert translated["type"] == "object"
    assert translated["properties"]["x"]["type"] == "string"
    assert translated["properties"]["items"]["type"] == "array"
    assert translated["properties"]["items"]["items"]["type"] == "number"
    assert translated["required"] == ["x"]  # 字段名不变


# ---------------------------------------------------------------------------
# analyze
# ---------------------------------------------------------------------------


def _fake_success_response():
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": '{"ok": true}'}}]},
        request=httpx.Request("POST", "http://x"),
    )


def test_analyze_success(monkeypatch):
    _setup_creds(monkeypatch)
    monkeypatch.setattr(httpx.Client, "post", lambda self, *a, **k: _fake_success_response())

    result = ot.analyze(None, "prompt", {"type": "OBJECT"})
    assert result == {"ok": True}


def test_analyze_model_not_configured_raises_without_request(monkeypatch):
    monkeypatch.setenv("OPENAI_TEXT_API_KEY", "text-key")
    monkeypatch.setenv("OPENAI_TEXT_API_BASE", "https://relay.example")
    monkeypatch.setattr(ot.config, "OPENAI_TEXT_MODEL", "")

    called = {"n": 0}
    monkeypatch.setattr(
        httpx.Client, "post",
        lambda self, *a, **k: called.__setitem__("n", called["n"] + 1),
    )

    with pytest.raises(AIGenerationError):
        ot.analyze(None, "prompt", {"type": "OBJECT"})
    assert called["n"] == 0


def test_analyze_credential_rotation_and_moderation(monkeypatch):
    _setup_creds(monkeypatch)
    monkeypatch.setenv("OPENAI_TEXT_API_KEY_2", "text-key-2")

    calls = {"n": 0}

    def fake_post(self, url, headers=None, **kwargs):
        calls["n"] += 1
        if calls["n"] == 1:
            return httpx.Response(500, text="gateway error", request=httpx.Request("POST", url))
        return _fake_success_response()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    result = ot.analyze(None, "prompt", {"type": "OBJECT"})
    assert result == {"ok": True}
    assert calls["n"] == 2


def test_analyze_moderation_blocked(monkeypatch):
    _setup_creds(monkeypatch)

    def fake_post(self, url, headers=None, **kwargs):
        return httpx.Response(400, text="moderation_blocked: nope", request=httpx.Request("POST", url))

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    with pytest.raises(ModerationBlocked):
        ot.analyze(None, "prompt", {"type": "OBJECT"})


def test_open_object_schema_uses_json_object_not_strict_schema(monkeypatch):
    """无 properties 的裸 OBJECT：OpenAI strict json_schema 会 400。"""
    _setup_creds(monkeypatch)
    captured = {}

    def fake_post(self, url, headers=None, json=None, **kwargs):
        captured["json"] = json
        return _fake_success_response()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    ot.analyze(None, "prompt", {"type": "OBJECT"})
    assert captured["json"]["response_format"] == {"type": "json_object"}


def test_structured_schema_still_uses_strict_json_schema(monkeypatch):
    _setup_creds(monkeypatch)
    captured = {}

    def fake_post(self, url, headers=None, json=None, **kwargs):
        captured["json"] = json
        return _fake_success_response()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    ot.analyze(
        None,
        "prompt",
        {"type": "OBJECT", "properties": {"text": {"type": "STRING"}}, "required": ["text"]},
    )
    fmt = captured["json"]["response_format"]
    assert fmt["type"] == "json_schema"
    assert fmt["json_schema"]["strict"] is True
    assert fmt["json_schema"]["schema"]["properties"]["text"]["type"] == "string"


def test_analyze_multi_image_count_in_messages(monkeypatch):
    _setup_creds(monkeypatch)
    captured = {}

    def fake_post(self, url, headers=None, json=None, **kwargs):
        captured["json"] = json
        return _fake_success_response()

    monkeypatch.setattr(httpx.Client, "post", fake_post)
    imgs = [Image.new("RGB", (8, 8)), Image.new("RGB", (8, 8))]
    ot.analyze(imgs, "prompt", {"type": "OBJECT"})
    content = captured["json"]["messages"][0]["content"]
    image_items = [c for c in content if c["type"] == "image_url"]
    assert len(image_items) == 2


def test_request_timeout_reads_openai_timeout_config(monkeypatch):
    monkeypatch.setattr(ot.config, "OPENAI_TIMEOUT", 600.0)
    timeout = ot._request_timeout()
    assert timeout.read == 600.0
    assert timeout.connect == 180.0
