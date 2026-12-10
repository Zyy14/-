import json
from pathlib import Path


TEMPLATE = Path(__file__).parents[1] / "templates" / "warm-editorial-style.json"


def _steps() -> dict[str, dict]:
    data = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    return {step["id"]: step for step in data["steps"]}


def test_phone_tiles_use_three_context_photos_without_app_focus_callouts():
    steps = _steps()

    assert not any(step["type"] == "analyze_screenshot_features" for step in steps.values())
    assert not any(step["type"] == "compose_focus_callout" for step in steps.values())
    for step_id in ("context1", "context2", "context3"):
        step = steps[step_id]
        assert step["type"] == "gen_cards"
        assert step["params"]["count"] == 3
        assert len(step["params"]["card_w_fracs"]) == 3
        assert len(set(step["params"]["card_w_fracs"])) == 3
        assert step["params"]["shadow"]["blur"] >= 20
        assert step["params"]["shadow"]["opacity"] >= 120


def test_context_collages_have_guides_and_strict_photo_quality_gates():
    steps = _steps()

    for index in (1, 2, 3):
        guide_id = f"context_guide{index}"
        step = steps[f"context{index}"]
        assert guide_id in step["inputs"]
        gate = step["params"]["quality_gate"]
        assert gate["threshold"] >= 84
        dimensions = {item["id"]: item for item in gate["dimensions"]}
        assert dimensions["phone_preservation"]["min_score"] >= 88
        assert dimensions["small_context_images"]["min_score"] >= 84
        assert dimensions["same_model_identity"]["min_score"] >= 90


def test_context_cards_stay_on_phone_outer_edges_and_clear_title_band():
    steps = _steps()
    tile_ranges = {1: (0.25, 0.50), 2: (0.50, 0.75), 3: (0.75, 1.00)}

    for index, (left, right) in tile_ranges.items():
        centers = steps[f"context{index}"]["params"]["centers"]
        assert all(left <= x <= right and y >= 0.30 for x, y in centers)
        # At least one card on each side of the centered phone.
        tile_mid = (left + right) / 2
        assert any(x < tile_mid for x, _ in centers)
        assert any(x > tile_mid for x, _ in centers)


def test_context_card_centers_leave_complete_tile_edge_gutters():
    steps = _steps()
    tile_ranges = {1: (0.25, 0.50), 2: (0.50, 0.75), 3: (0.75, 1.00)}

    for index, (left, right) in tile_ranges.items():
        params = steps[f"context{index}"]["params"]
        # Reserve half the deterministic card width plus a 1% full-canvas
        # gutter for rotation, white border, and the local PIL shadow.
        for (x, _), width in zip(params["centers"], params["card_w_fracs"]):
            half_rotated_bbox = width * 0.72
            assert x - half_rotated_bbox >= left + 0.005
            assert x + half_rotated_bbox <= right - 0.005
