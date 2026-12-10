"""photo_collage handler：把一批照片拼成倾斜网格底图 + 主题撞色渐变盖层（纯 PIL 确定性）。

参考效果：一排排微微倾斜的照片卡铺满**白底**，卡片之间露出白色缝隙，整体自上而下逐渐变淡
（顶部实、底部虚地融进白底），最后整幅压一层主题撞色蒙版（不透明度自上而下 0.8→0.4）。
全程纯 PIL 合成——同一批照片 + 同一主题给出像素级一致结果，四套之间网格排布不漂移
（AI 只管画格子里的照片内容，拼版这步不交给 AI）。

inputs 契约（按类型自动分，顺序无所谓）：
  - 恰好 1 个 **list**（照片列表，来自 gen_theme_photos）：网格格子素材，按行优先填格；
    不足则循环复用、过多则截断。
  - 可选 1 个 **dict**（analyze_theme 主题）：撞色盖层从中取 primary_color / accent_color。
    无主题时盖层回落 params.wash_color / 中性色。

params（均有缺省，模板可只给主题）：
  - rows / cols：网格行列，默认 4 行 3 列（先按参考图固定，需要再调）。
  - gap_frac：黑缝宽度占单格短边比例，默认 0.03。
  - tilt_deg：整片网格逆时针倾角（度），默认 8。
  - photo_alpha_top / photo_alpha_bottom：首行/末行照片不透明度，逐行线性插值，默认 0.8→0.4。
  - bg_color：缝隙/底衬色，默认白 (255,255,255)。
  - wash_primary_key / wash_accent_key：撞色取哪两个主题色，默认 primary_color / accent_color。
  - wash_color：无主题时的撞色兜底，默认取 accent 位。
  - wash_alpha_top / wash_alpha_bottom：撞色蒙版顶/底不透明度（0~1），默认 0.8→0.4，逐行线性。

产物：RGBA `Image`，尺寸 = **整幅**宽×高（`canvas.full_w` × `canvas.h`）。它是一张整幅
底图，不是单格产物，故按宽画布判据读 `full_w`；`tiles` 缺省 1 时 `full_w == w`，不分格
的模板逐像素零漂移。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from ._common import _fit_cover

_logger = logging.getLogger("collage_poster.photo_collage")

_FALLBACK_WASH = (120, 90, 200)  # 无主题、无 params.wash_color 时的中性撞色兜底。


def _parse_color(s: str) -> tuple[int, int, int] | None:
    """把 '#RRGGBB' / 'RRGGBB' / 'r,g,b' 解析成 (r,g,b)；解析不出返回 None。"""
    s = (s or "").strip()
    if not s:
        return None
    if "," in s:
        try:
            parts = [int(p) for p in s.split(",")]
        except ValueError:
            return None
        if len(parts) == 3 and all(0 <= v <= 255 for v in parts):
            return (parts[0], parts[1], parts[2])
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


def _split_inputs(inputs: Any) -> tuple[list[Image.Image], dict | None]:
    """拆 inputs：唯一 list=照片列表，可选 dict=theme。缺照片列表或列表空 → 报错。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    photos: list[Image.Image] | None = None
    theme: dict | None = None
    for it in items:
        if isinstance(it, list):
            if photos is not None:
                raise ValueError("photo_collage 收到多个列表输入，无法判定哪个是照片列表")
            photos = it
        elif isinstance(it, dict):
            theme = it
    if not photos:
        raise ValueError("photo_collage 缺少非空照片列表输入")
    if not all(isinstance(p, Image.Image) for p in photos):
        raise ValueError("photo_collage 照片列表须全为 Image")
    return photos, theme


