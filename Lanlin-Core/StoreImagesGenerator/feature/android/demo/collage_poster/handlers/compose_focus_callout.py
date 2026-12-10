"""把运行时识别到的真实截图局部做成透明放大说明卡（纯 PIL）。"""
from __future__ import annotations

from typing import Any

from PIL import Image, ImageDraw, ImageFilter, ImageOps


def handle_compose_focus_callout(ctx, inputs: Any, params: dict) -> Image.Image:
    """裁真实像素后做圆角、边框和阴影；绝不生成或重绘 UI。"""
    screenshot, analysis, contextual = _inputs(inputs)
    if bool((params or {}).get("contextual_only", False)):
        if contextual is None:
            raise ValueError("compose_focus_callout contextual_only=true 时需要情景图输入")
        ow, oh = _out_size(params or {})
        card = _fit_contextual(
            contextual, (ow, oh),
            str((params or {}).get("context_fit", (params or {}).get("fit", "cover"))),
        )
        out = _framed(card, (ow, oh), params or {}, showcase=False)
        out.info["focus_style"] = "contextual_only"
        out.info["focus_fit"] = str((params or {}).get("context_fit", "cover"))
        out.info["focus_candidate"] = None
        return out
    if analysis.get("_fallback") and bool((params or {}).get("hide_on_fallback", False)):
        ow, oh = _out_size(params or {})
        if contextual is not None:
            card = _fit_contextual(
                contextual, (ow, oh),
                str((params or {}).get("context_fit", (params or {}).get("fit", "contain"))),
            )
            out = _framed(card, (ow, oh), params or {}, showcase=False)
            out.info["focus_style"] = "contextual_fallback"
            out.info["focus_fit"] = str((params or {}).get("fit", "contain"))
            out.info["focus_candidate"] = None
            return out
        out = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
        out.info["focus_style"] = "hidden_fallback"
        out.info["focus_fit"] = str((params or {}).get("fit", "contain"))
        out.info["focus_candidate"] = None
        return out
    candidate = _candidate(analysis, params or {})
    ow, oh = _out_size(params or {})
    padding = float((params or {}).get("padding_frac", 0.03))
    crop = _crop(screenshot.convert("RGBA"), candidate["bbox_norm"], padding)
    style = _style(candidate, params or {})
    if style == "magnifier":
        out = _magnifier(crop, (ow, oh), params or {})
    else:
        card = _fit(crop, (ow, oh), str((params or {}).get("fit", "contain")))
        out = _framed(card, (ow, oh), params or {}, showcase=style == "result_showcase")
    out.info["focus_style"] = style
    out.info["focus_fit"] = str((params or {}).get("fit", "contain"))
    out.info["focus_candidate"] = candidate
    return out


def _fit_contextual(image: Image.Image, size: tuple[int, int], fit: str) -> Image.Image:
    rgba = image.convert("RGBA")
    bbox = rgba.getchannel("A").getbbox()
    if bbox is not None:
        rgba = rgba.crop(bbox)
    return _fit(rgba, size, fit)


