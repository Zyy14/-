import os
import tempfile
from collections import deque
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import config

PERSON_MODE_REPLACE = "replace"
PERSON_MODE_OVERLAY = "overlay"


def _screenshot_has_ui_person(shot_path: str | None) -> bool:
    """启发式判断 A 面截图内是否含明显真人/模特大图。"""
    if not shot_path or not Path(shot_path).exists():
        return False
    try:
        with Image.open(shot_path) as im:
            im = im.convert("RGB")
        w, h = im.size
        if w < 1 or h < 1:
            return False
        px = im.resize((120, max(1, int(h * 0.92 * 120 / w))))
        rw, rh = px.size
        skin = total = 0
        y0 = int(rh * 0.08)
        for y in range(y0, rh):
            for x in range(rw):
                r, g, b = px.getpixel((x, y))
                if (
                    r > 95 and g > 40 and b > 20
                    and max(r, g, b) - min(r, g, b) > 15
                    and abs(r - g) > 15
                    and r > b
                    and r > g * 0.85
                ):
                    skin += 1
                total += 1
        return (skin / max(total, 1)) >= config.UI_PERSON_SKIN_THRESHOLD
    except OSError:
        return False


def _estimate_ui_person_ratio(shot_path: str | None) -> float:
    """估算截图里人物可见占比。"""
    if not shot_path or not Path(shot_path).exists():
        return 0.0
    try:
        with Image.open(shot_path) as im:
            im = im.convert("RGB")
        w, h = im.size
        if w < 1 or h < 1:
            return 0.0
        px = im.resize((120, max(1, int(h * 0.92 * 120 / w))))
        rw, rh = px.size
        skin = total = 0
        y0 = int(rh * 0.08)
        for y in range(y0, rh):
            for x in range(rw):
                r, g, b = px.getpixel((x, y))
                if (
                    r > 95 and g > 40 and b > 20
                    and max(r, g, b) - min(r, g, b) > 15
                    and abs(r - g) > 15
                    and r > b
                    and r > g * 0.85
                ):
                    skin += 1
                total += 1
        return skin / max(total, 1)
    except OSError:
        return 0.0


def _largest_embedded_photo_ratio(shot_path: str | None) -> float:
    """估算截图里「最大一张内嵌实景照」占整屏的面积比（0~1）。

    判据：把图缩到约 120px 宽的网格，逐格算「照片感」——真实照片局部色彩方差大、
    色相丰富；而 App 的纯色卡片、文字、图标、图表局部都很平。把照片感达标的格子做
    四连通聚类，取最大连通块的面积 / 总面积。用于决定是否进屏内换图（REPLACE）。

    返回最大照片块面积比；无图 / 读不出 → 0.0。
    """
    if not shot_path or not Path(shot_path).exists():
        return 0.0
    try:
        with Image.open(shot_path) as im:
            rgb = im.convert("RGB")
    except OSError:
        return 0.0

    w, h = rgb.size
    if w < 8 or h < 8:
        return 0.0

    # 缩到约 120px 宽，降采样控成本；保持纵横比。
    tw = 120
    th = max(8, int(h * tw / w))
    small = rgb.resize((tw, th), Image.Resampling.BILINEAR)
    px = small.load()

    # 网格单元约 4px；逐格判断是否「照片感」。
    cell = 4
    cols = tw // cell
    rows = th // cell
    photo = [[False] * cols for _ in range(rows)]

    for r in range(rows):
        for c in range(cols):
            x0, y0 = c * cell, r * cell
            rs = gs = bs = 0
            rss = gss = bss = 0
            sat = 0
            n = 0
            for y in range(y0, y0 + cell):
                for x in range(x0, x0 + cell):
                    pr, pg, pb = px[x, y]
                    rs += pr; gs += pg; bs += pb
                    rss += pr * pr; gss += pg * pg; bss += pb * pb
                    sat += max(pr, pg, pb) - min(pr, pg, pb)
                    n += 1
            if n == 0:
                continue
            # 每通道方差之和：平面 UI / 纯色卡片接近 0，照片纹理显著偏高。
            var = (
                (rss - rs * rs / n)
                + (gss - gs * gs / n)
                + (bss - bs * bs / n)
            ) / n
            # 照片感 = 局部纹理够强（方差高）且有彩度（平均饱和度高，排除灰底黑字文本）。
            if var >= 300 and (sat / n) >= 20:
                photo[r][c] = True

    # 四连通聚类，取最大块面积比。
    seen = [[False] * cols for _ in range(rows)]
    best = 0
    for sr in range(rows):
        for sc in range(cols):
            if not photo[sr][sc] or seen[sr][sc]:
                continue
            stack = [(sr, sc)]
            seen[sr][sc] = True
            size = 0
            while stack:
                cr, cc = stack.pop()
                size += 1
                for dr, dc in ((1, 0), (-1, 0), (0, 1), (0, -1)):
                    nr, nc = cr + dr, cc + dc
                    if (
                        0 <= nr < rows and 0 <= nc < cols
                        and photo[nr][nc] and not seen[nr][nc]
                    ):
                        seen[nr][nc] = True
                        stack.append((nr, nc))
            best = max(best, size)

    total = rows * cols
    return best / total if total else 0.0


def _resolve_has_ui_person(page: dict, shot: str | None) -> bool:
    """是否进屏内换图（REPLACE）：page 显式标记优先，否则看「最大内嵌照占比」。"""
    if "has_ui_person" in page and page["has_ui_person"] is not None:
        return bool(page["has_ui_person"])
    return _largest_embedded_photo_ratio(shot) >= config.UI_PHOTO_AREA_THRESHOLD


def resolve_person_mode(page: dict, shot: str | None) -> str:
    return PERSON_MODE_REPLACE if _resolve_has_ui_person(page, shot) else PERSON_MODE_OVERLAY


def should_force_corner_model(page: dict, shot: str | None, person_mode: str) -> bool:
    import logging
    logger = logging.getLogger(__name__)
    logger.info("用户要求所有图片强制在右下角悬浮显示模特，跳过已有大人物检测。")
    return True


def _normalize_canvas(image_path: str) -> None:
    """把背景图归一化到标准画布尺寸（CANVAS_WIDTH × CANVAS_HEIGHT）。

    采用「cover」策略：保持原图宽高比等比缩放到刚好盖满画布，再居中裁切掉
    溢出的部分，绝不拉伸变形。当原图比例与画布不一致时，只损失边缘内容。
    """
    cw, ch = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
    with Image.open(image_path) as im:
        src = im.convert("RGB")
        sw, sh = src.size
        # 选放大倍率：取较大者保证两个方向都盖满画布（cover）。
        scale = max(cw / sw, ch / sh)
        new_w, new_h = max(cw, round(sw * scale)), max(ch, round(sh * scale))
        resized = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
        # 居中裁切到精确画布尺寸。
        left = (new_w - cw) // 2
        top = (new_h - ch) // 2
        resized.crop((left, top, left + cw, top + ch)).save(image_path)


