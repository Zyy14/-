"""slice_tiles handler 单测：切片逐像素正确、尺寸不符报错、tiles=1 干净退化。

覆盖：
- `tiles=4`：返回 4 张、各张 `size == (canvas.w, canvas.h)`；第 i 张与大图
  `[i*w:(i+1)*w]` 条带**逐像素相等**，且顺序从左到右不错位。
- 切片确定性（复跑逐像素一致）、不改入图。
- 入图宽 / 高 ≠ 整幅画布 → `ValueError` 点名实际值与期望值。
- `tiles=1`：返回 1 张且逐像素等于原图。
- inputs 无图 / 类型不对 → `ValueError`；单值与 [单值] 两种形态等价。

**像素比对一律先 `convert("RGB")`**：Pillow 12 的 `getbbox()` 对 RGBA 默认
`alpha_only=True`，直接拿 RGBA 差值图 getbbox 会恒为空、断言假过（见
`test_engine_reproduce.py` 的既有坑）。这里用 `ImageChops.difference` + RGB
getbbox 双保险。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_slice_tiles.py
"""
from __future__ import annotations

import pytest
from PIL import Image, ImageChops

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.slice_tiles import handle_slice_tiles


def _ctx(w=1290, h=2796, tiles=1) -> Context:
    shared = ProjectInput(
        project_name="Glow", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=Canvas(w, h, tiles),
    )
    return Context(shared=shared, ai=object(), resolve_asset=lambda r: r, seed=1)


