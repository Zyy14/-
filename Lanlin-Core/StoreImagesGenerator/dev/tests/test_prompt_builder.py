"""prompt_builder / openai_image_client 黑名单接入单测（plan 78）。

覆盖：
- pick_model_refs 剔除黑名单路径，永不抽中（含池不足回退补齐时也不复活黑名单图）。
- OpenAI moderation 命中时仅对 picked[0] 调 record_moderation_hit 一次；
  网关/网络错误（AIGenerationError）不计数。

189 迁移：_openai_generate_corner_model 底层改走
core.ai_providers.openai_image.generate_many，原先桩 `oic._request_once` 的两个
用例改为桩 `oic.openai_image.generate_many`，抛 ModerationBlocked / AIGenerationError
表达同一对失败语义（详见 tests/test_openai_corner_slow_retry.py 的等价覆盖）。
"""
from __future__ import annotations

import random
from unittest import mock

import pytest

import core.prompt_builder as pb
import core.openai_image_client as oic
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


# ---------- pick_model_refs 剔除黑名单 ----------

def test_pick_model_ref_skips_blacklisted_slot(monkeypatch):
    """固定轮换也要跳过黑名单；池里还有可用图时不能抽中被拉黑的那张。"""
    pool = [f"/m/{i}.png" for i in range(3)]
    monkeypatch.setattr(pb, "_model_refs", lambda gender="female": list(pool))
    monkeypatch.setattr(pb, "_gender_for_index", lambda index: "female")
    monkeypatch.setattr("core.model_blacklist.blacklisted_refs", lambda: {"/m/0.png"})
    # index=1, variant=0 原本落在 /m/0.png。
    assert pb._pick_model_ref(1, 0) == "/m/1.png"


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
    monkeypatch.setattr(oic.config, "CORNER_MODEL_REF_COUNT", 2, raising=False)


def test_moderation_hit_counts_only_picked0(monkeypatch, tmp_path, _key_set):
    from PIL import Image

    a = tmp_path / "female_a.png"
    b = tmp_path / "female_b.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(a)
    Image.new("RGB", (16, 16), (2, 2, 2)).save(b)
    refs = [str(a), str(b)]

    monkeypatch.setattr(oic, "_build_corner_model_prompt", lambda *args, **kw: "PROMPT")

    def _boom(*args, **kw):
        raise ModerationBlocked("AI 生成被内容安全策略拦截：your request was rejected")

    monkeypatch.setattr(oic.openai_image, "generate_many", _boom)

    with mock.patch("core.model_blacklist.record_moderation_hit") as rec:
        out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1}, max_retries=1)
    assert out is None
    rec.assert_called_once_with(str(a))  # 只对主选 picked[0] 计数一次


def test_gateway_error_not_counted(monkeypatch, tmp_path, _key_set):
    from PIL import Image

    a = tmp_path / "female_a.png"
    Image.new("RGB", (16, 16), (1, 1, 1)).save(a)
    monkeypatch.setattr(oic, "_build_corner_model_prompt", lambda *args, **kw: "PROMPT")

    def _conn_err(*args, **kw):
        raise AIGenerationError("连接失败：全部凭据/池耗尽")

    monkeypatch.setattr(oic.openai_image, "generate_many", _conn_err)

    with mock.patch("core.model_blacklist.record_moderation_hit") as rec:
        out = oic._openai_generate_corner_model([str(a)], {"name": "P"}, {"index": 1}, max_retries=0)
    assert out is None
    rec.assert_not_called()  # 网关错误不计数


# ---------- 生图 safety_settings：中转站不认图像专用 HarmCategory ----------

def test_loosest_safety_settings_omits_image_categories():
    """aaai 等中转站 protobuf 不认 HARM_CATEGORY_IMAGE_*，带上会 400。

    只发 4 个通用文本类别；图像专用类别必须排除。
    """
    settings = pb._loosest_safety_settings()
    names = [getattr(s.category, "name", str(s.category)) for s in settings]
    assert names
    assert all("IMAGE" not in n for n in names)
    assert "HARM_CATEGORY_HATE_SPEECH" in names
    assert "HARM_CATEGORY_IMAGE_HATE" not in names
