"""突破式内嵌人像 · 单图变体：实景人像 prompt + 生成入口 的单测（plan 97-*）。

覆盖验收点：
  (a) build_breakout_scene_model_prompt 含主题实景背景措辞（含实景/背景关键词，且**不含**
      transparent/white-background 的整张去背要求）、含「上半身在画面上部」构图约束、
      含 REFERENCE PERSON 松散锚点措辞。
  (b) generate_breakout_scene_model 无有效 ref → 返回 None、不触发生图。
  (c) 生图成功 → 调 _matte_to_transparent 时**带 top_frac**（== BREAKOUT_SINGLE_TOP_FRAC），
      **不调 getbbox 整裁**（结果高度 == 输入高度，未被裁剪）。
  (d) 生图返回空 / 抠图抛异常 → 返回 None（兜底不抛）。
"""
from __future__ import annotations

from pathlib import Path

from PIL import Image

from core.model_prompt import (
    build_breakout_scene_model_prompt,
    build_breakout_model_prompt,
)
from core.prompt_builder import (
    _build_breakout_scene_model_prompt,
    _build_breakout_model_prompt,
)
from core import orchestrator
from core.image_utils import BREAKOUT_SINGLE_TOP_FRAC


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "MyApp", "type": "App", "intro": ""}
    base.update(kw)
    return base


def _page(index: int = 1) -> dict:
    return {"index": index, "page": f"图{index}", "title": ""}


def _make_ref(tmp_path: Path) -> str:
    p = tmp_path / "ref.png"
    Image.new("RGB", (64, 64), (200, 180, 160)).save(p)
    return str(p)


# ---------------------------------------------------------------------------
# (a) 实景背景措辞 + 上半在画面上部 + REFERENCE PERSON 松散锚点
# ---------------------------------------------------------------------------

def test_scene_prompt_has_real_scene_background():
    prompt = build_breakout_scene_model_prompt(_product(), _page(1))
    low = prompt.lower()
    # 含真实实景 / 场景背景措辞
    assert "scene" in low
    assert "background" in low
    assert "environment" in low or "setting" in low
    # **不**要求整张透明 / 纯白去背（那是半身透明变体的要求）
    assert "transparent" not in low
    assert "white-background" not in low
    assert "pure white" not in low


def test_scene_prompt_has_top_composition():
    prompt = build_breakout_scene_model_prompt(_product(), _page(1))
    low = prompt.lower()
    # 上半身 / 头部在画面上部
    assert "top third" in low or "top of the frame" in low
    assert "upper body" in low
    # 下半为可见场景背景
    assert "bottom" in low


def test_scene_prompt_has_reference_person_anchor():
    prompt = build_breakout_scene_model_prompt(_product(), _page(1))
    assert "REFERENCE PERSON" in prompt
    assert "loose tone" in prompt.lower()


def test_scene_prompt_differs_from_halfbody_prompt():
    p, pg = _product(), _page(1)
    scene = build_breakout_scene_model_prompt(p, pg)
    half = build_breakout_model_prompt(p, pg)
    assert scene != half
    # 半身透明版含 HALF-BODY 强约束，实景版不应有该整裁半身约束
    assert "HALF-BODY" in half
    assert "HALF-BODY" not in scene


def test_scene_wrapper_delegates():
    p, pg = _product(), _page(1)
    assert _build_breakout_scene_model_prompt(p, pg) == build_breakout_scene_model_prompt(p, pg)
    # 不污染半身透明封装
    assert _build_breakout_scene_model_prompt(p, pg) != _build_breakout_model_prompt(p, pg)


# ---------------------------------------------------------------------------
# (b) 无有效 ref → None，不触发生图
# ---------------------------------------------------------------------------

def test_scene_no_ref_returns_none(monkeypatch):
    calls: list[str] = []
    monkeypatch.setattr(
        orchestrator, "_openai_generate_corner_model",
        lambda *a, **kw: (calls.append("openai"), "/tmp/x.png")[1],
    )
    monkeypatch.setattr(
        orchestrator, "_ai_generate_corner_model",
        lambda *a, **kw: (calls.append("gemini"), "/tmp/x.png")[1],
    )
    assert orchestrator.generate_breakout_scene_model(_product(), _page(1), []) is None
    assert orchestrator.generate_breakout_scene_model(
        _product(), _page(1), ["/nonexistent/a.png"]
    ) is None
    assert calls == []


# ---------------------------------------------------------------------------
# (c) 生图成功 → 半图抠图带 top_frac，不做 getbbox 整裁
# ---------------------------------------------------------------------------

