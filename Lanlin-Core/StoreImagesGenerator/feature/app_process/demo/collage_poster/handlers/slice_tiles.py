"""slice_tiles handler：把整幅宽图横向切成 `canvas.tiles` 张上架图（纯 PIL、不调 AI）。

宽画布方案的**最后一步**：前面所有 step 都在一整幅 `canvas.full_w × canvas.h`
（如 4×1290=5160 宽）上构图，元素跨接缝是白拿的——两张相邻上架图在货架上并排时
自然连成一片。构图完成后由本 handler 按格切开交付。

    inputs:  `[wide_image]` —— 一张整幅宽图（取 inputs 里第一张 Image，其余忽略）
    params:
      - 无 `index`（缺省）：切成全部 `canvas.tiles` 张，返回 `list[Image.Image]`，
        **按 tile 序从左到右**，每张 `canvas.w × canvas.h`。宽画布最后一步用这条。
      - 给 `index`（int，0-based）：**只裁出第 index 格**，返回**单张** `Image`
        （非列表）。供「裁单格 → 在真格上补装饰 → 贴回原位」的格级回路取某一格当独立
        底图用。index 越界（<0 或 ≥tiles）当场点名报错。
    产物：`list[Image.Image]`（无 index）或单张 `Image`（给 index）。

尺寸不符**当场点名报错**、不默默切歪：入图宽必须等于 `canvas.full_w`、高必须等于
`canvas.h`（口径同 `load_asset` 缺文件——宁可红一次，也不交付切错的图）。宽图若由
`ai_image(size="canvas")` 一路产出，尺寸天然对得上（155 已把整幅场景切到 full_w）。

`tiles == 1`（不分格，即四个现有模板）时返回单元素列表、内容即原图整幅拷贝，语义退化
得干净——但现有模板 outputs 里都不写本 step，落盘文件名一个字不变。

产物是**列表**而非单图，故 server 落盘处按列表展开成 `NN_<oid>_1.png`…（见
`server.py:_run_one_set`）。纯 PIL 确定性：同一张入图 → 逐像素同样的切片。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

_logger = logging.getLogger("collage_poster.slice_tiles")


def _wide_image(inputs: Any) -> Image.Image:
    """取 inputs 里第一张 Image；无图 / 类型不对当场点名报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    items = [it for it in items if it is not None]
    if not items:
        raise ValueError("slice_tiles 需 inputs=[wide_image]（一张整幅宽图产物）")

    images = [it for it in items if isinstance(it, Image.Image)]
    if not images:
        raise ValueError(
            "slice_tiles 的 inputs 必须含一张图片产物（Image），得到 "
            f"{[type(it).__name__ for it in items]}"
        )
    return images[0]


def _check_size(im: Image.Image, full_w: int, h: int) -> None:
    """校验入图恰为整幅尺寸；不符则点名实际值与期望值。"""
    if int(im.size[0]) != full_w or int(im.size[1]) != h:
        raise ValueError(
            f"slice_tiles 入图尺寸 {im.size[0]}x{im.size[1]} 与整幅画布 "
            f"{full_w}x{h} 不符（canvas.full_w × canvas.h），拒绝切歪"
        )


def _resolve_index(params: dict, tiles: int) -> int | None:
    """读 params.index：缺省 None（切全部）；给了校验 0<=index<tiles，越界点名报错。"""
    raw = (params or {}).get("index")
    if raw is None:
        return None
    try:
        idx = int(raw)
    except (TypeError, ValueError) as e:
        raise ValueError(f"slice_tiles params.index 须为整数，得到 {raw!r}") from e
    if idx < 0 or idx >= tiles:
        raise ValueError(
            f"slice_tiles params.index={idx} 越界（须 0<=index<canvas.tiles={tiles}）"
        )
    return idx


def handle_slice_tiles(ctx, inputs: Any, params: dict):
    """按 `canvas.tiles` 切图：无 index 返回全部 tiles 张列表；给 index 返回单张第 index 格。"""
    wide = _wide_image(inputs)
    canvas = ctx.shared.canvas
    tile_w, h, tiles = int(canvas.w), int(canvas.h), int(canvas.tiles)
    _check_size(wide, canvas.full_w, h)

    index = _resolve_index(params, tiles)
    if index is not None:
        # 只裁一格：返回单张 Image（非列表），供格级「裁→补装饰→贴回」回路取某格当底图。
        tile = wide.crop((index * tile_w, 0, (index + 1) * tile_w, h))
        _logger.info(
            "[slice_tiles] %sx%s → 单格 index=%s %sx%s", wide.size[0], wide.size[1],
            index, tile_w, h,
        )
        return tile

    out = [wide.crop((i * tile_w, 0, (i + 1) * tile_w, h)) for i in range(tiles)]
    _logger.info(
        "[slice_tiles] %sx%s → %s 张 %sx%s", wide.size[0], wide.size[1],
        len(out), tile_w, h,
    )
    return out
