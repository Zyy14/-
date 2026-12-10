"""stitch_tiles handler 单测：N 张单格 bg 硬拼成整幅宽图、逆运算配对 slice_tiles。

覆盖：
- 变长 N（2/3/6）：拼接张数与尺寸 `(N×w)×h` 正确、第 i 张逐像素落到 `x = i*w` 条带。
- 逆运算：`stitch(slice(wide))` 逐像素等于 wide（与 `slice_tiles` 配对）。
- 归一：喂非标准尺寸（如 1456×3152）也能拼成精确 `(N×w)×h`。
- `N == 1` 干净退化，逐像素等于归一后的单张。
- `N != canvas.tiles` → 报错并点名实际张数与 canvas.tiles。
- inputs 契约：无图 / 非图类型 / 单值与 [单值] 等价。
- 确定性（复跑逐像素一致）、不改入图。

**像素比对一律先 `convert("RGB")`**：Pillow 12 的 `getbbox()` 对 RGBA 默认
`alpha_only=True`，直接拿 RGBA 差值图 getbbox 会恒为空、断言假过。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_stitch_tiles.py
"""
from __future__ import annotations

import pytest
from PIL import Image, ImageChops

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers._common import _fit_cover
from demo.collage_poster.handlers.slice_tiles import handle_slice_tiles
from demo.collage_poster.handlers.stitch_tiles import handle_stitch_tiles


def _ctx(w=1290, h=2796, tiles=1) -> Context:
    shared = ProjectInput(
        project_name="Glow", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=Canvas(w, h, tiles),
    )
    return Context(shared=shared, ai=object(), resolve_asset=lambda r: r, seed=1)


def _tile(w: int, h: int, seed: int) -> Image.Image:
    """造一张单格 bg：底色随 seed 变，再叠与 (x,y) 强相关的纹理（错位一列即被抓到）。"""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    px = im.load()
    for x in range(w):
        for y in range(h):
            px[x, y] = ((40 * (seed + 1)) % 256, (x * 7 + y * 3) % 256, (x + y) % 256, 255)
    return im


