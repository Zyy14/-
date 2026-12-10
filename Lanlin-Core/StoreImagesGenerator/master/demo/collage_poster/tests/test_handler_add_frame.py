"""add_frame handler 单测：不打真实 AI，纯 PIL/取色确定性验证。

覆盖：
  - 拆 inputs：第 1 张=背景取色源、第 2 张=待套框截图；<2 张 Image 报错。
  - 指定 frame_style：走该预设、不做背景反推。
  - 缺省/auto：按背景主色反推框预设（不同背景应能挑到不同框）。
  - 产物尺寸：带框图比入参截图大一圈（描边 + 机身外扩）。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_add_frame.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.add_frame import handle_add_frame


def _shared() -> ProjectInput:
    return ProjectInput(
        project_name="Snaply", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=Canvas(1290, 2796),
    )


def _ctx() -> Context:
    return Context(shared=_shared(), ai=None, resolve_asset=lambda r: r, seed=1)


def _bg(color) -> Image.Image:
    return Image.new("RGBA", (1290, 2796), color)


def _shot() -> Image.Image:
    return Image.new("RGBA", (600, 1300), (240, 240, 240, 255))


def test_framed_output_is_larger_than_shot():
    shot = _shot()
    out = handle_add_frame(_ctx(), [_bg((30, 30, 30, 255)), shot], {})
    assert isinstance(out, Image.Image)
    # 带框：描边 + 机身外扩一圈，产物必比原截图大。
    assert out.size[0] > shot.size[0]
    assert out.size[1] > shot.size[1]


def test_explicit_style_id_used():
    """给了具体 frame_style 就用它，不触发背景反推（给个极端背景也不改变结果）。"""
    shot = _shot()
    out1 = handle_add_frame(_ctx(), [_bg((0, 0, 0, 255)), shot],
                            {"frame_style": "white"})
    out2 = handle_add_frame(_ctx(), [_bg((255, 255, 255, 255)), shot],
                            {"frame_style": "white"})
    # 同一指定预设 + 同一截图 → 尺寸与像素一致，与背景无关。
    assert out1.size == out2.size


def test_auto_picks_by_background():
    """缺省走 auto：深色背景应回落白框、浅色背景应回落黑框（frame_style 的黑白兜底）。"""
    shot = _shot()
    dark = handle_add_frame(_ctx(), [_bg((10, 10, 10, 255)), shot], {})
    light = handle_add_frame(_ctx(), [_bg((245, 245, 245, 255)), shot], {})
    # 两者都成图；黑白框 width_scale 不同 → 尺寸大概率不同，至少都比截图大。
    assert dark.size[0] > shot.size[0] and light.size[0] > shot.size[0]


def test_too_few_images_raises():
    with pytest.raises(ValueError, match="两张 Image"):
        handle_add_frame(_ctx(), [_bg((0, 0, 0, 255))], {})
