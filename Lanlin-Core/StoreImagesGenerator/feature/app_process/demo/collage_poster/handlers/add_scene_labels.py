"""在 Hero 情景拼贴上确定性绘制简短说明标签。"""
from __future__ import annotations

from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from core.fonts import get_font_candidates


def handle_add_scene_labels(ctx, inputs: Any, params: dict) -> Image.Image:
    image, theme = _inputs(inputs)
    out = image.convert("RGBA").copy()
    labels = _labels(theme.get(str(params.get("field") or "hero_scene_labels")))
    centers = _centers(params, out.size)
    fill = _hex(theme.get("title_text_color"), (35, 39, 31))
    accent = _hex(theme.get("primary_color"), (88, 111, 75))
    font = _font(max(18, round(out.width * float(params.get("font_size_frac", 0.022)))))
    for label, center in zip(labels, centers):
        _pill(out, label, center, font, fill, accent)
    return out


def _inputs(inputs: Any) -> tuple[Image.Image, dict]:
    image = None
    theme = None
    for item in (inputs if isinstance(inputs, list) else [inputs]):
        if image is None and isinstance(item, Image.Image):
            image = item
        elif isinstance(item, dict) and any(k in item for k in ("primary_color", "title_text_color")):
            theme = item
    if image is None or theme is None:
        raise ValueError("add_scene_labels 需要 inputs=[hero_image, theme]")
    return image, theme


def _labels(raw: Any) -> list[str]:
    parts = [p.strip() for p in str(raw or "").replace("；", "|").split("|") if p.strip()]
    fallback = ["Daily check-in", "Smart choices", "Steady progress", "Feel your best"]
    return (parts + fallback)[:4]


def _centers(params: dict, size: tuple[int, int]) -> list[tuple[int, int]]:
    raw = params.get("centers") or [[0.29, 0.29], [0.79, 0.22], [0.82, 0.55], [0.72, 0.88]]
    if not isinstance(raw, list) or len(raw) != 4:
        raise ValueError("add_scene_labels params.centers 须含 4 个 [x_frac,y_frac]")
    return [(round(float(x) * size[0]), round(float(y) * size[1])) for x, y in raw]


def _pill(out: Image.Image, text: str, center: tuple[int, int], font, fill, accent) -> None:
    text = text[:28]
    draw = ImageDraw.Draw(out)
    box = draw.textbbox((0, 0), text, font=font)
    tw, th = box[2] - box[0], box[3] - box[1]
    px, py = round(font.size * 0.72), round(font.size * 0.48)
    w, h = tw + px * 2, th + py * 2
    x, y = round(center[0] - w / 2), round(center[1] - h / 2)
    radius = h // 2
    local_mask = Image.new("L", (w + 1, h + 1), 0)
    ImageDraw.Draw(local_mask).rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
    shadow = local_mask.filter(ImageFilter.GaussianBlur(max(4, round(h * .16))))
    shadow_layer = Image.new("RGBA", local_mask.size, (0, 0, 0, 0))
    shadow_layer.putalpha(shadow.point(lambda v: round(v * .24)))
    out.alpha_composite(shadow_layer, (x + round(h * .06), y + round(h * .10)))
    draw = ImageDraw.Draw(out)
    draw.rounded_rectangle((x, y, x + w, y + h), radius=radius,
                           fill=(255, 252, 242, 246), outline=(*accent, 235),
                           width=max(2, round(h * .035)))
    draw.text(center, text, font=font, fill=(*fill, 255), anchor="mm")


def _font(size: int):
    for path in get_font_candidates("LINESeedSans_Bd"):
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _hex(raw: Any, fallback: tuple[int, int, int]) -> tuple[int, int, int]:
    value = str(raw or "").strip().lstrip("#")
    try:
        return tuple(int(value[i:i + 2], 16) for i in (0, 2, 4)) if len(value) == 6 else fallback
    except ValueError:
        return fallback
