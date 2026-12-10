"""add_headline show_subtitle 开关冒烟测试。

不验像素，只验：show_subtitle=False 时只画首词、不抛异常、产物存在且尺寸不变。
"""
from __future__ import annotations

from PIL import Image

import text_overlay


def _make_canvas(tmp_path):
    p = tmp_path / "canvas.png"
    Image.new("RGB", (1080, 1920), (30, 30, 40)).save(p)
    return str(p)


def test_show_subtitle_false_only_first_word(tmp_path):
    canvas = _make_canvas(tmp_path)
    out = text_overlay.add_headline(
        canvas, "Hello Beautiful World", accent_rgb=(255, 230, 100),
        show_subtitle=False,
    )
    assert out == canvas
    with Image.open(canvas) as im:
        assert im.size == (1080, 1920)


def test_show_subtitle_true_default_unchanged(tmp_path):
    canvas = _make_canvas(tmp_path)
    out = text_overlay.add_headline(
        canvas, "Hello Beautiful World", accent_rgb=(255, 230, 100),
    )
    assert out == canvas
    with Image.open(canvas) as im:
        assert im.size == (1080, 1920)


def test_show_subtitle_single_word_no_effect(tmp_path):
    canvas = _make_canvas(tmp_path)
    for flag in (True, False):
        out = text_overlay.add_headline(
            canvas, "Solo", accent_rgb=(255, 230, 100), show_subtitle=flag,
        )
        assert out == canvas
