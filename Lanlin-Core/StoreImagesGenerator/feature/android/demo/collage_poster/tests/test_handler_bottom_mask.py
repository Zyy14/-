"""bottom_mask handler 单测：纯 PIL 确定性验证，不打 AI。

覆盖：
  - 尺寸不变；顶部像素不受蒙版影响，底边被主题色染上。
  - 颜色优先级：params.color > theme[color_key] > 兜底。
  - 缺底图报错。
  - 四张同色 → 底边像素完全一致（对齐「四张蒙版一致」诉求）。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_bottom_mask.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.bottom_mask import handle_bottom_mask, _parse_color


def _ctx() -> Context:
    shared = ProjectInput(project_name="P", app_desc="d", slogan="s",
                          screenshots=("s.png",), canvas=Canvas(400, 800))
    return Context(shared=shared, ai=None, resolve_asset=lambda r: r, seed=1)


def _base() -> Image.Image:
    return Image.new("RGBA", (400, 800), (255, 255, 255, 255))


def test_size_preserved_and_bottom_tinted():
    out = handle_bottom_mask(_ctx(), [_base()], {"color": "#FF0000", "max_alpha": 255})
    assert out.size == (400, 800)
    # 顶部不受影响（仍白）；底边被红染。
    assert out.getpixel((200, 0))[:3] == (255, 255, 255)
    r, g, b, _ = out.getpixel((200, 799))
    assert r > 200 and g < 80 and b < 80


def test_color_priority_params_over_theme():
    theme = {"primary_color": "#00FF00"}
    out = handle_bottom_mask(_ctx(), [_base(), theme], {"color": "#0000FF", "max_alpha": 255})
    r, g, b, _ = out.getpixel((200, 799))
    assert b > 200 and r < 80  # 用了 params.color 蓝，而非 theme 绿


def test_color_from_theme_when_no_params():
    theme = {"primary_color": "#00FF00", "accent_color": "#FF00FF"}
    out = handle_bottom_mask(_ctx(), [_base(), theme], {"max_alpha": 255})
    r, g, b, _ = out.getpixel((200, 799))
    assert g > 200 and r < 80 and b < 80  # 默认取 primary_color 绿


def test_missing_base_raises():
    with pytest.raises(ValueError, match="缺少底图"):
        handle_bottom_mask(_ctx(), [{"primary_color": "#fff"}], {})


def test_four_frames_identical_bottom():
    theme = {"primary_color": "#123456"}
    outs = [handle_bottom_mask(_ctx(), [_base(), theme], {}) for _ in range(4)]
    row = [outs[0].getpixel((x, 799)) for x in range(0, 400, 40)]
    for o in outs[1:]:
        assert [o.getpixel((x, 799)) for x in range(0, 400, 40)] == row


def test_parse_color_forms():
    assert _parse_color("#FF8800") == (255, 136, 0)
    assert _parse_color("FF8800") == (255, 136, 0)
    assert _parse_color("255,136,0") == (255, 136, 0)
    assert _parse_color("#f80") == (255, 136, 0)
    assert _parse_color("nope") is None
    assert _parse_color("") is None
