# tests/test_prompt_polish.py
"""prompt_polish 单测：空输入 ValueError / 正常路径走文本模型 / 凭据缺失或
全站调用失败/被拦截统一转 PolishUnavailable。

195 迁移：底层改走 core.ai_providers.fallback.analyze_with_fallback，不再自己
判断 config.GCP_PROJECT_ID / 持有 config.get_client()——mock 改为直接
monkeypatch pp.analyze_with_fallback。
"""
from __future__ import annotations

import pytest

import core.prompt_polish as pp
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


def test_polish_theme_empty_raises():
    with pytest.raises(ValueError):
        pp.polish_theme("   ")


def test_polish_base_empty_raises():
    with pytest.raises(ValueError):
        pp.polish_base("")


def test_polish_unavailable_when_all_credentials_fail(monkeypatch):
    """底层全站失败（AIGenerationError）→ 统一转 PolishUnavailable。"""
    def _boom(*a, **k):
        raise AIGenerationError("全部中转站均失败")

    monkeypatch.setattr(pp, "analyze_with_fallback", _boom)
    with pytest.raises(pp.PolishUnavailable):
        pp.polish_theme("海边白裙日落")


def test_polish_unavailable_when_moderation_blocked(monkeypatch):
    """被内容安全拦截（ModerationBlocked）同样转 PolishUnavailable（195 计划明确
    要求 `except AIClientError` 一并兜住，不单独放行）。"""
    def _boom(*a, **k):
        raise ModerationBlocked("内容审核未通过")

    monkeypatch.setattr(pp, "analyze_with_fallback", _boom)
    with pytest.raises(pp.PolishUnavailable):
        pp.polish_theme("海边白裙日落")


def test_polish_theme_returns_model_text(monkeypatch):
    """正常路径：调文本模型并返回去空白后的文本，且用了配置里的润色模型。"""
    import config
    monkeypatch.setattr(config, "PROMPT_POLISH_MODEL", "gemini-2.5-flash")

    captured = {}

    def fake(images, prompt, schema, *, model=None, prefer=None):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["model"] = model
        captured["prefer"] = prefer
        return {"text": "  At the beach in a flowing white dress, golden sunset light.  "}

    monkeypatch.setattr(pp, "analyze_with_fallback", fake)

    out = pp.polish_theme("海边白裙日落")
    assert out == "At the beach in a flowing white dress, golden sunset light."
    assert captured["images"] is None
    assert captured["model"] == "gemini-2.5-flash"
    assert captured["prefer"] == "gemini"
    assert captured["schema"] == pp._TEXT_SCHEMA
    # system + user 拼成单段 prompt 传入。
    assert pp._THEME_SYSTEM in captured["prompt"]
    assert "海边白裙日落" in captured["prompt"]


def test_polish_raises_when_no_text_returned(monkeypatch):
    """模型返回空文本时抛 RuntimeError（非 PolishUnavailable，属于「调用成功但无内容」）。"""
    monkeypatch.setattr(pp, "analyze_with_fallback", lambda *a, **k: {"text": ""})
    with pytest.raises(RuntimeError):
        pp.polish_base("some base prompt")


def test_polish_base_without_instruction_uses_base_system(monkeypatch):
    """无指令：走 _BASE_SYSTEM，user 内容就是原模板。"""
    captured = {}
    monkeypatch.setattr(
        pp, "analyze_with_fallback",
        lambda images, prompt, schema, **k: (captured.update(prompt=prompt), {"text": "OUT"})[1],
    )
    pp.polish_base("ORIGINAL BASE")
    assert pp._BASE_SYSTEM in captured["prompt"]
    assert "ORIGINAL BASE" in captured["prompt"]


def test_polish_base_with_instruction_uses_edit_system(monkeypatch):
    """有指令：走 _BASE_EDIT_SYSTEM，user 内容同时含原模板与中文修改要求。"""
    captured = {}
    monkeypatch.setattr(
        pp, "analyze_with_fallback",
        lambda images, prompt, schema, **k: (captured.update(prompt=prompt), {"text": "OUT"})[1],
    )
    pp.polish_base("ORIGINAL BASE", instruction="换成户外自然光")
    assert pp._BASE_EDIT_SYSTEM in captured["prompt"]
    assert "ORIGINAL BASE" in captured["prompt"]
    assert "换成户外自然光" in captured["prompt"]
