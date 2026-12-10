"""Regression checks for arched-window's tile-0 badge geometry."""
from __future__ import annotations

from pathlib import Path

from demo.collage_poster.engine import load_template
from demo.collage_poster.handlers import HANDLERS


ROOT = Path(__file__).resolve().parents[3]
TEMPLATE_PATH = ROOT / "demo/collage_poster/templates/arched-window.json"


def _step(template: dict, step_id: str) -> dict:
    return next(step for step in template["steps"] if step["id"] == step_id)


def test_repeated_image_gates_stop_when_passed() -> None:
    """徽章、拱窗场景、主情景过关即停，不再固定打满 3 次。"""
    template = load_template(TEMPLATE_PATH, HANDLERS.keys())
    for step_id in ("badge", "scene1", "decor0"):
        gate = _step(template, step_id)["params"]["quality_gate"]
        assert gate["strategy"] == "stop_on_threshold"
        assert gate["max_attempts"] == 3


def test_tile0_badge_canvas_stays_between_content_and_bottom_decor() -> None:
    """Catches a badge canvas that can collide with hero content or footer decor."""
    template = load_template(TEMPLATE_PATH, HANDLERS.keys())
    badge = _step(template, "badge")
    placement = _step(template, "withbadge")

    badge_w, badge_h = badge["params"]["out_size"]
    dx, dy = placement["params"]["offset"]
    canvas_h = 2796
    badge_top = canvas_h - badge_h + dy
    badge_bottom = badge_top + badge_h

    assert badge["params"]["fit_mode"] == "alpha_contain"
    assert (badge_w, badge_h) == (600, 480)
    assert badge_w > badge_h
    assert dx == 65
    assert badge_top == 2070
    assert badge_bottom == 2550
    assert badge_top - 2050 >= 20
    assert 2570 - badge_bottom >= 20
