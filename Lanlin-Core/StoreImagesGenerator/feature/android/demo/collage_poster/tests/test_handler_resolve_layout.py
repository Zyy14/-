"""resolve_layout handler 单测：几何产出确定性、与 core.layouts 直调一致。

覆盖：
- 固定截图尺寸 + layout_id → frame/headline_center 为确定性固定值，且与直接调
  core.layouts 计算的逐值一致（handler 不自带第二套几何）。
- 未知 / 缺省 layout_id → 回退 DEFAULT_LAYOUT_ID，产出仍合法。
- canvas 确实从 ctx.shared 取（换画布 → 产出随之变）。
- inputs 契约（空 / 非图）当场点名报错。
- 宽画布 `params.tile`：产出只在 x 上平移 `tile * canvas.w`，尺寸/y 逐值不变
  （焊死「先按单格算、再平移」的顺序；谁改成先放大画布再算，等价性用例立刻红）。
- `tile` 越界 / 负数 / 非整数当场点名报错。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_resolve_layout.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from core import layouts
from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.resolve_layout import handle_resolve_layout


def _shared(w=1290, h=2796, tiles=1) -> ProjectInput:
    return ProjectInput(
        project_name="Glow", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=Canvas(w, h, tiles),
    )


def _ctx(w=1290, h=2796, tiles=1) -> Context:
    return Context(shared=_shared(w, h, tiles), ai=object(),
                   resolve_asset=lambda r: r, seed=1)


def _shot(w=1080, h=2340) -> Image.Image:
    return Image.new("RGBA", (w, h), (232, 236, 244, 255))


def _expected(layout_id: str, canvas: tuple[int, int], app_size: tuple[int, int]):
    """直接用 core.layouts 公开 API 算一份参考值。"""
    lay = layouts.get_layout(layout_id)
    frame = lay.app_frame(canvas, app_size)
    return lay.id, tuple(frame), tuple(lay.headline_box(canvas, frame))


# ---- 确定性 + 与 core 直调一致 ----

def test_matches_core_layouts_and_is_deterministic():
    out = handle_resolve_layout(_ctx(), _shot(), {"layout_id": "centered_top"})
    lid, frame, center = _expected("centered_top", (1290, 2796), (1080, 2340))

    assert out == {"layout_id": lid, "tile": 0,
                   "frame": frame, "headline_center": center}
    # 固定值钉死（回归护栏）：截图内屏区 + 上空白带中心
    assert out["frame"] == (129, 503, 1032, 2236)
    assert out["headline_center"] == (645, 234)
    # 复跑逐值一致
    assert handle_resolve_layout(_ctx(), _shot(), {"layout_id": "centered_top"}) == out


def test_inputs_accepts_list_form():
    """inputs 单值与 [单值] 两种形态产出一致（取第一张截图）。"""
    params = {"layout_id": "centered_top"}
    assert (handle_resolve_layout(_ctx(), [_shot()], params)
            == handle_resolve_layout(_ctx(), _shot(), params))


def test_different_layout_id_gives_different_geometry():
    a = handle_resolve_layout(_ctx(), _shot(), {"layout_id": "centered_top"})
    b = handle_resolve_layout(_ctx(), _shot(), {"layout_id": "phone_bottom"})
    assert a["layout_id"] == "centered_top"
    assert b["layout_id"] == "phone_bottom"
    assert a["frame"] != b["frame"]
    # 两者的标题中心各自与 core 直调一致（不同布局 → 不同空白带 → 不同中心）
    for out, lid in ((a, "centered_top"), (b, "phone_bottom")):
        _lid, frame, center = _expected(lid, (1290, 2796), (1080, 2340))
        assert (out["frame"], out["headline_center"]) == (frame, center)
    assert a["headline_center"] != b["headline_center"]


def test_frame_and_center_are_ints_and_in_canvas():
    out = handle_resolve_layout(_ctx(), _shot(), {"layout_id": "centered_top"})
    ax, ay, aw, ah = out["frame"]
    cx, cy = out["headline_center"]
    assert all(isinstance(v, int) for v in (ax, ay, aw, ah, cx, cy))
    assert aw > 0 and ah > 0
    assert 0 <= cx <= 1290 and 0 <= cy <= 2796
    # 标题中心 x 恒画布水平中心
    assert cx == 1290 // 2


# ---- 未知 / 缺省 layout_id 回退 DEFAULT ----

@pytest.mark.parametrize("params", [
    {"layout_id": "no_such_layout"},
    {"layout_id": ""},
    {"layout_id": None},
    {},
])
def test_unknown_or_missing_layout_id_falls_back_to_default(params):
    out = handle_resolve_layout(_ctx(), _shot(), params)
    lid, frame, center = _expected(layouts.DEFAULT_LAYOUT_ID, (1290, 2796), (1080, 2340))

    assert out["layout_id"] == layouts.DEFAULT_LAYOUT_ID == lid
    assert out["frame"] == frame
    assert out["headline_center"] == center
    # 产出仍合法
    assert out["frame"][2] > 0 and out["frame"][3] > 0


# ---- canvas 来自 shared ----

def test_canvas_read_from_shared():
    small = handle_resolve_layout(_ctx(1200, 1600), _shot(), {"layout_id": "centered_top"})
    big = handle_resolve_layout(_ctx(1290, 2796), _shot(), {"layout_id": "centered_top"})
    assert small != big
    # 与用 core 直调该画布尺寸算的一致 → 证明 canvas 取自 shared 而非硬编码
    _lid, frame, center = _expected("centered_top", (1200, 1600), (1080, 2340))
    assert small["frame"] == frame
    assert small["headline_center"] == center
    assert small["headline_center"][0] == 1200 // 2


def test_app_size_read_from_screenshot():
    """app_size 取截图原始宽高：换截图比例 → frame 宽高比随之变。"""
    tall = handle_resolve_layout(_ctx(), _shot(1080, 2340), {"layout_id": "centered_top"})
    wide = handle_resolve_layout(_ctx(), _shot(1080, 1600), {"layout_id": "centered_top"})
    assert tall["frame"] != wide["frame"]
    _lid, frame, _c = _expected("centered_top", (1290, 2796), (1080, 1600))
    assert wide["frame"] == frame


def test_inline_layout_normalizes_wrap_axes_from_json_list():
    out = handle_resolve_layout(
        _ctx(), _shot(),
        {"layout": {"phone_top_frac": 0.54, "wrap_axes": ["x", "y"]}},
    )
    assert out["layout_spec"]["wrap_axes"] == ["x", "y"]
    layout = layouts.make_layout(out["layout_spec"])
    assert layout.spec.wrap_axes == ("x", "y")


# ---- 宽画布 params.tile：偏移等价性 ----

def test_tile_shifts_x_only_and_keeps_size():
    """tiles=4 下 tile=1 == tile=0 且 x 各加 1290；y/宽/高逐值不变。

    这条焊死 design §三的坑：几何必须先按**单格**宽算完再平移。若谁改成先把画布放大
    到 full_w 再算，手机宽会按整幅比例被撑大（且居中到接缝上），本条立刻红。
    """
    ctx = _ctx(1290, 2796, tiles=4)
    base = handle_resolve_layout(ctx, _shot(), {"layout_id": "centered_top", "tile": 0})
    one = handle_resolve_layout(ctx, _shot(), {"layout_id": "centered_top", "tile": 1})

    assert base["frame"] == (129, 503, 1032, 2236)
    assert base["headline_center"] == (645, 234)
    # 固定值钉死平移后的落点
    assert one["frame"] == (1419, 503, 1032, 2236)
    assert one["headline_center"] == (1935, 234)
    # 逐值等价：只有 x 差一个格宽，尺寸与 y 一字不变
    assert one["frame"][0] - base["frame"][0] == 1290
    assert one["frame"][1:] == base["frame"][1:]
    assert one["headline_center"][0] - base["headline_center"][0] == 1290
    assert one["headline_center"][1] == base["headline_center"][1]
    assert one["layout_id"] == base["layout_id"]
    assert (base["tile"], one["tile"]) == (0, 1)


def test_last_tile_shift():
    """最后一格（tile=3 / tiles=4）：x 加 3 个格宽，尺寸仍不变。"""
    ctx = _ctx(1290, 2796, tiles=4)
    out = handle_resolve_layout(ctx, _shot(), {"layout_id": "centered_top", "tile": 3})
    assert out["frame"] == (129 + 3870, 503, 1032, 2236)
    assert out["headline_center"] == (645 + 3870, 234)
    assert out["tile"] == 3


def test_tile_zero_matches_unsharded_canvas_pixel_for_pixel():
    """tiles=4 的第 0 格 == 不分格画布的产出（除 tile 键）——零漂移护栏。"""
    wide = handle_resolve_layout(_ctx(1290, 2796, tiles=4), _shot(),
                                 {"layout_id": "centered_top_bleed", "tile": 0})
    single = handle_resolve_layout(_ctx(1290, 2796), _shot(),
                                   {"layout_id": "centered_top_bleed"})
    assert wide == single


def test_tile_default_is_zero_no_shift():
    """宽画布下不写 tile → 视作第 0 格，与单格画布逐值一致。"""
    ctx = _ctx(1290, 2796, tiles=4)
    out = handle_resolve_layout(ctx, _shot(), {"layout_id": "centered_top"})
    assert out["tile"] == 0
    assert out["frame"] == (129, 503, 1032, 2236)
    assert out["headline_center"] == (645, 234)


@pytest.mark.parametrize("layout_id", ["centered_top", "centered_top_bleed", "phone_bottom"])
def test_tile_shift_equivalence_across_layouts(layout_id):
    """各布局都遵守「单格算完再平移」：与 core 直调单格值仅差 x 平移。"""
    ctx = _ctx(1290, 2796, tiles=4)
    out = handle_resolve_layout(ctx, _shot(), {"layout_id": layout_id, "tile": 2})
    _lid, frame, center = _expected(layout_id, (1290, 2796), (1080, 2340))
    dx = 2 * 1290
    assert out["frame"] == (frame[0] + dx, frame[1], frame[2], frame[3])
    assert out["headline_center"] == (center[0] + dx, center[1])


# ---- tile 越界 / 非法值 ----

@pytest.mark.parametrize("tile", [4, 5, 99])
def test_tile_out_of_range_raises(tile):
    with pytest.raises(ValueError, match=r"params\.tile"):
        handle_resolve_layout(_ctx(1290, 2796, tiles=4), _shot(),
                              {"layout_id": "centered_top", "tile": tile})


def test_tile_on_unsharded_canvas_must_be_zero():
    """不分格画布（tiles=1）只有第 0 格合法。"""
    assert handle_resolve_layout(_ctx(), _shot(),
                                 {"layout_id": "centered_top", "tile": 0})["tile"] == 0
    with pytest.raises(ValueError, match=r"canvas\.tiles=1"):
        handle_resolve_layout(_ctx(), _shot(), {"layout_id": "centered_top", "tile": 1})


@pytest.mark.parametrize("tile", [-1, -1290])
def test_negative_tile_raises(tile):
    with pytest.raises(ValueError, match=r"params\.tile"):
        handle_resolve_layout(_ctx(1290, 2796, tiles=4), _shot(),
                              {"layout_id": "centered_top", "tile": tile})


@pytest.mark.parametrize("tile", ["1", 1.0, True, [1], {"t": 1}])
def test_non_integer_tile_raises(tile):
    with pytest.raises(ValueError, match="必须为整数"):
        handle_resolve_layout(_ctx(1290, 2796, tiles=4), _shot(),
                              {"layout_id": "centered_top", "tile": tile})


def test_tile_none_treated_as_missing():
    """显式 tile=None 与不写等价（缺省 0），不报错。"""
    ctx = _ctx(1290, 2796, tiles=4)
    assert (handle_resolve_layout(ctx, _shot(), {"layout_id": "centered_top", "tile": None})
            == handle_resolve_layout(ctx, _shot(), {"layout_id": "centered_top"}))


# ---- inputs 契约 ----

@pytest.mark.parametrize("bad", [None, [], [None]])
def test_missing_screenshot_raises(bad):
    with pytest.raises(ValueError, match=r"\[screenshot\]"):
        handle_resolve_layout(_ctx(), bad, {"layout_id": "centered_top"})


def test_non_image_input_raises():
    with pytest.raises(ValueError, match="必须是图片产物"):
        handle_resolve_layout(_ctx(), ["not-an-image"], {"layout_id": "centered_top"})
