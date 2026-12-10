"""Screen-photo replacement contracts for the two four-panel templates."""
from __future__ import annotations

from pathlib import Path

import pytest

from demo.collage_poster.engine import load_template
from demo.collage_poster.handlers import HANDLERS

_TEMPLATES_DIR = Path(__file__).resolve().parents[1] / "templates"
_SHOT_IDS = [f"shot{index}" for index in range(1, 5)]
_SCREEN_IDS = [f"screen{index}" for index in range(1, 5)]


@pytest.mark.parametrize("template_id", ["four-panel-showcase", "wide-canvas"])
def test_each_screenshot_is_replaced_with_a_distinct_model_before_generation(template_id: str):
    template = load_template(_TEMPLATES_DIR / f"{template_id}.json", HANDLERS.keys())
    steps = {step["id"]: step for step in template["steps"]}
    group = f"{template_id}-screen-models"

    for offset, (shot_id, screen_id) in enumerate(zip(_SHOT_IDS, _SCREEN_IDS)):
        model_id = f"screen_model{offset + 1}"
        assert steps[model_id] == {
            "id": model_id,
            "type": "pick_person",
            "params": {
                "gender": "female",
                "distinct_group": group,
                "index": offset,
            },
        }
        assert steps[screen_id]["type"] == "replace_screen_photo"
        assert steps[screen_id]["inputs"] == [shot_id, model_id]

    # Background generation must wait for the complete screen-replacement barrier,
    # including templates whose background only visually references one screenshot.
    assert set(steps["bg"]["inputs"]) >= set(_SCREEN_IDS)

    replacement_ids = set(_SCREEN_IDS)
    for step in template["steps"]:
        if step["id"] in replacement_ids:
            continue
        inputs = step.get("inputs", [])
        if isinstance(inputs, str):
            inputs = [inputs]
        raw_screenshots = set(inputs) & set(_SHOT_IDS)
        assert not raw_screenshots, (
            f"{template_id}:{step['id']} must use replaced screen inputs, "
            f"not {sorted(raw_screenshots)}"
        )
