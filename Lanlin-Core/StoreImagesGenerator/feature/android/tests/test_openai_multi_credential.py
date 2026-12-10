"""ChatGPT Image 多凭据「连续失败即切换 key/base」单测。

覆盖：
- _resolve_credentials：主凭据恒在首位；KEY_2/3 非空才纳入；BASE_N 空时沿用主 base。
- 角落模特：第 1 对快重试耗尽即切第 2 对，第 2 对成功；切换发生在 180s 慢重试之前。
- 角落模特：三对全失败后才等 180s 进入下一慢重试轮。
- 角落模特：moderation 命中立即停止，不切换、不等待。
- 模特工坊：第 1 对连续失败切第 2 对成功；三对全失败返回 []。

全程 mock，不触发真实网络；time.sleep 打桩记录等待秒数。
"""
from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

import config
import core.openai_image_client as oic


@pytest.fixture
def three_creds(monkeypatch):
    """配齐三对凭据（不同 base）。"""
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "key1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE", "https://b1/v1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_2", "key2")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE_2", "https://b2/v1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_3", "key3")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE_3", "https://b3/v1")
    monkeypatch.setattr(config, "CORNER_MODEL_SLOW_RETRY", 3)
    monkeypatch.setattr(config, "CORNER_MODEL_SLOW_RETRY_WAIT", 180.0)
    monkeypatch.setattr(config, "CORNER_MODEL_REF_COUNT", 2)


@pytest.fixture
def refs(tmp_path):
    a = tmp_path / "female_01.png"
    b = tmp_path / "female_02.png"
    a.write_bytes(b"x")
    b.write_bytes(b"y")
    return [str(a), str(b)]


@pytest.fixture
def sleeps(monkeypatch):
    calls: list[float] = []
    monkeypatch.setattr(oic.time, "sleep", lambda s: calls.append(s))
    return calls


# ---------- _resolve_credentials ----------

def test_resolve_only_primary(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "k1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE", "https://b1/v1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_2", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_3", "")
    assert oic._resolve_credentials() == [("k1", "https://b1/v1")]


def test_resolve_no_key_empty(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_2", "k2")
    # 主 key 空 → 第 1 对不纳入；但 KEY_2 仍纳入（base 沿用主 base）
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE", "https://b1/v1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE_2", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_3", "")
    assert oic._resolve_credentials() == [("k2", "https://b1/v1")]


def test_resolve_base_n_falls_back_to_primary(monkeypatch):
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "k1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE", "https://main/v1")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_2", "k2")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE_2", "")  # 空 → 沿用主 base
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_3", "")
    assert oic._resolve_credentials() == [
        ("k1", "https://main/v1"),
        ("k2", "https://main/v1"),
    ]


def test_resolve_all_three_ordered(three_creds):
    assert oic._resolve_credentials() == [
        ("key1", "https://b1/v1"),
        ("key2", "https://b2/v1"),
        ("key3", "https://b3/v1"),
    ]


# ---------- 角落模特：连续失败即切换 ----------

def test_corner_switches_to_second_cred_before_slow_wait(three_creds, sleeps, refs, monkeypatch):
    """第 1 对快重试耗尽 → 立刻用第 2 对（无 180s 等待），第 2 对成功。"""
    png = b"\x89PNG\r\n\x1a\n"
    seen_keys: list[str] = []

    def _fake(prompt, model_refs, size=None, background="opaque", api_key=None, api_base=None):
        seen_keys.append(api_key)
        if api_key == "key1":
            raise RuntimeError("HTTP 524: gateway timeout")
        return png

    monkeypatch.setattr(oic, "_request_once", _fake)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is not None and Path(out).exists()
    # 第 1 对被快重试 3 次后切到第 2 对，第 2 对首发即成功。
    assert seen_keys[:3] == ["key1", "key1", "key1"]
    assert seen_keys[3] == "key2"
    # 切换发生在慢重试等待之前：没有 180s 等待。
    assert 180.0 not in sleeps
    Path(out).unlink(missing_ok=True)


