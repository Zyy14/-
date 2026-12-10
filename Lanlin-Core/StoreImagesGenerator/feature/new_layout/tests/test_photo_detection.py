"""屏内换图触发判据：_largest_embedded_photo_ratio + resolve_person_mode。

判据语义：截图里「最大一张内嵌实景照」占整屏面积比 >= UI_PHOTO_AREA_THRESHOLD
才进 REPLACE，否则 OVERLAY。平面 UI / 纯色卡片 / 灰底文字不应触发。
"""

from __future__ import annotations

import random

from PIL import Image

import config
from core.image_utils import (
    _largest_embedded_photo_ratio,
    resolve_person_mode,
    PERSON_MODE_REPLACE,
    PERSON_MODE_OVERLAY,
)


def _flat_ui(tmp_path):
    """纯色「UI」截图：大白底 + 一块纯色卡片，无任何照片纹理。"""
    p = tmp_path / "flat.png"
    im = Image.new("RGB", (300, 650), (250, 250, 250))
    for y in range(120, 240):
        for x in range(20, 280):
            im.putpixel((x, y), (90, 140, 110))  # 纯色卡片
    im.save(p)
    return str(p)


def _with_photo(tmp_path, frac_h=0.45):
    """白底 UI 下方贴一块高彩度块状纹理，模拟内嵌实景照。

    用 8px 色块而非逐像素噪声：逐像素噪声在降采样到 ~120px 宽时会被均值抹平、
    方差塌缩；块状纹理缩放后仍保留方差与饱和度，更贴近真实照片的降采样行为。
    """
    p = tmp_path / "photo.png"
    w, h = 300, 650
    im = Image.new("RGB", (w, h), (250, 250, 250))
    rnd = random.Random(42)
    y0 = int(h * (1 - frac_h))
    for by in range(y0, h - 10, 8):
        for bx in range(20, w - 20, 8):
            col = (rnd.randint(120, 255), rnd.randint(30, 150), rnd.randint(0, 70))
            for y in range(by, min(by + 8, h - 10)):
                for x in range(bx, min(bx + 8, w - 20)):
                    im.putpixel((x, y), col)
    im.save(p)
    return str(p)


def test_flat_ui_has_no_photo(tmp_path):
    assert _largest_embedded_photo_ratio(_flat_ui(tmp_path)) < config.UI_PHOTO_AREA_THRESHOLD


def test_embedded_photo_detected(tmp_path):
    assert _largest_embedded_photo_ratio(_with_photo(tmp_path)) >= config.UI_PHOTO_AREA_THRESHOLD


def test_missing_path_is_zero(tmp_path):
    assert _largest_embedded_photo_ratio(None) == 0.0
    assert _largest_embedded_photo_ratio(str(tmp_path / "nope.png")) == 0.0


def test_resolve_person_mode_uses_photo_ratio(tmp_path):
    assert resolve_person_mode({}, _with_photo(tmp_path)) == PERSON_MODE_REPLACE
    assert resolve_person_mode({}, _flat_ui(tmp_path)) == PERSON_MODE_OVERLAY


def test_page_explicit_flag_overrides_heuristic(tmp_path):
    # page.has_ui_person 显式标记优先于像素判据。
    assert resolve_person_mode({"has_ui_person": True}, _flat_ui(tmp_path)) == PERSON_MODE_REPLACE
    assert resolve_person_mode({"has_ui_person": False}, _with_photo(tmp_path)) == PERSON_MODE_OVERLAY