def _wide(w: int, h: int, tiles: int) -> Image.Image:
    """造一张整幅宽图：每格刷不同底色 + 一条跨接缝的斜纹，便于抓错位。"""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    px = im.load()
    tile_w = w // tiles
    for x in range(w):
        for y in range(h):
            t = min(x // tile_w, tiles - 1)
            # 底色按格区分；再叠一条与 x 强相关的斜纹（错位一列即被抓到）
            px[x, y] = ((40 * (t + 1)) % 256, (x * 7 + y * 3) % 256, (x + y) % 256, 255)
    return im


def _same_pixels(a: Image.Image, b: Image.Image) -> bool:
    """逐像素相等判定（必须先 convert('RGB')，见模块头 Pillow 12 alpha_only 坑）。"""
    ra, rb = a.convert("RGB"), b.convert("RGB")
    if ra.size != rb.size:
        return False
    return ImageChops.difference(ra, rb).getbbox() is None


# ---- 探针自检：比对函数真能抓出差异（否则下面的相等断言都是假过） ----

def test_pixel_compare_detects_difference():
    a = Image.new("RGBA", (8, 8), (10, 20, 30, 255))
    b = a.copy()
    b.putpixel((3, 4), (10, 20, 31, 255))  # 只差 1 个通道 1 个像素
    assert _same_pixels(a, a.copy())
    assert not _same_pixels(a, b)
    # 差异只在 alpha 时，RGB 比对不该被 alpha_only 骗（此处仅证明工具行为已知）
    assert not _same_pixels(a, Image.new("RGBA", (9, 8), (10, 20, 30, 255)))


# ---- tiles=4：张数 / 尺寸 / 逐像素正确性 ----

def test_slices_four_tiles_sizes_and_pixels():
    ctx = _ctx(1290, 2796, 4)
    wide = _wide(5160, 2796, 4)

    out = handle_slice_tiles(ctx, [wide], {})

    assert isinstance(out, list) and len(out) == 4
    for i, tile in enumerate(out):
        assert tile.size == (1290, 2796)
        expected = wide.crop((i * 1290, 0, (i + 1) * 1290, 2796))
        assert _same_pixels(tile, expected), f"第 {i} 张切片像素与大图条带不符"


def test_slice_order_is_left_to_right():
    """第 i 张必须是第 i 个条带——错位/倒序立刻红。"""
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    out = handle_slice_tiles(ctx, wide, {})

    # 相邻切片互不相同（造图时每格底色不同），且第 i 张 != 第 j 个条带（i != j）
    for i, tile in enumerate(out):
        for j in range(4):
            band = wide.crop((j * 120, 0, (j + 1) * 120, 60))
            assert _same_pixels(tile, band) is (i == j), f"切片 {i} 错位到条带 {j}"


def test_is_deterministic_and_leaves_input_untouched():
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    before = wide.copy()

    a = handle_slice_tiles(ctx, wide, {})
    b = handle_slice_tiles(ctx, wide, {})

    assert len(a) == len(b) == 4
    for x, y in zip(a, b):
        assert _same_pixels(x, y)
    assert _same_pixels(wide, before), "入图被改动了"


def test_tiles_cover_full_width_without_gap_or_overlap():
    """把切片按序拼回去 == 原整幅图（既无漏像素也无重叠）。"""
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    out = handle_slice_tiles(ctx, wide, {})

    rebuilt = Image.new("RGBA", (480, 60))
    for i, tile in enumerate(out):
        rebuilt.paste(tile, (i * 120, 0))
    assert _same_pixels(rebuilt, wide)


# ---- tiles=1：干净退化 ----

def test_tiles_one_returns_single_image_equal_to_source():
    ctx = _ctx(1290, 2796, 1)
    src = _wide(1290, 2796, 1)

    out = handle_slice_tiles(ctx, [src], {})

    assert isinstance(out, list) and len(out) == 1
    assert out[0].size == (1290, 2796)
    assert _same_pixels(out[0], src)


def test_tiles_two_and_three_return_matching_counts():
    for tiles in (2, 3, 8):
        ctx = _ctx(100, 50, tiles)
        wide = _wide(100 * tiles, 50, tiles)
        out = handle_slice_tiles(ctx, wide, {})
        assert len(out) == tiles
        assert all(t.size == (100, 50) for t in out)


# ---- 尺寸不符：当场点名报错 ----

def test_wrong_width_raises_and_names_both_sizes():
    ctx = _ctx(1290, 2796, 4)
    # 只有单格宽（忘了在整幅上构图）
    with pytest.raises(ValueError) as e:
        handle_slice_tiles(ctx, Image.new("RGBA", (1290, 2796)), {})
    msg = str(e.value)
    assert "slice_tiles" in msg
    assert "1290x2796" in msg and "5160x2796" in msg


def test_slightly_wrong_width_raises_instead_of_slicing_askew():
    """差 1 像素也报错，不默默切歪。"""
    ctx = _ctx(1290, 2796, 4)
    with pytest.raises(ValueError, match="不符"):
        handle_slice_tiles(ctx, Image.new("RGBA", (5159, 2796)), {})


def test_wrong_height_raises():
    ctx = _ctx(1290, 2796, 4)
    with pytest.raises(ValueError) as e:
        handle_slice_tiles(ctx, Image.new("RGBA", (5160, 2000)), {})
    assert "5160x2000" in str(e.value) and "5160x2796" in str(e.value)


def test_correct_full_w_passes_for_tiles_one_too():
    """tiles=1 时期望宽就是单格宽；给整幅 4 倍宽反而该报错。"""
    ctx = _ctx(1290, 2796, 1)
    with pytest.raises(ValueError, match="不符"):
        handle_slice_tiles(ctx, Image.new("RGBA", (5160, 2796)), {})


# ---- inputs 契约 ----

def test_empty_inputs_raises():
    with pytest.raises(ValueError, match="wide_image"):
        handle_slice_tiles(_ctx(), [], {})
    with pytest.raises(ValueError, match="wide_image"):
        handle_slice_tiles(_ctx(), None, {})


def test_non_image_inputs_raises_and_names_type():
    with pytest.raises(ValueError) as e:
        handle_slice_tiles(_ctx(), "some prompt", {})
    assert "Image" in str(e.value) and "str" in str(e.value)

    with pytest.raises(ValueError) as e:
        handle_slice_tiles(_ctx(), [{"layout_id": "centered_top"}, 7], {})
    assert "dict" in str(e.value)


def test_single_and_list_input_forms_are_equivalent():
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    a = handle_slice_tiles(ctx, wide, {})
    b = handle_slice_tiles(ctx, [wide], {})
    assert len(a) == len(b)
    for x, y in zip(a, b):
        assert _same_pixels(x, y)


def test_extra_inputs_after_first_image_are_ignored():
    """多余 inputs（如 geom / prompt）不影响：取第一张 Image。"""
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    out = handle_slice_tiles(ctx, [wide, "prompt", Image.new("RGBA", (9, 9))], {})
    assert len(out) == 4
    assert _same_pixels(out[0], wide.crop((0, 0, 120, 60)))


def test_unrelated_params_are_ignored():
    """无关 params（如历史误写的 tiles/junk）不改行为；几何只由 canvas 说了算。

    注意：`index` 是**有意义**的参数（见下方 index 分支用例），不在此列。
    """
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    assert len(handle_slice_tiles(ctx, wide, {"tiles": 2, "junk": True})) == 4


# ---- index 分支：只裁单格，返回单张 Image（非列表） ----

def test_index_returns_single_image_matching_that_band():
    """给 index 返回单张第 index 格，逐像素等于大图对应条带。"""
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    for i in range(4):
        tile = handle_slice_tiles(ctx, wide, {"index": i})
        assert isinstance(tile, Image.Image), "给 index 时应返回单张 Image 而非列表"
        assert tile.size == (120, 60)
        assert _same_pixels(tile, wide.crop((i * 120, 0, (i + 1) * 120, 60)))


def test_index_matches_listmode_element():
    """index=i 的单张产物 == 无 index 列表模式的第 i 张（两条路同源）。"""
    ctx = _ctx(1290, 2796, 5)
    wide = _wide(6450, 2796, 5)
    listed = handle_slice_tiles(ctx, wide, {})
    for i in range(5):
        assert _same_pixels(handle_slice_tiles(ctx, wide, {"index": i}), listed[i])


def test_index_out_of_range_raises_and_names_bound():
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    for bad in (-1, 4, 99):
        with pytest.raises(ValueError, match="越界|index"):
            handle_slice_tiles(ctx, wide, {"index": bad})


def test_index_non_int_raises():
    ctx = _ctx(120, 60, 4)
    wide = _wide(480, 60, 4)
    with pytest.raises(ValueError, match="整数"):
        handle_slice_tiles(ctx, wide, {"index": "abc"})
    with pytest.raises(ValueError, match="整数"):
        handle_slice_tiles(ctx, wide, {"index": [0]})


def test_index_still_checks_input_size():
    """index 分支同样先校验整幅尺寸——差 1 像素也报错，不默默裁歪。"""
    ctx = _ctx(1290, 2796, 5)
    with pytest.raises(ValueError, match="不符"):
        handle_slice_tiles(ctx, Image.new("RGBA", (6449, 2796)), {"index": 0})
