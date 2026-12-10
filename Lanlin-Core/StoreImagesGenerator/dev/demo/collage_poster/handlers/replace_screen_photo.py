"""将截图内最大的真实照片替换为本地模特驱动的主题场景照。

只把定位到的照片框交给图像模型；生成完成后由 PIL cover + 圆角回填，框外 UI 像素保持不变。
找不到合格照片、分析失败或生图失败时原样返回截图，避免为了换人毁掉界面。
"""
from __future__ import annotations

import math
from typing import Any

from PIL import Image, ImageDraw

from ._events import emit_fallback

_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "found": {"type": "BOOLEAN"},
        "bbox_norm": {"type": "ARRAY", "items": {"type": "NUMBER"}},
        "scene": {"type": "STRING"},
    },
    "required": ["found", "bbox_norm", "scene"],
}


def handle_replace_screen_photo(ctx, inputs: Any, params: dict) -> Image.Image:
    """截图 + 本地模特参考 → 局部屏内模特照；不满足条件时原图返回。"""
    screenshot, model_ref = _images(inputs)
    params = params or {}
    minimum = _minimum_area(params)
    safe_top = _safe_top(params)
    found = _locate(ctx, screenshot, minimum, safe_top, params)
    if found is None:
        emit_fallback(ctx, params.get("_step_id", "replace_screen_photo"),
                      "screen_photo_not_found", "original_screenshot")
        return _with_debug(screenshot, {
            "status": "no_qualifying_photo", "min_area_frac": minimum, "safe_top_frac": safe_top,
        })

    box, scene = found
    w, h = box[2] - box[0], box[3] - box[1]
    prompt = _photo_prompt(ctx, scene, str(params.get("theme") or ""))
    try:
        generated = ctx.ai.image_to_image(
            model_ref, prompt, size=ctx.ai.canvas_to_size(w, h),
            backend="gemini", temperature=params.get("temperature"),
            model="gemini-3.1-flash-image",
            fit="cover",
        )
    except Exception as exc:  # noqa: BLE001 — 屏内换图失败时必须保住原截图
        emit_fallback(ctx, params.get("_step_id", "replace_screen_photo"),
                      "screen_photo_generation_failed", "original_screenshot", exc)
        return _with_debug(screenshot, {
            "status": "generation_failed", "bbox": list(box), "scene": scene,
            "error": f"{type(exc).__name__}: {exc}",
        })
    out = _paste_photo(screenshot, generated, box, float(params.get("corner_radius_frac", 0.06)))
    out.info["screen_photo_generated"] = generated.convert("RGBA")
    out.info["screen_photo_debug"] = {
        "status": "replaced", "bbox": list(box), "scene": scene,
        "generated_size": list(generated.size),
    }
    return out


def _images(inputs: Any) -> tuple[Image.Image, Image.Image]:
    images = [item for item in (inputs if isinstance(inputs, list) else [inputs]) if isinstance(item, Image.Image)]
    if len(images) < 2:
        raise ValueError("replace_screen_photo 需要 [screenshot, local_model] 两张 Image")
    return images[0], images[1]


def _minimum_area(params: dict) -> float:
    raw = params.get("min_area_frac", 0.05)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("replace_screen_photo params.min_area_frac 须为 0..1 数字") from exc
    if not 0 < value <= 1:
        raise ValueError("replace_screen_photo params.min_area_frac 须在 0..1")
    return value


def _max_aspect(params: dict) -> float:
    raw = params.get("max_aspect", 3.0)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("replace_screen_photo params.max_aspect 须为大于等于 1 的数字") from exc
    if not math.isfinite(value) or value < 1:
        raise ValueError("replace_screen_photo params.max_aspect 须大于等于 1")
    return value


def _safe_top(params: dict) -> float:
    raw = params.get("safe_top_frac", 0)
    try:
        value = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError("replace_screen_photo params.safe_top_frac 须为 0..1 数字") from exc
    if not 0 <= value < 1:
        raise ValueError("replace_screen_photo params.safe_top_frac 须在 0..1")
    return value


