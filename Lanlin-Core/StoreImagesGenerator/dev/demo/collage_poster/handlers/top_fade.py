"""top_fade handler：在图层顶部叠一层透明到不透明的 alpha 渐变，实现上半部分淡出效果。

用于让生活照等图层与背景自然融合：顶部虚化渐变透明、底部保持完全不透明。

inputs 契约：
  - 第 1 张 **Image**：要添加顶部渐变的图层。

params：
  - `height_frac`（可选 float）：渐变带高占图层高比例，默认 0.25（顶部 1/4 淡出）。
  - `reverse`（可选 bool）：默认 False = 顶部透明渐变到不透明；True = 顶部不透明渐变到透明。

产物：RGBA `Image`（顶部带 alpha 渐变的图层，尺寸不变）。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

_logger = logging.getLogger("collage_poster.top_fade")


def _first_image(inputs: Any) -> Image.Image:
    """取 inputs 里第一张 Image；无图报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    for it in items:
        if isinstance(it, Image.Image):
            return it
    raise ValueError("top_fade 缺少图层（Image）输入")


def handle_top_fade(ctx, inputs: Any, params: dict) -> Image.Image:
    """在图层顶部叠 alpha 渐变（顶=透明 → 下=不透明），实现上半部分淡出效果。"""
    params = params or {}
    layer = _first_image(inputs).convert("RGBA")
    w, h = layer.size

    height_frac = float(params.get("height_frac", 0.25))
    reverse = bool(params.get("reverse", False))
    band_h = max(1, int(round(h * height_frac)))

    _logger.info("[top_fade] size=%sx%s height_frac=%.3f band_h=%d reverse=%s",
                 w, h, height_frac, band_h, reverse)

    # 构造 1×band_h 的竖直 alpha 渐变列（顶=0 全透明 → 下=255 完全不透明），再横向拉伸到整宽。
    # reverse=True 时反向（顶=255 → 下=0）。
    if reverse:
        grad_data = [int(round(255 * (band_h - 1 - i) / max(1, band_h - 1))) for i in range(band_h)]
    else:
        grad_data = [int(round(255 * i / max(1, band_h - 1))) for i in range(band_h)]

    grad = Image.new("L", (1, band_h))
    grad.putdata(grad_data)
    alpha_band = grad.resize((w, band_h), Image.Resampling.LANCZOS)

    # 顶部 band_h 行用渐变 alpha，下方保持原图 alpha 不变（生活照通常全不透明，
    # 但保留原 alpha 以兼容已有透明区域）。
    orig_alpha = layer.getchannel("A")
    final_alpha = Image.new("L", (w, h))
    final_alpha.paste(alpha_band, (0, 0))
    if h > band_h:
        final_alpha.paste(orig_alpha.crop((0, band_h, w, h)), (0, band_h))

    result = layer.copy()
    result.putalpha(final_alpha)
    return result
