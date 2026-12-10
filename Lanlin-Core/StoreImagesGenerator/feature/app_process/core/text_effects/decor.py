"""装饰图案效果：相对文字块定位的形状 / PNG 素材贴花（双路径）。

@register("decor") —— 在文字块周围按锚点放装饰图案，z 决定压字下（背景装饰，
默认 Z_BG_DECOR）或盖字上（前景贴花）。两条来源路径：

  - source="shape"（默认）：程序化规则几何。circle/underline/ribbon/block/pill
    为本模块自带简版；star/heart/note 优先借用 image_utils 的精致 sticker（try
    import，借不到则降级到本模块自带简版，保证内核对 image_utils 零硬依赖）。
    颜色经 Palette 解析，支持按 accent 动态染色。
  - source="asset"：加载 assets/decorations/<name>.png。缺失记 warning 跳过。
    tint 为真 → 把素材 alpha 当 mask 染成指定色（染色模式）；否则原样直贴（彩色素材）。

公共定位：anchor（block.*/main.*/sub.* + glyph.first/last）给画布绝对锚点，
offset_frac=[dx, dy]（相对画布宽 W）平移，size_frac 给贴花尺寸（标量=正方形，
[w_frac, h_frac]=分别指定宽高，相对 W）。贴花以锚点为中心摆放。
"""
from __future__ import annotations

import logging
from pathlib import Path
from types import SimpleNamespace

from PIL import Image, ImageDraw, ImageFilter

from . import register
from .base import Z_BG_DECOR, Z_SHADOW, _draw_pill

logger = logging.getLogger(__name__)

# core/text_effects/decor.py → core/text_effects → core → 仓库根 → assets/decorations
_DECOR_DIR = Path(__file__).resolve().parent.parent.parent / "assets" / "decorations"


# ---------------------------------------------------------------- 自带简版形状
def _shape_circle(w: int, h: int, rgba: tuple) -> "Image.Image":
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).ellipse([0, 0, w - 1, h - 1], fill=rgba)
    return img


def _shape_block(w: int, h: int, rgba: tuple) -> "Image.Image":
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rectangle([0, 0, w - 1, h - 1], fill=rgba)
    return img


