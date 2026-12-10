"""overlay_layer handler 单测：纯 PIL、不碰 AI。两条路各自钉死。

  - 不给 anchor：**逐字保持历史行为**（_fit_cover 归一到底图尺寸再整幅叠）——既有模板
    （pixelart-cards）零影响，这是本次加 anchor 的护栏。
  - 给 anchor：图层保持自身尺寸不缩不裁，按锚点角对齐，超出底图部分被 PIL 裁掉；
    offset 再平移。配 gen_layer 用（那个产的层可以比单格宽，故意压进下一格）。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_overlay_layer.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.overlay_layer import handle_overlay_layer

_BG = (12, 34, 56, 255)
_FG = (200, 30, 40, 255)


def _ctx() -> Context:
    shared = ProjectInput(
        project_name="Snaply", app_desc="d", slogan="s",
        screenshots=("s.png",), canvas=Canvas(1290, 2796, tiles=4),
    )
    # ai 给 None：本 handler 全程不该碰 AI，碰了就 AttributeError 当场暴露。
    return Context(shared=shared, ai=None, resolve_asset=lambda r: r, seed=1)


def _base(size=(5160, 2796)):
    return Image.new("RGBA", size, _BG)


def _layer(size=(2051, 2516), color=_FG):
    """全幅不透明的层：便于按像素判定它落在底图的哪个矩形里。"""
    return Image.new("RGBA", size, color)


# —— 入参校验 ——

def test_needs_two_images():
    with pytest.raises(ValueError, match="需要两张 Image"):
        handle_overlay_layer(_ctx(), [_base()], {})


# —— 不给 anchor：历史行为（fit 归一） ——

def test_no_anchor_fits_layer_to_base_size():
    """层比底图小很多也会被 _fit_cover 摊满整幅——这正是历史行为，逐字保住。"""
    out = handle_overlay_layer(_ctx(), [_base(), _layer((2051, 2516))], {})
    assert out.size == (5160, 2796)
    # 摊满后四角都被层覆盖（不透明层 → 底图色一处不剩）。
    for xy in ((0, 0), (5159, 0), (0, 2795), (5159, 2795)):
        assert out.getpixel(xy) == _FG


def test_no_anchor_preserves_background_where_transparent():
    """层透明处透出底图原像素（背景像素级保留）。"""
    lay = Image.new("RGBA", (5160, 2796), (0, 0, 0, 0))
    lay.paste(_FG, (0, 0, 100, 100))
    out = handle_overlay_layer(_ctx(), [_base(), lay], {})
    assert out.getpixel((50, 50)) == _FG
    assert out.getpixel((3000, 1400)) == _BG


# —— 给 anchor：原尺寸锚点定位 ——

def test_anchor_bottom_left_keeps_layer_size_and_position():
    """bottom-left：层 2051×2516 贴在 (0, 2796-2516=280)，尺寸不缩。"""
    out = handle_overlay_layer(
        _ctx(), [_base(), _layer((2051, 2516))], {"anchor": "bottom-left"},
    )
    assert out.size == (5160, 2796)
    # 层占 x[0,2051) y[280,2796)：边界内外逐点验证。
    assert out.getpixel((0, 280)) == _FG
    assert out.getpixel((2050, 2795)) == _FG
    assert out.getpixel((0, 279)) == _BG, "层顶边之上应仍是底图"
    assert out.getpixel((2051, 2795)) == _BG, "层右边之外应仍是底图"


def test_anchor_layer_wider_than_tile_bleeds_into_next_tile():
    """层宽 2051 > 单格宽 1290：跨过 x=1290 接缝压进第 2 格（本次的核心用法）。"""
    out = handle_overlay_layer(
        _ctx(), [_base(), _layer((2051, 2516))], {"anchor": "bottom-left"},
    )
    assert out.getpixel((1289, 1500)) == _FG, "第 1 格内"
    assert out.getpixel((1300, 1500)) == _FG, "已压进第 2 格"
    assert out.getpixel((2060, 1500)) == _BG, "层右边界之外回到底图"


def test_anchor_top_left_is_default_for_missing_dims():
    """anchor 只给一维时另一维按 top/left 兜底：'left' → 顶边贴顶。"""
    out = handle_overlay_layer(_ctx(), [_base(), _layer((100, 200))], {"anchor": "left"})
    assert out.getpixel((0, 0)) == _FG
    assert out.getpixel((0, 199)) == _FG
    assert out.getpixel((0, 200)) == _BG


def test_anchor_bottom_right():
    """含 right → 右边贴右边；含 bottom → 底边贴底边。"""
    out = handle_overlay_layer(
        _ctx(), [_base(), _layer((100, 200))], {"anchor": "bottom-right"},
    )
    assert out.getpixel((5159, 2795)) == _FG
    assert out.getpixel((5060, 2596)) == _FG
    assert out.getpixel((5059, 2595)) == _BG


def test_anchor_center_centers_layer_both_axes():
    """center：层 100×200 居中贴在 5160×2796 底图上，四周留白对称。"""
    out = handle_overlay_layer(_ctx(), [_base(), _layer((100, 200))], {"anchor": "center"})
    x0, y0 = (5160 - 100) // 2, (2796 - 200) // 2
    assert out.getpixel((x0, y0)) == _FG
    assert out.getpixel((x0 + 99, y0 + 199)) == _FG
    assert out.getpixel((x0 - 1, y0)) == _BG
    assert out.getpixel((x0, y0 - 1)) == _BG


def test_anchor_center_crops_symmetrically_when_layer_larger():
    """层比底图大时居中贴：左右各裁掉一半，不是只裁一边（card-fan 首图的用法）。

    1958 宽的层贴到 1290 宽的画布：x0 = (1290-1958)//2 = -334，故层左边 334px 与右边
    1958-1290-334=334px 被对称裁掉，落在画布上的是层的正中一条。
    """
    base = _base((1290, 2796))
    lay = Image.new("RGBA", (1958, 2148), (0, 0, 0, 0))
    # 在层内部打两个记号：正中一点、左边缘一点。
    lay.paste(_FG, (979, 1074, 989, 1084))
    lay.paste((9, 9, 9, 255), (0, 1074, 10, 1084))
    out = handle_overlay_layer(_ctx(), [base, lay], {"anchor": "center"})
    assert out.size == (1290, 2796)
    # 层中心点落在画布中心附近（y0 = (2796-2148)//2 = 324）。
    assert out.getpixel((1290 // 2, 324 + 1074)) == _FG
    # 层左边缘那个记号被裁掉了，画布左边仍是底图色。
    assert out.getpixel((0, 324 + 1074)) == _BG
    # 层顶边之上是底图。
    assert out.getpixel((645, 323)) == _BG


def test_anchor_center_one_axis_only():
    """center 可与 top/bottom/left/right 组合，另一维才居中。"""
    lay = _layer((100, 200))
    bottom = handle_overlay_layer(_ctx(), [_base(), lay], {"anchor": "center-bottom"})
    x0 = (5160 - 100) // 2
    assert bottom.getpixel((x0, 2795)) == _FG, "水平居中、底边贴底"
    assert bottom.getpixel((x0, 2596 - 1)) == _BG

    right = handle_overlay_layer(_ctx(), [_base(), lay], {"anchor": "center-right"})
    y0 = (2796 - 200) // 2
    assert right.getpixel((5159, y0)) == _FG, "右边贴右、垂直居中"
    assert right.getpixel((5059, y0)) == _BG


def test_anchor_center_with_offset():
    """offset 仍在居中之后叠加。"""
    out = handle_overlay_layer(
        _ctx(), [_base(), _layer((100, 200))], {"anchor": "center", "offset": [20, -10]},
    )
    x0, y0 = (5160 - 100) // 2 + 20, (2796 - 200) // 2 - 10
    assert out.getpixel((x0, y0)) == _FG
    assert out.getpixel((x0 - 1, y0)) == _BG


def test_anchor_word_order_does_not_matter():
    """按子串判断，故 'left-bottom' 与 'bottom-left' 等价（与 compose_ai_phone 口径一致）。"""
    a = handle_overlay_layer(_ctx(), [_base(), _layer((300, 400))], {"anchor": "bottom-left"})
    b = handle_overlay_layer(_ctx(), [_base(), _layer((300, 400))], {"anchor": "left-bottom"})
    assert a.tobytes() == b.tobytes()


# —— offset ——

def test_offset_shifts_after_anchor():
    """offset 在锚点定位之后再平移，正右/正下。"""
    out = handle_overlay_layer(
        _ctx(), [_base(), _layer((100, 200))],
        {"anchor": "top-left", "offset": [40, 15]},
    )
    assert out.getpixel((39, 15)) == _BG
    assert out.getpixel((40, 15)) == _FG
    assert out.getpixel((139, 214)) == _FG
    assert out.getpixel((140, 215)) == _BG


def test_negative_offset_clips_silently():
    """负 offset 把层推出画布左上：超出部分由 PIL 裁掉，不报错。"""
    out = handle_overlay_layer(
        _ctx(), [_base(), _layer((100, 200))],
        {"anchor": "top-left", "offset": [-30, -50]},
    )
    assert out.size == (5160, 2796)
    assert out.getpixel((0, 0)) == _FG
    assert out.getpixel((69, 149)) == _FG
    assert out.getpixel((70, 150)) == _BG


def test_offset_ignored_without_anchor():
    """不给 anchor 时 offset 不生效（历史路径不引入新行为）。"""
    lay = _layer((2051, 2516))
    a = handle_overlay_layer(_ctx(), [_base(), lay], {})
    b = handle_overlay_layer(_ctx(), [_base(), lay], {"offset": [100, 100]})
    assert a.tobytes() == b.tobytes()


def test_rotation_is_deterministic_and_keeps_canvas_size():
    lay = Image.new("RGBA", (100, 200), (0, 0, 0, 0))
    lay.paste(_FG, (45, 0, 55, 30))
    out = handle_overlay_layer(
        _ctx(), [_base(), lay], {"anchor": "top-left", "rotation_deg": 20},
    )
    assert out.size == (5160, 2796)
    assert out.getpixel((50, 0)) != _FG, "旋转后顶端标记不应仍保持原位置"


def test_bad_rotation_raises():
    with pytest.raises(ValueError, match="rotation_deg"):
        handle_overlay_layer(
            _ctx(), [_base(), _layer((100, 200))],
            {"anchor": "top-left", "rotation_deg": "bad"},
        )


@pytest.mark.parametrize("bad", [[1], [1, 2, 3], "10,10", {"dx": 1}])
def test_bad_offset_raises(bad):
    with pytest.raises(ValueError, match="offset"):
        handle_overlay_layer(
            _ctx(), [_base(), _layer((100, 200))], {"anchor": "top-left", "offset": bad},
        )


# —— 确定性 ——

def test_deterministic():
    """同入参恒等出参（纯 PIL，无随机）。"""
    base, lay = _base(), _layer((2051, 2516))
    p = {"anchor": "bottom-left"}
    a = handle_overlay_layer(_ctx(), [base, lay], p)
    b = handle_overlay_layer(_ctx(), [base, lay], p)
    assert a.tobytes() == b.tobytes()
