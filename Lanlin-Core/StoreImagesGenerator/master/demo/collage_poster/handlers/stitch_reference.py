"""将任意数量的运行时截图规整后横向拼为 AI 联合参考图。"""
from __future__ import annotations

from typing import Any

from PIL import Image

from ._common import _fit_cover


def handle_stitch_reference(ctx, inputs: Any, params: dict) -> Image.Image:
    """不同于交付画布的 stitch_tiles，允许只拼一部分格作联合 AI reference。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    images = [item for item in items if isinstance(item, Image.Image)]
    if not images or len(images) != len(items):
        raise ValueError("stitch_reference 需要一张或多张 Image 输入")
    w, h = ctx.shared.canvas.w, ctx.shared.canvas.h
    out = Image.new("RGBA", (w * len(images), h), (0, 0, 0, 0))
    for index, image in enumerate(images):
        out.alpha_composite(_fit_cover(image.convert("RGBA"), (w, h)), (index * w, 0))
    return out
