"""背景图反推（194 迁移）：不再自己持有 Gemini client，改为
monkeypatch core.ai_providers.fallback.analyze_with_fallback。

（本模块此前无专属测试文件；改动的是推理流程本身，故新增覆盖，与
tests/test_title_style_infer.py 同构。）"""
from __future__ import annotations

import pytest
from PIL import Image

from core import bg_prompt_infer as inf
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


def _png_path(tmp_path, name="bg.png"):
    p = tmp_path / name
    Image.new("RGB", (32, 16), (40, 60, 120)).save(p, format="PNG")
    return str(p)


def test_infer_returns_label_and_fragment(tmp_path, monkeypatch):
    monkeypatch.setattr(
        inf, "analyze_with_fallback",
        lambda *a, **k: {"label": "冷调极简", "fragment": "cool blue gradient, soft ambient light"},
    )
    out = inf.infer_bg_prompt(_png_path(tmp_path))
    assert out["label"] == "冷调极简"
    assert "gradient" in out["fragment"]


def test_infer_passes_image_prompt_and_schema_with_gemini_preference(tmp_path, monkeypatch):
    captured = {}

    def fake(images, prompt, schema, *, prefer=None, **_k):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["prefer"] = prefer
        return {"label": "x", "fragment": "y"}

    monkeypatch.setattr(inf, "analyze_with_fallback", fake)
    inf.infer_bg_prompt(_png_path(tmp_path))

    assert isinstance(captured["images"], Image.Image)
    assert "color scheme" in captured["prompt"]
    assert captured["schema"] == inf._RESPONSE_SCHEMA
    assert captured["prefer"] == "gemini"


def test_infer_rejects_empty_fields(tmp_path, monkeypatch):
    monkeypatch.setattr(
        inf, "analyze_with_fallback",
        lambda *a, **k: {"label": "", "fragment": "x"},
    )
    with pytest.raises(RuntimeError, match="缺少"):
        inf.infer_bg_prompt(_png_path(tmp_path))


def test_infer_wraps_ai_generation_error_as_runtime_error(tmp_path, monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("全部中转站均失败")

    monkeypatch.setattr(inf, "analyze_with_fallback", _boom)
    with pytest.raises(RuntimeError, match="背景图反推调用失败"):
        inf.infer_bg_prompt(_png_path(tmp_path))


def test_infer_wraps_moderation_blocked_as_runtime_error(tmp_path, monkeypatch):
    def _boom(*a, **k):
        raise ModerationBlocked("内容审核未通过")

    monkeypatch.setattr(inf, "analyze_with_fallback", _boom)
    with pytest.raises(RuntimeError, match="背景图反推调用失败"):
        inf.infer_bg_prompt(_png_path(tmp_path))
