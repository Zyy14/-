"""ai_client.analyze_images 单测（口子1扩充：通用多模态 LLM 分析）。

全部 monkeypatch 掉 config.get_client 返回假 client，不打真实 LLM，只验确定性逻辑：
- 正常路径返回 dict、prompt 在首、图片 convert("RGB") 后传入、schema 与 mime 透传；
- 单图/多图入参都归一为 list；
- 失败：无返回/非法 JSON/非 dict/client 异常 → AIGenerationError；moderation → ModerationBlocked。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_ai_client_analyze.py
"""
from __future__ import annotations

import json
from contextlib import contextmanager

import pytest
from PIL import Image

from demo.collage_poster import ai_client


_SCHEMA = {
    "type": "OBJECT",
    "properties": {"theme": {"type": "STRING"}},
    "required": ["theme"],
}


class _Resp:
    def __init__(self, text):
        self.text = text


class _FakeModels:
    """记录每次 generate_content 的入参，按预设返回 _Resp 或抛异常。"""

    def __init__(self, resp=None, exc=None):
        self._resp = resp
        self._exc = exc
        self.calls: list[dict] = []

    def generate_content(self, *, model, contents, config):
        self.calls.append({"model": model, "contents": contents, "config": config})
        if self._exc is not None:
            raise self._exc
        return self._resp


class _FakeClient:
    def __init__(self, models):
        self.models = models


def _install(monkeypatch, models):
    monkeypatch.setattr(ai_client.config, "get_client", lambda: _FakeClient(models))
    return models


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
    assert slots == [ai_client._REVIEW_SEMAPHORE]


def test_analyze_uses_only_analysis_slot(monkeypatch):
    slots = []

    @contextmanager
    def record_slot(semaphore):
        slots.append(semaphore)
        yield

    monkeypatch.setattr(ai_client, "_ai_slot", record_slot)
    monkeypatch.setattr(ai_client, "_analyze_images_impl", lambda *args, **kwargs: {"ok": True})

    assert ai_client.analyze_images(_new_img(), "p", _SCHEMA) == {"ok": True}
    assert slots == [ai_client._ANALYSIS_SEMAPHORE]


# ---- 正常路径 ----

def test_analyze_returns_dict_and_passes_prompt_schema_mime(monkeypatch):
    models = _install(monkeypatch, _FakeModels(resp=_Resp(json.dumps({"theme": "暖粉"}))))
    out = ai_client.analyze_images(_new_img(), "分析主题色", _SCHEMA)

    assert out == {"theme": "暖粉"}
    call = models.calls[0]
    # prompt 在 contents 首位
    assert call["contents"][0] == "分析主题色"
    # 后续是图片，且已被 convert("RGB")
    imgs = call["contents"][1:]
    assert len(imgs) == 1
    assert all(isinstance(im, Image.Image) and im.mode == "RGB" for im in imgs)
    # response_schema 与 response_mime_type 被透传
    cfg = call["config"]
    assert cfg.response_schema == _SCHEMA
    assert cfg.response_mime_type == "application/json"


def test_single_image_normalized_to_list(monkeypatch):
    models = _install(monkeypatch, _FakeModels(resp=_Resp(json.dumps({"theme": "x"}))))
    ai_client.analyze_images(_new_img(), "p", _SCHEMA)
    assert len(models.calls[0]["contents"]) == 2  # prompt + 1 图


def test_multi_images_all_converted(monkeypatch):
    models = _install(monkeypatch, _FakeModels(resp=_Resp(json.dumps({"theme": "x"}))))
    imgs = [_new_img(), _new_img(mode="RGB", color=(1, 2, 3)), _new_img(mode="L", color=128)]
    ai_client.analyze_images(imgs, "p", _SCHEMA)
    passed = models.calls[0]["contents"][1:]
    assert len(passed) == 3
    assert all(im.mode == "RGB" for im in passed)


def test_model_override_and_default(monkeypatch):
    # 显式传 model 覆盖
    models = _install(monkeypatch, _FakeModels(resp=_Resp(json.dumps({"theme": "x"}))))
    ai_client.analyze_images(_new_img(), "p", _SCHEMA, model="my-model")
    assert models.calls[0]["model"] == "my-model"

    # 缺省走 _ANALYZE_MODEL
    models2 = _install(monkeypatch, _FakeModels(resp=_Resp(json.dumps({"theme": "x"}))))
    ai_client.analyze_images(_new_img(), "p", _SCHEMA)
    assert models2.calls[0]["model"] == ai_client._ANALYZE_MODEL


# ---- 失败路径 ----

def test_empty_text_raises_generation_error(monkeypatch):
    for bad in (None, ""):
        _install(monkeypatch, _FakeModels(resp=_Resp(bad)))
        with pytest.raises(ai_client.AIGenerationError):
            ai_client.analyze_images(_new_img(), "p", _SCHEMA)


def test_invalid_json_raises_generation_error(monkeypatch):
    _install(monkeypatch, _FakeModels(resp=_Resp("{not json")))
    with pytest.raises(ai_client.AIGenerationError):
        ai_client.analyze_images(_new_img(), "p", _SCHEMA)


def test_non_dict_json_raises_generation_error(monkeypatch):
    _install(monkeypatch, _FakeModels(resp=_Resp(json.dumps([1, 2, 3]))))
    with pytest.raises(ai_client.AIGenerationError):
        ai_client.analyze_images(_new_img(), "p", _SCHEMA)


def test_client_exception_raises_generation_error(monkeypatch):
    _install(monkeypatch, _FakeModels(exc=RuntimeError("gateway boom")))
    with pytest.raises(ai_client.AIGenerationError):
        ai_client.analyze_images(_new_img(), "p", _SCHEMA)


def test_moderation_hit_raises_moderation_blocked(monkeypatch):
    _install(monkeypatch, _FakeModels(exc=RuntimeError("request blocked: safety_violations detected")))
    with pytest.raises(ai_client.ModerationBlocked):
        ai_client.analyze_images(_new_img(), "p", _SCHEMA)
