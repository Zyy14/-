# tests/test_prompt_polish.py
"""prompt_polish 单测：未配 GCP 抛 PolishUnavailable / 空输入 ValueError / 正常路径走文本模型。"""
from __future__ import annotations

import pytest

import core.prompt_polish as pp


def test_polish_theme_empty_raises():
    with pytest.raises(ValueError):
        pp.polish_theme("   ")


def test_polish_base_empty_raises():
    with pytest.raises(ValueError):
        pp.polish_base("")


def test_polish_unavailable_without_gcp(monkeypatch):
    import config
    monkeypatch.setattr(config, "GCP_PROJECT_ID", "")
    with pytest.raises(pp.PolishUnavailable):
        pp.polish_theme("海边白裙日落")


def test_polish_theme_returns_model_text(monkeypatch):
    """配了 GCP 时调用文本模型并返回去空白后的文本。"""
    import config
    monkeypatch.setattr(config, "GCP_PROJECT_ID", "demo-proj")
    monkeypatch.setattr(config, "PROMPT_POLISH_MODEL", "gemini-2.5-flash")

    captured = {}

    class _Resp:
        text = "  At the beach in a flowing white dress, golden sunset light.  "

    class _Models:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return _Resp()

    class _Client:
        models = _Models()

    monkeypatch.setattr(config, "get_client", lambda: _Client())

    out = pp.polish_theme("海边白裙日落")
    assert out == "At the beach in a flowing white dress, golden sunset light."
    # 用了配置里的文本模型，且把用户主题作为 contents 传入
    assert captured["model"] == "gemini-2.5-flash"
    assert captured["contents"] == ["海边白裙日落"]


def test_polish_raises_when_model_errors(monkeypatch):
    """模型调用异常时包成 RuntimeError 抛出，供上游转 502。"""
    import config
    monkeypatch.setattr(config, "GCP_PROJECT_ID", "demo-proj")

    class _Models:
        def generate_content(self, **kwargs):
            raise RuntimeError("boom")

    class _Client:
        models = _Models()

    monkeypatch.setattr(config, "get_client", lambda: _Client())
    with pytest.raises(RuntimeError):
        pp.polish_base("some base prompt")


def _capture_client(monkeypatch, text="OUT"):
    """装一个记录入参、返回固定文本的假客户端，返回 captured dict。"""
    import config
    monkeypatch.setattr(config, "GCP_PROJECT_ID", "demo-proj")
    captured = {}

    class _Resp:
        pass
    _Resp.text = text

    class _Models:
        def generate_content(self, **kwargs):
            captured.update(kwargs)
            return _Resp()

    class _Client:
        models = _Models()

    monkeypatch.setattr(config, "get_client", lambda: _Client())
    return captured


def test_polish_base_without_instruction_uses_base_system(monkeypatch):
    """无指令：走 _BASE_SYSTEM，user 内容就是原模板。"""
    captured = _capture_client(monkeypatch)
    pp.polish_base("ORIGINAL BASE")
    assert captured["config"].system_instruction == pp._BASE_SYSTEM
    assert captured["contents"] == ["ORIGINAL BASE"]


def test_polish_base_with_instruction_uses_edit_system(monkeypatch):
    """有指令：走 _BASE_EDIT_SYSTEM，user 内容同时含原模板与中文修改要求。"""
    captured = _capture_client(monkeypatch)
    pp.polish_base("ORIGINAL BASE", instruction="换成户外自然光")
    assert captured["config"].system_instruction == pp._BASE_EDIT_SYSTEM
    user = captured["contents"][0]
    assert "ORIGINAL BASE" in user
    assert "换成户外自然光" in user
