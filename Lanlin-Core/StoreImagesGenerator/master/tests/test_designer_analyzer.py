"""core/designer/analyzer.py 单测：分析成功解析 dict / AI 不可用时按异常类型区分
错误提示（197 迁移新增——此前全仓库唯一未接入任何降级重试的分析点，也没有任何
测试覆盖，见 `grep -rln "designer.analyzer|designer_analyzer|analyze_reference_image"
tests/` 零命中）。

底层已改走 core.ai_providers.fallback.analyze_with_fallback，mock 直接
monkeypatch analyzer.analyze_with_fallback。
"""
from __future__ import annotations

import pytest
from PIL import Image

import core.designer.analyzer as analyzer
from core.ai_providers.errors import AIGenerationError, ModerationBlocked


def _img():
    return Image.new("RGB", (8, 8), (10, 20, 30))


def test_analyze_success_returns_parsed_dict(monkeypatch):
    """分析成功：直接返回 analyze_with_fallback 给的结构化 dict。"""
    captured = {}

    def fake(images, prompt, schema, *, model=None, prefer=None):
        captured["images"] = images
        captured["prompt"] = prompt
        captured["schema"] = schema
        captured["model"] = model
        captured["prefer"] = prefer
        return {"style": "极简", "colors": ["#FFFFFF", "#111111"]}

    monkeypatch.setattr(analyzer, "analyze_with_fallback", fake)
    result = analyzer.analyze_reference_image(_img())

    assert result == {"style": "极简", "colors": ["#FFFFFF", "#111111"]}
    assert captured["images"] is not None
    assert captured["schema"]["type"] == "OBJECT"
    assert "initial_prompt" in (captured["schema"].get("properties") or {})
    assert captured["prefer"] == "openai"
    assert captured["model"] == "gpt-5.6-sol"
    # system_prompt + user_prompt 拼成一段 prompt。
    assert "请分析这张商店图并按指定格式输出 JSON" in captured["prompt"]


def test_analyze_passes_config_override_model_and_system_prompt(monkeypatch):
    captured = {}

    def fake(images, prompt, schema, *, model=None, prefer=None):
        captured["model"] = model
        captured["prompt"] = prompt
        return {"initial_prompt": "ok"}

    monkeypatch.setattr(analyzer, "analyze_with_fallback", fake)
    analyzer.analyze_reference_image(
        _img(),
        config_override={"system_prompt": "CUSTOM_SYSTEM_PROMPT", "model": "gemini-3.5-flash"},
    )
    assert captured["model"] == "gemini-3.5-flash"
    assert "CUSTOM_SYSTEM_PROMPT" in captured["prompt"]


def test_analysis_has_content_rejects_empty_and_error():
    assert analyzer.analysis_has_content({}) is False
    assert analyzer.analysis_has_content({"error": "失败"}) is False
    assert analyzer.analysis_has_content({"initial_prompt": "  "}) is False
    assert analyzer.analysis_has_content({"initial_prompt": "layout"}) is True
    assert analyzer.analysis_has_content({"analysis": {"person_present": False}}) is True


def test_analyze_empty_object_is_not_success(monkeypatch):
    """模型返回空 {} 不能当成功，必须抛错让调用方标失败。"""
    monkeypatch.setattr(analyzer, "analyze_with_fallback", lambda *a, **k: {})
    with pytest.raises(RuntimeError, match="分析结果为空"):
        analyzer.analyze_reference_image(_img())


def test_analyze_moderation_blocked_raises_runtime_error_with_hint(monkeypatch):
    """被内容安全策略拦截 → RuntimeError，提示区分于"暂不可用"。"""
    def _boom(*a, **k):
        raise ModerationBlocked("内容审核未通过")

    monkeypatch.setattr(analyzer, "analyze_with_fallback", _boom)
    with pytest.raises(RuntimeError, match="内容安全策略拦截"):
        analyzer.analyze_reference_image(_img())


def test_analyze_generation_error_raises_runtime_error_with_hint(monkeypatch):
    """全站调用失败（AIGenerationError）→ RuntimeError，提示"暂不可用"。"""
    def _boom(*a, **k):
        raise AIGenerationError("全部中转站均失败")

    monkeypatch.setattr(analyzer, "analyze_with_fallback", _boom)
    with pytest.raises(RuntimeError, match="暂不可用"):
        analyzer.analyze_reference_image(_img())


def test_load_analysis_config_default_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(analyzer, "_CONFIG_PATH", tmp_path / "no_such.json")
    cfg = analyzer.load_analysis_config()
    assert cfg["model"] == "gpt-5.6-sol"
    assert "system_prompt" in cfg


def test_save_then_load_analysis_config_roundtrip(tmp_path, monkeypatch):
    path = tmp_path / "cfg.json"
    monkeypatch.setattr(analyzer, "_CONFIG_PATH", path)
    analyzer.save_analysis_config({"system_prompt": "X", "model": "m", "temperature": 0.5})
    assert path.exists()
    cfg = analyzer.load_analysis_config()
    assert cfg == {"system_prompt": "X", "model": "m", "temperature": 0.5}


def test_shipped_analysis_prompt_keeps_layout_and_forbids_concrete_product_facts():
    """分析稿只许把五类写成「换成当前产品的」，否则发布检查会判 prompt_locked。"""
    prompt = analyzer.load_analysis_config()["system_prompt"]
    for sentence in (
        "Replace the background theme with the current product's theme.",
        "Replace the title copy with the current product's copy.",
        "Replace the clothing, props, and actions with the current product's styling.",
        "Replace what the decorations depict with the current product's decorations.",
        "Replace the brand colors with the current product's brand colors.",
    ):
        assert sentence in prompt
    assert "1290×2796" in prompt
    assert "不要写出任何具体词" in prompt or "不写具体词" in prompt
    assert "不要点名" in prompt or "都算写死" in prompt
    assert "另编" in prompt