def test_scene_success_uses_half_matting_no_getbbox(monkeypatch, tmp_path):
    ref = _make_ref(tmp_path)

    # 生成的「原图」：一张有留白的竖图（上部人物，下部场景）。落盘供 orchestrator 读取。
    raw_h = 512
    raw = tmp_path / "raw.png"
    Image.new("RGB", (288, raw_h), (120, 150, 180)).save(raw)

    monkeypatch.setattr(
        orchestrator, "_ai_generate_corner_model", lambda *a, **kw: str(raw)
    )
    # 走 gemini 后端（默认非 chatgpt_image）；避免真实 client。
    monkeypatch.setattr(orchestrator, "get_model_backend", lambda _id: type("B", (), {"kind": "gemini"})())

    class _FakeClient:
        pass

    monkeypatch.setattr(orchestrator.config, "get_client", lambda: _FakeClient())
    monkeypatch.setattr(orchestrator.config, "resolve_model", lambda m: "fake-model")
    monkeypatch.setattr(orchestrator.config, "resolve_person_generation", lambda m: "ALLOW_ADULT")

    seen_top_frac: list = []

    def _fake_matte(img, top_frac=None):
        seen_top_frac.append(top_frac)
        # 半图抠图返回**同高度**的 RGBA（不裁剪），坐实「不做 getbbox 整裁」。
        return img.convert("RGBA")

    import core.image_utils as iu
    monkeypatch.setattr(iu, "_matte_to_transparent", _fake_matte)

    out = orchestrator.generate_breakout_scene_model(
        _product(), _page(1), [ref], model_backend_id="gemini"
    )
    assert out is not None
    # 带 top_frac，且 == 合成端同源常量
    assert seen_top_frac == [BREAKOUT_SINGLE_TOP_FRAC]
    # 输出未被 getbbox 整裁：高度 == 原图高度
    with Image.open(out) as im:
        assert im.height == raw_h


def test_scene_success_respects_explicit_top_frac(monkeypatch, tmp_path):
    ref = _make_ref(tmp_path)
    raw = tmp_path / "raw.png"
    Image.new("RGB", (288, 400), (120, 150, 180)).save(raw)

    monkeypatch.setattr(
        orchestrator, "_ai_generate_corner_model", lambda *a, **kw: str(raw)
    )
    monkeypatch.setattr(orchestrator, "get_model_backend", lambda _id: type("B", (), {"kind": "gemini"})())
    monkeypatch.setattr(orchestrator.config, "get_client", lambda: object())
    monkeypatch.setattr(orchestrator.config, "resolve_model", lambda m: "fake-model")
    monkeypatch.setattr(orchestrator.config, "resolve_person_generation", lambda m: "ALLOW_ADULT")

    seen: list = []

    def _fake_matte(img, top_frac=None):
        seen.append(top_frac)
        return img.convert("RGBA")

    import core.image_utils as iu
    monkeypatch.setattr(iu, "_matte_to_transparent", _fake_matte)

    out = orchestrator.generate_breakout_scene_model(
        _product(), _page(1), [ref], model_backend_id="gemini", top_frac=0.42
    )
    assert out is not None
    assert seen == [0.42]


# ---------------------------------------------------------------------------
# (d) 生图空 / 抠图抛异常 → None（兜底不抛）
# ---------------------------------------------------------------------------

def test_scene_gen_returns_empty_none(monkeypatch, tmp_path):
    ref = _make_ref(tmp_path)
    monkeypatch.setattr(orchestrator, "_ai_generate_corner_model", lambda *a, **kw: None)
    monkeypatch.setattr(orchestrator, "get_model_backend", lambda _id: type("B", (), {"kind": "gemini"})())
    monkeypatch.setattr(orchestrator.config, "get_client", lambda: object())
    monkeypatch.setattr(orchestrator.config, "resolve_model", lambda m: "fake-model")
    monkeypatch.setattr(orchestrator.config, "resolve_person_generation", lambda m: "ALLOW_ADULT")
    assert orchestrator.generate_breakout_scene_model(
        _product(), _page(1), [ref], model_backend_id="gemini"
    ) is None


def test_scene_matting_raises_none(monkeypatch, tmp_path):
    ref = _make_ref(tmp_path)
    raw = tmp_path / "raw.png"
    Image.new("RGB", (288, 400), (120, 150, 180)).save(raw)

    monkeypatch.setattr(orchestrator, "_ai_generate_corner_model", lambda *a, **kw: str(raw))
    monkeypatch.setattr(orchestrator, "get_model_backend", lambda _id: type("B", (), {"kind": "gemini"})())
    monkeypatch.setattr(orchestrator.config, "get_client", lambda: object())
    monkeypatch.setattr(orchestrator.config, "resolve_model", lambda m: "fake-model")
    monkeypatch.setattr(orchestrator.config, "resolve_person_generation", lambda m: "ALLOW_ADULT")

    def _boom(img, top_frac=None):
        raise RuntimeError("matting boom")

    import core.image_utils as iu
    monkeypatch.setattr(iu, "_matte_to_transparent", _boom)

    assert orchestrator.generate_breakout_scene_model(
        _product(), _page(1), [ref], model_backend_id="gemini"
    ) is None
