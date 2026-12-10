"""填充效果：用字形主体 mask 把纯色 / 竖直渐变 / 纹理图裁进文字内部。

@register("fill") —— 主标题（默认）文字填充。三种取色：
  - kind="solid"（默认）：单色，颜色取 params["color"]（语义值经 Palette 解析）。
  - kind="gradient"：竖直线性渐变（顶→底），colors=[top_rgb, bottom_rgb]，
    渐变按字形 bbox 高度展开（与 text_overlay 旧行为一致：色彩在字内充分对比）。
  - kind="texture"：用一张纹理图当填充贴图，按字形 bbox 缩放后裁进字内。纹理图取
    assets/decorations/<texture>.png（或显式路径），缺失记 warning 回落纯色。

填充范围由 geometry.emphasis_mask（强调段字形主体并集，不含描边）裁切，
保证落点与旧 add_headline_im 的主标题填充逐像素一致。
"""
from __future__ import annotations

import logging
from pathlib import Path

from PIL import Image

from . import register
from .base import _vertical_gradient, select_mask

logger = logging.getLogger(__name__)

# core/text_effects/fill.py → core/text_effects → core → 仓库根 → assets/decorations
_DECOR_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "decorations"


def _load_texture(name):
    """加载纹理图（assets/decorations/<name>.png 或显式路径）；缺失/失败返回 None。"""
    if not name:
        return None
    p = Path(name)
    if not p.suffix:
        p = _DECOR_DIR / f"{name}.png"
    elif not p.is_absolute():
        p = _DECOR_DIR / p.name
    if not p.exists():
        logger.warning("纹理填充素材不存在：%s，回落纯色", p)
        return None
    try:
        return Image.open(p).convert("RGBA")
    except Exception:
        logger.warning("纹理填充素材读取失败：%s，回落纯色", p, exc_info=True)
        return None


@register("fill")
def fill_handler(geometry, palette, params):
    """产出一层 (z, RGBA)：字形内部的纯色或竖直渐变填充（which 选主/副/全部）。"""
    which = (params.get("which") or "main").lower()
    mask = select_mask(geometry, which)
    bbox = mask.getbbox()
    if bbox is None:
        return []

    W, H = geometry.base_size
    z = int(params.get("z", 20))
    kind = (params.get("kind") or "solid").lower()

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))

    if kind == "gradient":
        colors = params.get("colors") or []
        if len(colors) >= 2:
            top_rgb = palette.resolve(colors[0])
            bottom_rgb = palette.resolve(colors[1])
        else:
            c = palette.resolve(params.get("color", "accent"))
            top_rgb = bottom_rgb = c
        bx0, by0, bx1, by1 = bbox
        grad = _vertical_gradient((bx1 - bx0, by1 - by0), top_rgb, bottom_rgb)
        layer.paste(grad, (bx0, by0))
        layer.putalpha(mask)
    elif kind == "texture":
        tex = _load_texture(params.get("texture") or params.get("name"))
        if tex is not None:
            bx0, by0, bx1, by1 = bbox
            tile = tex.resize((max(1, bx1 - bx0), max(1, by1 - by0))).convert("RGBA")
            layer.paste(tile, (bx0, by0))
            layer.putalpha(mask)
        else:
            # 纹理缺失：回落纯色，保证产物存在且尺寸不变。
            rgb = tuple(int(c) for c in palette.resolve(params.get("color", "accent"))[:3])
            solid = Image.new("RGBA", (W, H), tuple(rgb) + (255,))
            solid.putalpha(mask)
            layer = solid
    else:
        rgb = tuple(int(c) for c in palette.resolve(params.get("color", "accent"))[:3])
        solid = Image.new("RGBA", (W, H), tuple(rgb) + (255,))
        solid.putalpha(mask)
        layer = solid

    return [(z, layer)]
