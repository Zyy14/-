"""粉色日志：门槛过关即停，单格背景走 1K。"""
from __future__ import annotations

import json
from pathlib import Path


_TEMPLATE = Path("demo/collage_poster/templates/pink-journal.json")


def test_gates_stop_when_passed_and_background_is_1k():
    template = json.loads(_TEMPLATE.read_text(encoding="utf-8"))
    steps = {step["id"]: step for step in template["steps"]}
    assert steps["bg_tile"]["params"]["size"] == "709x1536"
    for step_id in ("top_hero_layer", "lower_title_decor_layer", "progress_cards"):
        gate = steps[step_id]["params"]["quality_gate"]
        assert gate["strategy"] == "stop_on_threshold"
        assert gate["max_attempts"] == 3
