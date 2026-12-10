"""布局贴图：背景图、主工具机模、设计台标题，最后一次 AI 改装饰和人物。"""
from __future__ import annotations

import io
import logging
from concurrent.futures import ThreadPoolExecutor

from PIL import Image

from core.ai_providers.errors import AIClientError
from core.ai_providers.fallback import generate_image_with_fallback
from core.frame_style import (
    AUTO_FRAME_STYLE_ID,
    get_frame_style,
    list_frame_styles,
    pick_frame_style_id_by_bg,
)
from core.image_utils import _composite_app_layer_im, _phone_frame_geometry, _sample_frame_surround
from core.layouts import DEFAULT_LAYOUT_ID, LAYOUTS, get_layout

from . import generator, page_config
from .gen_mark import mark_image_gen, submit_keeping_page

logger = logging.getLogger(__name__)

_TARGET_WH = (1290, 2796)
# OpenAI 1K 竖图官方档。背景按成图比例缩进这一档，避免走到 HD。
_ONE_K_PORTRAIT = (1024, 1536)
TITLE_PASTED = "pasted"
TITLE_INTEGRATED = "integrated"
TITLE_SKIPPED_EMPTY = "skipped_empty"
TITLE_SKIPPED_FAILED = "skipped_failed"

# 纯背景已经禁止画人。只保留禁中文和「不要抄参考图的人」，不附「小图各画一张新脸」。
_BG_CONSTRAINT = (
    "Output ONLY a background. No smartphone, no device frame, no text, "
    "no people, no app UI, and no logos. "
    + generator.NO_CHINESE_IMAGE_RULE
    + "\n"
    + generator.NO_REFERENCE_FACE_COPY_RULE
)

# 三列直立排开（2 / 3 / 2），列与列的 y 错落。排完后整组倾斜一次，再贴到画布上，超出裁掉。
# 单台 angle 保持 0。FAN_GROUP_ANGLE 是整组的 CSS 顺时针角度。
FAN_PHONE_W = 0.4
FAN_GROUP_ANGLE = 16.0
# 先把截图高度收到原来的 0.8，再交给主工具机模去画框。
FAN_SHOT_HEIGHT_SCALE = 0.8
FAN_COL_VISIBLE_GAP = 0.01
FAN_ROW_VISIBLE_GAP = 0.005
# 三列的屏幕左上角。外框厚度不在这里估，排的时候读机模几何。
_FAN_COL_X = 0.27
_FAN_COL_Y = (-0.18, 0.06, -0.14)


def _frame_style_for_geometry(frame_style):
    if isinstance(frame_style, str) or frame_style is None:
        sid = None if frame_style in (None, "", AUTO_FRAME_STYLE_ID) else frame_style
        return get_frame_style(sid)
    return frame_style


def fan_layout_metrics(frame_style, canvas_size: tuple[int, int], shot_size: tuple[int, int]):
    """列距、行距的可见缝之外，外扩用主工具机模的 inner_off，不另估厚度。"""
    cw, ch = canvas_size
    shot_w, shot_h = shot_size
    target_w = max(1, int(round(FAN_PHONE_W * cw)))
    target_h = max(1, int(round(target_w * shot_h / shot_w)))
    geom = _phone_frame_geometry(target_w, target_h, _frame_style_for_geometry(frame_style))
    col_gap = FAN_COL_VISIBLE_GAP + 2 * geom.inner_off / cw
    row_gap = FAN_ROW_VISIBLE_GAP + 2 * geom.inner_off / ch
    screen_h = target_h / ch
    step_y = screen_h + row_gap
    columns = (
        (_FAN_COL_X - FAN_PHONE_W - col_gap, (_FAN_COL_Y[0], _FAN_COL_Y[0] + step_y)),
        (_FAN_COL_X, (_FAN_COL_Y[1] - step_y, _FAN_COL_Y[1], _FAN_COL_Y[1] + step_y)),
        (_FAN_COL_X + FAN_PHONE_W + col_gap, (_FAN_COL_Y[2], _FAN_COL_Y[2] + step_y)),
    )
    slots = tuple(
        {"x_frac": x, "y_frac": y, "w_frac": FAN_PHONE_W, "angle": 0.0}
        for x, ys in columns
        for y in ys
    )
    return slots, col_gap, row_gap, screen_h