def _build_grid(
    photos: list[Image.Image],
    region_wh: tuple[int, int],
    rows: int,
    cols: int,
    gap: int,
    bg_color: tuple[int, int, int],
    alpha_top: float,
    alpha_bottom: float,
) -> Image.Image:
    """在 region 尺寸的底衬（默认白）上按行优先铺 rows×cols 张照片（每张 _fit_cover 进格），返回 RGBA。

    照片不足时循环复用、过多则截断。每格照片按所在行在 alpha_top→alpha_bottom 间线性取
    不透明度，与底衬合成——底部行更透明即更接近底衬色，形成自上而下融进白底的渐隐。
    """
    rw, rh = region_wh
    region = Image.new("RGBA", (rw, rh), (*bg_color, 255))
    cell_w = max(1, (rw - (cols + 1) * gap) // cols)
    cell_h = max(1, (rh - (rows + 1) * gap) // rows)

    n = len(photos)
    for r in range(rows):
        # 行不透明度：首行 alpha_top、末行 alpha_bottom，逐行线性插值。
        frac = r / max(1, rows - 1)
        a = alpha_top + (alpha_bottom - alpha_top) * frac
        a = max(0.0, min(1.0, a))
        for c in range(cols):
            src = photos[(r * cols + c) % n]
            cell = _fit_cover(src.convert("RGBA"), (cell_w, cell_h))
            if a < 1.0:
                alpha = cell.getchannel("A").point(lambda v, a=a: int(v * a))
                cell.putalpha(alpha)
            x = gap + c * (cell_w + gap)
            y = gap + r * (cell_h + gap)
            region.alpha_composite(cell, (x, y))
    return region


def _wash_overlay(
    size: tuple[int, int],
    color: tuple[int, int, int],
    alpha_top: float,
    alpha_bottom: float,
) -> Image.Image:
    """竖直渐变的撞色蒙版：顶部 alpha_top → 底部 alpha_bottom（0~1），逐行线性。返回整幅 RGBA。

    与 bottom_mask 的差别：这层铺满整幅（不是只底部一条），让照片网格整体被主题撞色罩住，
    社交感的撞色即由此而来；顶部更浓压住网格、底部更淡透出照片，与网格自身的上实下虚相错。
    """
    w, h = size
    a_top = max(0.0, min(1.0, alpha_top))
    a_bottom = max(0.0, min(1.0, alpha_bottom))
    grad = Image.new("L", (1, h))
    grad.putdata([
        int(round(255 * (a_top + (a_bottom - a_top) * i / max(1, h - 1)))) for i in range(h)
    ])
    alpha = grad.resize((w, h))
    wash = Image.new("RGBA", (w, h), (*color, 0))
    wash.putalpha(alpha)
    return wash


def handle_photo_collage(ctx, inputs: Any, params: dict) -> Image.Image:
    """把照片列表拼成倾斜网格底图，再叠主题撞色渐变；产物为**整幅**尺寸 RGBA。"""
    params = params or {}
    photos, theme = _split_inputs(inputs)

    rows = int(params.get("rows", 4))
    cols = int(params.get("cols", 3))
    gap_frac = float(params.get("gap_frac", 0.03))
    tilt_deg = float(params.get("tilt_deg", 8))
    a_top = float(params.get("photo_alpha_top", 0.8))
    a_bottom = float(params.get("photo_alpha_bottom", 0.4))
    bg_color = _parse_color(str(params.get("bg_color", ""))) or (255, 255, 255)

    canvas = ctx.shared.canvas
    # 产的是整幅底图（跨全部分格），故取 full_w 而非单格宽 w。下游 oversize / gap /
    # 旋转后中心裁回全部按 cw 走，自动适配宽画布。
    cw, ch = canvas.full_w, canvas.h

    # region 放大到画布的 1.4 倍：倾斜旋转后中心裁回画布不留黑角。
    oversize = 1.4
    rw, rh = int(cw * oversize), int(ch * oversize)
    gap = max(2, int(min(rw // cols, rh // rows) * gap_frac))

    grid = _build_grid(photos, (rw, rh), rows, cols, gap, bg_color, a_top, a_bottom)

    # 倾斜整片网格，再中心裁回画布尺寸（露出的角用底衬色补，实际被 oversize 盖住）。
    rotated = grid.rotate(
        tilt_deg, expand=True, resample=Image.BICUBIC, fillcolor=(*bg_color, 255),
    )
    left = (rotated.width - cw) // 2
    top = (rotated.height - ch) // 2
    base = rotated.crop((left, top, left + cw, top + ch)).convert("RGBA")

    # 撞色蒙版：取主题撞色（accent 优先做撞色），顶 0.8 → 底 0.4 渐变罩住整幅网格。
    wash_key = str(params.get("wash_accent_key", "accent_color"))
    color = None
    if theme is not None:
        color = _parse_color(str(theme.get(wash_key) or "")) or _parse_color(
            str(theme.get(str(params.get("wash_primary_key", "primary_color"))) or "")
        )
    if color is None:
        color = _parse_color(str(params.get("wash_color", ""))) or _FALLBACK_WASH
    w_top = float(params.get("wash_alpha_top", 0.8))
    w_bottom = float(params.get("wash_alpha_bottom", 0.4))

    _logger.info(
        "[photo_collage] grid=%dx%d gap=%d tilt=%.1f bg=%s alpha=%.2f→%.2f "
        "wash=%s@%.2f→%.2f photos=%d",
        rows, cols, gap, tilt_deg, bg_color, a_top, a_bottom,
        color, w_top, w_bottom, len(photos),
    )

    wash = _wash_overlay((cw, ch), color, w_top, w_bottom)
    return Image.alpha_composite(base, wash)