def _rounded_rgba(im: Image.Image, radius: int) -> Image.Image:
    im = im.convert("RGBA")
    mask = Image.new("L", im.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle(
        (0, 0, im.width - 1, im.height - 1), radius=radius, fill=255,
    )
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    out.paste(im, mask=mask)
    return out


def _frame_offset_for_width(target_w: int) -> int:
    """外框相对截图的单侧 inset（黑边 + 金属边），与 _composite_app_layer 一致。

    真源在 core.layouts.base.frame_offset_for_width，这里转发以兼容历史调用点。
    """
    from .layouts import frame_offset_for_width
    return frame_offset_for_width(target_w)


def _calc_app_frame(
    canvas_size: tuple[int, int],
    app_size: tuple[int, int],
    layout=None,
) -> tuple[int, int, int, int]:
    """按布局计算截图内屏区 (x, y, target_w, target_h)。

    layout 为 None 时回退默认布局（与历史 centered_top 像素一致）。
    """
    from .layouts import get_layout
    if layout is None:
        layout = get_layout(None)
    return layout.app_frame(canvas_size, app_size)


def _glow_color_for_palette(pi: int) -> tuple[int, int, int]:
    glow_colors = [
        (255, 30, 80),     # 1 红色系
        (255, 110, 0),     # 2 橙色系
        (255, 0, 180),     # 3 粉色系
        (180, 0, 255),     # 4 紫色系
        (0, 130, 255),     # 5 蓝紫色系
        (255, 120, 190),   # 6 粉黄色系
        (255, 60, 180),    # 7 黑色系
    ]
    return glow_colors[pi % len(glow_colors)]


def _has_native_dynamic_island(img: Image.Image, file_path: str = "") -> bool:
    """Check if the original screenshot already contains a native Simulator-drawn Dynamic Island capsule."""
    if file_path:
        path_lower = str(file_path).lower()
        if "simulator" in path_lower or "screenshot" in path_lower:
            return True

    w, h = img.size
    if (w == 1290 and h == 2796) or (w == 1179 and h == 2556):
        return True

    cx = w // 2
    cy_start = int(h * 0.022)
    cy_end = int(h * 0.048)
    
    black_count = 0
    test_width = int(w * 0.20)
    test_y = (cy_start + cy_end) // 2
    
    for dx in range(-test_width // 2, test_width // 2, 5):
        tx = cx + dx
        if 0 <= tx < w:
            pixel = img.getpixel((tx, test_y))
            r, g, b = pixel[:3]
            if r < 15 and g < 15 and b < 15:
                black_count += 1
                
    total_samples = test_width // 5
    if total_samples > 0 and (black_count / total_samples) > 0.8:
        return True
        
    return False



def _composite_app_layer(canvas_path: str, app_shot_path: str, pi: int = 0, layout=None) -> tuple[int, int, int, int] | None:
    with Image.open(canvas_path) as cim:
        canvas = cim.convert("RGBA")
    with Image.open(app_shot_path) as sim:
        app = sim.convert("RGBA")

    x, y, target_w, target_h = _calc_app_frame(canvas.size, app.size, layout=layout)
    app = app.resize((target_w, target_h), Image.Resampling.LANCZOS)
    
    # 动态采样截图左上角的背景色以决定状态栏底色
    sample_pixel = app.getpixel((max(0, min(10, target_w - 1)), max(0, min(10, target_h - 1))))
    r, g, b = sample_pixel[:3]
    bg_color = (r, g, b, 255)
    
    # 根据背景亮度动态决定状态栏文字和图标颜色（浅色背景用深色字，深色背景用浅色字）
    brightness = 0.299 * r + 0.587 * g + 0.114 * b
    is_light_bg = brightness > 150
    sb_text_color = (0, 0, 0, 220) if is_light_bg else (255, 255, 255, 220)
    sb_dim_color = (0, 0, 0, 80) if is_light_bg else (255, 255, 255, 80)
    
    has_di = _has_native_dynamic_island(app, app_shot_path)
    
    if not has_di:
        app_draw = ImageDraw.Draw(app)
        # 将遮罩高度提升至 5.5% 以完整覆盖原生灵动岛（原生灵动岛高度约为 5.1%），并采用纯色完全遮罩以消除渐变带来的边缘残留线
        status_bar_h = int(target_h * 0.055)
        app_draw.rectangle([(0, 0), (target_w, status_bar_h)], fill=bg_color)

    radius = max(24, int(target_w * 0.085))
    app = _rounded_rgba(app, radius)

    bezel_w = max(4, int(target_w * config.BEZEL_WIDTH_FRAC))
    metal_w = max(4, int(target_w * config.METAL_WIDTH_FRAC))
    
    frame_offset = bezel_w + metal_w
    phone_w = target_w + frame_offset * 2
    phone_h = target_h + frame_offset * 2
    px = x - frame_offset
    py = y - frame_offset

    g_col = _glow_color_for_palette(pi)
    glow = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    gd = ImageDraw.Draw(glow, "RGBA")
    glow_box = (
        x - int(target_w * 0.04),
        y - int(target_h * 0.02),
        x + target_w + int(target_w * 0.04),
        y + target_h + int(target_h * 0.03),
    )
    gd.rounded_rectangle(glow_box, radius=radius + 30, fill=g_col + (100,))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=25))
    
    gd_clear = ImageDraw.Draw(glow)
    gd_clear.rounded_rectangle(
        (px + 2, py + 2, px + phone_w - 2, py + phone_h - 2),
        radius=radius + frame_offset - 2,
        fill=(0, 0, 0, 0)
    )
    canvas.alpha_composite(glow)

    phone_body = Image.new("RGBA", (phone_w, phone_h), (0, 0, 0, 0))
    p_draw = ImageDraw.Draw(phone_body, "RGBA")
    outer_radius = radius + frame_offset

    # 绘制纯粹简约的黑色手机边框本体（完美契合素材产物参考里的极简纯黑机身样式）
    p_draw.rounded_rectangle(
        (0, 0, phone_w, phone_h),
        radius=outer_radius,
        fill=(8, 8, 10, 255)
    )

    phone_body.paste(app, (frame_offset, frame_offset), app)

    if not has_di:
        di_w = int(target_w * 0.28)
        di_h = max(24, int(target_h * 0.023))
        di_x = (phone_w - di_w) // 2
        di_y = frame_offset + int(target_h * 0.011)

        p_draw.rounded_rectangle(
            (di_x, di_y, di_x + di_w, di_y + di_h),
            radius=di_h // 2,
            fill=(10, 10, 10, 255)
        )

        sb_font_size = max(10, int(target_h * 0.011))
        sb_icon_h = max(8, int(target_h * 0.010))
        sb_baseline_y = di_y + di_h // 2
        
        time_str = "9:41"
        try:
            from text_overlay import _load_font
            time_font = _load_font(sb_font_size)
        except Exception:
            time_font = ImageFont.load_default()
            
        time_x = frame_offset + int(target_w * 0.06)
        time_y_pos = sb_baseline_y - sb_font_size // 2 - 1
        p_draw.text((time_x, time_y_pos), time_str, fill=sb_text_color, font=time_font)

        icon_group_r = phone_w - frame_offset - int(target_w * 0.06)
        
        bat_w = 20
        bat_h = 10
        bat_x = icon_group_r - bat_w
        bat_y = sb_baseline_y - bat_h // 2
        p_draw.rounded_rectangle(
            (bat_x, bat_y, bat_x + bat_w, bat_y + bat_h),
            radius=3,
            outline=sb_text_color,
            width=1
        )
        p_draw.rounded_rectangle(
            (bat_x + bat_w, bat_y + 3, bat_x + bat_w + 1, bat_y + bat_h - 3),
            radius=1,
            fill=sb_text_color
        )
        p_draw.rounded_rectangle(
            (bat_x + 2, bat_y + 2, bat_x + 2 + int((bat_w - 4) * 0.78), bat_y + bat_h - 2),
            radius=1,
            fill=sb_text_color
        )

        wifi_x = bat_x - 18
        wifi_y = sb_baseline_y
        p_draw.ellipse((wifi_x - 1, wifi_y + 3, wifi_x + 1, wifi_y + 5), fill=sb_text_color)
        p_draw.arc((wifi_x - 3, wifi_y - 1, wifi_x + 3, wifi_y + 5), start=210, end=330, fill=sb_text_color, width=1)
        p_draw.arc((wifi_x - 6, wifi_y - 4, wifi_x + 6, wifi_y + 5), start=210, end=330, fill=sb_text_color, width=1)

        sig_x = wifi_x - 18
        sig_y = sb_baseline_y - sb_icon_h // 2
        for bar_i in range(4):
            h = int(sb_icon_h * (bar_i + 1) / 4)
            bx = sig_x + bar_i * 3
            by = sig_y + sb_icon_h - h
            p_draw.rectangle(
                (bx, by, bx + 1.5, sig_y + sb_icon_h),
                fill=sb_text_color if bar_i < 3 else sb_dim_color
            )

    # 手机倾斜（设计 §7.1 / A 方案）：仅旋转 phone_body，按原中心点居中贴回。
    # 角度来自布局 phone_rotation(pi)；默认 0.0 时不进入分支，产物像素级不变。
    angle = 0.0
    if layout is not None and hasattr(layout, "phone_rotation"):
        try:
            angle = float(layout.phone_rotation(pi))
        except Exception:  # noqa: BLE001
            angle = 0.0

    if abs(angle) < 1e-6:
        canvas.paste(phone_body, (px, py), phone_body)
    else:
        # 原中心点：未旋转时 phone_body 左上角在 (px, py)，中心在 (px+phone_w/2, py+phone_h/2)。
        cx = px + phone_w / 2
        cy = py + phone_h / 2
        rotated = phone_body.rotate(
            angle, expand=True, resample=Image.Resampling.BICUBIC,
        )
        rx = int(round(cx - rotated.width / 2))
        ry = int(round(cy - rotated.height / 2))
        canvas.alpha_composite(rotated, (rx, ry))

    canvas.convert("RGB").save(canvas_path)
    return (x, y, target_w, target_h)


