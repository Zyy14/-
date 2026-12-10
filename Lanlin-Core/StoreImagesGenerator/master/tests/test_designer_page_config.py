from core.designer.page_config import (
    collect_title_texts,
    join_slogan,
    mirror_draft,
    placement_size,
    plan_title_copies,
    resolve_draft_copy,
    resolve_models,
    resolve_placements,
    resolve_screenshot_count,
    resolve_title_slots,
    select_page_screenshots,
)


def test_legacy_model_and_title_become_one_slot_and_one_placement():
    cfg = {"has_model": True, "model_gender": "male", "title_x": 12, "title_y": 34}
    assert resolve_models(cfg) == [{"gender": "male"}]
    assert resolve_placements(cfg) == [{"x": 12, "y": 34, "scale": 1.0}]


def test_legacy_ai_copy_ignores_leftover_slogan():
    cfg = {"slogan_mode": "ai", "slogan": "手填的旧标题"}
    assert resolve_draft_copy(cfg, task_slogan="任务标题") == ("", "", "ai")


def test_legacy_manual_slogan_splits_on_first_line_and_falls_back_to_task():
    assert resolve_draft_copy({"slogan": "Track\nEvery Day"}) == ("Track", "Every Day", "manual")
    assert resolve_draft_copy({"slogan": ""}, task_slogan="From Task") == ("From Task", "", "manual")


def test_empty_copy_fields_stay_manual_until_slogan_mode_is_ai():
    assert resolve_draft_copy({"main_title": "", "subtitle": "  "}) == ("", "", "manual")
    assert resolve_draft_copy({"main_title": "Only Main", "subtitle": ""}) == ("Only Main", "", "manual")


def test_slogan_mode_ai_wins_over_filled_copy():
    assert resolve_draft_copy({
        "slogan_mode": "ai",
        "main_title": "Keep",
        "subtitle": "Me",
    }) == ("", "", "ai")


def test_models_cap_invalid_gender_and_scale_clamp():
    cfg = {
        "models": [{"gender": "female"}, {"gender": "nope"}, {"gender": "male"}, {"gender": "female"}, {"gender": "male"}],
        "title_placements": [{"x": "8", "y": None, "scale": 9}, {"x": 1, "y": 2, "scale": 0}],
    }
    assert resolve_models(cfg) == [
        {"gender": "female"},
        {"gender": "female"},
        {"gender": "male"},
        {"gender": "female"},
    ]
    assert resolve_placements(cfg) == [
        {"x": 8, "y": 0, "scale": 2.0},
        {"x": 1, "y": 2, "scale": 0.25},
    ]
    assert placement_size(1) == (1290, 543)
    assert placement_size(0.5) == (645, 272)


def test_empty_placements_stay_empty_and_template_flags_are_legacy():
    assert resolve_placements({"title_placements": []}) == []
    page = {"has_person": True, "model_gender": "female"}
    assert resolve_models(page, legacy_flag="has_person") == [{"gender": "female"}]
    title = {"x": 5, "y": 6}
    assert resolve_placements(title, placements_key="placements", x_key="x", y_key="y") == [
        {"x": 5, "y": 6, "scale": 1.0}
    ]


def test_legacy_copy_repeats_across_placements_and_ai_drops_slogan():
    slotted, slots = resolve_title_slots({
        "main_title": "Track",
        "subtitle": "Daily",
        "title_placements": [
            {"x": 1, "y": 2, "scale": 1},
            {"x": 3, "y": 4, "scale": 0.5},
        ],
    })
    assert slotted is False
    assert slots == [
        {"text": "Track\nDaily", "x": 1, "y": 2, "scale": 1.0},
        {"text": "Track\nDaily", "x": 3, "y": 4, "scale": 0.5},
    ]
    _, ai_slots = resolve_title_slots({
        "slogan_mode": "ai",
        "slogan": "Old",
        "title_x": 5,
        "title_y": 6,
    })
    assert ai_slots == [{"text": "", "x": 5, "y": 6, "scale": 1.0}]


def test_titles_field_caps_at_four_and_empty_array_stays_empty():
    slotted, slots = resolve_title_slots({
        "titles": [{"text": "A"}, {"text": "B"}, {"text": "C"}, {"text": "D"}, {"text": "E"}],
    })
    assert slotted is True
    assert [item["text"] for item in slots] == ["A", "B", "C", "D"]
    assert resolve_title_slots({"titles": []}) == (True, [])


def test_plan_splits_manual_preview_and_published_external_title():
    slots = [
        {"text": "", "x": 0, "y": 0, "scale": 1},
        {"text": "Kept", "x": 1, "y": 1, "scale": 1},
        {"text": "  ", "x": 2, "y": 2, "scale": 1},
    ]
    assert plan_title_copies(slots, slotted=True, mode="manual", published=False) == [
        ("fixed", ""),
        ("fixed", "Kept"),
        ("ai",),
    ]
    assert plan_title_copies(slots, slotted=True, mode="ai", published=False) == [
        ("ai",),
        ("ai",),
        ("ai",),
    ]
    published = [
        {"text": "Preview", "x": 0, "y": 0, "scale": 1},
        {"text": "Preview 2", "x": 1, "y": 1, "scale": 1},
    ]
    assert plan_title_copies(
        published, slotted=True, mode="manual", published=True, external="Project",
    ) == [("fixed", "Project"), ("ai",)]
    assert plan_title_copies(
        published, slotted=True, mode="manual", published=True, external="",
    ) == [("fixed", ""), ("ai",)]


def test_collect_title_texts_skips_duplicate_ai_line():
    texts, failed, written = collect_title_texts(
        [("fixed", "Kept"), ("ai",), ("ai",)],
        lambda avoid: "Fresh" if avoid == ["Kept"] else "Kept",
    )
    assert texts == ["Kept", "Fresh", ""]
    assert failed == [3]
    assert written == [(2, "Fresh")]


def test_mirror_writes_new_and_legacy_fields():
    cfg = {
        "models": [{"gender": "male"}, {"gender": "female"}],
        "main_title": "Track",
        "subtitle": "Daily",
        "title_placements": [{"x": 10, "y": 20, "scale": 0.5}],
    }
    mirror_draft(cfg)
    assert cfg["has_model"] is True
    assert cfg["model_gender"] == "male"
    assert cfg["title_x"] == 10
    assert cfg["title_y"] == 20
    assert cfg["slogan"] == "Track\nDaily"
    assert cfg["slogan_mode"] == "manual"
    assert join_slogan("Track", "") == "Track"


def test_screenshot_count_defaults_and_clamps():
    assert resolve_screenshot_count({}) == 1
    assert resolve_screenshot_count({"screenshot_count": "nope"}) == 1
    assert resolve_screenshot_count({"screenshot_count": 0}) == 1
    assert resolve_screenshot_count({"screenshot_count": 9}) == 4
    assert resolve_screenshot_count({"screenshot_count": 3}) == 3


def test_select_page_screenshots_uses_ordinal_when_count_is_one():
    incoming = ["a", "b", "c"]
    assert select_page_screenshots(incoming, 1, 1, use_count=False) == ["b"]
    assert select_page_screenshots(incoming, 1, 3, use_count=False) == ["b"]
    assert select_page_screenshots(incoming, 5, 1, use_count=False) == []


def test_select_page_screenshots_takes_prefix_when_count_is_used():
    incoming = ["a", "b"]
    assert select_page_screenshots(incoming, 1, 3, use_count=True) == ["a", "b"]
    assert select_page_screenshots(["a", "b", "c", "d"], 2, 3, use_count=True) == ["a", "b", "c"]
