"""core/ai_providers/gemini_image.py 的中转客户端构造/尺寸映射/轮换/退化测试。"""
import io

import pytest
from PIL import Image

from core.ai_providers import gemini_image as gi
from core.ai_providers import relay_pool as rp
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


@pytest.fixture(autouse=True)
def _no_real_sleep(monkeypatch):
    monkeypatch.setattr(rp.time, "sleep", lambda *_a, **_k: None)


def _setup_creds(monkeypatch, n=1):
    for i in range(1, n + 1):
        suffix = "" if i == 1 else f"_{i}"
        monkeypatch.setenv(f"GEMINI_IMAGE_API_KEY{suffix}", f"key-{i}")
        monkeypatch.setenv(f"GEMINI_IMAGE_API_BASE{suffix}", f"https://relay-{i}.example")


# ---------------------------------------------------------------------------
# 尺寸映射（沿用既有验证逻辑）
# ---------------------------------------------------------------------------


def test_pick_aspect_ratio():
    assert gi._pick_aspect_ratio(1290, 2796) == "9:16"
    assert gi._pick_aspect_ratio(1000, 1000) == "1:1"


def test_pick_image_size_capped_by_config(monkeypatch):
    monkeypatch.setattr(gi.config, "GEMINI_IMAGE_MAX_TIER", "1K")
    assert gi._pick_image_size(2000, 2000) == "1K"
    monkeypatch.setattr(gi.config, "GEMINI_IMAGE_MAX_TIER", "4K")
    assert gi._pick_image_size(3000, 3000) == "4K"


def test_target_to_gemini():
    aspect, tier = gi._target_to_gemini(1290, 2796)
    assert aspect == "9:16"
    assert tier in ("1K", "2K", "4K")


# ---------------------------------------------------------------------------
# _client_for：中转构造方式
# ---------------------------------------------------------------------------


def test_client_for_uses_relay_not_vertex(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    fake_genai = type("M", (), {"Client": FakeClient})
    monkeypatch.setitem(__import__("sys").modules, "google.genai", fake_genai)
    # _client_for does `from google import genai` — patch the actually-imported module instead.
    import google

    monkeypatch.setattr(google, "genai", fake_genai, raising=False)

    cred = rp.RelayCredential(api_key="the-key", api_base="https://relay.example")
    gi._client_for(cred)
    assert captured["api_key"] == "the-key"
    assert captured["http_options"].base_url == "https://relay.example"


def test_client_for_uses_gemini_timeout_ms(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    import google

    monkeypatch.setattr(google, "genai", type("M", (), {"Client": FakeClient}), raising=False)
    monkeypatch.setattr(gi.config, "GEMINI_TIMEOUT", 600.0)
    cred = rp.RelayCredential(api_key="the-key", api_base="https://relay.example")
    gi._client_for(cred)
    assert captured["http_options"].timeout == 600_000


def test_client_for_strips_openai_v1_suffix(monkeypatch):
    captured = {}

    class FakeClient:
        def __init__(self, **kwargs):
            captured.update(kwargs)

    fake_genai = type("M", (), {"Client": FakeClient})
    import google

    monkeypatch.setattr(google, "genai", fake_genai, raising=False)

    cred = rp.RelayCredential(api_key="the-key", api_base="https://api.aaai.vip/v1")
    gi._client_for(cred)
    assert captured["http_options"].base_url == "https://api.aaai.vip"


# ---------------------------------------------------------------------------
# generate / generate_many：站内轮换、moderation、并发聚合
# ---------------------------------------------------------------------------


def _fake_resp_with_image(data: bytes = b"pngbytes"):
    part = type("Part", (), {"inline_data": type("Inline", (), {"data": data})()})()
    content = type("Content", (), {"parts": [part]})()
    cand = type("Cand", (), {"content": content, "finish_reason": "STOP"})()
    return type("Resp", (), {"candidates": [cand], "prompt_feedback": None})()


def _fake_resp_blocked():
    cand = type("Cand", (), {"content": None, "finish_reason": "SAFETY"})()
    return type("Resp", (), {"candidates": [cand], "prompt_feedback": None})()


def _png_bytes(w=64, h=64):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), (10, 20, 30)).save(buf, format="PNG")
    return buf.getvalue()


def test_generate_omits_image_harm_categories(monkeypatch):
    """真正发到中转站的 GenerateContentConfig 不得含 IMAGE_* 安全类别。"""
    _setup_creds(monkeypatch)
    captured = {}

    class FakeModels:
        def generate_content(self, **kwargs):
            captured["config"] = kwargs["config"]
            return _fake_resp_with_image(_png_bytes())

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(gi, "_client_for", lambda cred: FakeClient())
    gi.generate("prompt", (64, 64))
    names = [
        gi._enum_name(s.category)
        for s in (captured["config"].safety_settings or [])
    ]
    assert names
    assert all("IMAGE" not in n for n in names)
    assert "HARM_CATEGORY_IMAGE_HATE" not in names


def test_generate_credential_rotation(monkeypatch):
    _setup_creds(monkeypatch, n=2)
    calls = {"n": 0}

    class FakeModels:
        def generate_content(self, **kwargs):
            calls["n"] += 1
            if calls["n"] == 1:
                raise RuntimeError("relay 1 down")
            return _fake_resp_with_image(_png_bytes())

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(gi, "_client_for", lambda cred: FakeClient())

    data = gi.generate("prompt", (64, 64))
    assert calls["n"] == 2
    im = Image.open(io.BytesIO(data))
    assert im.size == (64, 64)


def test_generate_moderation_blocked(monkeypatch):
    _setup_creds(monkeypatch)

    class FakeModels:
        def generate_content(self, **kwargs):
            return _fake_resp_blocked()

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(gi, "_client_for", lambda cred: FakeClient())

    with pytest.raises(ModerationBlocked):
        gi.generate("prompt", (64, 64))


def test_generate_many_aggregates_and_resizes(monkeypatch):
    _setup_creds(monkeypatch)

    class FakeModels:
        def generate_content(self, **kwargs):
            return _fake_resp_with_image(_png_bytes(100, 100))

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(gi, "_client_for", lambda cred: FakeClient())

    items = gi.generate_many("prompt", (64, 64), n=3)
    assert len(items) == 3
    for b in items:
        im = Image.open(io.BytesIO(b))
        assert im.size == (64, 64)


def test_generate_many_all_fail_raises(monkeypatch):
    _setup_creds(monkeypatch)

    class FakeModels:
        def generate_content(self, **kwargs):
            raise RuntimeError("always down")

    class FakeClient:
        def __init__(self, **kwargs):
            self.models = FakeModels()

    monkeypatch.setattr(gi, "_client_for", lambda cred: FakeClient())

    with pytest.raises(AIGenerationError):
        gi.generate_many("prompt", (64, 64), n=2)