def _model_target_size(canvas_h: int, model_w: int, model_h: int, scale: float) -> tuple[int, int]:
    """模特目标尺寸。scale=1.0 复刻历史（int(base_h*1.30)）。"""
    base_h = canvas_h * config.MODEL_OVERLAY_HEIGHT_FRAC * config.MODEL_OVERLAY_SCALE
    # 历史基准高（含 0.65 画布封顶）；scale 是相对该基准的倍率，故在封顶之后乘。
    # 注意：本仓库 base_h*1.30 恒超过封顶，scale 若放进 min() 内会被封顶吃掉而失效。
    hist_h = min(int(base_h * 1.30), int(canvas_h * 0.65))
    target_h = max(1, int(hist_h * scale))
    target_w = max(1, int(model_w * target_h / model_h))
    return target_w, target_h


def _model_anchor_xy(canvas_size: tuple[int, int], target_size: tuple[int, int], model_spec) -> tuple[int, int]:
    """按 side/overflow 算模特左上角。right+overflow0.35 复刻历史右下角。

    自由定位（model_spec.is_free）时直接用 x_frac/y_frac 乘画布尺寸，
    凌驾 side/overflow（前端拖拽给出的左上角）。
    """
    bw, bh = canvas_size
    target_w, target_h = target_size
    if getattr(model_spec, "is_free", False):
        return int(model_spec.x_frac * bw), int(model_spec.y_frac * bh)
    y = bh - target_h
    of = int(target_w * model_spec.overflow_frac)
    if model_spec.side == "left":
        x = -of
    elif model_spec.side == "center":
        x = (bw - target_w) // 2
    else:  # right（默认）
        x = bw - target_w + of
    return x, y


def _has_meaningful_alpha(img: Image.Image, min_transparent_frac: float = 0.02) -> bool:
    """判断图像是否自带「有意义的」透明通道（已抠像的透明 PNG）。

    用途：区分 gpt-image 透明背景产出（真 alpha，应 preserve 直贴）与 Gemini 白底
    产出（alpha 全 255，应走 BFS 去白底）。也兜住上游不支持透明而返回白底的情况。

    判据：存在 alpha 通道，且透明像素（alpha 低于阈值）占比 >= min_transparent_frac。
    采样降到约 200px 宽以控成本。纯白底图 alpha 全 255 → 透明占比 0 → False。
    """
    if img.mode not in ("RGBA", "LA") and "A" not in img.getbands():
        return False
    alpha = img.convert("RGBA").split()[3]
    w, h = alpha.size
    if w < 1 or h < 1:
        return False
    if w > 200:
        scale = 200 / w
        alpha = alpha.resize((200, max(1, int(h * scale))), Image.Resampling.NEAREST)
    px = alpha.load()
    aw, ah = alpha.size
    transparent = 0
    total = aw * ah
    for y in range(ah):
        for x in range(aw):
            if px[x, y] < 16:
                transparent += 1
    return (transparent / max(total, 1)) >= min_transparent_frac


def _matte_to_transparent(img: Image.Image) -> Image.Image:
    """白底/不透明模特图 → 透明背景 RGBA。抠图主线与模特工坊共用的单一真相源。

    - 已带有意义 alpha（gpt-image 透明产出）：直接 preserve，不重复抠图。
    - 白底：按 config.MATTING_BACKEND 决策——
        "rembg" = BiRefNet 真抠图（软发丝边），未装 / 下载失败 / 推理异常时回退 BFS；
        其他（默认 "bfs"）= 纯 PIL 洪水填充去白底，零依赖、确定性。

    契约：进出都是 PIL.Image，输出 RGBA。任何 rembg 异常都被吞掉回退 BFS，绝不让
    抠图失败中断出图。core.model_gen._flatten_to_transparent 与 _prepare_corner_model
    都委托到这里，保证主线与模特工坊的去背景行为完全一致。
    """
    import logging

    logger = logging.getLogger(__name__)

    img = img.convert("RGBA")
    if _has_meaningful_alpha(img):
        return img
    if config.MATTING_BACKEND == "rembg":
        try:
            from core.matting import cutout
            return cutout(img)
        except Exception as e:  # noqa: BLE001 — rembg 未装 / 下载失败 / 推理异常都回退
            logger.warning(f"rembg 抠图失败，回退 BFS 去白底：{type(e).__name__}: {e}")
    return _remove_white_background(img)


def _prepare_corner_model(
    model_path: str,
    use_white_removal: bool = True,
    preserve_alpha: bool = False,
) -> Image.Image:
    """把模特图载入并按贴图前的处理（抠图/去白底）+ getbbox 裁掉留白，返回裁剪后 RGBA。

    这是「最终会贴上画布的人物本体」。编辑器预览与 compute_model_box_frac 都复用本函数，
    保证所见即所得——前端框住/显示的就是后端实际缩放贴入的同一裁剪结果。
    """
    with Image.open(model_path) as model_im:
        raw = model_im.convert("RGBA")
    if preserve_alpha:
        model = raw
    elif use_white_removal:
        # 复用模特工坊同一套去背景逻辑（按 MATTING_BACKEND 走 rembg 软发丝边→BFS 回退）。
        model = _matte_to_transparent(raw)
    else:
        model = _extract_model_subject(raw)
    bbox = model.getbbox()
    if bbox:
        model = model.crop(bbox)
    return model


