"""长投影效果：沿固定方向多次偏移叠加字形 mask，生成扁平化长投影（long shadow）。

@register("long_shadow") —— 复刻平面设计里常见的「长投影」：把主标题字形实心
mask 沿固定方向（angle_deg，默认 45° 右下）以 1px 步进重复偏移叠加 length 次，
形成一条从字形延伸出去的实心影带，染成 color、整体 alpha 衰减。默认垫在文字之下
（z=Z_SHADOW-1，比普通投影更靠后），由 fill/stroke 覆盖在上。

参数：
  - color：影色（语义值，可带第 4 位 alpha），默认深灰半透明。
  - length：投影长度（像素，沿方向的偏移步数），<=0 不产层。
  - angle_deg：投影方向角（0=向右，90=向下），默认 45。
  - z：合成档位，默认 Z_SHADOW - 1。
"""
from __future__ import annotations

import math

from PIL import Image, ImageDraw

from . import register
from .base import Z_SHADOW


def _glyph_mask(geometry) -> "Image.Image":
    """强调段字形实心 mask（不含描边），落点取 word_draws，与渲染口径一致。"""
    W, H = geometry.base_size
    mask = Image.new("L", (W, H), 0)
    md = ImageDraw.Draw(mask)
    drew = False
    for wd in geometry.word_draws:
        if not wd["emphasis"]:
            continue
        md.text((wd["x"], wd["y"]), wd["word"], font=wd["font"], fill=255)
        drew = True
    return mask if drew else None


@register("long_shadow")
def long_shadow_handler(geometry, palette, params):
    """产出一层 (z, RGBA)：主标题字形沿固定方向的扁平长投影。"""
    if not geometry.word_draws:
        return []

    length = int(params.get("length", 0))
    if length <= 0:
        return []

    W, H = geometry.base_size
    z = int(params.get("z", Z_SHADOW - 1))
    color = params.get("color", [0, 0, 0, 120])
    rgb = palette.resolve(color)
    alpha = color[3] if isinstance(color, (list, tuple)) and len(color) >= 4 else 120
    angle = math.radians(float(params.get("angle_deg", 45.0)))

    glyph = _glyph_mask(geometry)
    if glyph is None:
        return []

    # 单位方向向量，逐步累加偏移把字形 mask 重复叠加成连续影带。
    dx = math.cos(angle)
    dy = math.sin(angle)
    shadow_mask = Image.new("L", (W, H), 0)
    for i in range(1, length + 1):
        ox = int(round(dx * i))
        oy = int(round(dy * i))
        # 用 paste(255-mask) 的方式做并集：以 glyph 当 mask 把 255 刷到偏移位置。
        shadow_mask.paste(255, (ox, oy), glyph)

    # 影带不含字形本体（本体留给 fill 覆盖），从并集里挖掉原始字形区域。
    inv = glyph.point(lambda v: 255 - v)
    shadow_mask = Image.composite(shadow_mask, Image.new("L", (W, H), 0), inv)

    layer = Image.new("RGBA", (W, H), tuple(rgb) + (0,))
    layer.putalpha(shadow_mask.point(lambda v: v * int(alpha) // 255))
    return [(z, layer)]