def _fit(crop: Image.Image, size: tuple[int, int], fit: str) -> Image.Image:
    if fit not in {"contain", "cover"}:
        raise ValueError("compose_focus_callout params.fit 须为 contain 或 cover")
    if fit == "cover":
        return ImageOps.fit(crop, size, method=Image.Resampling.LANCZOS, centering=(0.5, 0.5))
    # contain keeps all factual UI pixels: the transparent margin lets the caller's background show through.
    card = Image.new("RGBA", size, (255, 255, 255, 238))
    inner = ImageOps.contain(crop, size, method=Image.Resampling.LANCZOS)
    card.alpha_composite(inner, ((size[0] - inner.width) // 2, (size[1] - inner.height) // 2))
    return card


def _framed(card: Image.Image, size: tuple[int, int], params: dict, *, showcase: bool) -> Image.Image:
    ow, oh = size
    # Keep a transparent gutter around the card. Previously the card filled the
    # output canvas, so its blurred shadow and edge stroke were cut off at all
    # four sides before overlay_layer even positioned it.
    gutter = max(8, round(min(ow, oh) * float(params.get("shadow_gutter_frac", 0.055))))
    inner_w, inner_h = max(1, ow - gutter * 2), max(1, oh - gutter * 2)
    card = card.resize((inner_w, inner_h), Image.Resampling.LANCZOS)
    radius = max(1, round(min(inner_w, inner_h) * float((params or {}).get("corner_radius_frac", 0.08))))
    mask = Image.new("L", (inner_w, inner_h), 0)
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, inner_w - 1, inner_h - 1), radius=radius, fill=255)
    card.putalpha(mask)
    out = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
    shadow = mask.filter(ImageFilter.GaussianBlur(max(1, round(min(ow, oh) * 0.025))))
    shadow_layer = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
    shadow_alpha = max(0.0, min(1.0, float(params.get("shadow_alpha", 0.28))))
    shadow_layer.putalpha(shadow.point(lambda value: round(value * shadow_alpha)))
    out.alpha_composite(shadow_layer, (gutter + gutter // 3, gutter + gutter // 2))
    out.alpha_composite(card, (gutter, gutter))
    border = Image.new("RGBA", (inner_w, inner_h), (0, 0, 0, 0))
    ImageDraw.Draw(border).rounded_rectangle((0, 0, inner_w - 1, inner_h - 1), radius=radius, outline=(255, 255, 255, 238), width=max(2, round(min(inner_w, inner_h) * 0.012)))
    out.alpha_composite(border, (gutter, gutter))
    if showcase:
        # A restrained deterministic result cue: it decorates the factual result without inventing UI/text.
        draw = ImageDraw.Draw(out)
        r = max(4, round(min(ow, oh) * 0.04))
        for x, y in ((round(ow * .08), round(oh * .10)), (round(ow * .90), round(oh * .84))):
            draw.ellipse((x - r, y - r, x + r, y + r), fill=(255, 255, 255, 225))
    return out


def _magnifier(crop: Image.Image, size: tuple[int, int], params: dict) -> Image.Image:
    ow, oh = size
    diameter = round(min(ow, oh) * float(params.get("lens_frac", .82)))
    zoom = ImageOps.fit(crop, (diameter, diameter), method=Image.Resampling.LANCZOS)
    mask = Image.new("L", (diameter, diameter), 0)
    ImageDraw.Draw(mask).ellipse((0, 0, diameter - 1, diameter - 1), fill=255)
    out = Image.new("RGBA", (ow, oh), (0, 0, 0, 0))
    x, y = (ow - diameter) // 2, (oh - diameter) // 2
    shadow = mask.filter(ImageFilter.GaussianBlur(max(2, round(diameter * .04))))
    shadow_layer = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    shadow_layer.putalpha(shadow.point(lambda value: round(value * .28)))
    out.alpha_composite(shadow_layer, (x + round(diameter * .03), y + round(diameter * .05)))
    zoom.putalpha(mask)
    out.alpha_composite(zoom, (x, y))
    ring = Image.new("RGBA", (diameter, diameter), (0, 0, 0, 0))
    ImageDraw.Draw(ring).ellipse((1, 1, diameter - 2, diameter - 2), outline=(255, 255, 255, 245), width=max(3, round(diameter * .025)))
    out.alpha_composite(ring, (x, y))
    # Handle makes the magnification grammar legible without relying on generated imagery.
    draw = ImageDraw.Draw(out)
    width = max(4, round(diameter * .06))
    draw.line((x + round(diameter * .75), y + round(diameter * .75), ow - round(width * .7), oh - round(width * .7)), fill=(255, 255, 255, 240), width=width)
    return out


def _style(candidate: dict, params: dict) -> str:
    wanted = str(params.get("style", "auto"))
    if wanted not in {"auto", "magnifier", "framed_zoom", "result_showcase"}:
        raise ValueError("compose_focus_callout params.style 须为 auto/magnifier/framed_zoom/result_showcase")
    if wanted != "auto":
        return wanted
    return str(candidate.get("presentation") or ("result_showcase" if candidate.get("visual_type") in {"result", "comparison"} else "framed_zoom"))


def _inputs(inputs: Any) -> tuple[Image.Image, dict | None, Image.Image | None]:
    screenshot = analysis = contextual = None
    for item in (inputs if isinstance(inputs, list) else [inputs]):
        if screenshot is None and isinstance(item, Image.Image):
            screenshot = item
        elif contextual is None and isinstance(item, Image.Image):
            contextual = item
        elif analysis is None and isinstance(item, dict) and isinstance(item.get("candidates"), list):
            analysis = item
    if screenshot is None:
        raise ValueError("compose_focus_callout 至少需要 screenshot Image 输入")
    return screenshot, analysis, contextual


def _candidate(analysis: dict, params: dict) -> dict:
    candidates = analysis.get("candidates")
    if not isinstance(candidates, list) or not candidates:
        raise ValueError("compose_focus_callout 未收到可用 candidates")
    wanted = params.get("candidate_id")
    if isinstance(wanted, str) and wanted.strip():
        for item in candidates:
            if isinstance(item, dict) and item.get("id") == wanted:
                return _valid_candidate(item)
        raise ValueError(f"compose_focus_callout 找不到 candidate_id={wanted!r}")
    index = params.get("candidate_index", 0)
    if isinstance(index, bool) or not isinstance(index, int) or not 0 <= index < len(candidates):
        raise ValueError("compose_focus_callout params.candidate_index 须是 candidates 范围内的整数")
    return _valid_candidate(candidates[index])


def _valid_candidate(item: Any) -> dict:
    if not isinstance(item, dict) or not isinstance(item.get("bbox_norm"), list) or len(item["bbox_norm"]) != 4:
        raise ValueError("compose_focus_callout candidate 缺少 bbox_norm")
    return item


def _out_size(params: dict) -> tuple[int, int]:
    raw = params.get("out_size")
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError("compose_focus_callout 需要 params.out_size=[w,h]")
    try:
        w, h = int(raw[0]), int(raw[1])
    except (TypeError, ValueError) as exc:
        raise ValueError("compose_focus_callout params.out_size 须为正整数") from exc
    if w <= 0 or h <= 0:
        raise ValueError("compose_focus_callout params.out_size 须为正整数")
    return w, h


def _crop(im: Image.Image, bbox: list, padding: float) -> Image.Image:
    if not 0 <= padding <= 0.25:
        raise ValueError("compose_focus_callout params.padding_frac 须在 0..0.25")
    x, y, w, h = (float(value) for value in bbox)
    left, top = max(0.0, x - w * padding), max(0.0, y - h * padding)
    right, bottom = min(1.0, x + w * (1 + padding)), min(1.0, y + h * (1 + padding))
    if right <= left or bottom <= top:
        raise ValueError("compose_focus_callout candidate bbox_norm 非法")
    iw, ih = im.size
    return im.crop((round(left * iw), round(top * ih), round(right * iw), round(bottom * ih)))
