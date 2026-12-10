"""角落模特 ChatGPT 后端慢重试单测（plan 79）。

覆盖：
- 网关类错误（HTTP 524 等非 moderation）→ 按 CORNER_MODEL_SLOW_RETRY_WAIT 等待、
  最多 CORNER_MODEL_SLOW_RETRY 轮后返回 None（sleep 打桩避免真等 180s）。
- moderation 命中 → 立即返回 None、不进入慢重试等待、picked[0] 计数一次。
- 首轮网关失败、次轮成功 → 返回图路径。

全程 mock，不触发真实网络；time.sleep 打桩记录调用而不真等待。
"""
from __future__ import annotations

from pathlib import Path

import pytest

import config
import core.openai_image_client as oic
import core.model_blacklist as bl


@pytest.fixture
def refs(tmp_path):
    """造两张真实存在的参考图文件，使 picked 非空。"""
    a = tmp_path / "female_01.png"
    b = tmp_path / "female_02.png"
    a.write_bytes(b"x")
    b.write_bytes(b"y")
    return [str(a), str(b)]


@pytest.fixture
def slow_cfg(monkeypatch):
    """固定单凭据慢重试场景，不受本机额外凭据配置影响。"""
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "sk-test")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_2", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE_2", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY_3", "")
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_BASE_3", "")
    monkeypatch.setattr(config, "CORNER_MODEL_SLOW_RETRY", 3)
    monkeypatch.setattr(config, "CORNER_MODEL_SLOW_RETRY_WAIT", 180.0)
    monkeypatch.setattr(config, "CORNER_MODEL_REF_COUNT", 2)


@pytest.fixture
def sleeps(monkeypatch):
    """打桩 time.sleep，记录每次等待秒数、不真等待。"""
    calls: list[float] = []
    monkeypatch.setattr(oic.time, "sleep", lambda s: calls.append(s))
    return calls


def test_gateway_error_slow_retries_then_none(slow_cfg, sleeps, refs, monkeypatch):
    """网关错误：3 轮都失败，返回 None，轮间各等 180s（共 2 次）。"""
    def _boom(*a, **k):
        raise RuntimeError("HTTP 524: gateway timeout")

    monkeypatch.setattr(oic, "_request_once", _boom)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is None
    # 慢重试 3 轮，轮间等待 = 3 - 1 = 2 次，每次 180s。
    slow_waits = [s for s in sleeps if s == 180.0]
    assert len(slow_waits) == 2


def test_moderation_returns_immediately_no_wait(slow_cfg, sleeps, refs, monkeypatch):
    """moderation 命中：立即返回 None，不进入任何慢重试等待，picked[0] 计数一次。"""
    hits: list[str] = []
    monkeypatch.setattr(bl, "record_moderation_hit", lambda ref: hits.append(ref))

    def _blocked(*a, **k):
        raise RuntimeError("moderation_blocked: safety system rejected")

    monkeypatch.setattr(oic, "_request_once", _blocked)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is None
    # 不触发 180s 慢重试等待。
    assert 180.0 not in sleeps
    # 只对主选 picked[0] 计数一次。
    assert hits == [refs[0]]


def test_first_round_gateway_then_success(slow_cfg, sleeps, refs, monkeypatch, tmp_path):
    """首轮网关失败（快重试耗尽），次轮成功返回图路径。"""
    png = (
        b"\x89PNG\r\n\x1a\n"  # 占位 PNG 字节，函数只落盘不校验内容
    )
    state = {"round": 0, "calls": 0}

    def _flaky(*a, **k):
        state["calls"] += 1
        # 前 3 次调用（第 1 轮的 max_retries+1=3 次快重试）全失败，之后成功。
        if state["calls"] <= 3:
            raise RuntimeError("HTTP 503: auth_unavailable")
        return png

    monkeypatch.setattr(oic, "_request_once", _flaky)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is not None
    assert Path(out).exists()
    assert Path(out).read_bytes() == png
    # 首轮 3 次快重试耗尽 → 1 次 180s 慢重试等待 → 次轮成功。
    assert sleeps.count(180.0) == 1
    Path(out).unlink(missing_ok=True)


def test_no_api_key_returns_none(monkeypatch, refs):
    """未配置 key：直接返回 None，不重试。"""
    monkeypatch.setattr(config, "OPENAI_IMAGE_API_KEY", "")
    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is None
