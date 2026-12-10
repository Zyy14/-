"""196 迁移的直接后果：GeminiLogoVisionAnalyzer._get_client 被删除后，
web/logo_prompt_v2.py 的 suggest-dimensions/refine-fragment/translate-fragment
三个路由不能再调用它取 client 传给 DimensionSuggester/FragmentRefiner——
否则会在请求期抛 AttributeError。这三个路由此前完全没有测试覆盖，本次改动
（app.py 无条件挂 GeminiLogoVisionAnalyzer + 路由不再取/传 client）新增覆盖。
"""
from __future__ import annotations

import pytest


@pytest.fixture
def client():
    import app as app_module
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client()


def test_suggest_dimensions_calls_suggester_without_client_injection(client, monkeypatch):
    import web.logo_prompt_v2 as v2

    captured = {}

    class _FakeSuggester:
        def __init__(self):
            captured["constructed"] = True

        def suggest(self, theme, existing_ids=None, count=3, image_bytes=None):
            captured["theme"] = theme
            captured["count"] = count
            return [{"id": "new_dim", "name_zh": "新维度"}]

    monkeypatch.setattr(v2, "DimensionSuggester", _FakeSuggester)

    resp = client.post(
        "/api/logo-prompts/v2/themes/word/suggest-dimensions",
        json={"existing_ids": ["a"], "count": 2},
    )
    assert resp.status_code == 200
    assert resp.get_json()["suggestions"][0]["id"] == "new_dim"
    assert captured["constructed"] is True
    assert captured["theme"] == "word"
    assert captured["count"] == 2


def test_suggest_dimensions_maps_runtime_error_to_502(client, monkeypatch):
    import web.logo_prompt_v2 as v2

    class _FakeSuggester:
        def suggest(self, *a, **k):
            raise RuntimeError("全部中转站均失败")

    monkeypatch.setattr(v2, "DimensionSuggester", _FakeSuggester)
    resp = client.post("/api/logo-prompts/v2/themes/word/suggest-dimensions", json={})
    assert resp.status_code == 502


def test_refine_fragment_calls_refiner_without_client_injection(client, monkeypatch):
    import web.logo_prompt_v2 as v2

    class _FakeRefiner:
        def refine(self, raw_input, dimension_name="", theme=""):
            return {"prompt_fragment": f"polished:{raw_input}", "name_zh": "标签"}

    monkeypatch.setattr(v2, "FragmentRefiner", _FakeRefiner)
    resp = client.post("/api/logo-prompts/v2/refine-fragment", json={"raw_input": "圆角"})
    assert resp.status_code == 200
    assert resp.get_json()["prompt_fragment"] == "polished:圆角"


def test_translate_fragment_calls_refiner_without_client_injection(client, monkeypatch):
    import web.logo_prompt_v2 as v2

    class _FakeRefiner:
        def translate(self, prompt_fragment):
            return f"翻译:{prompt_fragment}"

    monkeypatch.setattr(v2, "FragmentRefiner", _FakeRefiner)
    resp = client.post("/api/logo-prompts/v2/translate-fragment", json={"text": "rounded"})
    assert resp.status_code == 200
    assert resp.get_json()["translation"] == "翻译:rounded"


def test_suggest_dimensions_unavailable_when_vision_not_registered(client, monkeypatch):
    import app as app_module
    monkeypatch.setattr(app_module.app, "logo_prompt_v2_vision", None, raising=False)
    resp = client.post("/api/logo-prompts/v2/themes/word/suggest-dimensions", json={})
    assert resp.status_code == 503