def _wide(w: int, h: int, tiles: int) -> Image.Image:
    """造一张整幅宽图，每格底色不同 + 跨接缝斜纹（供逆运算测试切了再拼）。"""
    im = Image.new("RGBA", (w, h), (0, 0, 0, 255))
    px = im.load()
    tile_w = w // tiles
    for x in range(w):
        for y in range(h):
            t = min(x // tile_w, tiles - 1)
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
    assert not _same_pixels(a, Image.new("RGBA", (9, 8), (10, 20, 30, 255)))


# ---- 变长 N：张数 / 尺寸 / 逐像素落到正确条带 ----

@pytest.mark.parametrize("tiles", [2, 3, 6])
def test_stitch_variable_n_sizes_and_bands(tiles):
    w, h = 100, 50
    ctx = _ctx(w, h, tiles)
    parts = [_tile(w, h, seed=i) for i in range(tiles)]

    out = handle_stitch_tiles(ctx, parts, {})

    assert isinstance(out, Image.Image)
    assert out.size == (tiles * w, h)
    for i in range(tiles):
        band = out.crop((i * w, 0, (i + 1) * w, h))
        assert _same_pixels(band, parts[i]), f"第 {i} 格条带与入图不符"


def test_stitch_order_is_left_to_right():
    """第 i 张入图必须落到第 i 个条带——错位/倒序立刻红。"""
    w, h, tiles = 120, 60, 4
    ctx = _ctx(w, h, tiles)
    parts = [_tile(w, h, seed=i) for i in range(tiles)]
    out = handle_stitch_tiles(ctx, parts, {})

    for i in range(tiles):
        band = out.crop((i * w, 0, (i + 1) * w, h))
        for j in range(tiles):
            assert _same_pixels(band, parts[j]) is (i == j), f"条带 {i} 错位到入图 {j}"


# ---- 逆运算：stitch(slice(wide)) == wide ----

def test_stitch_is_inverse_of_slice():
    w, h, tiles = 120, 60, 4
    ctx = _ctx(w, h, tiles)
    wide = _wide(w * tiles, h, tiles)

    sliced = handle_slice_tiles(ctx, wide, {})
    restitched = handle_stitch_tiles(ctx, sliced, {})

    assert restitched.size == wide.size
    assert _same_pixels(restitched, wide), "stitch(slice(wide)) != wide"


@pytest.mark.parametrize("tiles", [2, 3, 8])
def test_stitch_slice_roundtrip_various_tiles(tiles):
    w, h = 90, 40
    ctx = _ctx(w, h, tiles)
    wide = _wide(w * tiles, h, tiles)
    assert _same_pixels(handle_stitch_tiles(ctx, handle_slice_tiles(ctx, wide, {}), {}), wide)


# ---- 归一：非标准尺寸也拼成精确 (N×w)×h ----

def test_non_standard_input_sizes_are_normalized():
    w, h, tiles = 1290, 2796, 3
    ctx = _ctx(w, h, tiles)
    # 喂 gpt-image 合法档 1456×3152（比例接近但不等于画布）
    parts = [Image.new("RGBA", (1456, 3152), (i * 30, 40, 50, 255)) for i in range(tiles)]

    out = handle_stitch_tiles(ctx, parts, {})

    assert out.size == (tiles * w, h)
    for i in range(tiles):
        band = out.crop((i * w, 0, (i + 1) * w, h))
        assert band.size == (w, h)
        # 每格内容 == 该入图 cover 归一到 (w,h) 的结果
        assert _same_pixels(band, _fit_cover(parts[i], (w, h)))


# ---- N == 1 干净退化 ----

def test_single_tile_returns_normalized_single():
    w, h = 1290, 2796
    ctx = _ctx(w, h, 1)
    src = Image.new("RGBA", (1456, 3152), (77, 88, 99, 255))

    out = handle_stitch_tiles(ctx, [src], {})

    assert out.size == (w, h)
    assert _same_pixels(out, _fit_cover(src, (w, h)))


def test_single_tile_already_correct_size_equals_source():
    w, h = 120, 60
    ctx = _ctx(w, h, 1)
    src = _tile(w, h, seed=2)
    out = handle_stitch_tiles(ctx, src, {})
    assert out.size == (w, h)
    assert _same_pixels(out, src)


# ---- N != canvas.tiles 当场点名报错 ----

def test_wrong_count_raises_and_names_both_numbers():
    ctx = _ctx(120, 60, 4)
    parts = [_tile(120, 60, i) for i in range(3)]  # 只给 3 张、要 4 格
    with pytest.raises(ValueError) as e:
        handle_stitch_tiles(ctx, parts, {})
    msg = str(e.value)
    assert "stitch_tiles" in msg
    assert "3" in msg and "4" in msg


def test_too_many_tiles_raises():
    ctx = _ctx(120, 60, 2)
    parts = [_tile(120, 60, i) for i in range(5)]
    with pytest.raises(ValueError, match="不符"):
        handle_stitch_tiles(ctx, parts, {})


def test_single_input_but_tiles_gt_one_raises():
    """tiles=4 却只给一张 → 报错，不默默当单格拼。"""
    ctx = _ctx(120, 60, 4)
    with pytest.raises(ValueError, match="不符"):
        handle_stitch_tiles(ctx, _tile(120, 60, 0), {})


# ---- inputs 契约 ----

def test_empty_inputs_raises():
    with pytest.raises(ValueError, match="bg"):
        handle_stitch_tiles(_ctx(), [], {})
    with pytest.raises(ValueError, match="bg"):
        handle_stitch_tiles(_ctx(), None, {})


def test_non_image_inputs_raises_and_names_type():
    ctx = _ctx(120, 60, 2)
    with pytest.raises(ValueError) as e:
        handle_stitch_tiles(ctx, "some prompt", {})
    assert "Image" in str(e.value) and "str" in str(e.value)

    with pytest.raises(ValueError) as e:
        handle_stitch_tiles(ctx, [_tile(120, 60, 0), {"layout_id": "x"}], {})
    assert "dict" in str(e.value)


def test_single_and_list_input_forms_are_equivalent():
    ctx = _ctx(120, 60, 1)
    src = _tile(120, 60, seed=3)
    a = handle_stitch_tiles(ctx, src, {})
    b = handle_stitch_tiles(ctx, [src], {})
    assert _same_pixels(a, b)


# ---- 确定性 / 不改入图 ----

def test_is_deterministic_and_leaves_inputs_untouched():
    w, h, tiles = 120, 60, 3
    ctx = _ctx(w, h, tiles)
    parts = [_tile(w, h, i) for i in range(tiles)]
    before = [p.copy() for p in parts]

    a = handle_stitch_tiles(ctx, parts, {})
    b = handle_stitch_tiles(ctx, parts, {})

    assert _same_pixels(a, b)
    for p, orig in zip(parts, before):
        assert _same_pixels(p, orig), "入图被改动了"


def test_params_are_ignored():
    """本 handler 无 params；写了也不改行为。"""
    ctx = _ctx(120, 60, 2)
    parts = [_tile(120, 60, i) for i in range(2)]
    out = handle_stitch_tiles(ctx, parts, {"tiles": 9, "junk": True})
    assert out.size == (240, 60)
