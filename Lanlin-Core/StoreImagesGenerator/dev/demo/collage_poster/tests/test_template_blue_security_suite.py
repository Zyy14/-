"""blue-security-suite 的 AI 内容层编排约束。"""
from __future__ import annotations

from pathlib import Path

from demo.collage_poster.engine import load_template
from demo.collage_poster.handlers import HANDLERS

_TEMPLATE = Path(__file__).resolve().parents[1] / "templates" / "blue-security-suite.json"


def _steps():
    template = load_template(_TEMPLATE, HANDLERS.keys())
    return template, {step["id"]: step for step in template["steps"]}


def test_template_uses_photographic_cards_parallel_to_shared_phone_for_p1_p2():
    template, steps = _steps()
    assert steps["p12_reference"]["type"] == "stitch_reference"
    assert steps["p12_reference"]["inputs"] == ["screen0", "screen1"]
    layer = steps["p12_foreground_layer"]
    assert layer["type"] == "gen_cards"
    assert layer["inputs"] == [
        "p12_foreground_prompt", "p12_layout_guide", "screen0", "screen1",
        "scene_model1hero", "scene_model2a", "scene_model2b",
    ]
    assert layer["params"]["count"] == 3
    assert layer["params"]["angles"] == [20, 20, 20]
    assert layer["params"]["shadow"]["color"] == [35, 67, 105]
    assert "p1_callout" not in steps and "p2_callout" not in steps
    prompt = steps["p12_foreground_prompt"]["params"]["content"]
    assert "tile-1 hero context" in prompt
    assert "real editorial photography" in prompt
    assert "never an icon, illustration" in prompt
    gate = layer["params"]["quality_gate"]
    assert any(dim["id"] == "photographic_hero" for dim in gate["dimensions"])
    assert any(dim["id"] == "phone_parallel_angle" for dim in gate["dimensions"])
    assert template["debug_outputs"] == [
        "screen0", "screen1", "screen2", "screen3", "bg_tile",
        "p12_foreground_layer", "p3_context", "p4_context", "p5_context",
    ]


def test_template_replaces_screen_photos_before_layout_and_theme_analysis():
    _template, steps = _steps()
    for index in range(4):
        assert steps[f"screen_model{index}"]["type"] == "pick_person"
        assert steps[f"screen_model{index}"]["params"]["distinct_group"] == "blue-security-suite-people"
        assert steps[f"screen{index}"]["type"] == "replace_screen_photo"
        assert steps[f"screen{index}"]["inputs"] == [f"shot{index}", f"screen_model{index}"]
    assert steps["theme"]["inputs"] == ["screen0", "screen1", "screen2", "screen3"]
    assert steps["phone01"]["inputs"][1] == "screen0"


def test_template_uses_warm_editorial_gen_cards_above_p3_to_p5_phones():
    _template, steps = _steps()
    screens = {3: "screen1", 4: "screen2", 5: "screen3"}
    for index in (3, 4, 5):
        layer = steps[f"p{index}_context"]
        assert layer["type"] == "gen_cards"
        assert layer["inputs"] == [
            f"p{index}_context_prompt", f"p{index}_layout_guide", screens[index],
            f"scene_model{index}a", f"scene_model{index}b",
        ]
        assert layer["params"]["count"] == 2
        assert len(layer["params"]["card_w_fracs"]) == 2
        assert len(layer["params"]["centers"]) == 2
        assert len(layer["params"]["angles"]) == 2
        assert layer["params"]["shadow"] == {
            "blur": 24, "opacity": 145, "offset": [8, 12],
            "grow": 3, "color": [35, 67, 105],
        }
        assert "quality_gate" in layer["params"]
        prompt = steps[f"p{index}_context_prompt"]["params"]["content"]
        assert "10-14 px white outer frame" in prompt
        assert "PIL adds it later" in prompt
        assert "never reuse one model" in prompt
        for suffix in ("a", "b"):
            assert steps[f"scene_model{index}{suffix}"]["params"]["distinct_group"] == "blue-security-suite-people"
        assert steps[f"scene_model{index}a"]["params"]["index"] != steps[f"scene_model{index}b"]["params"]["index"]
        assert steps[f"with_p{index}_context"]["inputs"] == [f"phone{index}", f"p{index}_context"]
        assert steps[f"title{index}_layer"]["inputs"][0] == f"with_p{index}_context"


def test_background_is_cool_tech_and_quality_gated():
    _template, steps = _steps()
    assert steps["bg_style_reference"]["type"] == "load_asset"
    hint = steps["bg_prompt"]["params"]["prompt_hint"]
    assert "cool white" in hint and "pale icy blue" in hint
    assert "quality_gate" in steps["bg_tile"]["params"]
