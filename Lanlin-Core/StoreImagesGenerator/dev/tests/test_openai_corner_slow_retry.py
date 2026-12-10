"""角落模特 ChatGPT 后端单测（189 迁移后）。

189 迁移前：本文件覆盖的是 core/openai_image_client.py 自建的「秒级快重试 + 180s
慢重试轮」（plan 79）。该机制已随 _openai_generate_corner_model 改走
core.ai_providers.openai_image 统一入口而整体移除——凭据轮换/重试都下沉到
core/ai_providers/relay_pool.py 的 RelayPool（覆盖见
tests/test_ai_providers_relay_pool.py 与 tests/test_ai_providers_openai_image.py）。

本文件重新聚焦 _openai_generate_corner_model 这层薄壳自身的业务行为契约：
- 成功：落盘临时 PNG，路径存在。
- moderation 命中：返回 None，且只对 picked[0]（本页锚点）计一次 record_moderation_hit。
- 全部凭据/池耗尽（AIGenerationError）：返回 None，不计 moderation。
- 锚点张数随 CORNER_MODEL_REF_COUNT 截断，且以 PIL Image 形式转发给统一入口。

全程 mock core.ai_providers.openai_image.generate_many，不触发真实网络。
"""
from __future__ import annotations

from pathlib import Path

import pytest

import config
import core.model_blacklist as bl
import core.openai_image_client as oic
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


@pytest.fixture
def refs(tmp_path):
    """造三张真实存在的参考图文件（真图，供 PIL 打开转发）。"""
    from PIL import Image

    paths = []
    for i, color in enumerate([(200, 150, 150), (150, 200, 150), (150, 150, 200)]):
        p = tmp_path / f"female_0{i + 1}.png"
        Image.new("RGB", (32, 32), color).save(p)
        paths.append(str(p))
    return paths


@pytest.fixture
def cfg(monkeypatch):
    monkeypatch.setattr(config, "CORNER_MODEL_REF_COUNT", 2, raising=False)


def test_success_writes_temp_png(cfg, refs, monkeypatch, tmp_path):
    from PIL import Image
    import io

    buf = io.BytesIO()
    Image.new("RGBA", (8, 8), (10, 20, 30, 255)).save(buf, format="PNG")
    png = buf.getvalue()

    monkeypatch.setattr(oic.openai_image, "generate_many", lambda *a, **k: [png])

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is not None
    assert Path(out).exists()
    assert Path(out).read_bytes() == png
    Path(out).unlink(missing_ok=True)


def test_moderation_blocked_returns_none_counts_picked0(cfg, refs, monkeypatch):
    """moderation 命中：返回 None，只对 picked[0]（本页锚点）计一次。"""
    hits: list[str] = []
    monkeypatch.setattr(bl, "record_moderation_hit", lambda ref: hits.append(ref))

    def _boom(*a, **k):
        raise ModerationBlocked("AI 生成被内容安全策略拦截：safety_violations=[sexual]")

    monkeypatch.setattr(oic.openai_image, "generate_many", _boom)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is None
    assert hits == [refs[0]]


def test_provider_exhausted_returns_none_no_moderation_count(cfg, refs, monkeypatch):
    """全部凭据/池耗尽（非 moderation）：返回 None，不计 moderation。"""
    hits: list[str] = []
    monkeypatch.setattr(bl, "record_moderation_hit", lambda ref: hits.append(ref))

    def _boom(*a, **k):
        raise AIGenerationError("未配置任何中转站凭据")

    monkeypatch.setattr(oic.openai_image, "generate_many", _boom)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is None
    assert hits == []


def test_ref_count_configurable(refs, monkeypatch):
    """喂给统一入口的锚点张数随 CORNER_MODEL_REF_COUNT 截断。"""
    monkeypatch.setattr(config, "CORNER_MODEL_REF_COUNT", 3, raising=False)
    captured = {}

    def _fake(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1, fit="stretch"):
        captured["n_refs"] = len(ref_images or [])
        captured["fit"] = fit
        return [b"\x89PNG\r\n\x1a\n"]

    monkeypatch.setattr(oic.openai_image, "generate_many", _fake)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is not None
    assert captured["n_refs"] == 3
    assert captured["fit"] == "cover"
    Path(out).unlink(missing_ok=True)


def test_ref_count_default_two(refs, monkeypatch):
    """缺省 CORNER_MODEL_REF_COUNT=2 时锚点仍为 2 张（零漂移）。"""
    monkeypatch.setattr(config, "CORNER_MODEL_REF_COUNT", 2, raising=False)
    captured = {}

    def _fake(prompt, target_wh, *, ref_images=None, ref_bg=None, n=1, fit="stretch"):
        captured["n_refs"] = len(ref_images or [])
        return [b"\x89PNG\r\n\x1a\n"]

    monkeypatch.setattr(oic.openai_image, "generate_many", _fake)

    out = oic._openai_generate_corner_model(refs, {"name": "P"}, {"index": 1})
    assert out is not None
    assert captured["n_refs"] == 2
    Path(out).unlink(missing_ok=True)
