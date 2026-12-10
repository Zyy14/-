"""外发光效果：主标题字形+描边的实心 mask 染发光色，按 alpha 缩放后高斯模糊成光晕。

@register("glow") —— 复刻 text_overlay 旧路径的外发光：
  1. 用主标题各词以 fill=255 + stroke_width/stroke_fill=255 画出「字形+描边」实心 mask；
  2. 新建一张发光色全填层，alpha = mask * (发光色 alpha / 255)；
  3. 高斯模糊 blur 半径成弥散光晕。
默认垫在描边/填充之下（z=Z_GLOW），与旧 en1 粉光晕落点/模糊一致。

参数：color（语义值，可带第 4 位 alpha，默认 255）、blur（模糊半径，<=0 不产层）、
stroke_width_frac（构建 mask 时的描边宽相对字号，对齐旧 main_stroke_frac）。
"""
from __future__ import annotations

from PIL import Image, ImageDraw, ImageFilter

from . import register
from .base import Z_GLOW, select_words


@register("glow")
def glow_handler(geometry, palette, params):
    """产出一层 (z, RGBA)：主标题字形的彩色外发光光晕。"""
    if not geometry.word_draws:
        return []

    blur = int(params.get("blur", 0))
    if blur <= 0:
        return []

    W, H = geometry.base_size
    z = int(params.get("z", Z_GLOW))
    color = params.get("color", "accent")
    resolved = palette.resolve(color)
    # resolve 可能返回 RGBA（如 palette.* 语义键携带 alpha）：取前三位作光色，
    # 第 4 位（若有）作发光 alpha；否则 alpha 从原始 color 取或用默认 255。
    rgb = tuple(int(c) for c in resolved[:3])
    if isinstance(resolved, (list, tuple)) and len(resolved) >= 4:
        ga = int(resolved[3])
    else:
        ga = color[3] if isinstance(color, (list, tuple)) and len(color) >= 4 else 255
    stroke_width_frac = float(params.get("stroke_width_frac", 0.03))
    which = (params.get("which") or "main").lower()

    # 字形+描边实心 mask（which 选主/副/全部；默认与旧 main_glow_mask 一致）。
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    drew = False
    for wd in select_words(geometry, which):
        sw = max(1, int(wd["size"] * stroke_width_frac))
        md.text(
            (wd["x"], wd["y"]), wd["word"], font=wd["font"], fill=255,
            stroke_width=sw, stroke_fill=255,
        )
        drew = True
    if not drew:
        return []

    layer = Image.new("RGBA", (W, H), tuple(rgb) + (0,))
    layer.putalpha(mask.point(lambda v: v * ga // 255))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))

    return [(z, layer)]
