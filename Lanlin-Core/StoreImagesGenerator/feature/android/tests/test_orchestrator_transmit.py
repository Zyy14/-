"""generate_single 参数透传单测：不触发 AI / PIL，只验证新参数流到位。"""
from __future__ import annotations

from unittest import mock

import core.orchestrator as orch


def test_generate_single_passes_model_spec(tmp_path, monkeypatch):
    seen = {}

    def fake_finalize(*a, **k):
        seen["model_spec"] = k.get("model_spec")
        seen["model_override"] = k.get("model_override")

    def fake_headline(*a, **k):
        seen["headline_called"] = True
        return a[0] if a else ""

    monkeypatch.setattr(orch, "_finalize_composite", fake_finalize)
    monkeypatch.setattr(orch.text_overlay, "add_headline", fake_headline)
    monkeypatch.setattr(orch, "_get_ai_theme", lambda *a, **k: None)

    fake_client = mock.MagicMock()
    monkeypatch.setattr(orch.config, "get_client", lambda: fake_client)
    monkeypatch.setattr(orch, "_extract_image", lambda r: b"\x89PNG_fake")

    product = {
        "id": "t",
        "name": "Test App",
        "type": "App",
        "pages": [{"index": 1, "title": "Hello World"}],
    }
    page = product["pages"][0]

    try:
        orch.generate_single(
            product, page, variant=0,
            overrides={},
            model_spec_id="right_small",
            batch_stamp="20260615_000000000000",
        )
    except Exception:
        pass

    assert seen.get("model_spec") is not None


def test_generate_corner_model_single_passes_through(monkeypatch):
    """generate_corner_model_single 应把 product/page/refs 透传给 _ai_generate_corner_model
    并原样返回其结果路径。"""
    from unittest import mock as _mock

    monkeypatch.setattr(orch.config, "get_client", lambda: _mock.MagicMock())
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(orch.config, "resolve_person_generation", lambda mid: "ALLOW_ADULT")

    seen = {}

    def _fake_ai(client, model_id, cfg, refs, product, page, load_img, **k):
        seen["refs"] = list(refs)
        seen["product"] = product
        seen["page"] = page
        seen["model_id"] = model_id
        return "/tmp/fake_corner.png"

    monkeypatch.setattr(orch, "_ai_generate_corner_model", _fake_ai)

    product = {"id": "p", "name": "Demo", "type": "App", "theme": "scene"}
    page = {"index": 4}
    out = orch.generate_corner_model_single(
        product, page, ["/tmp/ref1.png"], model="gemini-x",
    )
    assert out == "/tmp/fake_corner.png"
    assert seen["refs"] == ["/tmp/ref1.png"]
    assert seen["page"]["index"] == 4
    assert seen["product"]["id"] == "p"
    assert seen["model_id"] == "gemini-x"


def test_generate_corner_model_single_returns_none_on_failure(monkeypatch):
    """_ai_generate_corner_model 抛异常 → 返回 None（不向上抛）。"""
    from unittest import mock as _mock

    monkeypatch.setattr(orch.config, "get_client", lambda: _mock.MagicMock())
    monkeypatch.setattr(orch.config, "resolve_model", lambda m: m or "gemini-x")
    monkeypatch.setattr(orch.config, "resolve_person_generation", lambda mid: "ALLOW_ADULT")

    def _boom(*a, **k):
        raise RuntimeError("AI down")

    monkeypatch.setattr(orch, "_ai_generate_corner_model", _boom)

    out = orch.generate_corner_model_single(
        {"id": "p"}, {"index": 1}, ["/tmp/ref.png"], model=None,
    )
    assert out is None