def test_corner_all_creds_fail_then_slow_wait(three_creds, sleeps, refs, monkeypatch):
    """三对都失败 → 才等 180s 进入下一慢重试轮；共 2 次 180s（3 轮）。"""
    def _boom(*a, **k):
        raise RuntimeError("HTTP 524: gateway timeout")

    monkeypatch.setattr(oic, "_request_once", _boom)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is None
    slow_waits = [s for s in sleeps if s == 180.0]
    assert len(slow_waits) == 2  # 3 轮，轮间 2 次等待


def test_corner_moderation_stops_no_switch(three_creds, sleeps, refs, monkeypatch):
    """moderation 命中：立即停止，不切换凭据、不慢重试等待。"""
    import core.model_blacklist as bl
    monkeypatch.setattr(bl, "record_moderation_hit", lambda ref: None)
    seen_keys: list[str] = []

    def _blocked(prompt, model_refs, size=None, background="opaque", api_key=None, api_base=None):
        seen_keys.append(api_key)
        raise RuntimeError("moderation_blocked: safety system rejected")

    monkeypatch.setattr(oic, "_request_once", _blocked)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is None
    # 只用第 1 对（首发即 moderation），未切换到 key2/key3。
    assert set(seen_keys) == {"key1"}
    assert 180.0 not in sleeps


# ---------- 模特工坊：连续失败即切换 ----------

def _fake_client_factory(fail_keys: set[str], seen: list[str], b64_png: str):
    class FakeResp:
        def __init__(self, ok):
            self.status_code = 200 if ok else 500
            self.text = "" if ok else "gateway error"
            self.headers = {"content-type": "application/json"}
            self.content = b"x"
            self._ok = ok

        def json(self):
            return {"data": [{"b64_json": b64_png}]} if self._ok else {}

    class FakeClient:
        def __init__(self, *a, **k):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def post(self, url, headers=None, data=None, files=None):
            key = (headers or {}).get("Authorization", "").replace("Bearer ", "")
            seen.append(key)
            return FakeResp(key not in fail_keys)

    return FakeClient


def test_variants_switches_to_second_cred(three_creds, tmp_path, monkeypatch):
    import base64, io
    ref = tmp_path / "ref.png"
    Image.new("RGB", (32, 32), (200, 150, 150)).save(ref)
    buf = io.BytesIO()
    Image.new("RGBA", (8, 8), (1, 2, 3, 255)).save(buf, format="PNG")
    b64 = base64.b64encode(buf.getvalue()).decode()

    seen: list[str] = []
    monkeypatch.setattr(oic.httpx, "Client", _fake_client_factory({"key1"}, seen, b64))
    monkeypatch.setattr(oic.time, "sleep", lambda s: None)

    out = oic._openai_generate_model_variants(str(ref), "P", "1024x1024", n=1, max_retries=1)
    assert len(out) == 1
    # key1 快重试 2 次全失败后切 key2，key2 首发成功。
    assert seen[:2] == ["key1", "key1"]
    assert seen[2] == "key2"


def test_variants_all_creds_fail_returns_empty(three_creds, tmp_path, monkeypatch):
    ref = tmp_path / "ref.png"
    Image.new("RGB", (32, 32), (200, 150, 150)).save(ref)
    seen: list[str] = []
    monkeypatch.setattr(
        oic.httpx, "Client", _fake_client_factory({"key1", "key2", "key3"}, seen, "")
    )
    monkeypatch.setattr(oic.time, "sleep", lambda s: None)

    out = oic._openai_generate_model_variants(str(ref), "P", "1024x1024", n=1, max_retries=1)
    assert out == []
    # 三对都试过（每对 max_retries+1=2 次）。
    assert set(seen) == {"key1", "key2", "key3"}
