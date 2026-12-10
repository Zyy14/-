"""plan 105：generate_single 落 meta 时写 model_ai_fallback 标记的单测。

只验证 meta 里 model_ai_fallback 的取值，不触发真实生图 / 合成 / VLM：
  - mock 掉 _finalize_composite / add_headline / corner 生成 / _extract_image / get_client
  - 拦截 layers_store.save_meta 捕获落盘的 meta dict
  - shot / model_ref 用真实 tmp 文件

语义：应出 AI 角落模特（force_corner_overlay）、且非用户上传、但 AI 没产出
（generated_corner is None）→ 用了库存 model_ref 回退 → True；
其余（AI 成功 / 用户上传 / 模特关）一律 False。
"""
from __future__ import annotations

from unittest import mock

from PIL import Image

import core.orchestrator as orch
import core.layers_store as ls
from core.grade_planner import PagePlan


def _make_png(path) -> str:
    Image.new("RGB", (20, 40), (200, 200, 200)).save(path)
    return str(path)


def _base_mocks(monkeypatch, metas):
    """公共 mock：让 generate_single 跑到落 meta，且不触真实 AI/PIL。"""
    monkeypatch.setattr(orch, "_finalize_composite", lambda *a, **k: None)
    monkeypatch.setattr(orch.text_overlay, "add_headline", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)

    fake_client = mock.MagicMock()
    monkeypatch.setattr(orch.config, "get_client", lambda: fake_client)
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(orch.config, "resolve_person_generation", lambda mid: "ALLOW_ADULT")
    monkeypatch.setattr(orch, "_extract_image", lambda r: b"\x89PNG_fake")

    # 拦截 save_meta，捕获落盘 meta；后续暖缓存读盘用不到真实内容。
    real_save = ls.save_meta

    def spy_save(pid, stem, meta):
        metas.append(dict(meta))
        return real_save(pid, stem, meta)

    monkeypatch.setattr(ls, "save_meta", spy_save)
    # 暖缓存与贴纸不影响本测试，关掉/放过。
    monkeypatch.setattr(orch, "build_headline_cache", lambda *a, **k: None)


def _product_page(tmp_path):
    shot = _make_png(tmp_path / "shot.png")
    model_ref = _make_png(tmp_path / "model.png")
    product = {
        "id": "t",
        "name": "Test App",
        "type": "App",
        "pages": [{"index": 1, "title": "Hello", "screenshot": shot}],
    }
    return product, product["pages"][0], shot, model_ref


def _gen_meta(metas):
    """取本次生成主循环落的 meta（含 model_ai_fallback 键的那条）。"""
    for m in metas:
        if "model_ai_fallback" in m:
            return m
    return None


def test_fallback_true_when_ai_corner_fails(tmp_path, monkeypatch):
    """应出 AI 角落模特、非用户上传、AI 没产出 → model_ai_fallback True。"""
    metas: list[dict] = []
    _base_mocks(monkeypatch, metas)
    # corner 生成返回 None（模拟 AI 失败）
    monkeypatch.setattr(orch, "_ai_generate_corner_model", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_openai_generate_corner_model", lambda *a, **k: None)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260709_000000000000",
            page_plan=PagePlan("corner", None, "test:corner"),
        )
    except Exception:
        pass

    m = _gen_meta(metas)
    assert m is not None
    assert m["force_corner_overlay"] is True
    assert m["model_is_user_upload"] is False
    assert m["model_ai_fallback"] is True


def test_fallback_false_when_ai_corner_succeeds(tmp_path, monkeypatch):
    """AI 成功产出角落模特 → model_ai_fallback False。"""
    metas: list[dict] = []
    _base_mocks(monkeypatch, metas)
    corner = _make_png(tmp_path / "corner.png")
    monkeypatch.setattr(orch, "_ai_generate_corner_model", lambda *a, **k: corner)
    monkeypatch.setattr(orch, "_openai_generate_corner_model", lambda *a, **k: corner)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260709_000000000001",
            page_plan=PagePlan("corner", None, "test:corner"),
        )
    except Exception:
        pass

    m = _gen_meta(metas)
    assert m is not None
    assert m["force_corner_overlay"] is True
    assert m["model_ai_fallback"] is False


def test_fallback_false_when_model_off(tmp_path, monkeypatch):
    """不外放模特（force_corner_overlay False）→ model_ai_fallback False。"""
    metas: list[dict] = []
    _base_mocks(monkeypatch, metas)
    monkeypatch.setattr(orch, "_ai_generate_corner_model", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_openai_generate_corner_model", lambda *a, **k: None)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260709_000000000002",
            page_plan=PagePlan("none", None, "test:none"),
        )
    except Exception:
        pass

    m = _gen_meta(metas)
    assert m is not None
    assert m["force_corner_overlay"] is False
    assert m["model_ai_fallback"] is False


def test_fallback_false_when_user_upload(tmp_path, monkeypatch):
    """用户上传模特（model_is_user_upload True）→ model_ai_fallback False。"""
    metas: list[dict] = []
    _base_mocks(monkeypatch, metas)
    monkeypatch.setattr(orch, "_ai_generate_corner_model", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_openai_generate_corner_model", lambda *a, **k: None)
    # 强制走用户上传：resolve_model_override 返回 (path, True)
    product, page, shot, model_ref = _product_page(tmp_path)
    monkeypatch.setattr(orch, "resolve_model_override", lambda pg, pr: (model_ref, True))

    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            batch_stamp="20260709_000000000003",
            page_plan=PagePlan("corner", None, "test:corner"),
        )
    except Exception:
        pass

    m = _gen_meta(metas)
    assert m is not None
    assert m["model_is_user_upload"] is True
    assert m["model_ai_fallback"] is False
