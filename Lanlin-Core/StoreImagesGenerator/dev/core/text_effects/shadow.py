"""投影效果：主标题字形的普通投影（drop shadow）——偏移 + 柔化 + 染色。

@register("shadow") —— 复刻平面设计里最常见的「投影」：把主标题字形（可含描边环，
让投影覆盖到描边外沿）实心 mask 按 (dx, dy) 偏移、高斯模糊柔化、染成 color，垫在
文字之下（z=Z_SHADOW）。与 `long_shadow`（沿方向多次叠加的扁平长影带）、`glow`
（对称零偏移的外发光）、以及胶囊自身 `shadow_alpha`（整块矩形投影）都不同——这是
「文字本身」的柔边投影。

参数：
  - color：影色（语义值，可带第 4 位 alpha），默认黑色半透明 `[0,0,0,160]`。
  - offset：投影偏移 `[dx, dy]`（像素，正=右/下），默认 `[0, 6]`。
  - blur：高斯模糊半径，默认 6；`0`=硬边偏移影。
  - stroke_width_frac：构建 mask 时的描边宽相对字号，默认 `0`（只取字形本体）；
    >0 则让投影把描边环一起包进去（与 stroke 的 width_frac 对齐可得整体外扩影）。
  - z：合成档位，默认 Z_SHADOW（垫在描边/填充之下）。
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from . import register
from .base import Z_SHADOW, select_words


@register("shadow")
def shadow_handler(geometry, palette, params):
    """产出一层 (z, RGBA)：主标题字形的偏移柔边投影。"""
    if not geometry.word_draws:
        return []

    W, H = geometry.base_size
    z = int(params.get("z", Z_SHADOW))
    color = params.get("color", [0, 0, 0, 160])
    resolved = palette.resolve(color)
    # resolve 可能返回 RGBA（如 palette.* 语义键携带库里的 alpha）：取前三位作影色，
    # 第 4 位（若有）作 alpha；否则 alpha 从原始 color 取或用默认 160。
    rgb = tuple(int(c) for c in resolved[:3])
    if isinstance(resolved, (list, tuple)) and len(resolved) >= 4:
        alpha = int(resolved[3])
    else:
        alpha = color[3] if isinstance(color, (list, tuple)) and len(color) >= 4 else 160
    offset = params.get("offset", [0, 6])
    dx = int(offset[0]) if isinstance(offset, (list, tuple)) and len(offset) >= 1 else 0
    dy = int(offset[1]) if isinstance(offset, (list, tuple)) and len(offset) >= 2 else 0
    blur = int(params.get("blur", 6))
    stroke_width_frac = float(params.get("stroke_width_frac", 0.0))
    which = (params.get("which") or "main").lower()

    # 字形（可含描边环）实心 mask，落点取 word_draws + (dx, dy) 偏移（which 选主/副/全部）。
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    drew = False
    for wd in select_words(geometry, which):
        sw = max(0, int(wd["size"] * stroke_width_frac))
        md.text(
            (wd["x"] + dx, wd["y"] + dy), wd["word"], font=wd["font"], fill=255,
            stroke_width=sw, stroke_fill=255,
        )
        drew = True
    if not drew:
        return []

    if blur > 0:
        mask = mask.filter(ImageFilter.GaussianBlur(blur))

    layer = Image.new("RGBA", (W, H), tuple(rgb) + (0,))
    layer.putalpha(mask.point(lambda v: v * int(alpha) // 255))
    return [(z, layer)]
