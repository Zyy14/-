"""bottom_mask handler：在成图底部叠一层主题色竖直渐变蒙版（确定性 PIL 合成，不走 AI）。

为什么不用 AI 画蒙版：AI 修饰那步与「背景完全不变」硬约束打架，四张里往往只有个别命中。
这里改用 PIL 精确合成——同一主题色 → 四张像素级一致、必然出现。

inputs 契约（按类型自动分）：
  - 恰好 1 张 **Image**：待叠蒙版的成图（base）。
  - 可选 1 个 **dict**（analyze_theme 主题）：从中取蒙版颜色（primary_color/accent_color）。
    没给 theme 时走 params.color，再兜底中性深色。

params：
  - `color`（可选 str）：蒙版颜色，`#RRGGBB` 或 `r,g,b`。给了就优先用它。
  - `color_key`（可选 str）：从 theme 取哪个色，默认 `"primary_color"`，可设 `"accent_color"`。
  - `height_frac`（可选 float）：蒙版带高占画布高比例，默认 0.22。
  - `max_alpha`（可选 int）：底边最浓处 alpha（0~255），默认 200。

产物：RGBA `Image`（底部带主题色渐变蒙版的成图，尺寸不变）。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from ..renderer import overlay_bottom_mask

_logger = logging.getLogger("collage_poster.bottom_mask")

_FALLBACK_COLOR = (30, 32, 40)  # 无主题、无 params.color 时的中性深色兜底。


def _parse_color(s: str) -> tuple[int, int, int] | None:
    """把 '#RRGGBB' / 'RRGGBB' / 'r,g,b' 解析成 (r,g,b)；解析不出返回 None。"""
    s = (s or "").strip()
    if not s:
        return None
    if "," in s:
        try:
            parts = [int(p) for p in s.split(",")]
            if len(parts) == 3 and all(0 <= v <= 255 for v in parts):
                return (parts[0], parts[1], parts[2])
        except ValueError:
            return None
        return None
    h = s.lstrip("#")
    if len(h) == 3:
        h = "".join(c * 2 for c in h)
    if len(h) != 6:
        return None
    try:
        return (int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))
    except ValueError:
        return None


def _split_inputs(inputs: Any) -> tuple[Image.Image, dict | None]:
    """拆 inputs：唯一 Image=base，可选 dict=theme。缺 base 报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    base: Image.Image | None = None
    theme: dict | None = None
    for it in items:
        if isinstance(it, Image.Image):
            if base is not None:
                raise ValueError("bottom_mask 收到多张图片输入，无法判定哪张是底图")
            base = it
        elif isinstance(it, dict):
            theme = it
    if base is None:
        raise ValueError("bottom_mask 缺少底图（Image）输入")
    return base, theme


def handle_bottom_mask(ctx, inputs: Any, params: dict) -> Image.Image:
    """在底图底部叠主题色渐变蒙版。颜色优先 params.color，其次 theme[color_key]，再兜底。"""
    params = params or {}
    base, theme = _split_inputs(inputs)

    color = _parse_color(str(params.get("color", "")))
    if color is None and theme is not None:
        key = str(params.get("color_key", "primary_color")).strip() or "primary_color"
        color = _parse_color(str(theme.get(key) or ""))
    if color is None:
        color = _FALLBACK_COLOR
        _logger.info("[bottom_mask] 未解析到主题色，蒙版回落中性深色 %s", color)

    height_frac = float(params.get("height_frac", 0.22))
    max_alpha = int(params.get("max_alpha", 200))
    _logger.info("[bottom_mask] color=%s height_frac=%.3f max_alpha=%d", color, height_frac, max_alpha)

    return overlay_bottom_mask(base, color, height_frac=height_frac, max_alpha=max_alpha)
