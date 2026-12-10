"""ai_client.analyze_images 单测（口子1扩充：通用多模态 LLM 分析）。

198 迁移：底层改走 core.ai_providers.fallback.analyze_with_fallback（先 Gemini
中转站，全站失败退化到 OpenAI 文本模型）——moderation 判定 / JSON 解析 / 图片
list 归一化 / RGB 转换都已下沉到该统一入口内部（`gemini_text.analyze`/
`openai_text.analyze`，各有独立测试覆盖：
tests/test_ai_providers_gemini_text.py / tests/test_ai_providers_openai_text.py /
tests/test_ai_providers_fallback.py）。本文件不再重复验证这些下沉逻辑，只验证
`ai_client._analyze_images_impl`/`analyze_images`/`review_images` 这一层自己的
职责：并发槽选择、model 缺省/覆盖逻辑、以及原样转发 analyze_with_fallback 的
返回值/异常。

全部 monkeypatch 掉 ai_client.analyze_with_fallback，不打真实 LLM。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client_analyze.py
"""
from __future__ import annotations

from contextlib import contextmanager

import pytest
from PIL import Image

from core.ai_providers.errors import AIGenerationError, ModerationBlocked
from demo.collage_poster import ai_client


_SCHEMA = {
    "type": "OBJECT",
    "properties": {"theme": {"type": "STRING"}},
    "required": ["theme"],
}


def _new_img(w=40, h=30, mode="RGBA", color=(10, 20, 30, 255)):
    return Image.new(mode, (w, h), color)


def test_review_uses_only_review_slot(monkeypatch):
    slots = []

    @contextmanager
    def record_slot(semaphore):
        slots.append(semaphore)
        yield

    monkeypatch.setattr(ai_client, "_ai_slot", record_slot)
    monkeypatch.setattr(ai_client, "_analyze_images_impl", lambda *args, **kwargs: {"ok": True})

    assert ai_client.review_images(_new_img(), "p", _SCHEMA) == {"ok": True}
    assert slots == ["review"]


def test_analyze_uses_only_analysis_slot(monkeypatch):
    slots = []

    @contextmanager
    def record_slot(semaphore):
        slots.append(semaphore)
        yield

    monkeypatch.setattr(ai_client, "_ai_slot", record_slot)
    monkeypatch.setattr(ai_client, "_analyze_images_impl", lambda *args, **kwargs: {"ok": True})

    assert ai_client.analyze_images(_new_img(), "p", _SCHEMA) == {"ok": True}
    assert slots == ["analysis"]


# ---- 正常路径：透传给 analyze_with_fallback ----

def test_analyze_returns_dict_and_passes_images_prompt_schema(monkeypatch):
    captured = {}

    def fake(images, prompt, schema, *, model=None, prefer=None):
        captured.update(images=images, prompt=prompt, schema=schema, model=model, prefer=prefer)
        return {"theme": "暖粉"}

    monkeypatch.setattr(ai_client, "analyze_with_fallback", fake)
    img = _new_img()
    out = ai_client.analyze_images(img, "分析主题色", _SCHEMA)

    assert out == {"theme": "暖粉"}
    assert captured["images"] is img  # 单图/多图归一化已下沉到 provider 层，此处原样转发
    assert captured["prompt"] == "分析主题色"
    assert captured["schema"] == _SCHEMA
    assert captured["prefer"] == "gemini"


def test_multi_images_passed_through_as_is(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        ai_client, "analyze_with_fallback",
        lambda images, *a, **k: (captured.update(images=images), {"theme": "x"})[1],
    )
    imgs = [_new_img(), _new_img(mode="RGB", color=(1, 2, 3))]
    ai_client.analyze_images(imgs, "p", _SCHEMA)
    assert captured["images"] is imgs


def test_model_override_and_default(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        ai_client, "analyze_with_fallback",
        lambda images, prompt, schema, *, model=None, prefer=None: (
            captured.update(model=model), {"theme": "x"}
        )[1],
    )

    # 显式传 model 覆盖
    ai_client.analyze_images(_new_img(), "p", _SCHEMA, model="my-model")
    assert captured["model"] == "my-model"

    # 缺省走 _ANALYZE_MODEL
    ai_client.analyze_images(_new_img(), "p", _SCHEMA)
    assert captured["model"] == ai_client._ANALYZE_MODEL


def test_review_images_also_delegates_to_analyze_with_fallback(monkeypatch):
    captured = {}
    monkeypatch.setattr(
        ai_client, "analyze_with_fallback",
        lambda images, prompt, schema, **k: (captured.update(prompt=prompt), {"ok": True})[1],
    )
    out = ai_client.review_images(_new_img(), "质检", _SCHEMA)
    assert out == {"ok": True}
    assert captured["prompt"] == "质检"


# ---- 失败路径：原样转发 analyze_with_fallback 抛出的异常 ----

def test_generation_error_propagates_unchanged(monkeypatch):
    def _boom(*a, **k):
        raise AIGenerationError("AI 分析返回非合法 JSON：boom")

    monkeypatch.setattr(ai_client, "analyze_with_fallback", _boom)
    with pytest.raises(ai_client.AIGenerationError):
        ai_client.analyze_images(_new_img(), "p", _SCHEMA)


def test_moderation_blocked_propagates_unchanged(monkeypatch):
    def _boom(*a, **k):
        raise ModerationBlocked("AI 分析被内容安全策略拦截：safety_violations")

    monkeypatch.setattr(ai_client, "analyze_with_fallback", _boom)
    with pytest.raises(ai_client.ModerationBlocked):
        ai_client.analyze_images(_new_img(), "p", _SCHEMA)
