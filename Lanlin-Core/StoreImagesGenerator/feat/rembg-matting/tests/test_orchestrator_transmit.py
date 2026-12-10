"""generate_single 参数透传单测：不触发 AI / PIL，只验证新参数流到位。"""
from __future__ import annotations

from unittest import mock

import core.orchestrator as orch


def test_generate_single_passes_model_spec_and_subtitle(tmp_path, monkeypatch):
    seen = {}

    def fake_finalize(*a, **k):
        seen["model_spec"] = k.get("model_spec")
        seen["model_override"] = k.get("model_override")

    def fake_headline(*a, **k):
        seen["show_subtitle"] = k.get("show_subtitle")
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
            overrides={"subtitle": "off"},
            model_spec_id="right_small",
            batch_stamp="20260615_000000000000",
        )
    except Exception:
        pass

    assert seen.get("show_subtitle") is False
    assert seen.get("model_spec") is not None
