"""plan 88：generate_single 消费 page_plan / grade 的分支决策单测。

只验证分支决策，不触发真实生图 / 合成 / VLM：
  - mock 掉 _finalize_composite（捕获 person_mode / force_corner_overlay / model_spec）
  - mock 掉 corner 生成、add_headline、_get_ai_theme、_extract_image、get_client
  - shot / model_ref 用真实 tmp 文件（replace / corner 分支要求它们存在）

覆盖验收 (a)~(d)：
  (a) page_plan=None → 走旧启发式（should_force_corner_model 恒被调 1 次），零回归；
  (b) page_plan.person=="none" → 不进 replace、force_corner_overlay False（不触发 corner 生成）；
  (c) page_plan.person=="replace" 带框 → 不调 locate_largest_embedded_photo（复用 plan 框）；
  (d) page_plan.person=="corner" + 6 级 grade → model_spec.scale *= 0.85、overflow_frac→0.0。
"""
from __future__ import annotations

from unittest import mock

from PIL import Image

import core.orchestrator as orch
from core.grade import get_grade
from core.grade_planner import PagePlan


def _make_png(path) -> str:
    Image.new("RGB", (20, 40), (200, 200, 200)).save(path)
    return str(path)


def _base_mocks(monkeypatch, seen):
    """公共 mock：让 generate_single 能跑到 _finalize_composite 而不触真实 AI/PIL。"""
    def fake_finalize(*a, **k):
        seen["person_mode"] = a[2] if len(a) > 2 else None
        seen["force_corner_overlay"] = k.get("force_corner_overlay")
        seen["model_spec"] = k.get("model_spec")

    monkeypatch.setattr(orch, "_finalize_composite", fake_finalize)
    monkeypatch.setattr(orch.text_overlay, "add_headline", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)

    fake_client = mock.MagicMock()
    monkeypatch.setattr(orch.config, "get_client", lambda: fake_client)
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(orch.config, "resolve_person_generation", lambda mid: "ALLOW_ADULT")
    monkeypatch.setattr(orch, "_extract_image", lambda r: b"\x89PNG_fake")
    # corner 生成一律返回 None（走不到真实网络），不影响分支断言。
    monkeypatch.setattr(orch, "_ai_generate_corner_model", lambda *a, **k: None)
    monkeypatch.setattr(orch, "_openai_generate_corner_model", lambda *a, **k: None)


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


def test_page_plan_none_is_zero_drift_heuristic(tmp_path, monkeypatch):
    """(a) page_plan=None：走旧启发式，should_force_corner_model 被调恰 1 次。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    calls = {"n": 0}
    orig = orch.should_force_corner_model

    def spy(*a, **k):
        calls["n"] += 1
        return True  # 启发式判定要外放

    monkeypatch.setattr(orch, "should_force_corner_model", spy)
    monkeypatch.setattr(orch, "resolve_person_mode", lambda *a, **k: orch.PERSON_MODE_OVERLAY)
    # replace 不被复用（plan 框不存在）
    monkeypatch.setattr(orch, "locate_largest_embedded_photo", lambda *a, **k: None)

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000000",
            page_plan=None, grade=None,
        )
    except Exception:
        pass

    assert calls["n"] == 1
    # 启发式判定 True → 外放
    assert seen.get("force_corner_overlay") is True


def test_page_plan_none_person_no_replace_no_corner(tmp_path, monkeypatch):
    """(b) page_plan.person=='none'：force_corner_overlay False、不进 replace/corner。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    monkeypatch.setattr(orch, "should_force_corner_model", lambda *a, **k: True)
    monkeypatch.setattr(orch, "resolve_person_mode", lambda *a, **k: orch.PERSON_MODE_REPLACE)

    loc_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: loc_calls.__setitem__("n", loc_calls["n"] + 1),
    )
    corner_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "_ai_generate_corner_model",
        lambda *a, **k: corner_calls.__setitem__("n", corner_calls["n"] + 1),
    )

    product, page, shot, model_ref = _product_page(tmp_path)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000001",
            page_plan=PagePlan("none", None, "test:none"),
        )
    except Exception:
        pass

    assert seen.get("force_corner_overlay") is False
    assert seen.get("person_mode") == orch.PERSON_MODE_OVERLAY
    assert loc_calls["n"] == 0   # 不进 replace 定位
    assert corner_calls["n"] == 0  # 不触发 corner 生成


def test_page_plan_replace_reuses_box_no_vlm(tmp_path, monkeypatch):
    """(c) page_plan.person=='replace' 带框：不调 locate_largest_embedded_photo。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    monkeypatch.setattr(orch, "should_force_corner_model", lambda *a, **k: False)
    monkeypatch.setattr(orch, "resolve_person_mode", lambda *a, **k: orch.PERSON_MODE_OVERLAY)

    loc_calls = {"n": 0}
    monkeypatch.setattr(
        orch, "locate_largest_embedded_photo",
        lambda *a, **k: loc_calls.__setitem__("n", loc_calls["n"] + 1) or {},
    )
    rep_calls = {"box": None}

    def fake_replace(client, model_id, shot, box, model_ref, page, scene):
        rep_calls["box"] = box
        return shot  # 返回一个存在的路径当作换人结果

    monkeypatch.setattr(orch, "replace_photo_in_box", fake_replace)

    product, page, shot, model_ref = _product_page(tmp_path)
    planned = (10, 20, 100, 200)
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000002",
            page_plan=PagePlan("replace", planned, "test:replace"),
        )
    except Exception:
        pass

    assert loc_calls["n"] == 0        # 复用 plan 框，未重探 VLM
    assert rep_calls["box"] == planned  # 用的正是 plan 框
    assert seen.get("person_mode") == orch.PERSON_MODE_REPLACE


def test_page_plan_corner_applies_grade_scale_overflow(tmp_path, monkeypatch):
    """(d) page_plan.person=='corner' + 6 级 grade：scale*=0.85、overflow_frac→0.0。"""
    seen = {}
    _base_mocks(monkeypatch, seen)

    monkeypatch.setattr(orch, "should_force_corner_model", lambda *a, **k: False)
    monkeypatch.setattr(orch, "resolve_person_mode", lambda *a, **k: orch.PERSON_MODE_OVERLAY)
    monkeypatch.setattr(orch, "locate_largest_embedded_photo", lambda *a, **k: None)

    product, page, shot, model_ref = _product_page(tmp_path)
    grade6 = get_grade("6")
    # 默认 model_spec 为 right_large：scale=0.68。
    from core.model_spec import get_model_spec
    base_scale = get_model_spec(None).scale
    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={"stickers": "off", "headline": "off"},
            model_ref_override=model_ref,
            batch_stamp="20260707_000000000003",
            page_plan=PagePlan("corner", None, "test:corner"),
            grade=grade6,
        )
    except Exception:
        pass

    assert seen.get("force_corner_overlay") is True
    ms = seen.get("model_spec")
    assert ms is not None
    assert abs(ms.scale - base_scale * grade6.corner_scale_mul) < 1e-6
    assert ms.overflow_frac == grade6.corner_overflow_frac == 0.0
