"""描边效果：沿主标题字形画一圈描边环（字内填充透明，留给 fill 覆盖）。

@register("stroke") —— 复刻 text_overlay 旧路径里「先画描边环、填充随后覆盖」的做法：
对每个主标题词用 fill=(0,0,0,0) + stroke_width/stroke_fill 画一次，得到只有描边、
内部透明的环。width_frac 相对该词字号（与旧 main_stroke_frac 口径一致，最小 1px）。

颜色支持语义值（经 Palette 解析）；可带第 4 位 alpha（默认 255），对齐旧
main_stroke_rgba=(255,255,255,255)。落点取 geometry.word_draws，保证与旧直绘逐像素一致。
"""
from __future__ import annotations

from PIL import Image, ImageDraw

from . import register
from .base import Z_STROKE, _vertical_gradient, select_words


def _rgba(color, palette, default_alpha=255):
    rgb = palette.resolve(color)
    # resolve 可能已返回 RGBA（如 palette.main_stroke 语义键携带库里的描边 alpha）——
    # 直接采用其第 4 位，不再叠自己的 alpha；否则从原始 color 取或用默认。
    if isinstance(rgb, (list, tuple)) and len(rgb) >= 4:
        return tuple(int(c) for c in rgb[:4])
    alpha = color[3] if isinstance(color, (list, tuple)) and len(color) >= 4 else default_alpha
    return tuple(int(c) for c in rgb[:3]) + (int(alpha),)


@register("stroke")
def stroke_handler(geometry, palette, params):
    """产出一层 (z, RGBA)：主标题字形的描边环（内部透明）。

    默认纯色描边（color，逐像素同旧行为）。可选 gradient={"colors":[top,bottom]} 开启
    竖直渐变描边：先按纯色路径画出描边环得到 alpha mask，再用该 mask 裁一张竖直 RGB
    渐变贴进去，实现「上深下浅」等描边渐变。不传 gradient 时与旧行为逐像素一致。
    """
    if not geometry.word_draws:
        return []

    W, H = geometry.base_size
    z = int(params.get("z", Z_STROKE))
    width_frac = float(params.get("width_frac", 0.03))
    gradient = params.get("gradient")
    which = (params.get("which") or "main").lower()

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)

    # 渐变描边先用白色画环（只为拿 alpha 形状），纯色描边直接用目标色。
    stroke_rgba = (
        (255, 255, 255, 255) if gradient
        else _rgba(params.get("color", [255, 255, 255, 255]), palette)
    )

    drew = False
    for wd in select_words(geometry, which):
        sw = max(1, int(wd["size"] * width_frac))
        d.text(
            (wd["x"], wd["y"]), wd["word"], font=wd["font"],
            fill=(0, 0, 0, 0), stroke_width=sw, stroke_fill=stroke_rgba,
        )
        drew = True

    if not drew:
        return []

    if gradient:
        colors = gradient.get("colors") or []
        if len(colors) >= 2:
            top_rgb = palette.resolve(colors[0])
            bottom_rgb = palette.resolve(colors[1])
            mask = layer.split()[3]  # 描边环 alpha 形状
            bbox = mask.getbbox()
            if bbox is not None:
                bx0, by0, bx1, by1 = bbox
                grad = _vertical_gradient(
                    (bx1 - bx0, by1 - by0), top_rgb, bottom_rgb
                )
                grad_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
                grad_layer.paste(grad, (bx0, by0))
                grad_layer.putalpha(mask)
                layer = grad_layer

    return [(z, layer)]
