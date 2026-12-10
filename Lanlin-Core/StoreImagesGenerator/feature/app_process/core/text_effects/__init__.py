"""文字效果内核：Effect 注册表 + 渲染管线。

声明式效果系统的入口。每个具体效果用 `@register("type")` 注册一个 handler，
`render_text_layer` 建好 Geometry / Palette 后遍历 `style.effects`，逐个调 handler
收集 (z, RGBA层)，按 z 升序合成成一张透明文字图，再贴回 base。

本 plan（08）只搭骨架：`style.effects` 通常为空 → 产出全透明层 → 贴回后画布不变。
具体效果（描边/发光/阴影/装饰）由后续 plan 注册进来。

约定：
- 只依赖 PIL + 标准库 + core.fonts / core.text_style（经 base），不 import image_utils。
- 未知 type 跳过并记 warning，绝不抛异常（声明式数据容错）。
"""

from __future__ import annotations

import logging

from PIL import Image, ImageDraw, ImageFilter

from core.text_style import DEFAULT_TEXT_STYLE
from .base import (
    Effect,
    Geometry,
    Glyph,
    Palette,
    resolve_color,
    _rotate_layer,
    _shear_layer,
    _vertical_gradient,
    Z_BG_DECOR,
    Z_FG_DECOR,
    Z_FILL,
    Z_GLOW,
    Z_SHADOW,
    Z_STROKE,
)

logger = logging.getLogger(__name__)

__all__ = [
    "register",
    "render_text_layer",
    "Effect",
    "Geometry",
    "Glyph",
    "Palette",
    "resolve_color",
    "Z_BG_DECOR",
    "Z_GLOW",
    "Z_SHADOW",
    "Z_STROKE",
    "Z_FILL",
    "Z_FG_DECOR",
]

# 效果 type → handler 注册表。
_HANDLERS: dict[str, Effect] = {}


def register(type_name: str):
    """把一个 handler 注册到 `type_name`。

    用法：
        @register("stroke")
        def stroke_handler(geometry, palette, params): ...
    """

    def deco(fn: Effect) -> Effect:
        _HANDLERS[type_name] = fn
        return fn

    return deco


def render_text_layer(
    base: "Image.Image",
    title: str,
    accent_rgb=(255, 238, 88),
    layout_obj=None,
    app_size: tuple[int, int] | None = None,
    style=None,
    text_pos=None,
    text_palette=None,
) -> "Image.Image":
    """按 `style.effects` 把文字渲染成透明层并贴回 base，返回新的 RGBA 图。

    空标题 / 无 effects 时产出全透明层，贴回后画布像素不变（骨架行为）。
    未知效果 type 跳过并记 warning。

    text_pos（可选）：文字位置覆盖 {x_frac, y_frac}，透传给 layout.headline_box。
    None = 走布局默认 band（历史行为不变）。

    text_palette（可选）：本页选中配色的 overrides dict（键同
    TextPalette.to_style_overrides()），仅供 effects 模板里的 palette.* 语义键消费；
    None = 未选色，palette.* 回落 accent。签名向后兼容（默认 None）。
    """
    base = base.convert("RGBA")
    title = (title or "").strip()
    if not title:
        return base

    style = style or DEFAULT_TEXT_STYLE
    W, H = base.size

    # 文字块中心：layout 给 (center_x, center_y)；None 回退默认布局。
    from core.layouts import get_layout
    lay = layout_obj if layout_obj is not None else get_layout(None)
    if app_size is not None:
        frame = lay.app_frame((W, H), app_size)
    else:
        frame = lay.app_frame((W, H), (1179, 2556))
    center = lay.headline_box((W, H), frame, text_pos=text_pos)

    geometry = Geometry(
        base_size=(W, H),
        title=title,
        style=style,
        center=center,
        app_size=app_size,
    )

    # 二次定中心：total_h 只依赖字号/换行，不依赖 center（见 Geometry._build），故可先按
    # 候选中心排版拿到真实 total_h，再据此二次定中心——触发「文字块装不下选中空位带 →
    # 回退布局默认 title_center」。中心变了才重建 Geometry（total_h 不变，仅 card_y 平移）。
    final_center = lay.headline_box(
        (W, H), frame, text_pos=text_pos, block_h=geometry.total_h
    )
    if final_center != center:
        geometry = Geometry(
            base_size=(W, H),
            title=title,
            style=style,
            center=final_center,
            app_size=app_size,
        )
    palette = Palette(
        accent_rgb=tuple(int(c) for c in accent_rgb[:3]),
        resolved=text_palette,
    )

    # 无声明式 effects（当前全部内置预设）→ 走内置默认渲染，逐像素复刻旧 add_headline_im。
    # 有 effects（未来 JSON 模板，plan 11 接入）→ 走 handler 管线，容差由视觉回归守护。
    if not (style.effects or ()):
        return _render_builtin_default(base, geometry, palette, style, accent_rgb)

    # 遍历声明式效果，收集 (z, RGBA层)。
    layers: list[tuple[int, "Image.Image"]] = []
    for idx, effect in enumerate(style.effects or ()):
        etype = effect.get("type") if isinstance(effect, dict) else None
        params = effect if isinstance(effect, dict) else {}
        handler = _HANDLERS.get(etype) if etype else None
        if handler is None:
            logger.warning("未知文字效果 type=%r（第 %d 项），跳过", etype, idx)
            continue
        try:
            produced = handler(geometry, palette, params) or []
        except Exception:  # 单个效果失败不应炸掉整张图
            logger.warning("文字效果 type=%r 渲染失败，跳过", etype, exc_info=True)
            continue
        for z, layer in produced:
            layers.append((z, layer))

    # 按 z 升序稳定排序后合成到透明文字图，最后贴回 base。
    text_img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    for _z, layer in sorted(layers, key=lambda zl: zl[0]):
        if layer is not None:
            text_img = Image.alpha_composite(text_img, layer.convert("RGBA"))

    # 伪斜体：整张文字图错切（错切在旋转之前，pivot 口径与内置默认路径一致）。
    shear = getattr(style, "italic_shear", 0.0)
    if shear:
        text_img = _shear_layer(
            text_img, shear, geometry.card_y + geometry.total_h / 2
        )

    # 整块旋转：合成后的整张文字图绕文字块中心旋转（与内置默认路径同口径）。
    rot = getattr(style, "block_rotate_deg", 0.0)
    if rot:
        rot_center = (geometry.center[0], geometry.card_y + geometry.total_h / 2)
        text_img = _rotate_layer(text_img, rot, rot_center)

    return Image.alpha_composite(base, text_img)