def _paste_corner_model(
    image_path: str,
    model_path: str,
    pi: int = 0,
    use_white_removal: bool = True,
    layout=None,
    preserve_alpha: bool = False,
    model_spec=None,
) -> None:
    with Image.open(image_path) as base_im:
        base = base_im.convert("RGBA")
    model = _prepare_corner_model(
        model_path, use_white_removal=use_white_removal, preserve_alpha=preserve_alpha,
    )

    bw, bh = base.size
    if model_spec is not None and getattr(model_spec, "is_free", False):
        # 自由定位：宽由 w_frac * 画布宽决定，高按模特原始宽高比推导（不变形）。
        target_w = max(1, int(model_spec.w_frac * bw))
        target_h = max(1, int(model.height * target_w / model.width))
    elif model_spec is not None:
        target_w, target_h = _model_target_size(bh, model.width, model.height, model_spec.scale)
    else:
        # 历史路径：一字不改，保证零漂移。
        base_h = bh * config.MODEL_OVERLAY_HEIGHT_FRAC * config.MODEL_OVERLAY_SCALE
        target_h = max(1, min(int(base_h * 1.30), int(bh * 0.65)))
        target_w = max(1, int(model.width * target_h / model.height))
    model = model.resize((target_w, target_h), Image.Resampling.LANCZOS)

    mw, mh = model.size

    alpha = model.split()[3]
    alpha_arr = alpha.load()
    hard_cut_rows = min(8, mh)
    for row in range(mh - hard_cut_rows, mh):
        for col in range(mw):
            if alpha_arr[col, row] > 0:
                alpha_arr[col, row] = 255
    model.putalpha(alpha)

    shadow_opacity = 60
    shadow_blur = 8
    shadow_offset_x = 0
    shadow_offset_y = 4
    shadow_mask = Image.new("RGBA", (mw, mh), (15, 10, 15, shadow_opacity))
    shadow_mask.putalpha(model.split()[3])
    glow_halo = shadow_mask.filter(ImageFilter.GaussianBlur(radius=shadow_blur))

    if model_spec is not None:
        # 模特是独立维度：model_spec 位置优先，凌驾布局锚点。
        x, y = _model_anchor_xy((bw, bh), (target_w, target_h), model_spec)
    else:
        # 历史路径：默认右下角，layout.model_anchor 可覆盖（一字不改）。
        x_shift = int(target_w * 0.35)
        x = bw - target_w + x_shift
        y = bh - target_h
        if layout is not None:
            anchor = layout.model_anchor((bw, bh), (target_w, target_h))
            if anchor is not None:
                x, y = anchor

    base_glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    base_glow.paste(glow_halo, (x + shadow_offset_x, y + shadow_offset_y), glow_halo)
    base.alpha_composite(base_glow)
    base.paste(model, (x, y), model)
    base.convert("RGB").save(image_path)


def model_box_from_dims(canvas_w: int, canvas_h: int, mw: int, mh: int,
                        model_spec) -> dict | None:
    """纯几何：给定画布尺寸 + 裁剪后人物尺寸 + model_spec，算模特框占画布比例。

    canvas_w/h 必须是**最终合成用的归一化画布尺寸**（CANVAS_WIDTH×CANVAS_HEIGHT），
    因为 _finalize_composite 贴模特前必跑 _normalize_canvas——用原始背景层尺寸会导致
    宽高比不符、垂直锚点（y=bh-target_h）落点错位。
    """
    if mw < 1 or mh < 1 or canvas_w < 1 or canvas_h < 1:
        return None
    if getattr(model_spec, "is_free", False):
        target_w = max(1, int(model_spec.w_frac * canvas_w))
        target_h = max(1, int(mh * target_w / mw))
    else:
        target_w, target_h = _model_target_size(canvas_h, mw, mh, model_spec.scale)
    x, y = _model_anchor_xy((canvas_w, canvas_h), (target_w, target_h), model_spec)
    return {
        "x_frac": x / canvas_w,
        "y_frac": y / canvas_h,
        "w_frac": target_w / canvas_w,
        "model_ar": mh / mw,
    }


def compute_model_box_frac(canvas_path: str, model_path: str, model_spec,
                           model_is_user_upload: bool = False) -> dict | None:
    """算出按 model_spec 贴模特后，模特框占画布的比例 {x_frac,y_frac,w_frac,model_ar}。

    供 GET /api/recompose/model_box 给前端编辑器做拖拽框初值——几何全留后端，与
    _paste_corner_model 用同一套处理（去白底/抠图+裁留白）+ 几何，保证所见即所得。

    注意：画布尺寸用 config.CANVAS_*（最终归一化尺寸），**不是** canvas_path 的原始尺寸；
    canvas_path 仅保留兼容旧调用，不再用于取尺寸。读不到模特图返回 None。
    """
    try:
        model = _prepare_corner_model(
            model_path,
            use_white_removal=not model_is_user_upload,
            preserve_alpha=model_is_user_upload,
        )
    except (OSError, ValueError):
        return None
    return model_box_from_dims(
        config.CANVAS_WIDTH, config.CANVAS_HEIGHT, model.width, model.height, model_spec,
    )


def ensure_model_crop_preview(model_path: str, dst, model_is_user_upload: bool = False):
    """生成/复用「最终会贴入的裁剪后人物」预览 PNG，返回 (w, h) 或 None。

    缓存：dst 已存在且不比 model_path 旧 → 直接读尺寸返回，跳过昂贵的去白底 BFS
    （否则每次打开编辑器都重抠图，点击半天没反应）。与 _paste_corner_model /
    model_box_from_dims 同款处理，确保所见即所得。
    """
    dst = Path(dst)
    try:
        src_mtime = os.path.getmtime(model_path)
        if dst.exists() and os.path.getmtime(dst) >= src_mtime:
            with Image.open(dst) as im:
                return im.size  # (w, h)
    except OSError:
        pass
    try:
        model = _prepare_corner_model(
            model_path,
            use_white_removal=not model_is_user_upload,
            preserve_alpha=model_is_user_upload,
        )
    except (OSError, ValueError):
        return None
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_suffix(dst.suffix + ".tmp")
    model.save(tmp, format="PNG")
    tmp.replace(dst)
    return model.size


def save_model_crop_preview(model_path: str, dst, model_is_user_upload: bool = False) -> bool:
    """旧接口：生成裁剪预览，成功返回 True（保留向后兼容；新代码用 ensure_*）。"""
    return ensure_model_crop_preview(model_path, dst, model_is_user_upload) is not None


def _remove_white_background(img: Image.Image, threshold: int = 232) -> Image.Image:
    img = img.convert("RGBA")
    w, h = img.size
    pix = img.load()

    def is_bg_pixel(px: int, py: int) -> bool:
        r, g, b, _ = pix[px, py]
        return r >= threshold and g >= threshold and b >= threshold

    visited: set[tuple[int, int]] = set()
    q: deque[tuple[int, int]] = deque()

    for x in range(w):
        for y in (0, h - 1):
            if (x, y) not in visited and is_bg_pixel(x, y):
                visited.add((x, y))
                q.append((x, y))
    for y in range(1, h - 1):
        for x in (0, w - 1):
            if (x, y) not in visited and is_bg_pixel(x, y):
                visited.add((x, y))
                q.append((x, y))

    bg_pixels: set[tuple[int, int]] = set()
    while q:
        cx, cy = q.popleft()
        bg_pixels.add((cx, cy))
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in visited and is_bg_pixel(nx, ny):
                visited.add((nx, ny))
                q.append((nx, ny))

    for (bx, by) in bg_pixels:
        r, g, b, a = pix[bx, by]
        pix[bx, by] = (r, g, b, 0)

    for _ in range(2):
        to_clear = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = pix[x, y]
                if a > 0:
                    has_transparent_neighbor = False
                    for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                        if 0 <= nx < w and 0 <= ny < h:
                            if pix[nx, ny][3] == 0:
                                has_transparent_neighbor = True
                                break
                    if has_transparent_neighbor:
                        if r >= 200 and g >= 200 and b >= 200:
                            to_clear.append((x, y))
        if not to_clear:
            break
        for cx, cy in to_clear:
            r, g, b, _ = pix[cx, cy]
            pix[cx, cy] = (r, g, b, 0)

    a_ch = img.split()[3]
    hard_a = a_ch.point(lambda v: 0 if v < 128 else 255)
    img.putalpha(hard_a)
    return img