def _locate(
    ctx, screenshot: Image.Image, minimum: float, safe_top: float, params: dict,
) -> tuple[tuple[int, int, int, int], str] | None:
    prompt = (
        "You are a UI layout analyzer. Inspect this mobile app screenshot. Find the single largest "
        "embedded real-world photograph inside the app UI. It is not an icon, chart, text block, "
        "status bar, app header, solid-color banner, or decorative illustration. Return found=false if "
        "no such photo exists. bbox_norm must tightly enclose photo pixels only: none of its edges may "
        "include status/header pixels, text, buttons, blank card area, or an adjacent photo. If a gallery "
        "has separate photo tiles, select exactly one tile, never a multi-tile collage. "
        f"The top {safe_top:.0%} of this screenshot is a protected UI area and the bbox must start below it. "
        "When found=true, bbox_norm must be [x,y,w,h] normalized 0..1; scene must briefly describe the "
        "visible real-world scene in English."
    )
    try:
        raw = ctx.ai.analyze_images([screenshot], prompt, _SCHEMA)
    except Exception:  # noqa: BLE001
        return None
    if not isinstance(raw, dict) or not raw.get("found"):
        return None
    bbox = _box(raw.get("bbox_norm"), screenshot.size, safe_top)
    if bbox is None:
        return None
    x0, y0, x1, y1 = bbox
    bw, bh = x1 - x0, y1 - y0
    if (bw * bh) / float(screenshot.width * screenshot.height) < minimum:
        return None
    long_side, short_side = max(bw, bh), min(bw, bh)
    if short_side <= 0 or long_side / short_side > _max_aspect(params):
        return None
    return bbox, str(raw.get("scene") or "").strip()


def _box(raw: Any, size: tuple[int, int], safe_top: float = 0) -> tuple[int, int, int, int] | None:
    if not isinstance(raw, (list, tuple)) or len(raw) != 4:
        return None
    try:
        x, y, w, h = (float(value) for value in raw)
    except (TypeError, ValueError):
        return None
    if w <= 0 or h <= 0:
        return None
    iw, ih = size
    x0, y0 = max(0, min(iw, round(x * iw))), max(0, min(ih, round(y * ih)))
    x1, y1 = max(x0, min(iw, round((x + w) * iw))), max(y0, min(ih, round((y + h) * ih)))
    if y0 < round(ih * safe_top):
        return None
    return (x0, y0, x1, y1) if x1 - x0 >= 2 and y1 - y0 >= 2 else None


def _photo_prompt(ctx, scene: str, theme: str = "") -> str:
    theme = (theme or "").strip()
    if theme:
        # 设计台传入产品主题时，穿着和动作跟主题走，不锁在原照片的场景上。
        # 旧模板不传 theme，仍按识别到的 scene 换人。
        scene_line = (
            f"Restyle her outfit, props and activity to this product theme: {theme}. "
            "Keep her face from the reference. Do not keep unrelated clothing, props or "
            "scenery from the original photograph."
        )
    elif scene:
        scene_line = f"Naturally place her in this real-life scene: {scene}."
    else:
        scene_line = "Use a natural real-life setting that fits the app's purpose."
    return (
        "Generate one realistic lifestyle photograph only — not a UI, phone, app chrome, border, "
        "text, logo, or watermark. Use IMAGE 1 as the same approved adult female local model: preserve "
        "her recognizable face, skin tone, hair, and overall identity. "
        f"App context: {str(ctx.shared.app_desc or '').strip()}. {scene_line} "
        "She is the only person, naturally integrated into the scene, with a bright confident sunny "
        "smile and relaxed energetic pose. Fill the entire frame edge-to-edge with the photograph."
    )


def _paste_photo(base: Image.Image, photo: Image.Image, box: tuple[int, int, int, int], radius_frac: float) -> Image.Image:
    x0, y0, x1, y1 = box
    bw, bh = x1 - x0, y1 - y0
    scale = max(bw / photo.width, bh / photo.height)
    resized = photo.convert("RGBA").resize((round(photo.width * scale), round(photo.height * scale)), Image.Resampling.LANCZOS)
    left, top = (resized.width - bw) // 2, (resized.height - bh) // 2
    patch = resized.crop((left, top, left + bw, top + bh))
    radius = max(0, round(min(bw, bh) * max(0.0, min(0.5, radius_frac))))
    mask = Image.new("L", (bw, bh), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, bw - 1, bh - 1), radius=radius, fill=255)
    out = base.convert("RGBA")
    out.paste(patch, (x0, y0), mask)
    return out


def _with_debug(screenshot: Image.Image, debug: dict[str, Any]) -> Image.Image:
    out = screenshot.convert("RGBA")
    out.info["screen_photo_debug"] = debug
    return out
