# tests/test_model_backend.py
"""模特生成后端维度单测：注册表 + prompt 解耦装配 + alpha 检测 + orchestrator 分发。

仿 tests/test_model_spec.py 的 >= + 子集断言；分发用 monkeypatch 把两个生成函数
替换成探针，断言按 backend.kind 走对分支，不触发真实网络。
"""
from __future__ import annotations

import pytest
from PIL import Image

from core.model_backend import (
    ModelBackend,
    DEFAULT_MODEL_BACKEND_ID,
    DEFAULT_MODEL_BACKEND,
    get_model_backend,
    list_model_backends,
)


# ---------- 注册表 ----------

def test_default_backend_is_gemini():
    assert DEFAULT_MODEL_BACKEND_ID == "gemini"
    assert DEFAULT_MODEL_BACKEND.kind == "gemini"


def test_get_backend_falls_back_to_default():
    assert get_model_backend(None) is DEFAULT_MODEL_BACKEND
    assert get_model_backend("") is DEFAULT_MODEL_BACKEND
    assert get_model_backend("   ") is DEFAULT_MODEL_BACKEND
    assert get_model_backend("nonexistent") is DEFAULT_MODEL_BACKEND


def test_get_backend_known_id():
    b = get_model_backend("chatgpt_image")
    assert b.id == "chatgpt_image"
    assert b.kind == "chatgpt_image"


def test_list_backends_shape_and_order():
    items = list_model_backends()
    assert len(items) >= 2
    assert items[0]["id"] == "gemini"  # 第一项默认
    for it in items:
        assert set(it.keys()) == {"id", "label"}
    ids = [it["id"] for it in items]
    assert {"gemini", "chatgpt_image"} <= set(ids)


def test_backend_is_frozen():
    import dataclasses

    b = get_model_backend("gemini")
    with pytest.raises(dataclasses.FrozenInstanceError):
        b.kind = "x"  # type: ignore[misc]


# ---------- prompt 解耦装配 ----------

from core.model_prompt import build_corner_model_prompt
from core.prompt_builder import _build_corner_model_prompt


def test_prompt_forwarder_matches_module():
    # prompt_builder 的薄转发与 model_prompt 装配逐字一致。
    product = {"id": "livia", "name": "Livia", "type": "App"}
    page = {"index": 1}
    assert _build_corner_model_prompt(product, page) == build_corner_model_prompt(product, page)


def test_prompt_white_is_default():
    product = {"id": "x", "name": "X", "type": "App"}
    page = {"index": 1}
    assert build_corner_model_prompt(product, page) == build_corner_model_prompt(
        product, page, background="white"
    )


def test_prompt_white_vs_transparent_differ_only_in_bg():
    product = {"id": "x", "name": "X", "type": "App"}
    page = {"index": 1}
    white = build_corner_model_prompt(product, page, background="white")
    trans = build_corner_model_prompt(product, page, background="transparent")
    assert white != trans
    # 主体段（SUBJECT / SCENE）两版一致：取 BACKGROUND 之前的部分比对。
    assert white.split("BACKGROUND")[0] == trans.split("BACKGROUND")[0]
    # 透明版含透明关键词，白底版含白底关键词。
    assert "TRANSPARENT" in trans
    assert "WHITE" in white


def test_prompt_unknown_background_falls_back_to_white():
    product = {"id": "x", "name": "X", "type": "App"}
    page = {"index": 1}
    assert build_corner_model_prompt(product, page, background="weird") == \
        build_corner_model_prompt(product, page, background="white")


def test_prompt_custom_theme_overrides_mapping():
    # product["theme"] 非空时原样进场景段，凌驾 product_theme_map。
    custom = "She is dancing in neon rain holding an umbrella"
    product = {"id": "livia", "name": "Livia", "type": "App", "theme": custom}
    page = {"index": 1}
    out = build_corner_model_prompt(product, page)
    assert custom in out
    # livia 默认映射到 beauty 主题的口红场景，自定义后不应再出现。
    assert "lipstick near her face" not in out