FAN_SLOTS, FAN_COL_BOX_GAP, FAN_ROW_BOX_GAP, _FAN_SCREEN_H = fan_layout_metrics(
    get_frame_style("white"), _TARGET_WH, (1170, int(round(2532 * FAN_SHOT_HEIGHT_SCALE))),
)
FAN_SLOT_COUNT = len(FAN_SLOTS)


def assign_fan_screenshots(screenshots: list, count: int = FAN_SLOT_COUNT) -> list:
    """凑满固定台数。不够就从头复用，多出来的不贴进这一页。"""
    shots = [shot for shot in screenshots if shot is not None]
    if not shots:
        raise RuntimeError("三列错落需要至少一张截图")
    if len(shots) >= count:
        return list(shots[:count])
    return [shots[i % len(shots)] for i in range(count)]


def shorten_fan_screenshot(shot: Image.Image, scale: float = FAN_SHOT_HEIGHT_SCALE) -> Image.Image:
    """截图先改高度，机模按新的高宽比来画。保留上方，裁掉下方。"""
    im = shot.convert("RGBA")
    width, height = im.size
    new_h = max(1, int(round(height * scale)))
    if new_h >= height:
        return im
    return im.crop((0, 0, width, new_h))


def _resolve_shared_frame(canvas: Image.Image, frame_style):
    """一组手机只用一个机模。自动跟背景时只采样一次，不再每台各挑一款。"""
    if frame_style != AUTO_FRAME_STYLE_ID:
        return frame_style
    cw, ch = canvas.size
    tw, th = max(8, cw // 5), max(8, ch // 5)
    rgb = _sample_frame_surround(canvas, (cw - tw) // 2, (ch - th) // 2, tw, th, 8)
    return get_frame_style(pick_frame_style_id_by_bg(rgb))


def paste_fan(canvas: Image.Image, screenshots: list, frame_style) -> Image.Image:
    """截图改高度、套同一款机模，再在放大的底上直立贴三列，整组倾斜后裁回画布。"""
    frame_style = _resolve_shared_frame(canvas, frame_style)
    shots = [shorten_fan_screenshot(shot) for shot in assign_fan_screenshots(screenshots)]
    slots, _col_gap, _row_gap, _screen_h = fan_layout_metrics(
        frame_style, canvas.size, shots[0].size,
    )
    cw, ch = canvas.size
    pad = int(max(cw, ch) * 0.55)
    sheet = Image.new("RGBA", (cw + pad * 2, ch + pad * 2), (0, 0, 0, 0))
    sw, sh = sheet.size
    for shot, slot in zip(shots, slots):
        placed = {
            "x_frac": (slot["x_frac"] * cw + pad) / sw,
            "y_frac": (slot["y_frac"] * ch + pad) / sh,
            "w_frac": slot["w_frac"] * cw / sw,
            "angle": 0.0,
        }
        sheet, _frame = _composite_app_layer_im(
            sheet, shot, app_box=placed, frame_style=frame_style,
        )
    tilted = sheet.rotate(
        -FAN_GROUP_ANGLE,
        resample=Image.Resampling.BICUBIC,
        expand=False,
        fillcolor=(0, 0, 0, 0),
    )
    cropped = tilted.crop((pad, pad, pad + cw, pad + ch))
    base = canvas.convert("RGBA")
    base.alpha_composite(cropped)
    return base


def phone_frac_for_layout(layout) -> dict[str, float]:
    """机模在 1290×2796 上的归一化框，给设计台示意图用。"""
    x, y, w, h = layout.app_frame(_TARGET_WH, (1170, 2532))
    cw, ch = _TARGET_WH
    return {
        "x": x / cw,
        "y": y / ch,
        "w": w / cw,
        "h": h / ch,
        "angle": float(layout.phone_rotation(0)) if hasattr(layout, "phone_rotation") else 0.0,
    }


def list_selectable_layouts() -> list[dict]:
    """设计台下拉用的布局。去掉要靠上一页接续的延伸布局。"""
    items = []
    for lay in LAYOUTS.values():
        if getattr(lay, "phone_extends_next", False) or getattr(lay, "phone_extends_from_prev", False):
            continue
        items.append({
            "id": lay.id,
            "label": lay.label,
            "phone": phone_frac_for_layout(lay),
        })
    return items


def resolve_layout_and_frame(layout_id: str | None, frame_style_id: str | None):
    """合法时用传入值。未知布局、延伸布局、未知机模：两者一起回到默认。"""
    known_frames = {item["id"] for item in list_frame_styles()}
    raw_layout = (layout_id or "").strip()
    raw_frame = (frame_style_id or "").strip() or AUTO_FRAME_STYLE_ID
    layout = LAYOUTS.get(raw_layout) if raw_layout else get_layout(DEFAULT_LAYOUT_ID)
    bad_layout = bool(raw_layout) and (
        layout is None
        or getattr(layout, "phone_extends_next", False)
        or getattr(layout, "phone_extends_from_prev", False)
    )
    bad_frame = raw_frame not in known_frames
    if bad_layout or bad_frame:
        logger.warning(
            "布局贴图回退到默认布局和自动机模：layout_id=%s frame_style_id=%s",
            raw_layout or layout_id,
            raw_frame,
        )
        return get_layout(DEFAULT_LAYOUT_ID), AUTO_FRAME_STYLE_ID
    return layout, raw_frame


def background_request_size(target: tuple[int, int] = _TARGET_WH) -> tuple[int, int]:
    """把成图画布按比例缩进 1K 竖图档，长边不超过 1024×1536。"""
    tw, th = target
    bw, bh = _ONE_K_PORTRAIT
    scale = min(bw / tw, bh / th)
    return max(1, round(tw * scale)), max(1, round(th * scale))


def render_layout_page(
    *,
    bg_prompt: str,
    screenshot: Image.Image | None,
    reference_image: Image.Image,
    slogan: str = "",
    title_style_source: str = "library",
    title_style: str | None = None,
    title_mode: str = "separate",
    title_x: int = 0,
    title_y: int = 0,
    title_placements: list | None = None,
    title_lines: list | None = None,
    model_image: Image.Image | None = None,
    model_gender: str = "female",
    model_images: list | None = None,
    model_genders: list[str] | None = None,
    model_theme: str = "",
    layout_id: str = "",
    frame_style_id: str = "auto",
    decorate_mode: str = "edit",
    decor_theme: str = "",
    page_prompt: str = "",
    decor_prompt: str = "",
    fan: bool = False,
    screenshots: list | None = None,
) -> dict:
    """跑布局贴图的四步，返回最终图、装饰提示词和标题结果。

    未传 model_images、model_genders、title_placements 时，仍按单张模特和
    title_x、title_y 的一处标题处理。title_failures 是没贴上的标题序号，从 1 计。
    """
    if fan:
        if not assign_fan_screenshots(screenshots or []):
            raise RuntimeError("三列错落需要至少一张截图")
    elif screenshot is None:
        raise RuntimeError("布局贴图需要截图")

    text = (slogan or "").strip()
    background_prompt = f"{(bg_prompt or '').strip()}\n\n{_BG_CONSTRAINT}"
    # 没传多处标题时，仍按原来的单点贴一处，缩放为 1。
    # title_lines 的每一条自带文案和位置；空文案的条不生成。
    lines = None
    if title_lines is not None:
        _slotted, lines = page_config.resolve_title_slots({"titles": title_lines})
        text = "\n".join(item["text"].strip() for item in lines if item["text"].strip())
        placements = lines
    elif title_placements is None:
        placements = [{"x": title_x, "y": title_y, "scale": 1}]
    else:
        placements = page_config.resolve_placements({"title_placements": title_placements})
    model_list, gender_list = _layout_models(
        model_image, model_gender, model_images, model_genders,
    )
    # 空文案、空摆放，或标题画进装饰里时，不另生成艺术字。
    # 空数组表示这一页单独合成、不贴标题，和没写文案一样跳过。
    if title_mode == "ai_integrated":
        title_status = TITLE_INTEGRATED if text else TITLE_SKIPPED_EMPTY
        generate_titles = False
    elif not text or not placements:
        title_status = TITLE_SKIPPED_EMPTY
        generate_titles = False
    else:
        title_status = TITLE_SKIPPED_FAILED
        generate_titles = True

    def _background() -> Image.Image:
        prompt = background_prompt
        size = background_request_size()
        try:
            with mark_image_gen("背景", size):
                data = generate_image_with_fallback(
                    prompt, size, ref_images=None, prefer="openai",
                )[0]
        except AIClientError as exc:
            raise RuntimeError(str(exc)) from exc
        image = Image.open(io.BytesIO(data)).convert("RGBA")
        if image.size != _TARGET_WH:
            image = image.resize(_TARGET_WH, Image.Resampling.LANCZOS)
        return image

    def _one_title(placement: dict) -> Image.Image | None:
        size = page_config.placement_size(placement["scale"])
        line = placement.get("text") if lines is not None else text
        line = str(line or "").strip()
        # 仿参考图时继续把参考图交给出标题，尺寸按这一处的缩放。
        if title_style_source == "ai_mimic_reference":
            return generator.generate_title_image(
                line, reference_image=reference_image, out_size=size,
            )
        return generator.generate_title_image(line, style_id=title_style, out_size=size)

    def _titles() -> list[Image.Image | None]:
        # 同一线程按处顺序生成，和背景并行，避免完成顺序打乱序号。
        images: list[Image.Image | None] = []
        for placement in placements:
            if lines is not None and not str(placement.get("text") or "").strip():
                images.append(None)
                continue
            images.append(_one_title(placement))
        return images

    with ThreadPoolExecutor(max_workers=2) as pool:
        bg_future = submit_keeping_page(pool, _background)
        title_future = submit_keeping_page(pool, _titles) if generate_titles else None
        title_images = title_future.result() if title_future is not None else []
        background = bg_future.result()

    pasted_titles: list[tuple[Image.Image, dict]] = []
    title_failures: list[int] = []
    if generate_titles:
        for index, (placement, title_image) in enumerate(
            zip(placements, title_images), start=1,
        ):
            if lines is not None and not str(placement.get("text") or "").strip():
                continue
            if title_image is None:
                title_failures.append(index)
            else:
                pasted_titles.append((title_image, placement))
        if pasted_titles:
            title_status = TITLE_PASTED

    if fan:
        frame_style = (
            (frame_style_id or "").strip() or AUTO_FRAME_STYLE_ID
        )
        known_frames = {item["id"] for item in list_frame_styles()}
        if frame_style not in known_frames:
            frame_style = AUTO_FRAME_STYLE_ID
        if frame_style != AUTO_FRAME_STYLE_ID:
            frame_style = get_frame_style(frame_style)
        canvas = paste_fan(background, screenshots or [], frame_style)
    else:
        layout, frame_style_id_resolved = resolve_layout_and_frame(layout_id, frame_style_id)
        # 合成函数只认 FrameStyle、None，或字符串 "auto"（按背景挑框）。其它样式 id 要先变成对象。
        frame_style = (
            frame_style_id_resolved
            if frame_style_id_resolved == AUTO_FRAME_STYLE_ID
            else get_frame_style(frame_style_id_resolved)
        )
        canvas, _frame = _composite_app_layer_im(
            background, screenshot, layout=layout, frame_style=frame_style,
        )
    # 中间图在装饰前贴上成功的标题。装饰参考图仍用没贴标题的画布。
    intermediate = _paste_titles(canvas, pasted_titles)

    overlay = decorate_mode == "overlay"
    effective_page_prompt = (decor_prompt if overlay and decor_prompt else page_prompt)
    prompt = _decorate_prompt(
        has_model=len(model_list) == 1,
        model_gender=gender_list[0] if len(model_list) == 1 else model_gender,
        model_theme=model_theme,
        decor_theme=decor_theme,
        overlay=overlay,
        page_prompt=effective_page_prompt,
        title_mode=title_mode,
        slogan=text,
        model_genders=gender_list if len(model_list) >= 2 else None,
    )
    refs = [canvas, reference_image, *model_list]
    from core.model_redraw import generate_image_redrawing_model

    try:
        with mark_image_gen("绿幕" if overlay else "装饰", _TARGET_WH):
            data = generate_image_redrawing_model(
                prompt, _TARGET_WH, refs, prefer="openai",
            )
    except AIClientError as exc:
        raise RuntimeError(str(exc)) from exc
    generated = Image.open(io.BytesIO(data)).convert("RGBA")
    greenscreen_raw = None
    greenscreen_keyed = None
    if decorate_mode == "overlay":
        from core.image_utils import _remove_solid_background
        greenscreen_raw = generated.copy()
        layer = _remove_solid_background(generated)
        greenscreen_keyed = layer.copy()
        image = canvas.convert("RGBA").copy()
        if layer.size != image.size:
            layer = layer.resize(image.size, Image.Resampling.LANCZOS)
        image.alpha_composite(layer)
    else:
        if generated.size != _TARGET_WH:
            generated = generated.resize(_TARGET_WH, Image.Resampling.LANCZOS)
        image = generated
    image = _paste_titles(image, pasted_titles)
    return {
        "image": image,
        "intermediate": intermediate,
        "greenscreen_raw": greenscreen_raw,
        "greenscreen_keyed": greenscreen_keyed,
        "prompt": prompt,
        "sent_prompts": [
            {"title": "第 1 次 · 纯背景", "text": background_prompt},
            {
                "title": "第 2 次 · 绿幕" if overlay else "第 2 次 · 装饰",
                "text": prompt,
            },
        ],
        "title_status": title_status,
        "title_failures": title_failures,
    }


def _layout_models(
    model_image: Image.Image | None,
    model_gender: str,
    model_images: list | None,
    model_genders: list[str] | None,
) -> tuple[list, list[str]]:
    """未传新名单时沿用单张模特。新名单按传入顺序，性别缺了就补 female。"""
    if model_images is None:
        if model_image is None:
            return [], []
        return [model_image], [model_gender]
    images = list(model_images)
    if model_genders is None:
        return images, [model_gender] * len(images)
    genders: list[str] = []
    for index in range(len(images)):
        raw = model_genders[index] if index < len(model_genders) else "female"
        genders.append(raw if raw in ("female", "male") else "female")
    return images, genders


def _paste_titles(base: Image.Image, titles: list[tuple[Image.Image, dict]]) -> Image.Image:
    """按坐标把成功的标题贴上去。一处都没有时原样返回，不复制画布。"""
    image = base
    for title_image, placement in titles:
        image = generator.compose_final(
            image, title_image, int(placement["x"]), int(placement["y"]),
        )
    return image


def _decorate_prompt(
    *,
    has_model: bool,
    model_gender: str,
    model_theme: str,
    decor_theme: str,
    overlay: bool,
    page_prompt: str,
    title_mode: str = "separate",
    slogan: str = "",
    model_genders: list[str] | None = None,
) -> str:
    noun, possessive, other = generator._outer_model_words(model_gender)
    theme = (decor_theme or model_theme or "").strip() or "this app"
    outfit = (model_theme or "").strip() or "a brand-safe casual lifestyle look that fits this app"
    if overlay:
        lines = [
            "Create a decoration layer for an App Store screenshot (1290×2796).",
            "HARD CONSTRAINT: do not draw a phone, smartphone, device frame, bezel, notch, "
            "status bar, screen, or app UI. Image 1 already contains the device; copy none of it.",
            "Image 1 is the page so far. Use it to see where the device sits and which areas are open.",
            "Image 2 is only a layout reference for where decorations sit and how dense they are. "
            "Do not copy its objects, props, icons, motifs, or phone.",
            "The output background must be a flat pure green (RGB 0,255,0), "
            "with no gradient, texture, or scenery.",
            "Do not draw any shadow, drop shadow, cast shadow, glow, or soft fringe. "
            "Decorations and title must be flat and fully opaque, with hard edges, so no dark pixels sit on the green.",
            f"Every decoration and other graphic element must come only from this product theme: {theme}.",
            "Do not invent objects that are not in that theme, and do not take any object from image 2.",
            "Place decorations and the person where this page's layout puts them, including over the device. "
            "Do not draw the background or the phone from that layout. "
            "Do not limit them to small stickers or to a ring around the device. "
            "Keep green visible around each element. Do not use green inside the elements. "
            "Keep every added element fully inside the canvas, with green around it. "
            "Do not let an element touch or cross the left, right, top, or bottom edge.",
        ]
        if title_mode == "ai_integrated" and slogan:
            lines.append(
                "Draw this title on the green layer, in the title area described by the page layout. "
                f"Use this exact wording and no other text:\n{slogan}"
            )
        else:
            lines.append("Do not draw any text or title.")
    else:
        lines = [
            "You are editing image 1 into the final App Store screenshot (1290×2796).",
            "Image 1 already has the correct background and the device frame filled with the real app screenshot.",
            "Keep image 1's background: same colors, gradient, and texture. "
            "Do not replace it with image 2's background or scenery.",
            "Image 2 is only a layout reference for where decorations sit and how dense they are. "
            "Do not copy its objects, props, icons, motifs, phone, or app UI.",
            f"Every decoration and other graphic element must come only from this product theme: {theme}.",
            "Do not invent objects that are not in that theme, and do not take any object from image 2.",
            "Add them where this page's layout describes.",
        ]
        if title_mode == "ai_integrated" and slogan:
            lines.append(
                "Draw this title into the image, in the title area described by the page layout. "
                f"Use this exact wording and no other text:\n{slogan}"
            )
        else:
            lines.append("Do not add any text or title.")
        lines.append(
            "Do not redraw the app UI inside the device. The screen content in image 1 is already correct."
        )
    if model_genders is not None and len(model_genders) >= 2:
        # 两名及以上从 Image 3 起写明每一张的性别，只替换 Image 2 里已有的主要人物。
        face_bits = []
        for index, gender in enumerate(model_genders):
            face_noun, _possessive, _other = generator._outer_model_words(gender)
            face_bits.append(f"Image {index + 3} is the {face_noun}'s face.")
        clothing = (
            (
                f"Change only the clothes of those main people to: {outfit}. "
                f"{generator.SMALL_IMAGE_OUTFIT_EXCLUSION}"
            )
            if overlay
            else (
                f"Restyle only those main people's outfit, props and activity to: {outfit}. "
                f"{generator.SMALL_IMAGE_OUTFIT_EXCLUSION}"
            )
        )
        lines.append(
            " ".join(face_bits)
            + " Match each face to a main person of the same gender already in Image 2, in image order. "
            "Do not add people who are not already in Image 2. "
            "Do not paste these faces into small portraits, circular headshots, thumbnails, or photo cards. "
            "If one gender has more face images than main people of that gender, do not use the extra images. "
            "If one gender has more main people than faces of the same gender, "
            "the extra main people keep the look from Image 2. "
            + clothing
        )
    elif has_model and overlay:
        lines.append(
            f"Image 3 is the {noun}'s face for the page's main person only. "
            f"Use this {noun} only in the way this page's layout describes. "
            "Follow that layout for which side, how large, how cropped, and whether the person covers the device. "
            "A half-body crop stays half-body. Do not extend the person into a full-body figure or a wider scene. "
            "Do not default to a corner, and do not turn the person into a card unless the layout asks for a card. "
            f"Keep {possessive} face on the main person. "
            f"Change only the clothes on the main person's body to: {outfit}. "
            f"{generator.SMALL_IMAGE_OUTFIT_EXCLUSION} "
            "The page layout's crop and height override this outfit. Do not lengthen the person "
            "to show trousers below the hips, a long coat, or shoes. If the outfit mentions footwear "
            "or a full-length garment, show only the part that fits inside the stated crop. "
            "The cutout is the person. Do not add a room, wardrobe, closet, furniture, or any scenery around the person. "
            "If that outfit sentence mentions a place or furniture, ignore that part. "
            f"Do not copy a {other}. Do not draw an extra phone with this person."
        )
    elif has_model:
        lines.append(
            f"Image 3 is the {noun}'s face for the page's main person only. "
            f"Use this {noun} only in the way this page's layout describes. "
            "Follow that layout for placement. Covering the device screen is allowed when the layout does that. "
            "Do not default to a corner, and do not turn the person into a card unless the layout asks for a card. "
            f"Keep {possessive} face on the main person. "
            f"Restyle only the main person's outfit, props and activity to: {outfit}. "
            f"{generator.SMALL_IMAGE_OUTFIT_EXCLUSION} "
            f"Do not copy a {other}."
        )
    else:
        lines.append("Do not add a person. If a reference contains a person, ignore that person.")
    layout_note = (page_prompt or "").strip() or "(no extra page layout)"
    if overlay:
        lines.append(
            "This page's layout is only for decorations and the person. "
            "Ignore any background, gradient, scenery, phone, device frame, screen, or app UI in it. "
            "The rules above already set those: the background is pure green, and image 1 already has the phone.\n"
            + layout_note
        )
    else:
        lines.append("This page's layout:\n" + layout_note)
    if overlay:
        lines.append(
            "HARD CONSTRAINT, this overrides the page layout and both images: "
            "do not draw a phone, smartphone, device frame, bezel, notch, status bar, screen, or app UI. "
            "Do not draw any shadow, drop shadow, or glow."
        )
        if title_mode == "ai_integrated" and slogan:
            lines.append(
                "The title wording above is allowed. Everything else except the added elements and that title "
                "is pure green RGB 0,255,0."
            )
        else:
            lines.append("Do not draw any text. Everything except the added elements is pure green RGB 0,255,0.")
    else:
        lines.append("Output a portrait image at roughly 1:2.17 aspect ratio (like 1290×2796).")
    if model_genders:
        rule_genders = [item if item in ("female", "male") else "female" for item in model_genders]
    elif has_model:
        rule_genders = [model_gender if model_gender in ("female", "male") else "female"]
    else:
        rule_genders = []
    lines.append(generator.person_system_rules(rule_genders))
    lines.append(generator.IMAGE_CLOSING_RULES)
    return "\n".join(lines)
