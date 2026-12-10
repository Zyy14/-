"""stitch_tiles handler：把 N 张单格 bg 从左到右硬拼成一整幅宽图（纯 PIL、不调 AI）。

`slice_tiles` 的**逆运算**：宽画布方案原来靠 `ai_image(size="canvas")` 一次性出整幅
`canvas.full_w × canvas.h` 底图，靠 prompt 约束跨接缝连续。本 handler 提供另一条 bg 来源
——调用方各自生成 N 张**单格宽**的 bg（可同张可多张），交给本 handler 从左到右硬拼成
`(N × canvas.w) × canvas.h` 的整幅宽 canvas，之后接入 wide-canvas 现有合成链
（`resolve_layout / place_phone / gen_title / slice_tiles`），下游一行不改。

    inputs:  N 张单格 bg（Image）——按 inputs 出现顺序从左到右拼
    params:  无
    产物:    一张 `(N × canvas.w) × canvas.h` 的 RGBA 宽图

要点：
- 从 `ctx.shared.canvas` 只读单格 `canvas.w` / `canvas.h`；**绝不用 `full_w` 当输出宽**
  ——输出宽由入图张数 N 决定（`N × w`），`full_w` 是「模板声明的 tiles × w」的另一真源，
  用它当宽会在 N != tiles 时把校验绕过去。
- 每张入图先 `_fit_cover` 归一到 `(w, h)`（等比铺满再居中裁，绝不拉伸/留空），再 `paste`
  到 `x = i * w`（i 从 0）——硬拼、不羽化，接缝连续性由调用方的 bg prompt 负责。
- `N != canvas.tiles` **当场点名报错**（口径同 `slice_tiles` 尺寸不符）：宁可红一次，也不
  交付格数对不上的宽图。
- `N == 1` 干净退化：归一单张返回 `w × h`。
- 纯 PIL 确定性、不改入图（在新建画布上 paste 归一后的拷贝）。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from ._common import _fit_cover

_logger = logging.getLogger("collage_poster.stitch_tiles")


def _stitch_images(inputs: Any) -> list[Image.Image]:
    """取 inputs 里所有 Image（按序）；无图 / 非图混入当场点名报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    items = [it for it in items if it is not None]
    if not items:
        raise ValueError("stitch_tiles 需 inputs=[bg1, bg2, ...]（N 张单格 bg）")

    non_images = [it for it in items if not isinstance(it, Image.Image)]
    if non_images:
        raise ValueError(
            "stitch_tiles 的 inputs 只能是图片产物（Image），混入了 "
            f"{[type(it).__name__ for it in non_images]}"
        )
    return items


def _check_count(n: int, tiles: int) -> None:
    """校验入图张数恰为 canvas.tiles；不符则点名实际张数与期望。"""
    if n != tiles:
        raise ValueError(
            f"stitch_tiles 入图 {n} 张与 canvas.tiles={tiles} 不符"
            "（每格一张、张数须等于分格数），拒绝拼错"
        )


def handle_stitch_tiles(ctx, inputs: Any, params: dict) -> Image.Image:
    """把 N 张单格 bg 归一到 (w, h) 后从左到右硬拼成 (N×w)×h 的整幅宽图。"""
    images = _stitch_images(inputs)
    canvas = ctx.shared.canvas
    w, h, tiles = int(canvas.w), int(canvas.h), int(canvas.tiles)
    _check_count(len(images), tiles)

    n = len(images)
    out = Image.new("RGBA", (n * w, h))
    for i, im in enumerate(images):
        out.paste(_fit_cover(im, (w, h)).convert("RGBA"), (i * w, 0))

    _logger.info(
        "[stitch_tiles] %s 张单格 %sx%s → 整幅 %sx%s", n, w, h, n * w, h,
    )
    return out