def _render_builtin_default(base, geometry, palette, style, accent_rgb):
    """内置默认渲染：无 effects 的样式按分段字形直接合成。

    复用 geometry 已算好的排版（lines / word_draws / card_y / total_h）。只画分段字形：
    强调段按 accent / 渐变 / 外发光 / 描边环；普通段按白字 + 阴影。不再画任何胶囊，
    也不再派生「副标题压暗色」——胶囊改由模板显式 decor(shape=pill, mode=band) 表达
    （plan 20）。保留 italic_shear / 文字阴影 / 渐变填充 / 外发光等非「主副二分」能力。
    """
    W, H = geometry.base_size
    accent_rgb = tuple(int(c) for c in accent_rgb[:3])

    gradient_on = style.main_fill_gradient is not None
    # 发光开关：跟随主色时只需 blur>0（发光色取 accent）；否则旧口径，须显式设 main_glow_rgba。
    glow_follow_accent = getattr(style, "main_glow_follow_accent", False)
    glow_on = style.main_glow_blur > 0 and (
        glow_follow_accent or style.main_glow_rgba is not None
    )

    shadow_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    text_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    td = ImageDraw.Draw(text_layer)

    # 投影色：shadow_rgb 非空则用它（彩色投影），否则黑（旧行为，逐像素零漂移）。
    shadow_fill = (*(style.shadow_rgb or (0, 0, 0)), style.shadow_alpha)
    # 副标题（普通段）填充：sub_color_rgb 非空则用它补 alpha=255，否则白字（旧行为）。
    sub_fill = (tuple(style.sub_color_rgb[:3]) + (255,)) if style.sub_color_rgb else (255, 255, 255, 255)

    main_fill_mask = Image.new("L", (W, H), 0)
    main_glow_mask = Image.new("L", (W, H), 0)
    mfd = ImageDraw.Draw(main_fill_mask)
    mgd = ImageDraw.Draw(main_glow_mask)

    # 逐词画文字（落点取 geometry.word_draws，与旧直绘逐像素一致）。
    for wd in geometry.word_draws:
        w, f, x, wy, sz = wd["word"], wd["font"], wd["x"], wd["y"], wd["size"]
        if wd["emphasis"]:
            stroke_w = max(1, int(sz * style.main_stroke_frac))
            for dx, dy in style.shadow_offsets:
                sd.text((x + dx, wy + dy), w, font=f,
                        fill=shadow_fill)
            if gradient_on or glow_on:
                mfd.text((x, wy), w, font=f, fill=255)
                mgd.text((x, wy), w, font=f, fill=255,
                         stroke_width=stroke_w, stroke_fill=255)
                td.text((x, wy), w, font=f, fill=(0, 0, 0, 0),
                        stroke_width=stroke_w, stroke_fill=style.main_stroke_rgba)
                if not gradient_on:
                    td.text((x, wy), w, font=f, fill=tuple(accent_rgb) + (255,))
            else:
                td.text((x, wy), w, font=f, fill=tuple(accent_rgb) + (255,),
                        stroke_width=stroke_w, stroke_fill=style.main_stroke_rgba)
        else:
            # 普通段（副标题）：填充色 = sub_color_rgb 或白；描边 = sub_stroke_rgba（可选）。
            for dx, dy in style.shadow_offsets:
                sd.text((x + dx, wy + dy), w, font=f,
                        fill=shadow_fill)
            if style.sub_stroke_rgba is not None:
                sub_stroke_w = max(1, int(sz * style.sub_stroke_frac))
                td.text((x, wy), w, font=f, fill=sub_fill,
                        stroke_width=sub_stroke_w,
                        stroke_fill=tuple(style.sub_stroke_rgba))
            else:
                td.text((x, wy), w, font=f, fill=sub_fill)

    # 主标题渐变填充：字形主体 mask 把竖直渐变（按字形 bbox 高展开）刷入 text_layer。
    if gradient_on:
        bbox = main_fill_mask.getbbox()
        if bbox is not None:
            bx0, by0, bx1, by1 = bbox
            grad = _vertical_gradient(
                (bx1 - bx0, by1 - by0),
                style.main_fill_gradient[0], style.main_fill_gradient[1],
            )
            fill_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
            fill_layer.paste(grad, (bx0, by0))
            fill_layer.putalpha(main_fill_mask)
            text_layer = Image.alpha_composite(text_layer, fill_layer)

    # 主标题外发光：字形+描边 mask 染发光色、按 alpha 缩放后高斯模糊。
    glow_layer = None
    if glow_on:
        if glow_follow_accent:
            # 跟随每页主色：发光色取 accent_rgb，alpha 由 main_glow_alpha 控制（默认 255）。
            glow_rgb = accent_rgb
            ga = getattr(style, "main_glow_alpha", 255)
        else:
            glow_rgb = tuple(style.main_glow_rgba[:3])
            ga = style.main_glow_rgba[3] if len(style.main_glow_rgba) >= 4 else 255
        glow_layer = Image.new("RGBA", (W, H), tuple(glow_rgb) + (0,))
        glow_layer.putalpha(main_glow_mask.point(lambda v: v * ga // 255))
        glow_layer = glow_layer.filter(
            ImageFilter.GaussianBlur(style.main_glow_blur)
        )

    # 伪斜体：文字层 / 文字阴影层 / 发光层错切。
    if style.italic_shear:
        pivot_y = geometry.card_y + geometry.total_h / 2
        shadow_layer = _shear_layer(shadow_layer, style.italic_shear, pivot_y)
        text_layer = _shear_layer(text_layer, style.italic_shear, pivot_y)
        if glow_layer is not None:
            glow_layer = _shear_layer(glow_layer, style.italic_shear, pivot_y)

    # 整块旋转：把文字层 / 阴影层 / 发光层作为整体绕文字块中心旋转（行与行一起倾斜）。
    rot = getattr(style, "block_rotate_deg", 0.0)
    if rot:
        rot_center = (geometry.center[0], geometry.card_y + geometry.total_h / 2)
        shadow_layer = _rotate_layer(shadow_layer, rot, rot_center)
        text_layer = _rotate_layer(text_layer, rot, rot_center)
        if glow_layer is not None:
            glow_layer = _rotate_layer(glow_layer, rot, rot_center)

    shadow_blur = shadow_layer.filter(ImageFilter.GaussianBlur(style.shadow_blur))
    base = Image.alpha_composite(base, shadow_blur)
    if glow_layer is not None:
        base = Image.alpha_composite(base, glow_layer)
    base = Image.alpha_composite(base, text_layer)

    return base