def _shape_pill(w: int, h: int, rgba: tuple) -> "Image.Image":
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle(
        [0, 0, w - 1, h - 1], radius=max(1, min(w, h) // 2), fill=rgba,
    )
    return img


def _shape_underline(w: int, h: int, rgba: tuple) -> "Image.Image":
    # 细长圆头横条（下划线），与 pill 同形但语义不同，半径取高度一半成圆头。
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ImageDraw.Draw(img).rounded_rectangle(
        [0, 0, w - 1, h - 1], radius=max(1, h // 2), fill=rgba,
    )
    return img


def _shape_ribbon(w: int, h: int, rgba: tuple) -> "Image.Image":
    # 简版丝带：矩形主体 + 两端三角缺口（燕尾）。
    img = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    notch = max(2, w // 10)
    d.rectangle([notch, 0, w - 1 - notch, h - 1], fill=rgba)
    # 左右两端的燕尾（梯形），用稍暗的同色模拟折边。
    r, g, b, a = rgba
    fold = (max(0, r - 30), max(0, g - 30), max(0, b - 30), a)
    d.polygon([(0, 0), (notch, 0), (notch, h - 1), (0, h - 1),
               (notch // 2, h // 2)], fill=fold)
    d.polygon([(w - 1, 0), (w - 1 - notch, 0), (w - 1 - notch, h - 1),
               (w - 1, h - 1), (w - 1 - notch // 2, h // 2)], fill=fold)
    return img


def _shape_star_simple(side: int, rgb: tuple) -> "Image.Image":
    import math
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx = cy = side // 2
    r_outer = int(side * 0.46)
    r_inner = int(r_outer * 0.42)
    pts = []
    for i in range(8):  # 4 角星
        ang = math.radians(i * 45 - 90)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + int(r * math.cos(ang)), cy + int(r * math.sin(ang))))
    d.polygon(pts, fill=tuple(rgb) + (255,))
    return img


def _shape_heart_simple(side: int, rgb: tuple) -> "Image.Image":
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    cx, cy = side // 2, side // 2
    r = int(side * 0.22)
    hr, hg, hb = rgb[:3]
    d.ellipse([cx - r - 2, cy - r - 6, cx - 2, cy + r - 4], fill=(hr, hg, hb, 255))
    d.ellipse([cx + 2, cy - r - 6, cx + r + 2, cy + r - 4], fill=(hr, hg, hb, 255))
    d.polygon([(cx, cy + r + 10), (cx - r - 6, cy), (cx + r + 6, cy)],
              fill=(hr, hg, hb, 255))
    return img


def _shape_note_simple(side: int, rgb: tuple) -> "Image.Image":
    img = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    pw, ph = int(side * 0.52), int(side * 0.60)
    px, py = (side - pw) // 2, int(side * 0.18)
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=8, fill=(255, 252, 245, 255))
    ar, ag, ab = rgb[:3]
    for i in range(4):
        ly = py + 14 + i * 12
        d.rounded_rectangle([px + 12, ly, px + pw - 14, ly + 5], radius=2,
                            fill=(ar, ag, ab, 200 if i else 255))
    return img


def _borrow_sticker(name: str, *args):
    """尝试借用 image_utils 的精致 sticker 工厂；借不到（导入失败/无此函数/
    调用异常）返回 None，由调用方降级到自带简版。保证内核对 image_utils 零硬依赖。"""
    try:
        import core.image_utils as iu  # 延迟导入，避免模块级硬依赖
    except Exception:
        return None
    fn = getattr(iu, name, None)
    if fn is None:
        return None
    try:
        return fn(*args)
    except Exception:
        logger.warning("借用 image_utils.%s 失败，降级自带简版", name, exc_info=True)
        return None


_SIMPLE_BAR_SHAPES = {"circle", "block", "pill", "underline", "ribbon"}


def _build_shape(shape: str, w: int, h: int, rgba: tuple) -> "Image.Image | None":
    """按 shape 名构形。bar 类用 (w,h)；star/heart/note 为正方形贴花，
    优先借 image_utils 精致版（取 max(w,h) 为边长），借不到降级自带简版。"""
    shape = (shape or "circle").lower()
    if shape == "circle":
        return _shape_circle(w, h, rgba)
    if shape == "block":
        return _shape_block(w, h, rgba)
    if shape == "pill":
        return _shape_pill(w, h, rgba)
    if shape == "underline":
        return _shape_underline(w, h, rgba)
    if shape == "ribbon":
        return _shape_ribbon(w, h, rgba)

    side = max(w, h)
    rgb = rgba[:3]
    if shape == "star":
        return _borrow_sticker("_make_star_sticker", side, rgb) \
            or _shape_star_simple(side, rgb)
    if shape == "heart":
        return _borrow_sticker("_make_heart_sticker", side, rgb) \
            or _shape_heart_simple(side, rgb)
    if shape == "note":
        return _borrow_sticker("_make_note_sticker", side, (255, 252, 245), rgb) \
            or _shape_note_simple(side, rgb)

    logger.warning("未知 decor shape=%r，降级为 circle", shape)
    return _shape_circle(w, h, rgba)


# ---------------------------------------------------------------- 素材路径
def _load_asset_sprite(params, palette, sw: int, sh: int) -> "Image.Image | None":
    """加载 assets/decorations/<name>.png（或显式 path）。缺失记 warning 返回 None。
    tint 为真时把素材 alpha 当 mask 染成指定色，否则原样直贴。统一缩放到 (sw, sh)。"""
    name = params.get("name") or params.get("asset")
    if not name:
        logger.warning("decor source=asset 缺少 name/asset，跳过")
        return None
    p = Path(name)
    if not p.suffix:
        p = _DECOR_DIR / f"{name}.png"
    elif not p.is_absolute():
        p = _DECOR_DIR / p.name
    if not p.exists():
        logger.warning("decor 素材不存在：%s，跳过", p)
        return None
    try:
        img = Image.open(p).convert("RGBA").resize((max(1, sw), max(1, sh)))
    except Exception:
        logger.warning("decor 素材读取失败：%s，跳过", p, exc_info=True)
        return None

    tint = params.get("tint")
    if tint:
        color_val = tint if not isinstance(tint, bool) else params.get("color", "accent")
        rgb = tuple(int(c) for c in palette.resolve(color_val)[:3])
        alpha = img.split()[3]
        dyed = Image.new("RGBA", img.size, tuple(rgb) + (0,))
        dyed.putalpha(alpha)
        img = dyed
    return img


# ---------------------------------------------------------------- 胶囊带路径
def _pill_band_layer(geometry, palette, params):
    """把副标题/主标题文字行包进圆角胶囊带（投影 + 本体 + 可选渐变/高光）。

    复用 base._draw_pill 原语，逐字沿用 _render_builtin_default 的胶囊几何
    （pad 相对行高/字号、半径相对胶囊高），让「副标题胶囊 / 主标题胶囊」能用
    decor(shape=pill, mode=band) 表达且与旧视觉容差内一致。投影单独高斯模糊后
    垫在本体之下，整体落在 z（默认 Z_BG_DECOR）。

    参数：
      - which: "normal"（默认）只裹普通段行 / "emphasis" 只裹强调段行 / "all" 全部。
        兼容旧名："sub"→"normal"、"main"→"emphasis"。
      - fill: 胶囊填充色（语义值，可带 alpha），默认白 (255,255,255,235)。
      - pad_x_frac / pad_y_frac: 左右 / 上下内边距相对行高，默认 0.30 / 0.34。
      - pad_left_frac / pad_right_frac / pad_top_frac / pad_bottom_frac:
        单方向内边距（相对行高），各自缺省时回落到 pad_x_frac / pad_y_frac，
        用于左右或上下需要不对称留白的场景（不传即与旧行为一致）。
      - radius_frac: 圆角相对胶囊高，默认 0.5。
      - shadow_blur / shadow_alpha: 投影模糊与投影透明度，默认 12 / 70。
      - shadow_offset=[dx, dy] / shadow_color: 投影位移与颜色（默认黑、向下 2px）。
        shadow_color 给白等非黑色 + shadow_blur=0 → 白色实心错位边（贴纸投影感）。
      - quad_offsets=[[dx,dy] x4]（角序 tl/tr/br/bl，相对胶囊高的 frac，正 y 向下）:
        四角各自位移 → polygon 不规则四边形（如左高右低梯形）。可与 corner_radii
        叠加 → 每个尖角换成相切圆弧（圆角斜四边形，投影同形倒圆）；不传或全 0 时
        保持锐角。仍互斥 alpha_gradient/edge_blur/bevel，仅纯色/渐变（竖直或水平）生效。
      - fill_gradient_angle: "vertical"（默认，顶→底）/ "horizontal"（左→右），控 fill_gradient
        的 RGB 渐变方向；不传即竖直（旧行为零漂移）。
    """
    W, H = geometry.base_size
    which = (params.get("which") or "normal").lower()
    # 兼容旧分段名：sub→normal、main→emphasis。
    which = {"sub": "normal", "main": "emphasis"}.get(which, which)
    fill = params.get("fill", [255, 255, 255, 235])
    resolved_fill = palette.resolve(fill)
    rgb = tuple(int(c) for c in resolved_fill[:3])
    # resolve 可能返回 RGBA（palette.* 语义键携带 alpha）：优先用它，否则从原始 fill 取。
    if isinstance(resolved_fill, (list, tuple)) and len(resolved_fill) >= 4:
        fill_alpha = int(resolved_fill[3])
    else:
        fill_alpha = fill[3] if isinstance(fill, (list, tuple)) and len(fill) >= 4 else 235
    fill_rgba = tuple(rgb) + (int(fill_alpha),)

    pad_x_frac = float(params.get("pad_x_frac", 0.30))
    pad_y_frac = float(params.get("pad_y_frac", 0.34))
    # 单方向内边距：缺省回落到对称值，保持旧行为零漂移。
    pad_left_frac = float(params.get("pad_left_frac", pad_x_frac))
    pad_right_frac = float(params.get("pad_right_frac", pad_x_frac))
    pad_top_frac = float(params.get("pad_top_frac", pad_y_frac))
    pad_bottom_frac = float(params.get("pad_bottom_frac", pad_y_frac))
    radius_frac = float(params.get("radius_frac", 0.5))
    shadow_blur = int(params.get("shadow_blur", 12))
    shadow_alpha = int(params.get("shadow_alpha", 70))

    # 垂直居中修正：把胶囊上下沿从「名义格子(y, y+lh)」改锚到「该行真实墨迹带」，
    # 让文字在胶囊里上下留白相等，且换字体自动正确（偏移是几何层量出来的，不是
    # 这里写死的数）。**默认 "stable" 开启**（各字体墨迹带位置不同，名义格子居中会
    # 让文字上下偏——竞速赛车偏下、LINE Seed 偏上）。取值：
    #   不传 / true / "stable" → 锚 font-stable 墨迹带（只随字体变，同字体不管打什么字都稳，默认）。
    #   "content"              → 锚 content-fit 墨迹带（裹当前文字最紧，但随有无降部上下跳）。
    #   false / "off"          → 关闭，退回旧行为（锚名义格子，逐像素等价历史输出）。
    ov = params.get("optical_v_center", "stable")
    if ov is True:
        ov = "stable"
    ov_mode = ov if ov in ("stable", "content") else None

    pill = SimpleNamespace(
        fill_rgba=fill_rgba,
        fill_gradient=params.get("fill_gradient"),
        fill_gradient_angle=params.get("fill_gradient_angle"),
        bevel_highlight_rgba=params.get("bevel_highlight_rgba"),
        shadow_alpha=shadow_alpha,
        # 增量能力透传（全部默认关闭，_draw_pill 不传即旧行为）。
        alpha_gradient=params.get("alpha_gradient"),
        edge_blur=int(params.get("edge_blur", 0) or 0),
        corner_radii=params.get("corner_radii"),
        # 投影位移 / 颜色透传：给白色实心错位投影等（默认黑、向下 2px）。
        shadow_offset=params.get("shadow_offset"),
        shadow_color=params.get("shadow_color"),
        # 四角位移透传：非空 → polygon 不规则四边形，可叠 corner_radii 倒圆（与羽化/bevel 互斥）。
        quad_offsets=params.get("quad_offsets"),
    )

    pill_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)

    drew = False
    for line in geometry.lines:
        if which == "normal" and line["emphasis"]:
            continue
        if which == "emphasis" and not line["emphasis"]:
            continue
        lw = line["width"]
        lh = line["lh"]
        y = line["y_top"]
        # 行水平中心：优先取几何记录的真实 cx（副标题偏移时跟随），缺省回落画布中心
        # （旧行为逐像素等价：cx=W/2 时 px0/px1 与 (W±lw)/2 完全一致）。
        line_cx = float(line.get("cx", W / 2.0))
        pad_left = int(lh * pad_left_frac)
        pad_right = int(lh * pad_right_frac)
        pad_top = int(lh * pad_top_frac)
        pad_bottom = int(lh * pad_bottom_frac)
        px0 = line_cx - lw / 2.0 - pad_left
        px1 = line_cx + lw / 2.0 + pad_right
        if ov_mode:
            # 垂直方向锚到真实墨迹带 + 对称留白：文字一点不动，胶囊裹住墨迹上下均匀。
            # 上下留白统一取 pad_top/pad_bottom 的均值，保证「等距」不受旧非对称值影响。
            key_top = "ink_top_stable" if ov_mode == "stable" else "ink_top"
            key_bot = "ink_bot_stable" if ov_mode == "stable" else "ink_bot"
            ink_top = float(line.get(key_top, y))
            ink_bot = float(line.get(key_bot, y + lh))
            pad_v = (pad_top + pad_bottom) / 2.0
            py0 = ink_top - pad_v
            py1 = ink_bot + pad_v
        else:
            py0 = y - pad_top
            py1 = y + lh + pad_bottom
        radius = int((py1 - py0) * radius_frac)
        _draw_pill(pill_layer, sd, (px0, py0, px1, py1), radius, pill)
        drew = True

    if not drew:
        return None
    shadow_layer = shadow_layer.filter(ImageFilter.GaussianBlur(shadow_blur))
    return Image.alpha_composite(shadow_layer, pill_layer)


# ---------------------------------------------------------------- handler
@register("decor")
def decor_handler(geometry, palette, params):
    """产出一层 (z, RGBA)：相对文字块按锚点定位的装饰图案（形状或 PNG 素材）。"""
    if not geometry.lines:
        return []

    W, H = geometry.base_size

    # 胶囊带特例：shape=pill + mode=band → 裹住文字行（复刻旧胶囊视觉）。
    source = (params.get("source") or "shape").lower()
    if source == "shape" and (params.get("shape") or "").lower() == "pill" \
            and (params.get("mode") or "").lower() == "band":
        z = int(params.get("z", Z_BG_DECOR))
        layer = _pill_band_layer(geometry, palette, params)
        return [(z, layer)] if layer is not None else []

    z = int(params.get("z", Z_BG_DECOR))

    # 尺寸：标量=正方形；[w_frac, h_frac]=分别指定（相对 W）。
    size_frac = params.get("size_frac", 0.15)
    if isinstance(size_frac, (list, tuple)) and len(size_frac) >= 2:
        sw = max(1, int(W * float(size_frac[0])))
        sh = max(1, int(W * float(size_frac[1])))
    else:
        sw = sh = max(1, int(W * float(size_frac)))

    # 锚点（缺失回落块中心）→ offset_frac 平移（相对 W）。
    anchor = params.get("anchor", "block.bottom")
    ax, ay = geometry.anchors.get(anchor) or \
        geometry.anchors.get("block.center", (W // 2, H // 2))
    off = params.get("offset_frac", [0.0, 0.0])
    if isinstance(off, (list, tuple)) and len(off) >= 2:
        off_x, off_y = float(off[0]), float(off[1])
    else:
        off_x = off_y = float(off) if isinstance(off, (int, float)) else 0.0
    cx = int(ax + W * off_x)
    cy = int(ay + W * off_y)

    if source == "asset":
        sprite = _load_asset_sprite(params, palette, sw, sh)
    else:
        rgb = tuple(int(c) for c in palette.resolve(params.get("color", "accent"))[:3])
        alpha = int(params.get("alpha", 255))
        sprite = _build_shape(params.get("shape", "circle"), sw, sh, tuple(rgb) + (alpha,))
    if sprite is None:
        return []

    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    spw, sph = sprite.size
    # paste 接受负坐标并自动裁剪；用 sprite 自身 alpha 当 mask 保边。
    layer.paste(sprite, (cx - spw // 2, cy - sph // 2), sprite)
    return [(z, layer)]
