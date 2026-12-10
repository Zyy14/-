"""prompt_builder / openai_image_client 黑名单接入单测（plan 78）。

覆盖：
- pick_model_refs 剔除黑名单路径，永不抽中（含池不足回退补齐时也不复活黑名单图）。
- OpenAI moderation 命中时仅对 picked[0] 调 record_moderation_hit 一次；
  网关/网络错误（ConnectError）不计数。
"""
from __future__ import annotations

import random
from unittest import mock

import pytest

import core.prompt_builder as pb
import core.openai_image_client as oic


# ---------- pick_model_refs 剔除黑名单 ----------

def test_pick_model_refs_excludes_blacklist(monkeypatch):
    pool = [f"/m/{i}.png" for i in range(4)]
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": list(pool))
    monkeypatch.setattr(
        "core.model_blacklist.blacklisted_refs", lambda: {"/m/0.png", "/m/1.png"}
    )
    picks = pb.pick_model_refs("female", 2, rng=random.Random(0))
    assert len(picks) == 2
    assert "/m/0.png" not in picks and "/m/1.png" not in picks


def test_blacklist_not_resurrected_on_refill(monkeypatch):
    """池被拉黑到不足 n 张时，回退补齐也不复活黑名单图。"""
    pool = ["/m/0.png", "/m/1.png", "/m/2.png"]
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": list(pool))
    monkeypatch.setattr(
        "core.model_blacklist.blacklisted_refs", lambda: {"/m/0.png", "/m/1.png"}
    )
    picks = pb.pick_model_refs("female", 3, rng=random.Random(0))
    assert len(picks) == 3
    assert all(p == "/m/2.png" for p in picks)  # 唯一未拉黑的图，补齐可重复


def test_pick_model_refs_empty_blacklist_zero_drift(monkeypatch):
    pool = [f"/m/{i}.png" for i in range(5)]
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": list(pool))
    monkeypatch.setattr("core.model_blacklist.blacklisted_refs", lambda: set())
    picks = pb.pick_model_refs("female", 3, rng=random.Random(1))
    assert len(picks) == 3
    assert len(set(picks)) == 3


# ---------- OpenAI moderation 命中仅对 picked[0] 计数 ----------

@pytest.fixture
def _key_set(monkeypatch):
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY", "sk-test", raising=False)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY_2", "", raising=False)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_BASE_2", "", raising=False)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_KEY_3", "", raising=False)
    monkeypatch.setattr(oic.config, "OPENAI_IMAGE_API_BASE_3", "", raising=False)
    monkeypatch.setattr(oic.config, "CORNER_MODEL_REF_COUNT", 2, raising=False)
    monkeypatch.setattr(oic.config, "CORNER_MODEL_SLOW_RETRY", 1, raising=False)


def test_moderation_hit_counts_only_picked0(monkeypatch, tmp_path, _key_set):
    a = tmp_path / "female_a.png"
    b = tmp_path / "female_b.png"
    a.write_bytes(b"x")
    b.write_bytes(b"y")
    refs = [str(a), str(b)]

    monkeypatch.setattr(oic, "_build_corner_model_prompt", lambda *args, **kw: "PROMPT")

    def _boom(*args, **kw):
        raise RuntimeError("moderation_blocked: your request was rejected")

    monkeypatch.setattr(oic, "_request_once", _boom)

    with mock.patch("core.model_blacklist.record_moderation_hit") as rec:
        out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1}, max_retries=1)
    assert out is None
    rec.assert_called_once_with(str(a))  # 只对主选 picked[0] 计数一次


def test_gateway_error_not_counted(monkeypatch, tmp_path, _key_set):
    import httpx

    a = tmp_path / "female_a.png"
    a.write_bytes(b"x")
    monkeypatch.setattr(oic, "_build_corner_model_prompt", lambda *args, **kw: "PROMPT")

    def _conn_err(*args, **kw):
        raise httpx.ConnectError("connection refused")

    monkeypatch.setattr(oic, "_request_once", _conn_err)

    with mock.patch("core.model_blacklist.record_moderation_hit") as rec:
        out = oic._openai_generate_corner_model([str(a)], {"name": "P"}, {"index": 1}, max_retries=0)
    assert out is None
    rec.assert_not_called()  # 网关错误不计数
