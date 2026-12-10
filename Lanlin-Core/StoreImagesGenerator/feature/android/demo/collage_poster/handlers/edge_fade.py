"""edge_fade handler：在图层的上/下/左/右任意边叠 alpha 渐变，让整张图四周溶进背景。

是 top_fade 的四边推广版：top_fade 只化顶部一条边，全幅生活照贴到渐变背景上时，
下半部的照片块与左右两条硬直线仍在，看起来像「贴了张别的素材」。edge_fade 把
指定的边都做成「边缘透明 → 内侧不透明」的线性渐变，硬矩形边界消失，照片四周自然
淡入渐变底图。四边取最小 alpha 合成，故角落也一并淡出，不留直角。

inputs 契约：
  - 第 1 张 **Image**：要做四周淡出的图层。

params（各边淡出带宽，占对应维度比例；top/bottom 占高，left/right 占宽）：
  - `fade_frac`（可选 float）：未单独指定的边所用的默认带宽比例，默认 0.15。
  - `top` / `bottom` / `left` / `right`（可选 float）：单独指定某边带宽比例；
    显式给 0 表示该边不淡出；不给则回落到 `fade_frac`。
  - `bounds`（可选 `[left, top, right, bottom]` 或 `"alpha"`）：将渐变限制在该像素框内；
    `"alpha"` 自动读取输入层实际非透明像素 bbox。带宽改按该框的宽高计算，用于 AI 前景
    在透明画布中的实际位置会轻微漂移、但渐变必须严格从内容自身边缘开始的情况。

产物：RGBA `Image`（四周带 alpha 渐变的图层，尺寸不变）。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image, ImageChops

_logger = logging.getLogger("collage_poster.edge_fade")


def _first_image(inputs: Any) -> Image.Image:
    """取 inputs 里第一张 Image；无图报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    for it in items:
        if isinstance(it, Image.Image):
            return it
    raise ValueError("edge_fade 缺少图层（Image）输入")


def _ramp(n: int) -> list[int]:
    """长度 n 的 0→255 线性渐变列表（n<=1 时返回 [255]）。"""
    if n <= 1:
        return [255]
    return [int(round(255 * i / (n - 1))) for i in range(n)]


def _edge_mask(w: int, h: int, side: str, band: int) -> Image.Image:
    """构造整幅 L 遮罩：指定边的 band 像素内 0→255 渐变，其余全 255。

    side ∈ {top, bottom, left, right}；band<=0 时返回全 255（该边不淡出）。
    """
    mask = Image.new("L", (w, h), 255)
    if band <= 0:
        return mask
    if side in ("top", "bottom"):
        band = min(band, h)
        col = Image.new("L", (1, band))
        col.putdata(_ramp(band))  # 顶部/上沿 0（透明）→ 内侧 255
        strip = col.resize((w, band), Image.Resampling.LANCZOS)
        if side == "bottom":
            strip = strip.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            mask.paste(strip, (0, h - band))
        else:
            mask.paste(strip, (0, 0))
    else:  # left / right
        band = min(band, w)
        row = Image.new("L", (band, 1))
        row.putdata(_ramp(band))  # 左沿 0（透明）→ 内侧 255
        strip = row.resize((band, h), Image.Resampling.LANCZOS)
        if side == "right":
            strip = strip.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            mask.paste(strip, (w - band, 0))
        else:
            mask.paste(strip, (0, 0))
    return mask


def _bounded_edge_mask(
    w: int, h: int, side: str, band: int, bounds: tuple[int, int, int, int],
) -> Image.Image:
    """构造仅在 bounds 内生效的指定边缘渐变遮罩。"""
    left, top, right, bottom = bounds
    mask = Image.new("L", (w, h), 255)
    bw, bh = right - left, bottom - top
    if band <= 0:
        return mask
    if side in ("top", "bottom"):
        band = min(band, bh)
        strip = Image.new("L", (1, band))
        strip.putdata(_ramp(band))
        strip = strip.resize((bw, band), Image.Resampling.LANCZOS)
        if side == "bottom":
            strip = strip.transpose(Image.Transpose.FLIP_TOP_BOTTOM)
            mask.paste(strip, (left, bottom - band))
        else:
            mask.paste(strip, (left, top))
    else:
        band = min(band, bw)
        strip = Image.new("L", (band, 1))
        strip.putdata(_ramp(band))
        strip = strip.resize((band, bh), Image.Resampling.LANCZOS)
        if side == "right":
            strip = strip.transpose(Image.Transpose.FLIP_LEFT_RIGHT)
            mask.paste(strip, (right - band, top))
        else:
            mask.paste(strip, (left, top))
    return mask


def _bounds(
    raw: Any, w: int, h: int, alpha: Image.Image,
) -> tuple[int, int, int, int] | None:
    if raw is None:
        return None
    if raw == "alpha":
        bbox = alpha.getbbox()
        if bbox is None:
            raise ValueError("edge_fade bounds='alpha' 但输入层没有非透明像素")
        return bbox
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        raise ValueError("edge_fade params.bounds 须为 [left, top, right, bottom]")
    try:
        left, top, right, bottom = (int(v) for v in raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("edge_fade params.bounds 须为整数") from exc
    if not (0 <= left < right <= w and 0 <= top < bottom <= h):
        raise ValueError(f"edge_fade params.bounds 超出图层尺寸 {w}x{h}: {raw!r}")
    return left, top, right, bottom


def handle_edge_fade(ctx, inputs: Any, params: dict) -> Image.Image:
    """在图层四边（可选）叠 alpha 渐变，实现四周淡出、溶进背景。"""
    params = params or {}
    layer = _first_image(inputs).convert("RGBA")
    w, h = layer.size
    source_alpha = layer.getchannel("A")
    bounds = _bounds(params.get("bounds"), w, h, source_alpha)

    fade_frac = float(params.get("fade_frac", 0.15))

    def _frac(side: str) -> float:
        v = params.get(side, None)
        return fade_frac if v is None else float(v)

    fade_w, fade_h = (bounds[2] - bounds[0], bounds[3] - bounds[1]) if bounds else (w, h)
    bands = {
        "top": max(0, int(round(fade_h * _frac("top")))),
        "bottom": max(0, int(round(fade_h * _frac("bottom")))),
        "left": max(0, int(round(fade_w * _frac("left")))),
        "right": max(0, int(round(fade_w * _frac("right")))),
    }
    _logger.info("[edge_fade] size=%sx%s bounds=%s fade_frac=%.3f bands=%s", w, h, bounds, fade_frac, bands)

    # 四边遮罩取最小值合成：角落同时受两边约束，故一并淡出、不留直角。
    fade = Image.new("L", (w, h), 255)
    for side, band in bands.items():
        if band > 0:
            edge = _bounded_edge_mask(w, h, side, band, bounds) if bounds else _edge_mask(w, h, side, band)
            fade = ImageChops.darker(fade, edge)

    # 与原 alpha 取最小，兼容已有透明区域。
    final_alpha = ImageChops.darker(source_alpha, fade)
    result = layer.copy()
    result.putalpha(final_alpha)
    return result