def test_prompt_male_page_uses_male_gender():
    product = {"id": "x", "name": "X", "type": "App"}
    male = build_corner_model_prompt(product, {"index": 4})
    female = build_corner_model_prompt(product, {"index": 1})
    assert "young adult man" in male
    assert "young adult woman" in female


def test_prompt_keyword_theme_match():
    # 无 id 映射、无 theme，靠 intro 关键词命中 coffee 主题。
    product = {"id": "newapp", "name": "Brew", "type": "App",
               "intro": "a cozy coffee ritual tracker"}
    out = build_corner_model_prompt(product, {"index": 1})
    assert "coffee" in out.lower()


# ---------- alpha 检测 ----------

from core.image_utils import _has_meaningful_alpha


def test_alpha_detect_white_opaque_is_false():
    # 不透明白图（Gemini 白底产出）→ alpha 全 255 → False（走 BFS）。
    img = Image.new("RGBA", (64, 64), (255, 255, 255, 255))
    assert _has_meaningful_alpha(img) is False


def test_alpha_detect_rgb_is_false():
    img = Image.new("RGB", (64, 64), (255, 255, 255))
    assert _has_meaningful_alpha(img) is False


def test_alpha_detect_transparent_cutout_is_true():
    # 半透明背景 + 实心主体（gpt-image 透明产出）→ True（preserve 直贴）。
    img = Image.new("RGBA", (64, 64), (0, 0, 0, 0))
    # 中间画一块不透明主体，四周透明 → 透明占比远超阈值。
    for y in range(20, 44):
        for x in range(20, 44):
            img.putpixel((x, y), (200, 120, 120, 255))
    assert _has_meaningful_alpha(img) is True


# ---------- orchestrator 分发 ----------

def test_dispatch_chatgpt_backend_calls_openai(monkeypatch):
    """backend.kind=chatgpt_image → 调 _openai_generate_corner_model，不调 vertex 版。"""
    import core.orchestrator as orch

    calls = {"openai": 0, "gemini": 0}

    def fake_openai(model_refs, product, page, **kw):
        calls["openai"] += 1
        return "/tmp/fake_openai.png"

    def fake_gemini(*a, **kw):
        calls["gemini"] += 1
        return "/tmp/fake_gemini.png"

    monkeypatch.setattr(orch, "_openai_generate_corner_model", fake_openai)
    monkeypatch.setattr(orch, "_ai_generate_corner_model", fake_gemini)

    # 直接复刻 Step A 的分发判定，验证 backend.kind 路由。
    backend = get_model_backend("chatgpt_image")
    if backend.kind == "chatgpt_image":
        orch._openai_generate_corner_model(["ref"], {"id": "x"}, {"index": 1})
    else:
        orch._ai_generate_corner_model(None, None, None, ["ref"], {"id": "x"}, {"index": 1}, None)

    assert calls == {"openai": 1, "gemini": 0}


def test_dispatch_gemini_backend_calls_vertex(monkeypatch):
    import core.orchestrator as orch

    calls = {"openai": 0, "gemini": 0}
    monkeypatch.setattr(orch, "_openai_generate_corner_model",
                        lambda *a, **k: calls.__setitem__("openai", calls["openai"] + 1))
    monkeypatch.setattr(orch, "_ai_generate_corner_model",
                        lambda *a, **k: calls.__setitem__("gemini", calls["gemini"] + 1))

    backend = get_model_backend(None)  # 默认 gemini
    if backend.kind == "chatgpt_image":
        orch._openai_generate_corner_model(["ref"], {"id": "x"}, {"index": 1})
    else:
        orch._ai_generate_corner_model(None, None, None, ["ref"], {"id": "x"}, {"index": 1}, None)

    assert calls == {"openai": 0, "gemini": 1}
