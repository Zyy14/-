"""Dating 粉渐变：只有首图 AI 贴手机带质量门，不过就重出。"""
from __future__ import annotations

from pathlib import Path

from demo.collage_poster.engine import load_template
from demo.collage_poster.handlers import HANDLERS

_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "dating.json"


def _steps():
    template = load_template(_TEMPLATE, HANDLERS.keys())
    return {step["id"]: step for step in template["steps"]}


def test_dating_hero_phone_gate_reviews_raw_phone_before_key_and_place():
    steps = _steps()
    raw = steps["hero_phone"]
    gate = raw["params"]["quality_gate"]
    assert raw["type"] == "place_phone"
    assert raw["inputs"] == ["shot1", "mk"]
    assert raw["params"]["mode"] == "ai_raw"
    assert gate["strategy"] == "stop_on_threshold"
    assert gate["max_attempts"] >= 2
    refs = gate["references"]
    assert {"source": "product", "id": "mk"} in [
        {k: item[k] for k in ("source", "id")} for item in refs
    ]
    assert {"source": "product", "id": "shot1"} in [
        {k: item[k] for k in ("source", "id")} for item in refs
    ]
    dim_ids = {dim["id"] for dim in gate["dimensions"]}
    assert {"device_geometry", "screen_fidelity"} <= dim_ids

    placed = steps["hero"]
    assert placed["type"] == "place_phone"
    assert placed["inputs"] == ["bg", "hero_phone"]
    assert placed["params"]["mode"] == "ai_place"
    assert "quality_gate" not in placed["params"]
    for page_id in ("sc2p", "sc3p", "sc4p"):
        assert "quality_gate" not in steps[page_id]["params"]
