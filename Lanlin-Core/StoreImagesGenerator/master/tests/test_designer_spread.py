"""连页：分组、合并参考图、等分裁切、宽图 Prompt、分析是否仍有效。"""
from __future__ import annotations

import pytest
from PIL import Image

from core.designer import spread


def _page(index, **extra):
    page = {
        "index": index,
        "ref_image": f"ref_p{index}.png",
        "config": {"render_mode": "ai_edit", "ai_prompt": f"panel {index}"},
    }
    page.update(extra)
    return page


def test_assign_groups_writes_shared_spread_and_rejects_gap():
    pages = [_page(i) for i in range(4)]
    spread.assign_groups(pages, [[0, 1], [2, 3]])
    assert pages[0]["spread"]["id"] == "p0-p1"
    assert pages[0]["spread"]["index"] == 0
    assert pages[1]["spread"]["index"] == 1
    assert pages[0]["spread"]["count"] == 2
    assert pages[0]["spread"]["ref"] == pages[1]["spread"]["ref"]
    assert "spread" not in pages[2] or pages[2]["spread"]["id"] == "p2-p3"

    with pytest.raises(ValueError, match="相邻"):
        spread.assign_groups([_page(i) for i in range(3)], [[0, 2]])


def test_assign_groups_rejects_over_six_and_non_ai_edit():
    pages = [_page(i) for i in range(7)]
    with pytest.raises(ValueError, match="6"):
        spread.assign_groups(pages, [list(range(7))])

    mixed = [_page(0), _page(1, config={"render_mode": "fan", "ai_prompt": "x"})]
    with pytest.raises(ValueError, match="整图 AI"):
        spread.assign_groups(mixed, [[0, 1]])


def test_membership_change_marks_stale_not_blank():
    pages = [_page(0), _page(1)]
    spread.assign_groups(pages, [[0, 1]])
    for page in pages:
        page["analysis"] = {"ai_prompt": "wide"}
        page["analysis_for"] = pages[0]["spread"]["id"]
    spread.assign_groups(pages, [])
    assert "spread" not in pages[0]
    assert pages[0]["analysis_for"] == "stale"
    assert pages[1]["analysis_for"] == "stale"
    assert spread.analysis_is_current(pages[0]) is False


def test_legacy_page_without_marker_stays_current():
    page = _page(0, analysis={"ai_prompt": "old"})
    assert spread.analysis_is_current(page) is True
    page["analysis_for"] = ""
    assert spread.analysis_is_current(page) is True


def test_phone_crosses_does_not_attach_screenshot():
    assert spread.phone_needs_screenshot("center") is True
    assert spread.phone_needs_screenshot("left") is True
    assert spread.phone_needs_screenshot("none") is False
    assert spread.phone_needs_screenshot("crosses-left") is False
    assert spread.phone_needs_screenshot("crosses-right") is False


def test_merge_equal_slices_uses_original_span():
    original = Image.new("RGB", (40, 10), (0, 0, 0))
    for x, color in ((0, (255, 0, 0)), (10, (0, 255, 0)), (20, (0, 0, 255)), (30, (255, 255, 0))):
        for dx in range(10):
            for y in range(10):
                original.putpixel((x + dx, y), color)
    slices = [original.crop((i * 10, 0, (i + 1) * 10, 10)) for i in range(4)]
    merged = spread.merge_reference(
        slices[1:3],
        original=original,
        split_points=[0, 10, 20, 30, 40],
        page_indexes=[1, 2],
        page_count=4,
    )
    assert merged.size == (1290 * 2, 2796)
    # 整段截取后再缩放，左半仍偏绿、右半仍偏蓝，而不是把切片各自拉过一次后接错。
    assert merged.getpixel((100, 100))[1] > merged.getpixel((100, 100))[2]
    assert merged.getpixel((1400, 100))[2] > merged.getpixel((1400, 100))[1]


def test_merge_without_original_resizes_each_slice():
    slices = [
        Image.new("RGB", (10, 30), (255, 0, 0)),
        Image.new("RGB", (40, 10), (0, 0, 255)),
    ]
    merged = spread.merge_reference(
        slices, original=None, split_points=None, page_indexes=[0, 1], page_count=2,
    )
    assert merged.size == (1290 * 2, 2796)
    assert merged.getpixel((10, 10))[0] > 200
    assert merged.getpixel((1300, 10))[2] > 200


def test_split_points_mismatch_refuses_original_crop():
    original = Image.new("RGB", (20, 10), (1, 2, 3))
    slices = [original.crop((0, 0, 10, 10)), original.crop((10, 0, 20, 10))]
    with pytest.raises(ValueError, match="重新切分"):
        spread.merge_reference(
            slices,
            original=original,
            split_points=[0, 10],
            page_indexes=[0, 1],
            page_count=2,
        )


def test_crop_spread_splits_exact_halves():
    wide = Image.new("RGB", (1290 * 2, 2796), (0, 0, 0))
    for x in range(1290):
        wide.putpixel((x, 0), (255, 0, 0))
    left, right = spread.crop_spread(wide, 2)
    assert left.size == (1290, 2796)
    assert right.size == (1290, 2796)
    assert left.getpixel((0, 0))[:3] == (255, 0, 0)
    assert right.getpixel((0, 0))[:3] == (0, 0, 0)


def test_assign_groups_copies_anchor_config_to_every_member():
    pages = [_page(0), _page(1)]
    pages[0]["config"]["ai_prompt"] = "shared"
    pages[1]["config"]["ai_prompt"] = "other"
    spread.assign_groups(pages, [[0, 1]])
    assert pages[1]["config"]["ai_prompt"] == "shared"
    assert pages[0]["config"] is not pages[1]["config"]


def test_spread_prompt_uses_one_configuration_for_the_wide_image():
    text = spread.build_spread_prompt({
        "ai_prompt": "Keep one phone centered on the canvas.",
        "bg_prompt": "",
        "lock_text": "",
        "title_mode": "separate",
        "title_text": "",
        "screenshots": ["screenshot-a.png"],
        "models": ["woman"],
    }, 2)
    assert "reference.png" in text
    assert "2580×2796" in text or "2580x2796" in text
    assert "Panel 1" not in text and "Panel 2" not in text
    assert "screenshot-a.png" in text
    assert "one continuous background" in text
    assert "only layout direction" in text
    assert "Do not paint any title text" in text


def test_expand_indices_includes_whole_group_once():
    pages = [_page(i) for i in range(3)]
    spread.assign_groups(pages, [[1, 2]])
    units = spread.units_for(pages, [1])
    assert len(units) == 1
    assert [page["index"] for page in units[0]] == [1, 2]

    all_units = spread.units_for(pages, [0, 1, 2])
    assert [[page["index"] for page in unit] for unit in all_units] == [[0], [1, 2]]


def test_stored_group_errors_when_count_disagrees():
    pages = [_page(0), _page(1)]
    spread.assign_groups(pages, [[0, 1]])
    pages[1]["spread"]["count"] = 3
    errors = spread.validate_stored(pages)
    assert errors
