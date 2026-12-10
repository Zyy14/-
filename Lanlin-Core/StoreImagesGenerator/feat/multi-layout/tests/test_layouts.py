"""布局回归测试。

centered_top 必须与历史实现像素级一致：这些 golden 值是在重构前从旧的
image_utils._calc_app_frame / _theme_sticker_slots / text_overlay 顶部估算中
实测捕获的，任何改动若让它们漂移，即视为回归。
"""

from __future__ import annotations

import config
from core.layouts import get_layout, list_layouts, frame_offset_for_width
from core.layouts.registry import DEFAULT_LAYOUT_ID


CANVAS = (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)  # (1080, 1920)


# ---------- frame_offset ----------

def test_frame_offset_golden():
    assert frame_offset_for_width(400) == 13
    assert frame_offset_for_width(500) == 17
    assert frame_offset_for_width(1000) == 34


# ---------- centered_top: app_frame ----------

def test_centered_top_app_frame_golden():
    lay = get_layout("centered_top")
    assert lay.app_frame(CANVAS, (1179, 2556)) == (170, 278, 739, 1603)
    assert lay.app_frame(CANVAS, (1290, 2796)) == (170, 278, 739, 1603)
    assert lay.app_frame(CANVAS, (1170, 2532)) == (170, 278, 740, 1603)


# ---------- centered_top: sticker_slots ----------

def test_centered_top_sticker_slots_golden():
    lay = get_layout("centered_top")
    frame = (170, 278, 739, 1603)
    slots = lay.sticker_slots(frame, sz=172)
    assert slots == {
        "left_top": (-12, 419),
        "left_mid": (-17, 914),
        "right_top": (943, 419),
        "bezel_left": (40, 790),
        "bezel_right": (851, 502),
    }


# ---------- centered_top: model_anchor ----------

def test_centered_top_model_anchor_golden():
    lay = get_layout("centered_top")
    # 历史 _paste_corner_model: x = bw - target_w + int(target_w*0.35), y = bh - target_h
    assert lay.model_anchor(CANVAS, (600, 998)) == (1080 - 600 + 210, 1920 - 998)


# ---------- centered_top: headline_box ----------

def test_centered_top_headline_box_golden():
    lay = get_layout("centered_top")
    # 历史 add_headline 顶部估算：phone_top=278, frame_offset(est)=24,
    # phone_top_outer=254, band_bottom=254-40=214, band_top=int(1920*0.02)=38
    frame = (170, 278, 739, 1603)
    band_top, band_bottom, cx = lay.headline_box(CANVAS, frame)
    assert band_top == 38
    assert band_bottom == 214
    assert cx == 540


# ---------- registry / lookup ----------

def test_default_layout_is_centered_top():
    assert DEFAULT_LAYOUT_ID == "centered_top"
    assert get_layout(None).id == "centered_top"
    assert get_layout("").id == "centered_top"
    assert get_layout("nonexistent").id == "centered_top"


def test_get_layout_caches_instances():
    assert get_layout("centered_top") is get_layout("centered_top")


def test_list_layouts_shape():
    items = list_layouts()
    assert items[0] == {"id": "centered_top", "label": "居中吸顶（默认）"}
    ids = [it["id"] for it in items]
    assert "phone_bottom" in ids
    for it in items:
        assert set(it.keys()) == {"id", "label"}


# ---------- phone_bottom: app_frame sits at bottom ----------

def test_phone_bottom_app_frame_anchored_to_bottom():
    lay = get_layout("phone_bottom")
    ax, ay, aw, ah = lay.app_frame(CANVAS, (1179, 2556))
    fo = frame_offset_for_width(aw)
    bottom_pad = int(config.CANVAS_HEIGHT * config.SCREEN_BOTTOM_MARGIN_FRAC)
    # 外框底边应贴到 (ch - bottom_pad)
    assert ay + ah + fo == config.CANVAS_HEIGHT - bottom_pad
    # 水平居中
    assert ax == (config.CANVAS_WIDTH - aw) // 2
    # 吸底应比吸顶更靠下
    top_frame = get_layout("centered_top").app_frame(CANVAS, (1179, 2556))
    assert ay > top_frame[1]
