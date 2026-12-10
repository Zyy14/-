"""突破式内嵌人像 · 组件 2：半身透明人像 prompt + 生成入口 的单测。

覆盖 plan 93 验收点：
  (a) build_breakout_model_prompt 含半身/上半身约束关键词，且不等于 build_corner_model_prompt
      的产出（两者独立、互不污染）。
  (b) prompt 含透明/纯色背景措辞（便于抠图）。
  (c) generate_breakout_model 无 model_ref 时返回 None，且不触发任何生图后端调用。
"""
from __future__ import annotations

import pytest

from core.model_prompt import build_breakout_model_prompt, build_corner_model_prompt
from core.prompt_builder import _build_breakout_model_prompt, _build_corner_model_prompt
from core import orchestrator


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "MyApp", "type": "App", "intro": ""}
    base.update(kw)
    return base


def _page(index: int = 1) -> dict:
    return {"index": index, "page": f"图{index}", "title": ""}


# ---------------------------------------------------------------------------
# (a) 半身构图关键词 + 与角落模特 prompt 互不相同
# ---------------------------------------------------------------------------

def test_breakout_prompt_has_halfbody_keywords():
    prompt = build_breakout_model_prompt(_product(), _page(1))
    low = prompt.lower()
    # 含半身 / 上半身构图约束
    assert "half-body" in low or "half body" in low
    assert "upper-body" in low or "upper body" in low
    # 明确不出腿/脚（半身裁切）
    assert "legs" in low and "feet" in low


def test_breakout_prompt_differs_from_corner_prompt():
    p, pg = _product(), _page(1)
    breakout = build_breakout_model_prompt(p, pg)
    corner = build_corner_model_prompt(p, pg)
    assert breakout != corner
    # 角落模特模板首句是 upper-body lifestyle portrait，突破式是 HALF-BODY，两者措辞不同
    assert "HALF-BODY" in breakout
    assert "HALF-BODY" not in corner


def test_breakout_wrapper_delegates():
    """薄封装 _build_breakout_model_prompt 与底层函数产出一致。"""
    p, pg = _product(), _page(1)
    assert _build_breakout_model_prompt(p, pg) == build_breakout_model_prompt(
        p, pg, background="transparent"
    )
    # 封装不污染角落模特封装
    assert _build_breakout_model_prompt(p, pg) != _build_corner_model_prompt(p, pg)


# ---------------------------------------------------------------------------
# (b) 透明 / 纯色背景措辞（便于抠图）
# ---------------------------------------------------------------------------

def test_breakout_prompt_transparent_background():
    prompt = build_breakout_model_prompt(_product(), _page(1), background="transparent")
    low = prompt.lower()
    assert "transparent" in low
    # 便于抠图 / 合成的措辞
    assert "cutout" in low or "compositing" in low


def test_breakout_prompt_male_page_gender():
    """图4 走男性素材、其余女性（性别铁律沿用 JSON male_page_index）。"""
    male = build_breakout_model_prompt(_product(), _page(4)).lower()
    female = build_breakout_model_prompt(_product(), _page(1)).lower()
    assert "man" in male
    assert "woman" in female


# ---------------------------------------------------------------------------
# (c) generate_breakout_model 无 model_ref → None，不触发生图
# ---------------------------------------------------------------------------

def test_generate_breakout_no_ref_returns_none(monkeypatch):
    calls: list[str] = []

    def _spy_openai(*a, **kw):
        calls.append("openai")
        return "/tmp/should_not_happen.png"

    def _spy_gemini(*a, **kw):
        calls.append("gemini")
        return "/tmp/should_not_happen.png"

    monkeypatch.setattr(orchestrator, "_openai_generate_corner_model", _spy_openai)
    monkeypatch.setattr(orchestrator, "_ai_generate_corner_model", _spy_gemini)

    # 无参考图 / 全不存在的路径都应直接返回 None、不触发任何生图后端。
    assert orchestrator.generate_breakout_model(_product(), _page(1), []) is None
    assert orchestrator.generate_breakout_model(
        _product(), _page(1), ["/nonexistent/a.png", "/nonexistent/b.png"]
    ) is None
    assert calls == []