def _extract_model_subject(model: Image.Image) -> Image.Image:
    if model.mode != "RGBA":
        model = model.convert("RGBA")

    bbox = model.getbbox()
    if bbox:
        model = model.crop(bbox)

    alpha = model.split()[3]
    if alpha.getbbox() and alpha.getextrema()[0] < 250:
        cleaned_alpha = alpha.point(lambda x: 0 if x < 128 else 255)
        model.putalpha(cleaned_alpha)
        return model

    rgb = model.convert("RGB")
    w, h = rgb.size
    pix = rgb.load()

    border = []
    step = max(1, min(w, h) // 60)
    for x in range(0, w, step):
        border.append(pix[x, 0])
        border.append(pix[x, h - 1])
    for y in range(0, h, step):
        border.append(pix[0, y])
        border.append(pix[w - 1, y])
    if not border:
        return model

    br = sorted(c[0] for c in border)[len(border) // 2]
    bg = sorted(c[1] for c in border)[len(border) // 2]
    bb = sorted(c[2] for c in border)[len(border) // 2]

    def is_bg(c: tuple[int, int, int]) -> bool:
        return abs(c[0] - br) + abs(c[1] - bg) + abs(c[2] - bb) < 78

    bgmask = Image.new("1", (w, h), 0)
    bpx = bgmask.load()
    q = deque()
    for x in range(w):
        if is_bg(pix[x, 0]):
            bpx[x, 0] = 1
            q.append((x, 0))
        if is_bg(pix[x, h - 1]):
            bpx[x, h - 1] = 1
            q.append((x, h - 1))
    for y in range(h):
        if is_bg(pix[0, y]):
            bpx[0, y] = 1
            q.append((0, y))
        if is_bg(pix[w - 1, y]):
            bpx[w - 1, y] = 1
            q.append((w - 1, y))

    while q:
        x, y = q.popleft()
        for nx, ny in ((x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)):
            if nx < 0 or ny < 0 or nx >= w or ny >= h:
                continue
            if bpx[nx, ny]:
                continue
            if is_bg(pix[nx, ny]):
                bpx[nx, ny] = 1
                q.append((nx, ny))

    out = model.copy()
    opx = out.load()
    for y in range(h):
        for x in range(w):
            if bpx[x, y]:
                opx[x, y] = (opx[x, y][0], opx[x, y][1], opx[x, y][2], 0)

    a = out.split()[3]
    out.putalpha(a)
    
    bbox_out = out.getbbox()
    if bbox_out:
        out = out.crop(bbox_out)
    return out


def _theme_colors(product: dict, page: dict, variant: int) -> tuple[tuple[int, int, int, int], tuple[int, int, int, int]]:
    text = f"{product.get('name', '')} {product.get('type', '')} {page.get('page', '')} {page.get('title', '')}".lower()
    if any(k in text for k in ("beauty", "makeup", "lip", "美妆", "口红", "化妆")):
        return (255, 130, 190, 230), (255, 240, 170, 230)
    if any(k in text for k in ("photo", "camera", "shot", "video", "拍摄", "相机")):
        return (120, 210, 255, 230), (255, 245, 140, 220)
    base = [
        ((255, 170, 220, 220), (255, 245, 170, 220)),
        ((150, 205, 255, 220), (255, 195, 235, 220)),
        ((255, 205, 145, 220), (255, 150, 200, 220)),
    ]
    return base[variant % len(base)]


def _sticker_shadow(base: Image.Image, sticker: Image.Image, px: int, py: int) -> None:
    mw, mh = sticker.size
    alpha = sticker.split()[3]

    shadow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    shadow_src = Image.new("RGBA", (mw, mh), (10, 5, 20, 110))
    shadow_src.putalpha(alpha)
    shadow_blurred = shadow_src.filter(ImageFilter.GaussianBlur(radius=max(4, mw // 10)))

    ox, oy = int(mw * 0.08), int(mh * 0.12)
    sx, sy = px + ox, py + oy
    if 0 <= sx < base.width and 0 <= sy < base.height:
        shadow_layer.paste(shadow_blurred, (sx, sy), shadow_blurred)
    base.alpha_composite(shadow_layer)
    if 0 <= px < base.width and 0 <= py < base.height:
        base.alpha_composite(sticker, dest=(px, py))


def _make_lipstick_sticker(size: int, tube_hue: tuple, bullet_color: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    tw = max(12, int(size * 0.30))
    th = int(size * 0.52)
    cw = max(14, int(tw * 1.18))
    ch = int(size * 0.26)
    bw = max(8, int(tw * 0.72))
    bh = int(size * 0.18)

    cx = size // 2
    tube_y  = size - th - int(size * 0.06)
    cap_y   = tube_y - ch + 3
    blt_y   = cap_y - bh + 2

    r = max(3, tw // 5)

    tr, tg, tb = tube_hue
    d.rounded_rectangle([cx - tw//2, tube_y, cx + tw//2, tube_y + th],
                        radius=r, fill=(tr, tg, tb, 255))
    d.rounded_rectangle([cx - tw//2 + 2, tube_y + 4, cx - tw//4, tube_y + th - 6],
                        radius=1, fill=(min(255, tr+70), min(255, tg+70), min(255, tb+70), 130))

    cr, cg, cb = max(0, tr - 30), max(0, tg - 30), max(0, tb - 30)
    d.rounded_rectangle([cx - cw//2, cap_y, cx + cw//2, cap_y + ch],
                        radius=r + 1, fill=(cr, cg, cb, 255))
    d.rounded_rectangle([cx - cw//2, cap_y, cx + cw//2, cap_y + ch],
                        radius=r + 1, outline=(220, 215, 230, 160), width=1)
    d.rounded_rectangle([cx - cw//2 + 3, cap_y + 3, cx, cap_y + ch - 4],
                        radius=1, fill=(255, 255, 255, 50))

    br2 = max(2, bw // 4)
    br_col, bg_col, bb_col = bullet_color
    d.rounded_rectangle([cx - bw//2, blt_y, cx + bw//2, blt_y + bh],
                        radius=br2, fill=(max(0, br_col - 30), max(0, bg_col - 30), max(0, bb_col - 30), 255))
    d.rounded_rectangle([cx - bw//2 + 1, blt_y, cx + bw//2 - 1, blt_y + bh - 1],
                        radius=br2, fill=(br_col, bg_col, bb_col, 255))
    d.rounded_rectangle([cx - bw//2 + 2, blt_y + 2, cx - 1, blt_y + bh // 2],
                        radius=1, fill=(255, 180, 190, 110))

    return img


def _make_compact_sticker(size: int, plate_color: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    cx, cy = size // 2, size // 2
    r_outer = int(size * 0.44)
    r_inner = int(r_outer * 0.75)
    r_glass = int(r_inner * 0.55)

    pr, pg, pb = plate_color

    d.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
              fill=(80, 70, 85, 255))
    d.ellipse([cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer],
              outline=(230, 220, 240, 180), width=2)

    d.ellipse([cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner],
              fill=(pr, pg, pb, 255))

    for step in range(4):
        a = 40 - step * 9
        off = int(r_inner * 0.15 * step)
        sr = max(1, r_inner - step * int(r_inner * 0.18))
        d.ellipse([cx - sr + off, cy - sr - off, cx + sr + off, cy + sr - off],
                  fill=(min(255, pr + 60), min(255, pg + 60), min(255, pb + 60), a))

    d.ellipse([cx - r_inner + 4, cy - r_inner + 4,
               cx - r_inner + 4 + r_glass, cy - r_inner + 4 + r_glass],
              fill=(255, 255, 255, 60))
    hp = max(2, int(r_glass * 0.35))
    d.ellipse([cx - int(r_inner * 0.55), cy - int(r_inner * 0.55),
               cx - int(r_inner * 0.55) + hp, cy - int(r_inner * 0.55) + hp],
              fill=(255, 255, 255, 200))

    return img


def _make_star_sticker(size: int, star_color: tuple, points: int = 4) -> Image.Image:
    import math
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    cx, cy = size // 2, size // 2
    r_outer = int(size * 0.44)
    r_inner = int(r_outer * 0.38)

    sr, sg, sb = star_color

    pts = []
    for i in range(points * 2):
        ang = math.radians(i * 180 / points - 90)
        r = r_outer if i % 2 == 0 else r_inner
        pts.append((cx + int(r * math.cos(ang)), cy + int(r * math.sin(ang))))

    d.polygon(pts, fill=(max(0, sr - 50), max(0, sg - 50), max(0, sb - 50), 200))

    pts_h = [(x - 1, y - 2) for x, y in pts]
    d.polygon(pts_h, fill=(min(255, sr + 30), min(255, sg + 30), min(255, sb + 30), 240))

    gr = max(3, int(r_inner * 0.7))
    d.ellipse([cx - gr, cy - gr, cx + gr, cy + gr],
              fill=(255, 255, 255, 160))

    sp = max(2, int(r_outer * 0.12))
    d.ellipse([cx - sp, cy - r_outer + 2, cx + sp, cy - r_outer + 2 + sp * 2],
              fill=(255, 255, 255, 220))

    return img


def _make_gloss_ball_sticker(size: int, ball_color: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")

    cx, cy = size // 2, size // 2
    r = int(size * 0.44)
    br, bg, bb = ball_color

    d.ellipse([cx - r, cy - r, cx + r, cy + r],
              fill=(max(0, br - 55), max(0, bg - 55), max(0, bb - 55), 255))
    mr = int(r * 0.90)
    d.ellipse([cx - mr, cy - mr, cx + mr, cy + mr],
              fill=(br, bg, bb, 255))

    for i in range(5):
        a = max(5, 55 - i * 12)
        off = int(mr * 0.20 * (1 - i / 5))
        hr = int(mr * (0.65 - i * 0.10))
        hx = cx - int(mr * 0.20) + off // 2
        hy = cy - int(mr * 0.22) - off
        if hr > 2:
            d.ellipse([hx - hr, hy - hr, hx + hr, hy + hr],
                      fill=(255, 255, 255, a))

    sp = max(3, int(mr * 0.22))
    sx = cx - int(mr * 0.38)
    sy = cy - int(mr * 0.42)
    d.ellipse([sx - sp, sy - sp, sx + sp, sy + sp],
              fill=(255, 255, 255, 210))

    sp2 = max(2, int(sp * 0.5))
    d.ellipse([sx + sp - 1, sy + sp - 1, sx + sp - 1 + sp2, sy + sp - 1 + sp2],
              fill=(255, 255, 255, 140))

    return img


# PIL 前景贴纸：LLM 只能从该列表选 2 个（禁止圆球/粉饼类）
THEME_STICKER_TYPES: tuple[str, ...] = (
    "lipstick", "coffee", "cloud", "note", "hanger", "heart", "star",
)
STICKER_SIZE_SCALE = 1.30  # 相对基准放大 30%

_STICKER_SCHEMES = [
    ((95, 60, 70),        (215, 45, 75),           (220, 100, 140, 255),   (200, 60, 100),         (255, 210, 70)),
    ((75, 50, 65),        (185, 30, 55),           (240, 130, 160, 255),   (180, 40, 90),          (255, 180, 120)),
    ((110, 75, 90),       (230, 60, 90),           (200, 80, 120, 255),    (220, 80, 110),         (200, 230, 100)),
    ((70, 55, 80),        (200, 40, 70),           (210, 110, 150, 255),   (150, 50, 120),         (120, 200, 255)),
]

_THEME_STICKER_KEYWORDS: tuple[tuple[str, tuple[str, ...]], ...] = (
    ("lipstick", ("lipstick", "lip gloss", "口红", "唇膏", "彩妆", "色号", "美妆", "makeup", "beauty", "lipstick shades")),
    ("coffee", ("coffee", "mug", "cup", "bean", "咖啡", "饮品", "饮料", "beverage", "桌面仪式")),
    ("cloud", ("rain cloud", "raindrop", "雨天", "雾色", "聆听日志", "rainy")),
    ("note", ("diary book", "日记本", "便签", "workstation", "人体工学", "办公习惯", "习惯记录")),
    ("hanger", ("hanger", "closet", "wardrobe", "outfit", "clothing", "wear", "穿搭", "衣橱", "衣物", "服装", "层次感")),
    ("heart", ("heart", "心情", "emotion", "感受", "comfort")),
    ("star", ("star", "sparkle", "闪光", "glint", "trend")),
)

_THEME_STICKER_SLOTS = ("left_top", "left_mid", "right_top", "bezel_left", "bezel_right")


_STICKER_TYPE_ALIASES: dict[str, tuple[str, ...]] = {
    "lipstick": ("lipstick", "lip", "lipstick shades", "口红", "唇膏", "彩妆", "美妆"),
    "coffee": ("coffee", "mug", "cup", "bean", "咖啡", "饮品", "beverage"),
    "cloud": ("cloud", "rain", "raindrop", "rainy", "雨天", "雾色"),
    "note": ("note", "diary", "journal", "日记", "日记本", "便签", "记录", "办公"),
    "hanger": ("hanger", "wardrobe", "closet", "outfit", "穿搭", "衣橱", "衣物", "服装"),
    "heart": ("heart", "mood", "心情", "emotion", "感受"),
    "star": ("star", "sparkle", "glint", "闪光", "星星"),
}


def _normalize_sticker_type(raw: str) -> str | None:
    """将 LLM / 文案片段映射到允许的贴纸 ID。"""
    if not raw:
        return None
    s = str(raw).strip().lower().replace("-", "_").replace(" ", "_")
    if s in THEME_STICKER_TYPES:
        return s
    for stype, aliases in _STICKER_TYPE_ALIASES.items():
        if s == stype or s in aliases:
            return stype
        if any(a in s for a in aliases if len(a) > 3):
            return stype
    # 子串匹配（装饰文案里的自然语言描述）
    blob = s.replace("_", " ")
    for stype, aliases in _STICKER_TYPE_ALIASES.items():
        if any(a in blob for a in aliases):
            return stype
    return None


def _pick_pair_from_list(types: list[str], variant: int, page_idx: int) -> tuple[str, str]:
    if len(types) >= 2:
        a, b = types[0], types[1]
    elif len(types) == 1:
        a, b = types[0], "star"
    else:
        a, b = "star", "star"
    if (variant + page_idx) % 2:
        a, b = b, a
    return a, b


def _parse_theme_sticker_types(
    product: dict,
    page: dict,
    variant: int,
    ai_theme: dict | None = None,
) -> tuple[str, str]:
    """优先用 LLM theme_stickers；否则从 intro / theme_decorations 关键词回退。"""
    page_idx = page.get("index", 1)
    allowed = set(THEME_STICKER_TYPES)

    raw_stickers = (ai_theme or {}).get("theme_stickers")
    if isinstance(raw_stickers, list):
        picked: list[str] = []
        for item in raw_stickers:
            t = _normalize_sticker_type(str(item))
            if t and t in allowed and t not in picked:
                picked.append(t)
            if len(picked) >= 2:
                break
        if picked:
            return _pick_pair_from_list(picked, variant, page_idx)

    intro = product.get("intro") or product.get("name") or ""
    text = " ".join(
        [
            intro,
            product.get("type") or "",
            page.get("page") or "",
            page.get("title") or "",
            (ai_theme or {}).get("theme_decorations") or "",
        ]
    ).lower()

    matched: list[str] = []
    for stype, keys in _THEME_STICKER_KEYWORDS:
        if any(k in text for k in keys):
            matched.append(stype)
    if not matched:
        for token in text.replace("，", " ").replace("。", " ").split():
            t = _normalize_sticker_type(token)
            if t and t not in matched:
                matched.append(t)
    if not matched:
        matched = ["star"]

    seen: set[str] = set()
    unique: list[str] = []
    for t in matched:
        if t not in seen:
            seen.add(t)
            unique.append(t)
    if "star" not in unique:
        unique.append("star")

    i = (variant + page_idx) % len(unique)
    j = (i + 1) % len(unique)
    return unique[i], unique[j]


def _theme_sticker_slots(
    ax: int,
    ay: int,
    aw: int,
    ah: int,
    sz: int,
    layout=None,
) -> dict[str, tuple[int, int]]:
    """机外/边框悬浮锚点：左上、左中、右上、左右边框中部。

    委托给布局的 sticker_slots；layout 为 None 时回退默认布局（与历史一致）。
    """
    from .layouts import get_layout
    if layout is None:
        layout = get_layout(None)
    return layout.sticker_slots((ax, ay, aw, ah), sz)


def _sticker_pos_avoid_phone(
    px: int,
    py: int,
    sticker: Image.Image,
    phone: tuple[int, int, int, int],
    canvas_size: tuple[int, int],
) -> tuple[int, int]:
    """将贴纸平移到不与手机屏幕区域相交的位置。"""
    sw, sh = sticker.size
    cw, ch = canvas_size
    ax, ay, aw, ah = phone
    pad = max(12, int(min(aw, ah) * 0.02))
    pl, pt, pr, pb = ax - pad, ay - pad, ax + aw + pad, ay + ah + pad

    def hits(x: int, y: int) -> bool:
        return x < pr and x + sw > pl and y < pb and y + sh > pt

    if not hits(px, py):
        return px, py

    for cx, cy in (
        (px, pt - sh - pad),
        (pl - sw - pad, py),
        (pr + pad, py),
        (px, pb + pad),
    ):
        cx = max(0, min(cx, cw - sw))
        cy = max(0, min(cy, ch - sh))
        if not hits(cx, cy):
            return cx, cy

    return max(0, min(px, cw - sw)), max(0, min(pt - sh - pad, ch - sh))


def _make_heart_sticker(size: int, color: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    cx, cy = size // 2, size // 2 + int(size * 0.04)
    r = int(size * 0.22)
    hr, hg, hb = color[:3]
    d.ellipse([cx - r - 2, cy - r - 6, cx - 2, cy + r - 4], fill=(hr, hg, hb, 255))
    d.ellipse([cx + 2, cy - r - 6, cx + r + 2, cy + r - 4], fill=(hr, hg, hb, 255))
    d.polygon(
        [(cx, cy + r + 10), (cx - r - 6, cy), (cx + r + 6, cy)],
        fill=(max(0, hr - 20), max(0, hg - 20), max(0, hb - 20), 255),
    )
    d.ellipse([cx - 6, cy - 8, cx + 2, cy], fill=(255, 255, 255, 120))
    return img


def _make_note_sticker(size: int, paper: tuple, accent: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    pw, ph = int(size * 0.52), int(size * 0.60)
    px, py = (size - pw) // 2, int(size * 0.18)
    pr, pg, pb = paper[:3]
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=8, fill=(pr, pg, pb, 255))
    d.rounded_rectangle([px, py, px + pw, py + ph], radius=8, outline=(240, 235, 250, 200), width=2)
    ar, ag, ab = accent[:3]
    for i in range(4):
        ly = py + 14 + i * 12
        d.rounded_rectangle([px + 12, ly, px + pw - 14, ly + 5], radius=2, fill=(ar, ag, ab, 200 if i else 255))
    d.polygon([(px + pw - 18, py + ph - 18), (px + pw + 6, py + ph + 6), (px + pw - 28, py + ph + 4)],
              fill=(max(0, pr - 25), max(0, pg - 25), max(0, pb - 25), 255))
    return img


def _make_coffee_sticker(size: int, cup: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    cx = size // 2
    cr, cg, cb = cup[:3]
    bw, bh = int(size * 0.42), int(size * 0.34)
    by = int(size * 0.38)
    d.rounded_rectangle([cx - bw // 2, by, cx + bw // 2, by + bh], radius=10, fill=(cr, cg, cb, 255))
    d.arc([cx - bw // 2 - 10, by + 6, cx - bw // 2 + 4, by + bh - 6], start=270, end=90, fill=(80, 55, 40, 255), width=3)
    d.ellipse([cx - bw // 2 + 6, by + 6, cx + bw // 2 - 6, by + 16], fill=(255, 245, 230, 180))
    for i in range(3):
        sx = cx - 8 + i * 8
        d.arc([sx - 4, by - 18 - i * 4, sx + 4, by - 4], start=200, end=340, fill=(220, 220, 220, 160 - i * 30), width=2)
    return img


def _make_cloud_sticker(size: int, cloud: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    cx, cy = size // 2, size // 2
    cr, cg, cb = cloud[:3]
    r1, r2, r3 = int(size * 0.20), int(size * 0.16), int(size * 0.14)
    d.ellipse([cx - r1 - 10, cy - 6, cx - 4, cy + r1], fill=(cr, cg, cb, 255))
    d.ellipse([cx - r2, cy - r2 - 4, cx + r2, cy + r2], fill=(min(255, cr + 20), min(255, cg + 20), min(255, cb + 20), 255))
    d.ellipse([cx + 4, cy - 8, cx + r3 + 18, cy + r3], fill=(cr, cg, cb, 255))
    d.ellipse([cx - 10, cy + 2, cx + 16, cy + 10], fill=(255, 255, 255, 90))
    return img


def _make_hanger_sticker(size: int, metal: tuple) -> Image.Image:
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img, "RGBA")
    cx = size // 2
    mr, mg, mb = metal[:3]
    d.arc([cx - 18, 16, cx + 18, 46], start=20, end=160, fill=(mr, mg, mb, 255), width=4)
    d.line([(cx, 30), (cx, int(size * 0.72))], fill=(mr, mg, mb, 255), width=4)
    d.line([(cx - 26, int(size * 0.72)), (cx + 26, int(size * 0.72))], fill=(mr, mg, mb, 255), width=4)
    d.rounded_rectangle([cx - 22, int(size * 0.72), cx + 22, int(size * 0.78)], radius=3, fill=(mr, mg, mb, 255))
    return img


def _build_theme_sticker(stype: str, size: int, scheme: tuple) -> Image.Image:
    tube_hue, bullet_col, compact_col, ball_col, star_col = scheme
    if stype == "lipstick":
        return _make_lipstick_sticker(size, tube_hue, bullet_col)
    if stype == "coffee":
        return _make_coffee_sticker(size, bullet_col)
    if stype == "cloud":
        return _make_cloud_sticker(size, (180, 210, 255))
    if stype == "note":
        return _make_note_sticker(size, (255, 252, 245), compact_col[:3])
    if stype == "hanger":
        return _make_hanger_sticker(size, (120, 125, 140))
    if stype == "heart":
        return _make_heart_sticker(size, ball_col[:3])
    return _make_star_sticker(size, star_col)


def _overlay_foreground_elements(
    image_path: str,
    product: dict,
    page: dict,
    variant: int,
    app_frame: tuple[int, int, int, int] | None,
    ai_theme: dict | None = None,
    layout=None,
) -> None:
    with Image.open(image_path) as im:
        base = im.convert("RGBA")

    w, h = base.size

    if not app_frame:
        ax, ay, aw, ah = int(w * 0.12), int(h * 0.22), int(w * 0.76), int(h * 0.72)
    else:
        ax, ay, aw, ah = app_frame

    page_idx   = page.get("index", 1)
    scheme_idx = (variant + page_idx) % len(_STICKER_SCHEMES)
    scheme     = _STICKER_SCHEMES[scheme_idx]
    tube_hue, bullet_col, compact_col, ball_col, star_col = scheme

    sz = max(72, int(aw * 0.18 * STICKER_SIZE_SCALE))
    type_a, type_b = _parse_theme_sticker_types(product, page, variant, ai_theme=ai_theme)
    slots = _theme_sticker_slots(ax, ay, aw, ah, sz, layout=layout)
    slot_i = (variant + page_idx) % len(_THEME_STICKER_SLOTS)
    slot_a = _THEME_STICKER_SLOTS[slot_i]
    slot_b = _THEME_STICKER_SLOTS[(slot_i + 2) % len(_THEME_STICKER_SLOTS)]
    pos_a = slots[slot_a]
    pos_b = slots[slot_b]

    sticker_a = _build_theme_sticker(type_a, sz, scheme).rotate(
        12 + (variant * 7) % 16, expand=True, resample=Image.Resampling.BICUBIC,
    )
    sticker_b = _build_theme_sticker(type_b, sz, scheme).rotate(
        -8 - (variant * 5) % 14, expand=True, resample=Image.Resampling.BICUBIC,
    )

    phone_rect = (ax, ay, aw, ah)
    pos_a = _sticker_pos_avoid_phone(pos_a[0], pos_a[1], sticker_a, phone_rect, (w, h))
    pos_b = _sticker_pos_avoid_phone(pos_b[0], pos_b[1], sticker_b, phone_rect, (w, h))

    _sticker_shadow(base, sticker_a, pos_a[0], pos_a[1])
    _sticker_shadow(base, sticker_b, pos_b[0], pos_b[1])

    base.convert("RGB").save(image_path)


def _finalize_composite(
    image_path: str,
    app_layer_path: str,
    person_mode: str,
    model_ref: str | None,
    force_corner_overlay: bool = False,
    product: dict | None = None,
    page: dict | None = None,
    variant: int = 0,
    corner_model_path: str | None = None,
    ai_theme: dict | None = None,
    layout=None,
    show_stickers: bool = True,
    model_is_user_upload: bool = False,
    model_spec=None,
) -> None:
    from .prompt_builder import resolve_palette_index
    from .layouts import get_layout
    if layout is None:
        layout = get_layout(None)
    _normalize_canvas(image_path)
    pi = resolve_palette_index(variant)

    # 完全自定义模板的逃生通道：若布局自行接管合成，直接返回。
    ctx = {
        "image_path": image_path,
        "app_layer_path": app_layer_path,
        "person_mode": person_mode,
        "model_ref": model_ref,
        "force_corner_overlay": force_corner_overlay,
        "product": product,
        "page": page,
        "variant": variant,
        "corner_model_path": corner_model_path,
        "ai_theme": ai_theme,
        "pi": pi,
    }
    if layout.compose(ctx):
        return

    app_frame = None
    if app_layer_path and Path(app_layer_path).exists():
        app_frame = _composite_app_layer(image_path, app_layer_path, pi=pi, layout=layout)
    if force_corner_overlay:
        import logging
        logger = logging.getLogger(__name__)
        if model_is_user_upload and model_ref and Path(model_ref).exists():
            logger.info(f"使用本地上传人物图直接贴入右下角（保留 alpha，不抠图）: {Path(model_ref).name}")
            _paste_corner_model(image_path, model_ref, pi=pi, preserve_alpha=True, layout=layout, model_spec=model_spec)
        elif corner_model_path and Path(corner_model_path).exists():
            logger.info(f"使用 AI 生成主题模特贴入右下角: {Path(corner_model_path).name}")
            _paste_corner_model(image_path, corner_model_path, pi=pi, use_white_removal=True, layout=layout, model_spec=model_spec)
        elif model_ref and Path(model_ref).exists():
            logger.info("AI 模特不可用，回退使用原始 model_ref + BFS 抠图")
            _paste_corner_model(image_path, model_ref, pi=pi, use_white_removal=False, layout=layout, model_spec=model_spec)
    if show_stickers and product is not None and page is not None:
        _overlay_foreground_elements(
            image_path, product, page, variant, app_frame=app_frame, ai_theme=ai_theme,
            layout=layout,
        )


def _skin_like(r: int, g: int, b: int) -> bool:
    return (
        r > 95 and g > 40 and b > 20
        and max(r, g, b) - min(r, g, b) > 15
        and abs(r - g) > 15 and r > b and r > g * 0.85
    )


def _has_white_block_artifact(image_path: str) -> bool:
    try:
        with Image.open(image_path) as im:
            im = im.convert("RGB")
    except OSError:
        return False
    w, h = im.size
    px = im.load()
    sx = max(1, w // 300)
    sy = max(1, h // 300)
    min_comp = max(130, (w * h) // 3500)

    seen = set()
    for y in range(0, h, sy):
        for x in range(0, w, sx):
            if (x, y) in seen:
                continue
            r, g, b = px[x, y]
            if not (r > 242 and g > 242 and b > 242):
                continue

            stack = [(x, y)]
            comp = []
            while stack:
                cx, cy = stack.pop()
                if (cx, cy) in seen:
                    continue
                seen.add((cx, cy))
                rr, gg, bb = px[cx, cy]
                if not (rr > 238 and gg > 238 and bb > 238):
                    continue
                comp.append((cx, cy))
                for nx, ny in ((cx + sx, cy), (cx - sx, cy), (cx, cy + sy), (cx, cy - sy)):
                    if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in seen:
                        stack.append((nx, ny))

            if len(comp) < min_comp:
                continue
            xs = [p[0] for p in comp]
            ys = [p[1] for p in comp]
            bw = max(xs) - min(xs) + sx
            bh = max(ys) - min(ys) + sy
            ratio = len(comp) / max(1, (bw // sx) * (bh // sy))
            if ratio > 0.84 and bw > int(w * 0.05) and bh > int(h * 0.02):
                if not (min(ys) < int(h * 0.07) and bh < int(h * 0.05)):
                    return True
    return False
