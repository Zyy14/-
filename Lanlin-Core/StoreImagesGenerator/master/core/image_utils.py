import math
import os
import tempfile
from collections import deque, namedtuple
from datetime import datetime
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter, ImageFont
import config

PERSON_MODE_REPLACE = "replace"
PERSON_MODE_OVERLAY = "overlay"

# 突破式内嵌人像：半身人像顶部冲出内嵌框的比例（选项 B，允许越过机身边框）。
# 集中放置便于后续调整 / 阶段二开放为可配置。
BREAKOUT_OVERSHOOT = 0.30

# 单图突破式内嵌：一张图同时承担「上半去背透明冲出框顶 + 下半保留场景铺满框内」。
# 「框顶边所在的高度占整张人像的比例」——语义上等于 overshoot（上半冲出区占比），
# 故由 BREAKOUT_OVERSHOOT 派生，集中放置便于后续微调。
BREAKOUT_SINGLE_TOP_FRAC = BREAKOUT_OVERSHOOT

# 突破式内嵌人像水平对齐 left/right 时相对内嵌框宽的水平偏移量（center 时不偏移）。
BREAKOUT_H_ALIGN_SHIFT_FRAC = 0.25

# 突破式几何可调参数的安全区间：越界一律 clamp，避免除零 / 画面溢出。
BREAKOUT_OVERSHOOT_MIN = 0.0
BREAKOUT_OVERSHOOT_MAX = 0.9
BREAKOUT_SCALE_MUL_MIN = 0.3
BREAKOUT_SCALE_MUL_MAX = 3.0
_BREAKOUT_H_ALIGNS = ("left", "center", "right")


def _clamp_breakout_params(
    overshoot: float,
    h_align: str,
    scale_mul: float,
) -> tuple[float, str, float]:
    """把突破式几何三参 clamp 到安全范围（合成入口统一调用）。

    - overshoot ∈ [0, 0.9]（非法/非数 → BREAKOUT_OVERSHOOT）。
    - scale_mul ∈ [0.3, 3]（非法/非数 → 1.0；避免除零 / 画面溢出）。
    - h_align 非 left/center/right → center。
    """
    try:
        ov = float(overshoot)
    except (TypeError, ValueError):
        ov = BREAKOUT_OVERSHOOT
    ov = min(BREAKOUT_OVERSHOOT_MAX, max(BREAKOUT_OVERSHOOT_MIN, ov))
    try:
        sm = float(scale_mul)
    except (TypeError, ValueError):
        sm = 1.0
    sm = min(BREAKOUT_SCALE_MUL_MAX, max(BREAKOUT_SCALE_MUL_MIN, sm))
    ha = h_align if h_align in _BREAKOUT_H_ALIGNS else "center"
    return ov, ha, sm


def _breakout_h_align_offset(h_align: str, box_w_canvas: float) -> int:
    """按 left/center/right 返回人像水平落点相对框宽的像素偏移（center=0，零漂移）。"""
    if h_align == "left":
        return -int(round(BREAKOUT_H_ALIGN_SHIFT_FRAC * box_w_canvas))
    if h_align == "right":
        return int(round(BREAKOUT_H_ALIGN_SHIFT_FRAC * box_w_canvas))
    return 0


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


def _normalize_canvas_im(src: Image.Image) -> Image.Image:
    """内存版归一化：把图等比 cover 缩放 + 居中裁切到标准画布尺寸，返回 RGB 图。

    与 _normalize_canvas 同一套像素计算（cover 等比缩放、居中裁切），但不读写文件，
    供 _finalize_composite 在内存里串联各合成步骤、最后一次性存盘（避免逐步重编码）。
    """
    cw, ch = config.CANVAS_WIDTH, config.CANVAS_HEIGHT
    src = src.convert("RGB")
    sw, sh = src.size
    # 选放大倍率：取较大者保证两个方向都盖满画布（cover）。
    scale = max(cw / sw, ch / sh)
    new_w, new_h = max(cw, round(sw * scale)), max(ch, round(sh * scale))
    resized = src.resize((new_w, new_h), Image.Resampling.LANCZOS)
    # 居中裁切到精确画布尺寸。
    left = (new_w - cw) // 2
    top = (new_h - ch) // 2
    return resized.crop((left, top, left + cw, top + ch))


def _normalize_canvas(image_path: str) -> None:
    """把背景图归一化到标准画布尺寸（CANVAS_WIDTH × CANVAS_HEIGHT）。

    采用「cover」策略：保持原图宽高比等比缩放到刚好盖满画布，再居中裁切掉
    溢出的部分，绝不拉伸变形。当原图比例与画布不一致时，只损失边缘内容。

    薄包装：开文件 → _normalize_canvas_im → 存盘。像素与内存版一致。
    """
    with Image.open(image_path) as im:
        _normalize_canvas_im(im).save(image_path)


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


def _app_box_to_xywh(app_box, cw: int, ch: int, aw: int, ah: int):
    """把归一化 app_box 解析成像素 (x, y, target_w, target_h)。

    app_box 为 dict 且 x_frac/y_frac/w_frac 三者齐全可转 float、w_frac>0 → 返回像素四元组
    （target_h 按截图原始宽高比 ah/aw 推高，不变形）；否则返回 (None, None, None, None) 让调用方回落布局。
    """
    if not isinstance(app_box, dict) or aw < 1 or ah < 1:
        return None, None, None, None
    try:
        x_frac = float(app_box["x_frac"])
        y_frac = float(app_box["y_frac"])
        w_frac = float(app_box["w_frac"])
    except (KeyError, TypeError, ValueError):
        return None, None, None, None
    if not (w_frac > 0):
        return None, None, None, None
    target_w = int(w_frac * cw)
    target_h = int(target_w * ah / aw)
    if target_w < 1 or target_h < 1:
        return None, None, None, None
    x = int(x_frac * cw)
    y = int(y_frac * ch)
    return x, y, target_w, target_h


def app_box_from_dims(canvas_w: int, canvas_h: int, aw: int, ah: int, layout=None) -> dict | None:
    """纯几何：给定归一化画布尺寸 + 截图原始尺寸，算当前布局下截图框占画布比例。

    供前端编辑器做拖拽框初值——与 model_box_from_dims 同义：app_ar = 高/宽，供前端定框高。
    入参尺寸非法（<=0）返回 None。
    """
    if canvas_w < 1 or canvas_h < 1 or aw < 1 or ah < 1:
        return None
    x, y, tw, th = _calc_app_frame((canvas_w, canvas_h), (aw, ah), layout=layout)
    return {
        "x_frac": x / canvas_w,
        "y_frac": y / canvas_h,
        "w_frac": tw / canvas_w,
        "app_ar": th / tw,
    }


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



def _sample_frame_surround(
    canvas: "Image.Image", x: int, y: int, tw: int, th: int, margin: int
) -> tuple[int, int, int]:
    """采样手机框四周一圈的背景主色，返回 (r,g,b)。

    screen 区在 canvas 的 (x,y,tw,th)；机身往外扩 inner_off。传入的 margin 应 ≥ 最厚机身的
    inner_off，使采样带落在框外的纯背景上（此刻 canvas 尚未合成辉光/机身，全是背景像素）。
    采样上下左右四条紧贴框外的窄带，复用 alpha 加权平均手法；越界自动裁剪，全空回落中性灰。
    """
    band = max(2, int(tw * 0.02))  # 采样带厚度
    cw, ch = canvas.size
    # 四条带的外接框（canvas 坐标），紧贴框外缘往外 band 像素。
    ox0, oy0 = x - margin, y - margin           # 框外缘左上
    ox1, oy1 = x + tw + margin, y + th + margin  # 框外缘右下
    rects = [
        (ox0 - band, oy0 - band, ox1 + band, oy0),        # 上
        (ox0 - band, oy1, ox1 + band, oy1 + band),        # 下
        (ox0 - band, oy0, ox0, oy1),                       # 左
        (ox1, oy0, ox1 + band, oy1),                       # 右
    ]
    sum_r = sum_g = sum_b = sum_a = 0.0
    for rx0, ry0, rx1, ry1 in rects:
        rx0, ry0 = max(0, int(rx0)), max(0, int(ry0))
        rx1, ry1 = min(cw, int(rx1)), min(ch, int(ry1))
        if rx1 <= rx0 or ry1 <= ry0:
            continue
        strip = canvas.crop((rx0, ry0, rx1, ry1)).convert("RGBA")
        # 降采样控成本：窄带本就小，缩到长边 ~64px 足够稳。
        w, h = strip.size
        scale = 64.0 / max(w, h)
        if scale < 1.0:
            strip = strip.resize(
                (max(1, int(w * scale)), max(1, int(h * scale))),
                Image.Resampling.LANCZOS,
            )
        for pr, pg, pb, pa in strip.getdata():
            sum_r += pr * pa
            sum_g += pg * pa
            sum_b += pb * pa
            sum_a += pa
    if sum_a <= 0:
        return (128, 128, 128)  # 中性灰兜底（与 text_palette._NEUTRAL_BG 同义）
    return (
        int(round(sum_r / sum_a)),
        int(round(sum_g / sum_a)),
        int(round(sum_b / sum_a)),
    )


def _resolve_phone_angle(app_box=None, layout=None, pi: int = 0) -> float:
    """解析机身倾斜角（PIL 约定，逆时针为正）——机身、辉光、突破人像共用的单一真源。

    优先级：app_box.angle（前端编辑器手动旋转，CSS 顺时针为正→取负对齐所见）
    优先于布局 phone_rotation(pi)；二者皆缺/非法/为 0 时返回 0.0（不旋转）。
    """
    app_angle = None
    if isinstance(app_box, dict) and app_box.get("angle") is not None:
        try:
            app_angle = float(app_box["angle"])
        except (TypeError, ValueError):
            app_angle = None
    if app_angle is not None:
        # CSS rotate 顺时针为正；PIL rotate 逆时针为正 → 取负对齐编辑器所见（与贴纸一致）。
        return -app_angle
    if layout is not None and hasattr(layout, "phone_rotation"):
        try:
            return float(layout.phone_rotation(pi))
        except Exception:  # noqa: BLE001
            return 0.0
    return 0.0


_PhoneGeom = namedtuple(
    "_PhoneGeom",
    "radius frame_offset white_w inner_off phone_w phone_h outer_radius black_radius",
)


def _phone_frame_geometry(target_w: int, target_h: int, frame_style) -> "_PhoneGeom":
    """由截图屏区尺寸 + frame_style 派生机身几何（辉光与机身 sprite 的单一真源）。

    纯几何、无副作用、不读画布：所有 int/round/max 语义与历史 _composite_app_layer_im
    内联计算逐字一致，故任何调用点复用它都不改像素。
    - frame_offset：机身外扩厚度，按 frame_style.width_scale 缩放（倍率 1 复刻历史）。
    - white_w：黑机身外的白描边宽（黑框 1/3，至少 1px）。
    - inner_off = 白边 + 黑框 = 截图屏区在 phone_body 内的左上偏移。
    """
    radius = max(24, int(target_w * 0.085))
    bezel_w = max(4, int(target_w * config.BEZEL_WIDTH_FRAC))
    metal_w = max(4, int(target_w * config.METAL_WIDTH_FRAC))
    frame_offset = max(2, int((bezel_w + metal_w) * frame_style.width_scale))
    white_w = max(1, round(frame_offset / 3))
    inner_off = frame_offset + white_w
    phone_w = target_w + inner_off * 2
    phone_h = target_h + inner_off * 2
    outer_radius = radius + inner_off       # 最外层白框圆角
    black_radius = radius + frame_offset    # 黑色机身圆角（往内缩 white_w）
    return _PhoneGeom(radius, frame_offset, white_w, inner_off, phone_w, phone_h, outer_radius, black_radius)


def _paint_rounded_rect(target: Image.Image, bbox, radius: int, solid_rgba, gradient) -> None:
    """在 target(RGBA) 上按 bbox+radius 画圆角矩形：gradient 为 None 走单色 solid_rgba，
    否则用竖直渐变（顶→底）+ 圆角 mask 贴入。

    gradient=((r,g,b),(r,g,b))=（顶色, 底色）。渐变按 bbox 自身高度铺满（顶=bbox 顶、底=bbox 底），
    圆角形状由与单色分支完全相同的 rounded_rectangle 调用产生（只是画到 L mask 上），故圆角
    像素与历史单色一致，几何零漂移。复用 text_effects 的竖直渐变工具，保持渐变口径统一。
    """
    if gradient is None:
        ImageDraw.Draw(target, "RGBA").rounded_rectangle(bbox, radius=radius, fill=solid_rgba)
        return
    from .text_effects.base import _vertical_gradient
    x0, y0, x1, y1 = (int(round(v)) for v in bbox)
    w = max(1, x1 - x0)
    h = max(1, y1 - y0)
    top_rgb, bot_rgb = gradient
    grad = _vertical_gradient((w, h), top_rgb, bot_rgb).convert("RGBA")
    mask = Image.new("L", (w, h), 0)
    # 局部坐标 (0,0,w,h) 画同一圆角矩形作 alpha 形状：相对全图坐标仅平移，圆角与单色分支等价。
    ImageDraw.Draw(mask).rounded_rectangle((0, 0, w, h), radius=radius, fill=255)
    target.paste(grad, (x0, y0), mask)


def _build_phone_sprite(
    app: Image.Image,
    target_wh: tuple[int, int],
    angle: float,
    frame_style,
    pi: int = 0,
    top_left: tuple[int, int] = (0, 0),
    *,
    app_src_path: str = "",
) -> tuple[Image.Image, tuple[int, int]]:
    """造一部手机的 RGBA 图层（描边框+机身+圆角截图+状态栏/灵动岛+按 angle 旋转），画布无关。

    从 _composite_app_layer_im 抽出的纯函数：入参全部显式、不读全局画布尺寸，供跨页渲染
    （plan 03）直接复用「算出一模一样的手机贴到别处」。

    入参：
      app       —— 已 resize 到 target_wh 的截图（RGBA）；本函数就地画状态栏遮罩并圆角化。
      target_wh —— 截图屏区像素尺寸 (target_w, target_h)，机身几何据此派生。
      angle     —— 机身倾斜角（PIL 约定，见 _resolve_phone_angle）；abs<1e-6 视为不旋转。
      frame_style —— 机身颜色 + 厚度倍率（FrameStyle）。
      pi        —— 调色序号（本函数不直接消费，保留以对齐调用形态 / 供后续扩展）。
      top_left  —— 未旋转时 phone_body 左上角在目标画布上的坐标 (px, py)。
      app_src_path —— 仅供原生灵动岛路径判定，与历史一致。

    返回 (sprite, (paste_x, paste_y))：
      未旋转 → sprite 即正放机身，坐标 == top_left；
      旋转   → sprite 为 expand 旋转后的图层，坐标为绕机身中心旋转后的左上角。
    调用方据 angle 选合成算子（未旋转 paste(mask)、旋转 alpha_composite），与历史像素一致。
    """
    target_w, target_h = target_wh
    px, py = top_left

    geom = _phone_frame_geometry(target_w, target_h, frame_style)
    inner_off = geom.inner_off
    white_w = geom.white_w
    phone_w, phone_h = geom.phone_w, geom.phone_h
    outer_radius = geom.outer_radius
    black_radius = geom.black_radius
    radius = geom.radius

    # 动态采样截图左上角的背景色以决定状态栏底色
    sample_pixel = app.getpixel((max(0, min(10, target_w - 1)), max(0, min(10, target_h - 1))))
    r, g, b = sample_pixel[:3]
    bg_color = (r, g, b, 255)

    # 根据背景亮度动态决定状态栏文字和图标颜色（浅色背景用深色字，深色背景用浅色字）
    brightness = 0.299 * r + 0.587 * g + 0.114 * b
    is_light_bg = brightness > 150
    sb_text_color = (0, 0, 0, 220) if is_light_bg else (255, 255, 255, 220)
    sb_dim_color = (0, 0, 0, 80) if is_light_bg else (255, 255, 255, 80)

    has_di = _has_native_dynamic_island(app, app_src_path)

    if not has_di:
        app_draw = ImageDraw.Draw(app)
        # 将遮罩高度提升至 5.5% 以完整覆盖原生灵动岛（原生灵动岛高度约为 5.1%），并采用纯色完全遮罩以消除渐变带来的边缘残留线
        status_bar_h = int(target_h * 0.055)
        app_draw.rectangle([(0, 0), (target_w, status_bar_h)], fill=bg_color)

    app = _rounded_rgba(app, radius)

    phone_body = Image.new("RGBA", (phone_w, phone_h), (0, 0, 0, 0))
    p_draw = ImageDraw.Draw(phone_body, "RGBA")

    # 先绘制最外层描边框，再在内侧 white_w 处绘制黑色机身，
    # 二者圆角同心（outer_radius = black_radius + white_w），描边厚度均匀。
    # 描边/机身色由 frame_style 决定；有对应竖直渐变字段时走渐变绘制（圆角几何不变），
    # 无则回退单色 border_rgba / body_rgba（历史行为，像素一致）。
    _paint_rounded_rect(
        phone_body, (0, 0, phone_w, phone_h), outer_radius,
        frame_style.border_rgba, getattr(frame_style, "border_gradient", None),
    )
    _paint_rounded_rect(
        phone_body, (white_w, white_w, phone_w - white_w, phone_h - white_w), black_radius,
        frame_style.body_rgba, getattr(frame_style, "body_gradient", None),
    )

    phone_body.paste(app, (inner_off, inner_off), app)

    if not has_di:
        di_w = int(target_w * 0.28)
        di_h = max(24, int(target_h * 0.023))
        di_x = (phone_w - di_w) // 2
        di_y = inner_off + int(target_h * 0.011)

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

        time_x = inner_off + int(target_w * 0.06)
        time_y_pos = sb_baseline_y - sb_font_size // 2 - 1
        p_draw.text((time_x, time_y_pos), time_str, fill=sb_text_color, font=time_font)

        icon_group_r = phone_w - inner_off - int(target_w * 0.06)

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

    # 手机倾斜（设计 §7.1 / A 方案）：旋转 phone_body，按原中心点 (cx, cy) 居中贴回。
    # 未旋转直接返回正放机身 + top_left；旋转则 expand 后按机身中心重算左上角。
    if abs(angle) < 1e-6:
        return phone_body, (px, py)
    rotated = phone_body.rotate(
        angle, expand=True, resample=Image.Resampling.BICUBIC,
    )
    cx = px + phone_w / 2
    cy = py + phone_h / 2
    rx = int(round(cx - rotated.width / 2))
    ry = int(round(cy - rotated.height / 2))
    return rotated, (rx, ry)


def _composite_app_layer(canvas_path: str, app_shot_path: str, pi: int = 0, layout=None, app_box=None) -> tuple[int, int, int, int] | None:
    """薄包装：开 canvas/app 文件 → _composite_app_layer_im → 存盘。"""
    with Image.open(canvas_path) as cim:
        canvas = cim.convert("RGBA")
    with Image.open(app_shot_path) as sim:
        app = sim.convert("RGBA")
    canvas, frame = _composite_app_layer_im(canvas, app, pi=pi, layout=layout, app_box=app_box, app_src_path=app_shot_path)
    canvas.convert("RGB").save(canvas_path)
    return frame


def _composite_app_layer_im(canvas: Image.Image, app: Image.Image, pi: int = 0, layout=None, app_box=None, app_src_path: str = "", frame_style=None, wrap_axes=(), wrap_period=None) -> tuple[Image.Image, tuple[int, int, int, int] | None]:
    """内存版：在 canvas（RGBA）上贴 app 截图框，返回 (canvas, frame)。不读写文件。

    app_src_path 仅用于原生灵动岛判定（路径名含 simulator/screenshot 时直判），
    与历史 _composite_app_layer 一致；缺省则纯按像素/尺寸判定。

    frame_style：FrameStyle=机身颜色+厚度倍率；None=回退默认预设（黑色细边框）；
    字符串 "auto"=跟随背景，采样框四周背景主色后按「和谐同系」挑预设。仅作用于本
    函数的机身绘制，不改布局几何真源。
    """
    from .frame_style import get_frame_style, pick_frame_style_id_by_bg, AUTO_FRAME_STYLE_ID
    # frame_style 可为 FrameStyle / None / "auto"。"auto" 延到拿到框几何后按背景像素解析（见下）。
    auto_frame = (frame_style == AUTO_FRAME_STYLE_ID)
    if frame_style is None:
        frame_style = get_frame_style(None)
    canvas = canvas.convert("RGBA")
    app = app.convert("RGBA")

    cw, ch = canvas.size
    aw, ah = app.size
    x, y, target_w, target_h = _app_box_to_xywh(app_box, cw, ch, aw, ah)
    if target_w is None:
        # app_box 缺省/非法/越界 → 回落默认布局，像素与历史一致
        x, y, target_w, target_h = _calc_app_frame(canvas.size, app.size, layout=layout)
    app = app.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # 「自动（跟随背景）」：此刻 canvas 仍是纯背景（辉光/机身尚未合成），采样框四周一圈背景主色，
    # 挑一个和谐同系且对比足够的预设。margin 取最厚机身（width_scale=1.0）的 inner_off，
    # 保证采样带落在框外背景上而非将来的机身区。解析后 frame_style 变为具体 FrameStyle，
    # 后续绘制逻辑完全复用（像素与显式选同一预设时一致）。
    if auto_frame:
        _bezel = max(4, int(target_w * config.BEZEL_WIDTH_FRAC))
        _metal = max(4, int(target_w * config.METAL_WIDTH_FRAC))
        _full_off = max(2, _bezel + _metal)
        _margin = _full_off + max(1, round(_full_off / 3))  # frame_offset + white_w（满厚）
        _bg_rgb = _sample_frame_surround(canvas, x, y, target_w, target_h, _margin)
        frame_style = get_frame_style(pick_frame_style_id_by_bg(_bg_rgb))
    
    # 手机倾斜角度（设计 §7.1 / A 方案）：优先级见 _resolve_phone_angle：app_box.angle
    # 优先于布局 phone_rotation(pi)；二者皆缺/为 0 时不旋转，产物像素级不变。
    angle = _resolve_phone_angle(app_box, layout, pi)

    # 辉光 + 机身 sprite 的绘制抽成可复用块（跨页延伸的接收页共用同一块，保像素一致）。
    # 环绕出血不裁截图再重画：在完整手机 sprite 已旋转的同一几何上，按画布周期贴副本。
    # 这样一部手机从底部出去，会在顶部以连续的截面回来；x/y 同开时角落也成立。
    # 非法轴静默忽略，空元组走单次调用，历史像素保持不变。
    # 调用方没单独传轴时，用布局预设上的 wrap_axes（如下拉里的「底部溢出·顶部接回」）。
    if not wrap_axes and layout is not None:
        spec_axes = getattr(getattr(layout, "spec", None), "wrap_axes", ()) or ()
        if spec_axes:
            wrap_axes = spec_axes
    axes = {str(axis).lower() for axis in (wrap_axes or ())}
    try:
        period_w, period_h = (int(v) for v in wrap_period)
    except (TypeError, ValueError):
        period_w, period_h = cw, ch
    period_w = period_w if period_w > 0 else cw
    period_h = period_h if period_h > 0 else ch
    # 足够覆盖任意一侧出血，且不依赖手机正放：旋转后的 bbox 最大不超过原宽高之和。
    span = target_w + target_h + 2 * max(target_w, target_h) * 0.08
    nx = max(1, math.ceil(span / period_w)) if "x" in axes else 0
    ny = max(1, math.ceil(span / period_h)) if "y" in axes else 0
    x_offsets = tuple(i * period_w for i in range(-nx, nx + 1)) if nx else (0,)
    y_offsets = tuple(i * period_h for i in range(-ny, ny + 1)) if ny else (0,)
    for dx in x_offsets:
        for dy in y_offsets:
            _draw_phone_with_glow_im(
                canvas, app.copy(), x + dx, y + dy, target_w, target_h, angle, frame_style,
                pi=pi, app_src_path=app_src_path,
            )
    return canvas, (x, y, target_w, target_h)


def _draw_phone_with_glow_im(
    canvas: Image.Image,
    app: Image.Image,
    x: int,
    y: int,
    target_w: int,
    target_h: int,
    angle: float,
    frame_style,
    pi: int = 0,
    app_src_path: str = "",
) -> Image.Image:
    """在 canvas 上按显式几何画「辉光 + 机身 sprite」，就地改并返回 canvas。

    从 _composite_app_layer_im 抽出的可复用块：入参全部显式，供跨页延伸接收页
    （_composite_prev_extend_im）用「上一页几何」在本页画布上重画同一部手机的越界半边。

    约定：
      - frame_style 必须已解析为 FrameStyle（不接受 "auto" 哨兵；auto 的按背景选框在
        调用方 _composite_app_layer_im 里先解析）。
      - app 须已 resize 到 (target_w, target_h)（_build_phone_sprite 会就地画状态栏遮罩）。
      - (x, y) 是截图屏区左上在 canvas 上的坐标，可为负（越界部分由 PIL 自动裁）。
    所有 int/round 语义与历史 _composite_app_layer_im 内联逐字一致，故既有路径像素零回归。
    """
    # 机身几何（描边/机身厚度、圆角、phone_w/h）由 target 屏区尺寸 + frame_style 派生。
    # 与辉光、机身 sprite 共用同一真源，避免两处各算一遍导致漂移。
    geom = _phone_frame_geometry(target_w, target_h, frame_style)
    phone_w, phone_h = geom.phone_w, geom.phone_h
    radius = geom.radius
    outer_radius = geom.outer_radius
    # 未旋转时 phone_body 左上角在画布上的坐标（截图屏区左上 (x,y) 往外缩 inner_off）。
    px = x - geom.inner_off
    py = y - geom.inner_off

    # 旋转中心（画布坐标）：未旋转时 phone_body 左上角在 (px, py)，中心即 (cx, cy)。
    cx = px + phone_w / 2
    cy = py + phone_h / 2

    # 辉光：画在与 canvas 同尺寸的缓冲上，随机身绕同一中心 (cx, cy) 旋转后合成。
    # 辉光模糊/裁剪本质与画布尺寸耦合（溢出画布的部分被裁掉再模糊），故保留内联，
    # 不并入画布无关的 _build_phone_sprite；机身 sprite 才是可跨页复用的单元。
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
        radius=outer_radius - 2,
        fill=(0, 0, 0, 0)
    )
    # 辉光跟随机身倾斜：绕同一中心 (cx, cy) 旋转同一角度后再合成。
    # glow 与 canvas 同尺寸，故绕画布内的 (cx, cy) 旋转即可保持与机身对齐。
    if abs(angle) >= 1e-6:
        glow = glow.rotate(
            angle, resample=Image.Resampling.BICUBIC,
            center=(cx, cy),
        )
    canvas.alpha_composite(glow)

    # 造机身 sprite（描边+机身+圆角截图+状态栏+按 angle 旋转），返回 (sprite, 粘贴左上角)。
    sprite, (sx, sy) = _build_phone_sprite(
        app, (target_w, target_h), angle, frame_style, pi=pi,
        top_left=(px, py), app_src_path=app_src_path,
    )
    # 合成算子与历史逐字一致：未旋转走 paste(mask)（sprite 尺寸==phone_w/h，坐标==(px,py)）；
    # 旋转走 alpha_composite（sprite 为 expand 旋转后的图层，坐标为绕中心重算的左上角）。
    if abs(angle) < 1e-6:
        canvas.paste(sprite, (sx, sy), sprite)
    else:
        canvas.alpha_composite(sprite, (sx, sy))

    return canvas


def _composite_prev_extend_im(
    canvas: Image.Image,
    prev_app: Image.Image,
    prev_layout,
    pi: int = 0,
    prev_page_index: int = 1,
    prev_app_src_path: str = "",
    frame_style=None,
) -> Image.Image:
    """跨页延伸「接收页」左缘重建上一页那部右溢手机的右半（方案 B），就地改并返回 canvas。

    并发安全：不读上一页产物文件，只用「上一页截图 prev_app + 上一页布局 prev_layout」纯算
    重建上一页手机的几何与 sprite——同一截图 + 同一布局 → 同一 sprite。接收页把它整体左移
    一个画布宽（x_prev - cw）贴出，左半越界由 PIL 自动裁，只露右半，与上一页右溢半边互补。

    入参：
      canvas       —— 接收页画布（RGBA），已归一化到 CANVAS 尺寸。
      prev_app     —— 上一页截图（RGBA/RGB，会转 RGBA），本函数不改原图（copy 后 resize）。
      prev_layout  —— 上一页延伸布局对象（phone_extends_next=True）。
      pi           —— 调色序号，用于辉光颜色（应与上一页一致，接收页复用同 variant 的 pi）。
      prev_page_index —— 上一页页索引，供 phone_rotation(pi) 取上一页所用倾斜角。
      prev_app_src_path —— 上一页截图源路径，仅供原生灵动岛判定。
      frame_style  —— FrameStyle / None / "auto"；"auto" 按接收页画布左缘背景解析（与主路径同源）。

    返回就地改后的 canvas。上一页布局非延伸（phone_extends_next 非真）时不动画布、直接返回。
    """
    from .frame_style import get_frame_style, pick_frame_style_id_by_bg, AUTO_FRAME_STYLE_ID
    from .layouts import resolve_extend_receive_geometry

    # 仅当上一页布局确为「向下一页延伸」时才进入；否则视为误配，安全返回不动画布。
    if not getattr(prev_layout, "phone_extends_next", False):
        return canvas

    canvas = canvas.convert("RGBA")
    prev_app = prev_app.convert("RGBA")
    cw, ch = canvas.size

    # 纯算重建上一页手机几何（上一页自身画布坐标）+ 倾斜角。
    geo = resolve_extend_receive_geometry(
        prev_layout, (cw, ch), prev_app.size, prev_page_index=prev_page_index,
    )
    x_prev, y_prev, target_w, target_h = geo["frame"]
    angle = geo["angle"]

    # 接收页坐标：整体左移一个画布宽，左半越界自动裁，只露右半接续上一页右溢半边。
    x = x_prev - cw
    y = y_prev

    prev_app = prev_app.resize((target_w, target_h), Image.Resampling.LANCZOS)

    # frame_style 解析：与主路径同源。"auto" 按「接收页画布」上手机所在带的背景像素挑框；
    # 采样点用接收页实际 (x, y)（可为负，_sample_frame_surround 越界自动裁）。
    auto_frame = (frame_style == AUTO_FRAME_STYLE_ID)
    if frame_style is None:
        frame_style = get_frame_style(None)
    if auto_frame:
        _bezel = max(4, int(target_w * config.BEZEL_WIDTH_FRAC))
        _metal = max(4, int(target_w * config.METAL_WIDTH_FRAC))
        _full_off = max(2, _bezel + _metal)
        _margin = _full_off + max(1, round(_full_off / 3))
        _bg_rgb = _sample_frame_surround(canvas, x, y, target_w, target_h, _margin)
        frame_style = get_frame_style(pick_frame_style_id_by_bg(_bg_rgb))

    # 复用与主路径同一块辉光 + 机身绘制，保证接续半边与上一页右半像素一致。
    _draw_phone_with_glow_im(
        canvas, prev_app, x, y, target_w, target_h, angle, frame_style,
        pi=pi, app_src_path=prev_app_src_path,
    )
    return canvas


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


def _matte_to_transparent(img: Image.Image, top_frac: float | None = None) -> Image.Image:
    """白底/不透明模特图 → 透明背景 RGBA。抠图主线与模特工坊共用的单一真相源。

    - 已带有意义 alpha（gpt-image 透明产出）：直接 preserve，不重复抠图。
    - 白底：按 config.MATTING_BACKEND 决策——
        "rembg" = BiRefNet 真抠图（软发丝边），未装 / 下载失败 / 推理异常时回退 BFS；
        其他（默认 "bfs"）= 纯 PIL 洪水填充去白底，零依赖、确定性。

    半图抠图（top_frac）：只对上半（整图高度的这一比例）去背景，下半原样保留。缺省
    None 时读 config.MATTING_TOP_FRAC；0/None/越界 = 关闭，整张抠图（行为不变）。仅 rembg
    路径支持——bfs 回退不做半图（洪水填充本就与底色相关，语义不同）。

    契约：进出都是 PIL.Image，输出 RGBA。任何 rembg 异常都被吞掉回退 BFS，绝不让
    抠图失败中断出图。core.model_gen._flatten_to_transparent 与 _prepare_corner_model
    都委托到这里，保证主线与模特工坊的去背景行为完全一致。
    """
    import logging

    logger = logging.getLogger(__name__)

    if top_frac is None:
        top_frac = getattr(config, "MATTING_TOP_FRAC", 0) or 0

    img = img.convert("RGBA")
    if _has_meaningful_alpha(img):
        return img
    if config.MATTING_BACKEND == "rembg":
        try:
            from core.matting import cutout
            return cutout(img, top_frac=top_frac)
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
    """薄包装：开画布文件 → _paste_corner_model_im → 存盘。"""
    with Image.open(image_path) as base_im:
        base = base_im.convert("RGBA")
    base = _paste_corner_model_im(
        base, model_path, pi=pi, use_white_removal=use_white_removal,
        layout=layout, preserve_alpha=preserve_alpha, model_spec=model_spec,
    )
    base.convert("RGB").save(image_path)


def _paste_corner_model_im(
    base: Image.Image,
    model_path: str,
    pi: int = 0,
    use_white_removal: bool = True,
    layout=None,
    preserve_alpha: bool = False,
    model_spec=None,
    safe_fit: bool = False,
) -> Image.Image:
    """内存版：在 base（RGBA）右下角（或 model_spec 指定位）贴模特，返回 base。

    model_path 是持久化模特图层文件，仍按需读取/抠图（带缓存）。画布不读写文件。

    safe_fit（plan 70）：仅用于「AI 模特不可用、回退直贴库存原图」这条兜底路径。
    库存图多为竖构图人像、手臂横向范围大，按常规右溢出几何贴入会切手。开启后对
    「非自由定位」路径做保护——若模特宽超出画布可用宽度则等比缩到留边可容，并把
    水平落点钳到画布内（留最小边距），保证整体（含手臂横向范围）不出血。
    不改自由定位（is_free）与常规 AI 分支，保编辑器所见即所得与 baseline 零漂移。
    """
    base = base.convert("RGBA")
    model = _prepare_corner_model(
        model_path, use_white_removal=use_white_removal, preserve_alpha=preserve_alpha,
    )

    bw, bh = base.size
    is_free = model_spec is not None and getattr(model_spec, "is_free", False)
    if is_free:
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

    # 兜底安全适配：只作用于非自由定位路径，把过宽的库存原图等比缩到画布留边内。
    safe_margin = 0
    if safe_fit and not is_free:
        safe_margin = max(1, int(bw * 0.03))
        avail_w = max(1, bw - 2 * safe_margin)
        if target_w > avail_w:
            target_h = max(1, int(target_h * avail_w / target_w))
            target_w = avail_w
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

    # 兜底安全适配：把水平落点钳回画布内并留最小边距（此时 target_w 已 <= 可用宽）。
    if safe_fit and not is_free:
        x = max(safe_margin, min(x, bw - target_w - safe_margin))

    base_glow = Image.new("RGBA", base.size, (0, 0, 0, 0))
    base_glow.paste(glow_halo, (x + shadow_offset_x, y + shadow_offset_y), glow_halo)
    base.alpha_composite(base_glow)
    base.paste(model, (x, y), model)
    return base


def _breakout_box_on_canvas(
    box_px: tuple[float, float, float, float],
    shot_size: tuple[int, int],
    app_frame: tuple[int, int, int, int],
) -> tuple[float, float, float]:
    """把 VLM 给的**原始截图**框坐标映射到**最终大画布**坐标（纯算术，无 PIL 依赖）。

    截图被 _composite_app_layer_im 缩放贴到画布屏区 app_frame=(ax, ay, target_w, target_h)
    （inner_off 内偏移后的屏幕区，不含机身黑边）。box_px 是原始截图像素坐标，
    shot_size=(aw, ah) 是原始截图尺寸。

    返回 (box_cx, box_bottom, box_h_canvas)：内嵌框在画布上的水平中心、底边 y、框高。
    """
    x0, y0, x1, y1 = box_px
    aw, ah = shot_size
    ax, ay, target_w, target_h = app_frame
    sx = target_w / aw
    sy = target_h / ah
    box_cx = ax + (x0 + x1) / 2 * sx
    box_bottom = ay + y1 * sy
    box_h_canvas = (y1 - y0) * sy
    return box_cx, box_bottom, box_h_canvas


def _paste_breakout_model_im(
    canvas: Image.Image,
    model_path: str,
    box_px: tuple[float, float, float, float],
    shot_size: tuple[int, int],
    app_frame: tuple[int, int, int, int],
    overshoot: float = BREAKOUT_OVERSHOOT,
    angle: float = 0.0,
    h_align: str = "center",
    scale_mul: float = 1.0,
) -> Image.Image:
    """把半身透明人像按「框底对齐 + 水平居中 + 顶部冲出 overshoot」叠到画布（选项 B）。

    - 抠图/裁白复用 _prepare_corner_model（半身 AI 图默认 use_white_removal）。
    - 用 _breakout_box_on_canvas 拿到内嵌框在画布上的 (box_cx, box_bottom, box_h_canvas)。
    - 人像目标高 person_h = box_h_canvas / (1-overshoot)，宽按人像**原始宽高比**推导（不变形）。
    - 落点：底边 = box_bottom（paste_y = box_bottom - person_h），水平中心 = box_cx。
    - 允许 paste_y 为负 / paste_x 越界（可越机身边框，PIL paste 自动裁掉画布外部分）。

    h_align：left/center/right，在框宽范围内水平平移人像落点（center=0，逐像素零回归）。
    scale_mul：在算出的人像高/宽上统一再乘该系数（等比缩放不变形），1.0 时零回归。

    angle（PIL 约定，逆时针为正）：机身倾斜时人像随机身一起倾斜。_breakout_box_on_canvas
    给的落点是**未旋转**屏区坐标，故先在整幅透明层上把人像按正放落点摆好，再绕**机身旋转中心**
    （屏区中心 cx=ax+target_w/2、cy=ay+target_h/2，与 _composite_app_layer_im 里 inner_off
    相消后的中心一致）旋转同一角度——与辉光跟随机身的做法（同一层同一中心同一角度）一致，
    保证人像姿态与锚点都贴合斜置的框。angle≈0 时走直贴分支，像素与历史一致（零回归）。
    """
    canvas = canvas.convert("RGBA")
    model = _prepare_corner_model(model_path, use_white_removal=True)

    box_cx, box_bottom, box_h_canvas = _breakout_box_on_canvas(box_px, shot_size, app_frame)

    denom = max(1e-6, 1.0 - overshoot)
    # scale_mul 在算出的高上统一再乘（宽按原始宽高比随之等比缩放），1.0 时逐像素零回归。
    person_h = max(1, int(round(box_h_canvas / denom * scale_mul)))
    person_w = max(1, int(round(model.width * person_h / model.height)))
    model = model.resize((person_w, person_h), Image.Resampling.LANCZOS)

    # h_align 偏移量以内嵌框宽为基准（平移语义与框对齐，不随人像宽变）。
    _bx0, _by0, _bx1, _by1 = box_px
    _aw, _ah = shot_size
    _ax0, _ay0, _atw, _ath = app_frame
    box_w_canvas = max(1, int(round((_bx1 - _bx0) * (_atw / _aw))))
    h_offset = _breakout_h_align_offset(h_align, box_w_canvas)
    paste_x = int(round(box_cx - person_w / 2)) + h_offset
    paste_y = int(round(box_bottom - person_h))

    if abs(angle) < 1e-6:
        canvas.paste(model, (paste_x, paste_y), model)
        return canvas

    # 机身倾斜：在整幅透明层摆好正放人像后，绕屏区中心旋转同一角度再合成（同辉光）。
    ax, ay, target_w, target_h = app_frame
    cx = ax + target_w / 2
    cy = ay + target_h / 2
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(model, (paste_x, paste_y), model)
    layer = layer.rotate(
        angle, resample=Image.Resampling.BICUBIC, center=(cx, cy),
    )
    canvas.alpha_composite(layer)
    return canvas


def _breakout_single_geometry(
    box_px: tuple[float, float, float, float],
    shot_size: tuple[int, int],
    app_frame: tuple[int, int, int, int],
    top_frac: float = BREAKOUT_SINGLE_TOP_FRAC,
) -> tuple[float, float, float, float, float]:
    """单图突破式内嵌的落点几何（纯算术，无 PIL 依赖，便于单测）。

    单张人像图里，从顶部往下 top_frac 处的那条水平线对应「内嵌框顶边」：
    - 上半（0~top_frac）= 冲出框顶的透明人像区；
    - 下半（top_frac~1）= 保留场景、恰好铺满内嵌框的不透明区。

    复用 _breakout_box_on_canvas 拿到内嵌框在画布上的 (box_cx, box_bottom, box_h_canvas)。
    推导：
      person_h = box_h_canvas / (1 - top_frac)  # 下半 = box_h_canvas 恰好盖框，上半冲出
      box_top  = box_bottom - box_h_canvas
      paste_y  = box_bottom - person_h          # 人像底边对齐框底

    返回 (box_cx, box_top, box_bottom, box_h_canvas, person_h)。
    """
    box_cx, box_bottom, box_h_canvas = _breakout_box_on_canvas(box_px, shot_size, app_frame)
    denom = max(1e-6, 1.0 - top_frac)
    person_h = box_h_canvas / denom
    box_top = box_bottom - box_h_canvas
    return box_cx, box_top, box_bottom, box_h_canvas, person_h


def _paste_breakout_single_im(
    canvas: Image.Image,
    model_path: str,
    box_px: tuple[float, float, float, float],
    shot_size: tuple[int, int],
    app_frame: tuple[int, int, int, int],
    top_frac: float = BREAKOUT_SINGLE_TOP_FRAC,
    angle: float = 0.0,
    h_align: str = "center",
    scale_mul: float = 1.0,
) -> Image.Image:
    """把**单图**突破式内嵌人像叠到画布（一张图 = 上半透明冲出 + 下半场景铺满框）。

    与 _paste_breakout_model_im 的关键差异：
    - 人像**已由上游做过半图抠图**（上半透明、下半不透明场景），本函数**不再抠图**，
      也不走 _prepare_corner_model 的 getbbox 整裁（那会破坏「框顶线」比例基准）——
      直接 Image.open 读 RGBA 保留其 alpha。
    - 下半是不透明场景，需 cover 盖住整个内嵌框，且套与框一致的圆角遮罩，
      使方角不戳出内嵌框圆角（框边不漏截图原图）。

    几何用 _breakout_single_geometry 拿高度/落点，宽度用**真实内嵌框宽** box_w_canvas
    （不再用生成图 9:16 比例推的人像宽当框宽，否则框偏方时下半盖不满 / 溢出）。人像按
    COVER 缩放到 (box_w_canvas × person_h)：等比放大不变形、水平居中裁切、垂直裁切量按
    top_frac 反推，使「框顶线」始终精确落在框顶；底边对齐 box_bottom、水平中心对齐 box_cx。

    h_align：left/center/right，在框宽范围内水平平移人像落点（center=0，逐像素零回归）。
    scale_mul：在几何算出的人像高/宽上统一再乘该系数（等比缩放不变形），1.0 时零回归。

    angle：机身倾斜时整体绕屏区中心旋转同一角度（同 _paste_breakout_model_im / 辉光）；
    angle≈0 走直贴分支，像素与历史直贴一致。
    """
    canvas = canvas.convert("RGBA")
    model = Image.open(model_path).convert("RGBA")

    box_cx, box_top, box_bottom, box_h_canvas, person_h_f = _breakout_single_geometry(
        box_px, shot_size, app_frame, top_frac,
    )
    # scale_mul 在几何算出的高上统一再乘（宽随之等比缩放），1.0 时逐像素零回归。
    person_h = max(1, int(round(person_h_f * scale_mul)))
    # 宽度 = 真实内嵌框宽（不再用生成图比例推）。box_w_canvas 由 box_px 映射到画布：
    # 与 _breakout_box_on_canvas 同源的水平缩放，保证下半恰好盖满框宽。
    x0, _y0, x1, _y1 = box_px
    aw, _ah = shot_size
    _ax, _ay, target_w, _target_h = app_frame
    box_w_canvas = max(1, int(round((x1 - x0) * (target_w / aw))))
    # 盖框宽随 scale_mul 等比缩放（与 person_h 同系数，保持不变形）。h_align 偏移量以
    # 未缩放框宽为基准（平移语义与框对齐，不随缩放而变）。
    person_w = max(1, int(round(box_w_canvas * scale_mul)))

    # COVER：把人像等比缩放到「宽 >= person_w 且高 >= person_h」，再裁到
    # (person_w × person_h)。等比不变形；水平居中裁。垂直裁切量按 top_frac 反推——
    # 缩放后「框顶线」在 top_frac*scaled_h 处，裁完要落在 top_frac*person_h，故从
    # top_frac*(scaled_h - person_h) 起裁，保住「框顶线」精确对齐（不因盖宽而漂移）。
    scale = max(person_w / model.width, person_h / model.height)
    scaled_w = max(person_w, int(round(model.width * scale)))
    scaled_h = max(person_h, int(round(model.height * scale)))
    model = model.resize((scaled_w, scaled_h), Image.Resampling.LANCZOS)
    crop_x = (scaled_w - person_w) // 2
    crop_y = int(round(top_frac * (scaled_h - person_h)))
    model = model.crop((crop_x, crop_y, crop_x + person_w, crop_y + person_h))

    # 下半盖框区：人像从 top_frac 处到底边这一段，恰好铺满内嵌框。对这段套圆角遮罩，
    # 使方角不戳出内嵌框圆角。上半（冲出区）保持人像自身 alpha 不额外裁切。
    lower_top = int(round(person_h * top_frac))
    lower_h = person_h - lower_top
    if lower_h > 0:
        radius = max(8, int(min(box_w_canvas, box_h_canvas) * 0.06))
        rmask = Image.new("L", (person_w, lower_h), 0)
        ImageDraw.Draw(rmask).rounded_rectangle(
            (0, 0, person_w - 1, lower_h - 1), radius=radius, fill=255,
        )
        # 把下半原 alpha 与圆角遮罩相乘，只裁下半的方角。
        lower = model.crop((0, lower_top, person_w, person_h))
        cur_alpha = lower.split()[3]
        new_alpha = Image.new("L", lower.size, 0)
        new_alpha.paste(cur_alpha, mask=rmask)
        lower.putalpha(new_alpha)
        model.paste(lower, (0, lower_top))

    h_offset = _breakout_h_align_offset(h_align, box_w_canvas)
    paste_x = int(round(box_cx - person_w / 2)) + h_offset
    paste_y = int(round(box_bottom - person_h))

    if abs(angle) < 1e-6:
        canvas.paste(model, (paste_x, paste_y), model)
        return canvas

    ax, ay, target_w, target_h = app_frame
    cx = ax + target_w / 2
    cy = ay + target_h / 2
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(model, (paste_x, paste_y), model)
    layer = layer.rotate(
        angle, resample=Image.Resampling.BICUBIC, center=(cx, cy),
    )
    canvas.alpha_composite(layer)
    return canvas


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


def _remove_solid_background(img: Image.Image, tolerance: int = 60) -> Image.Image:
    """泛化的纯色背景抠图：采样四角主色作 key，从边缘泛洪把相近色置透明。

    用于 AI 生成的贴纸图（要求纯色 chroma-key 绿底）。与 _remove_white_background
    同结构（边缘 BFS + 防边缘残留二次清理），区别在于 key 颜色由四角采样得出而非写死白，
    故对绿/洋红/任意纯色底都稳。tolerance 是与 key 的曼哈顿距离阈值。
    """
    img = img.convert("RGBA")
    w, h = img.size
    if w < 2 or h < 2:
        return img
    pix = img.load()

    # 四角各取一像素，按出现的「主色」当 key（多数表决，避免某角恰好压住主体）。
    corners = [pix[0, 0], pix[w - 1, 0], pix[0, h - 1], pix[w - 1, h - 1]]
    from collections import Counter
    key = Counter((c[0], c[1], c[2]) for c in corners).most_common(1)[0][0]
    kr, kg, kb = key

    def is_bg_pixel(px: int, py: int) -> bool:
        r, g, b, _ = pix[px, py]
        return abs(r - kr) + abs(g - kg) + abs(b - kb) <= tolerance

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

    bg_pixels: list[tuple[int, int]] = []
    while q:
        cx, cy = q.popleft()
        bg_pixels.append((cx, cy))
        for nx, ny in ((cx + 1, cy), (cx - 1, cy), (cx, cy + 1), (cx, cy - 1)):
            if 0 <= nx < w and 0 <= ny < h and (nx, ny) not in visited and is_bg_pixel(nx, ny):
                visited.add((nx, ny))
                q.append((nx, ny))

    for (bx, by) in bg_pixels:
        r, g, b, _ = pix[bx, by]
        pix[bx, by] = (r, g, b, 0)

    # 防边缘残留：把仍贴着透明区、且明显偏向 key 色的像素也清掉（去绿边/色溢出）。
    edge_tol = tolerance + 40
    for _ in range(2):
        to_clear = []
        for y in range(h):
            for x in range(w):
                r, g, b, a = pix[x, y]
                if a == 0:
                    continue
                touches_transparent = False
                for nx, ny in ((x + 1, y), (x - 1, y), (x, y + 1), (x, y - 1)):
                    if 0 <= nx < w and 0 <= ny < h and pix[nx, ny][3] == 0:
                        touches_transparent = True
                        break
                if touches_transparent and (
                    abs(r - kr) + abs(g - kg) + abs(b - kb) <= edge_tol
                ):
                    to_clear.append((x, y))
        if not to_clear:
            break
        for cx, cy in to_clear:
            r, g, b, _ = pix[cx, cy]
            pix[cx, cy] = (r, g, b, 0)

    # 清封闭孤岛：镂空前景（如围成一圈的花边/胸针）孔洞里露出的背景色，被前景
    # 完全包围、连不到图像外缘，边缘泛洪进不去而整片残留。这里全局扫一遍，把任何
    # 仍不透明、且颜色就是 key 色（距 key ≤ tolerance）的像素也清掉——不依赖连通性。
    # 用与泛洪同一个 tolerance，只清明显是背景 key 的像素；真前景（宝石等距 key 远）不受影响。
    for y in range(h):
        for x in range(w):
            r, g, b, a = pix[x, y]
            if a and abs(r - kr) + abs(g - kg) + abs(b - kb) <= tolerance:
                pix[x, y] = (r, g, b, 0)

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
# 落点定完后把贴纸整体夹回画布内时，四边保留的最小边距（占画布短边比例）。
# 0.0 = 贴边不留白；调大则贴纸更往画布内收。可按需微调。
STICKER_CLAMP_MARGIN_FRAC = 0.0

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

# 围绕截图四周的悬浮槽位：左/右/上/下各两点。顺序交错排列（左→右→上→下），
# 让相邻贴纸落在不同边，环绕一圈而非挤在同侧。
_THEME_STICKER_SLOTS = (
    "left_top", "right_top", "top_left", "bottom_right",
    "left_bottom", "right_bottom", "top_right", "bottom_left",
)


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
    return _pick_pair_from_list(
        _sticker_candidate_types(product, page, ai_theme), variant, page_idx,
    )


def _sticker_candidate_types(
    product: dict,
    page: dict,
    ai_theme: dict | None = None,
) -> list[str]:
    """汇总该图的候选贴纸类型（去重、有序、至少含 star）。

    优先 LLM theme_stickers；否则从 intro/type/标题/theme_decorations 关键词匹配。
    供随机选型 pick_random_sticker_types 与旧 pair 选型共用。
    """
    allowed = set(THEME_STICKER_TYPES)
    raw_stickers = (ai_theme or {}).get("theme_stickers")
    if isinstance(raw_stickers, list):
        picked: list[str] = []
        for item in raw_stickers:
            t = _normalize_sticker_type(str(item))
            if t and t in allowed and t not in picked:
                picked.append(t)
        if picked:
            if "star" not in picked:
                picked.append("star")
            return picked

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
    return unique


def pick_random_sticker_types(
    product: dict,
    page: dict,
    variant: int,
    ai_theme: dict | None = None,
    rng=None,
) -> list[str]:
    """随机选 2-3 个贴纸类型（按用户要求：数量随机、不设上限由编辑器新增）。

    候选取自 _sticker_candidate_types；候选不足时用 star 补足到至少 2 个。
    rng 可注入（测试用），缺省用模块级 random。
    """
    import random as _random
    rng = rng or _random
    candidates = _sticker_candidate_types(product, page, ai_theme)
    n = rng.choice([2, 3])
    if len(candidates) >= n:
        # 保序随机抽 n 个（保留候选优先级的同时引入随机性）。
        picked = candidates[:1] + rng.sample(candidates[1:], n - 1) if len(candidates) > 1 else candidates[:n]
        picked = picked[:n]
    else:
        picked = list(candidates)
        while len(picked) < n:
            picked.append("star")
    return picked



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


def pick_random_sticker_subjects(
    product: dict,
    page: dict,
    variant: int,
    ai_theme: dict | None = None,
    rng=None,
) -> list[dict]:
    """随机选 2-3 个贴纸主体（{subject, label}），主体为自由文本（可主题相关）。

    优先用 LLM 主题主体 ai_theme["theme_stickers"]（[{subject,label}, ...]）；
    缺失/不足时用预设类型（star 等）的英文主体兜底补足。rng 可注入（测试用）。
    """
    import random as _random
    rng = rng or _random

    subjects: list[dict] = []
    seen: set[str] = set()
    raw = (ai_theme or {}).get("theme_stickers")
    if isinstance(raw, list):
        for item in raw:
            if isinstance(item, dict) and item.get("subject"):
                subj = str(item["subject"]).strip()
                label = str(item.get("label") or subj).strip()
            elif isinstance(item, str):  # 兼容老格式（type id 字符串）
                subj, label = _preset_subject(item)
            else:
                continue
            key = subj.lower()
            if subj and key not in seen:
                seen.add(key)
                subjects.append({"subject": subj, "label": label})

    n = rng.choice([2, 3])
    if len(subjects) >= n:
        # 保序随机抽 n 个（保留主题优先级的同时引入随机性）。
        picked = (subjects[:1] + rng.sample(subjects[1:], n - 1)
                  if len(subjects) > 1 else subjects[:n])
        picked = picked[:n]
    else:
        picked = list(subjects)
        while len(picked) < n:
            picked.append({"subject": "a glossy sparkle star", "label": "星星"})
    return picked


def _preset_subject(type_id: str) -> tuple[str, str]:
    """预设 type id → (英文主体, 中文标签)，供老格式/兜底用。"""
    labels = {
        "lipstick": "口红", "coffee": "咖啡", "cloud": "云朵", "note": "便签",
        "hanger": "衣架", "heart": "爱心", "star": "星星",
    }
    from .sticker_gen import resolve_subject
    tid = (type_id or "star").strip().lower()
    return resolve_subject(tid), labels.get(tid, tid)


def compute_initial_sticker_specs(
    subjects: list,
    canvas_w: int,
    canvas_h: int,
    app_frame: tuple[int, int, int, int] | None,
    variant: int,
    page_idx: int,
    layout=None,
    start_index: int = 0,
    model_present: bool = True,
    product_id: str | None = None,
    stem: str | None = None,
    model_box: tuple[float, float, float, float] | None = None,
    headline_box: tuple[float, float, float, float] | None = None,
    clamp_margin_frac: float = STICKER_CLAMP_MARGIN_FRAC,
    occupied_centers: list[tuple[float, float]] | None = None,
) -> list[dict]:
    """为 N 个贴纸算初始位置/大小（*_frac 相对画布），按落点模型取四角候选。

    位置取自 layout.sticker_center_slots（四角候选中心：每角先试边框角，遇越界/压模特/
    压标题则退到该竖边 1/3 点；中心落在左/右竖边上，空白边侧两角优先、上下优先）。
    model_box/headline_box（画布绝对 (x0,y0,x1,y1)，可选）透传给回退判断；缺省时只按
    「角落越界即退」。落点定完后按 clamp_margin_frac 把贴纸整体夹回画布内（尽量不出血）。
    落点分配：每个候选角**最多放一张**，按优先级依次领取「未占用且在画布内」的角；
    领不到（候选被占满或全越界）→ 该张**不贴**（从结果中省略，不再环绕叠放）。
    occupied_centers（画布绝对中心，可选）：已有贴纸各占离它最近的候选角，供编辑器
    新增贴纸时避开已贴位置——已有贴纸在的角不再复用。
    倒斜布局（phone_rotation≠0）时把每个中心绕手机中心旋转同角度，并把该角度（CSS 顺时针
    约定，取负对齐编辑器/机身）写入 spec.angle。

    中心落点换算成左上角存 x_frac/y_frac（中心 - target 半宽高）；target_h 用贴纸真实
    宽高比（sh/sw）而非 sz，避免细长贴纸 y 跑偏——product_id/stem 齐全时读取每张贴纸
    图层原始尺寸算真实高；读不到则按正方形（sz）估算。

    subjects 为 [{subject, label}, ...]（自由主体）或 [type_id str, ...]（兼容老格式）。
    返回 [{index, subject, label, x_frac, y_frac, w_frac, angle}, ...]。index 从
    start_index 起递增（供编辑器新增贴纸时续号）。所有 *_frac 相对归一化画布。
    """
    if app_frame:
        ax, ay, aw, ah = app_frame
    else:
        ax, ay, aw = int(canvas_w * 0.12), int(canvas_h * 0.22), int(canvas_w * 0.76)
        ah = int(canvas_h * 0.72)

    sz = max(72, int(aw * 0.18 * STICKER_SIZE_SCALE))
    from .layouts import get_layout, rotate_point_around
    from .prompt_builder import resolve_palette_index
    lay = layout if layout is not None else get_layout(None)
    centers = lay.sticker_center_slots(
        (ax, ay, aw, ah), (canvas_w, canvas_h), model_present=model_present,
        sticker_size=sz, model_box=model_box, headline_box=headline_box,
    )
    if not centers:  # 防御：布局返回空时回落屏区中心，避免取模除零
        centers = [(ax + aw // 2, ay + ah // 2)]

    # 倒斜跟随：手机旋转角（布局 phone_rotation，PIL 逆时针为正）。合成用 pi=resolve_palette_index(variant)
    # 作参数；旋转中心 = 屏区中心 (ax+aw/2, ay+ah/2)（机身外框对称，中心与边框宽度无关）。
    tilt = 0.0
    if hasattr(lay, "phone_rotation"):
        try:
            tilt = float(lay.phone_rotation(resolve_palette_index(variant)))
        except Exception:  # noqa: BLE001
            tilt = 0.0
    phone_cx, phone_cy = ax + aw / 2.0, ay + ah / 2.0

    def _rotated(i: int) -> tuple[float, float]:
        """候选下标 i 的中心（倒斜后）。"""
        cx, cy = centers[i]
        if abs(tilt) > 1e-6:
            cx, cy = rotate_point_around((cx, cy), (phone_cx, phone_cy), tilt)
        return cx, cy

    def _in_canvas(cx: float, cy: float) -> bool:
        return 0 <= cx < canvas_w and 0 <= cy < canvas_h

    def _claim(used: set[int]) -> tuple[float, float] | None:
        """按候选顺序领取第一个「未占用且在画布内」的角；无可用返回 None（该张不贴）。"""
        for i in range(len(centers)):
            if i in used:
                continue
            cx, cy = _rotated(i)
            if _in_canvas(cx, cy):
                used.add(i)
                return cx, cy
        return None

    from . import layers_store as _ls

    def _sticker_ar(idx: int) -> float:
        """读取贴纸图层原始 sh/sw；读不到（无图层/未提供 pid/stem）回落 1.0（正方形）。"""
        if not (product_id and stem):
            return 1.0
        try:
            layer = _ls.sticker_path(product_id, stem, idx)
            if not layer.exists():
                return 1.0
            with Image.open(layer) as _st:
                sw, sh = _st.size
            if sw >= 1 and sh >= 1:
                return sh / sw
        except OSError:
            return 1.0
        return 1.0

    # 预占用：已有贴纸各自吃掉离它最近的候选角（编辑器新增贴纸时传入其中心，
    # 避免新贴纸落到已被占的角上）。每个已有贴纸最多占一个候选。
    used_centers: set[int] = set()
    for ocx, ocy in (occupied_centers or []):
        best_i, best_d = None, None
        for i in range(len(centers)):
            if i in used_centers:
                continue
            rcx, rcy = _rotated(i)
            d = (rcx - ocx) ** 2 + (rcy - ocy) ** 2
            if best_d is None or d < best_d:
                best_i, best_d = i, d
        if best_i is not None:
            used_centers.add(best_i)

    specs: list[dict] = []
    for n, item in enumerate(subjects):
        if isinstance(item, dict):
            subject = str(item.get("subject") or "").strip()
            label = str(item.get("label") or subject).strip()
        else:  # 老格式：type id 字符串
            subject, label = _preset_subject(str(item))
        idx = start_index + n
        claimed = _claim(used_centers)
        if claimed is None:
            # 没有可用落点（候选被占满或全越界）→ 该张不贴，跳过。
            continue
        cx, cy = claimed
        # target 尺寸：宽 = sz，高按贴纸真实宽高比（sh/sw），与合成阶段一致，避免细长贴纸 y 跑偏。
        target_w = sz
        target_h = max(1, int(target_w * _sticker_ar(idx)))
        # 中心 → 左上角。
        px = cx - target_w / 2.0
        py = cy - target_h / 2.0
        # 落点定完后把贴纸整体夹回画布内（尽量不出画布），四边留 clamp_margin。
        # 贴纸比画布还大时不夹（无解），仅在能放下时收边。倒斜按轴对齐盒近似处理。
        margin = clamp_margin_frac * min(canvas_w, canvas_h)
        if target_w + 2 * margin <= canvas_w:
            px = min(max(px, margin), canvas_w - target_w - margin)
        if target_h + 2 * margin <= canvas_h:
            py = min(max(py, margin), canvas_h - target_h - margin)
        # 倒斜时把 CSS 顺时针角写入 spec（合成/编辑器取负对齐 PIL 逆时针）。
        spec_angle = -tilt if abs(tilt) > 1e-6 else 0
        specs.append({
            "index": idx,
            "subject": subject,
            "label": label,
            "x_frac": px / canvas_w,
            "y_frac": py / canvas_h,
            "w_frac": sz / canvas_w,
            "angle": spec_angle,
        })
    return specs


def sticker_box_from_dims(canvas_w: int, canvas_h: int, sw: int, sh: int,
                          spec: dict) -> dict | None:
    """单张贴纸的编辑器框几何：给定画布尺寸 + 贴纸图原始尺寸 + spec，返回带宽高比的框。

    与 _composite_sticker_layers 同款几何（宽 = w_frac*画布宽，高按贴纸原始宽高比推），
    供 GET /api/recompose/stickers 给前端编辑器做拖拽框初值，保证所见即所得。
    """
    if sw < 1 or sh < 1 or canvas_w < 1 or canvas_h < 1:
        return None
    return {
        "index": spec.get("index"),
        "type": spec.get("type"),
        "subject": spec.get("subject"),
        "label": spec.get("label") or spec.get("subject") or spec.get("type"),
        "x_frac": float(spec.get("x_frac", 0.0)),
        "y_frac": float(spec.get("y_frac", 0.0)),
        "w_frac": float(spec.get("w_frac", 0.1)),
        "angle": float(spec.get("angle", 0) or 0),
        "sticker_ar": sh / sw,
    }


def _composite_sticker_layers(
    image_path: str,
    product_id: str,
    stem: str,
    stickers: list[dict],
) -> None:
    """薄包装：开画布文件 → _composite_sticker_layers_im → 存盘。"""
    with Image.open(image_path) as im:
        base = im.convert("RGBA")
    base, changed = _composite_sticker_layers_im(base, product_id, stem, stickers)
    if changed:
        base.convert("RGB").save(image_path)


def _composite_sticker_layers_im(
    base: Image.Image,
    product_id: str,
    stem: str,
    stickers: list[dict],
) -> tuple[Image.Image, bool]:
    """内存版：在 base（RGBA）上按 spec 贴各贴纸图层，返回 (base, changed)。

    替代旧的代码手绘 _overlay_foreground_elements：贴纸现由 AI 生图 + 抠图产出，
    本函数只负责按 spec 几何贴入。缺图层/非法 spec 跳过该张。贴纸图层文件按需读取。
    """
    from . import layers_store as ls

    base = base.convert("RGBA")
    valid = [s for s in (stickers or []) if isinstance(s, dict) and s.get("index") is not None]
    if not valid:
        return base, False

    bw, bh = base.size

    changed = False
    for s in valid:
        layer = ls.sticker_path(product_id, stem, int(s["index"]))
        if not layer.exists():
            continue
        try:
            with Image.open(layer) as st_im:
                sticker = st_im.convert("RGBA")
        except OSError:
            continue
        sw, sh = sticker.size
        if sw < 1 or sh < 1:
            continue
        target_w = max(1, int(float(s.get("w_frac", 0.1)) * bw))
        target_h = max(1, int(target_w * sh / sw))
        sticker = sticker.resize((target_w, target_h), Image.Resampling.LANCZOS)
        # 左上角（未旋转框）。旋转绕框中心，保持中心不动。
        px = int(float(s.get("x_frac", 0.0)) * bw)
        py = int(float(s.get("y_frac", 0.0)) * bh)
        angle = float(s.get("angle", 0) or 0)
        if abs(angle) > 0.01:
            cx, cy = px + target_w / 2, py + target_h / 2
            # CSS rotate 顺时针为正；PIL rotate 逆时针为正 → 取负对齐编辑器所见。
            sticker = sticker.rotate(-angle, expand=True, resample=Image.Resampling.BICUBIC)
            px = int(cx - sticker.width / 2)
            py = int(cy - sticker.height / 2)
        # 无阴影：直接按 alpha 贴入（贴纸本身已是抠好的透明 PNG）。
        # 出界策略：贴纸（旋转/缩放后）与画布有交集就 alpha_composite——PIL 原生支持负 dest
        # 与右/下溢出，自动裁掉画布外部分（部分出界→保留并裁剪）。仅完全无交集才跳过，
        # 避免旧守卫 `0<=px<width` 把「本该被裁一部分」错误升级成「整张丢弃」。
        sw2, sh2 = sticker.size
        if px + sw2 > 0 and px < base.width and py + sh2 > 0 and py < base.height:
            base.alpha_composite(sticker, dest=(px, py))
            changed = True

    return base, changed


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
    sticker_specs: list[dict] | None = None,
    product_id: str | None = None,
    stem: str | None = None,
    app_box=None,
    headline: dict | None = None,
    frame_style=None,
    breakout_model_path: str | None = None,
    breakout_box_px: tuple[float, float, float, float] | None = None,
    breakout_shot_size: tuple[int, int] | None = None,
    breakout_single_path: str | None = None,
    breakout_overshoot: float = BREAKOUT_OVERSHOOT,
    breakout_h_align: str = "center",
    breakout_scale_mul: float = 1.0,
    prev_extend: dict | None = None,
) -> None:
    """合成持久化图层到 image_path。

    headline（可选）：{title, style}。给定且 title 非空时，在同一张
    内存画布上叠加标题文案再存盘，免去调用方再开/存一次文件（recompose 提速关键）。
    accent 由 pi 推导、app_size 由 app_layer 推导，与历史 add_headline 调用等价。

    prev_extend（可选，跨页延伸方案 B 接收页专用）：
      {"shot": 上一页截图路径, "layout": 上一页延伸布局对象, "page_index": 上一页页索引}。
      给定且齐全时，在贴本页自身手机之前先把上一页那部右溢手机的右半在左缘纯算重建贴出
      （见 _composite_prev_extend_im），本页手机/模特/贴纸/标题再叠在其上。
      None（默认）= 不进延伸接收分支，全程零回归。
    """
    from .prompt_builder import resolve_palette_index
    from .layouts import get_layout
    if layout is None:
        layout = get_layout(None)
    pi = resolve_palette_index(variant)

    # 全内存管线：归一化 → 贴截图 → 贴模特 → 贴纸 全程持有一张 RGBA 画布，
    # 只在最后一次性 convert RGB 存盘，避免每步重复 decode/encode 整张 3.6MP PNG。
    # 像素与逐步存盘版逐像素一致（中间 PNG 无损、画布始终不透明）。
    with Image.open(image_path) as _im:
        canvas = _normalize_canvas_im(_im).convert("RGBA")

    # 完全自定义模板的逃生通道：若布局自行接管合成，直接返回。
    # base.compose 恒返回 False 且不读 image_path；canvas 入 ctx 供未来自定义布局复用。
    ctx = {
        "image_path": image_path,
        "canvas": canvas,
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

    # 跨页延伸接收（方案 B）：在贴本页自身手机之前，先把上一页那部右溢手机的右半在左缘
    # 纯算重建贴出。放在最前面，让本页手机/模特/贴纸/标题都叠在接续半边之上。
    # prev_extend 缺省/不齐/上一页布局非延伸 → 不触发，零回归。
    if prev_extend:
        _pe_shot = prev_extend.get("shot")
        _pe_layout = prev_extend.get("layout")
        if (
            _pe_shot and _pe_layout is not None
            and getattr(_pe_layout, "phone_extends_next", False)
            and Path(_pe_shot).exists()
        ):
            try:
                with Image.open(_pe_shot) as _pe_im:
                    _pe_app = _pe_im.convert("RGBA")
                canvas = _composite_prev_extend_im(
                    canvas, _pe_app, _pe_layout, pi=pi,
                    prev_page_index=int(prev_extend.get("page_index", 1)),
                    prev_app_src_path=_pe_shot, frame_style=frame_style,
                )
            except Exception as ee:  # noqa: BLE001
                import logging
                logging.getLogger(__name__).warning(
                    f"跨页延伸接续贴附失败（仅合成本页内容）: {type(ee).__name__}: {ee}"
                )

    app_frame = None
    if app_layer_path and Path(app_layer_path).exists():
        with Image.open(app_layer_path) as _ash:
            app = _ash.convert("RGBA")
        canvas, app_frame = _composite_app_layer_im(canvas, app, pi=pi, layout=layout, app_box=app_box, app_src_path=app_layer_path, frame_style=frame_style)
    if force_corner_overlay:
        import logging
        logger = logging.getLogger(__name__)
        if model_is_user_upload and model_ref and Path(model_ref).exists():
            logger.info(f"使用本地上传人物图直接贴入右下角（保留 alpha，不抠图）: {Path(model_ref).name}")
            canvas = _paste_corner_model_im(canvas, model_ref, pi=pi, preserve_alpha=True, layout=layout, model_spec=model_spec)
        elif corner_model_path and Path(corner_model_path).exists():
            # AI 模特：优先复用已抠好的 __model_crop.png 缓存（BFS/rembg 产物），
            # 缓存命中即直接 preserve_alpha 贴入，跳过每次 ~2s 的重抠图（recompose 卡顿根源）。
            # 缓存随 __model.png 的 mtime 失效，结果与现场抠图像素一致。
            cut_path = None
            if product_id and stem:
                from . import layers_store as ls
                crop_dst = ls.model_crop_path(product_id, stem)
                if ensure_model_crop_preview(corner_model_path, crop_dst,
                                             model_is_user_upload=False) is not None:
                    cut_path = str(crop_dst)
            if cut_path:
                logger.info(f"使用 AI 模特抠图缓存贴入右下角（跳过重抠图）: {Path(cut_path).name}")
                canvas = _paste_corner_model_im(canvas, cut_path, pi=pi, preserve_alpha=True, layout=layout, model_spec=model_spec)
            else:
                logger.info(f"使用 AI 生成主题模特贴入右下角: {Path(corner_model_path).name}")
                canvas = _paste_corner_model_im(canvas, corner_model_path, pi=pi, use_white_removal=True, layout=layout, model_spec=model_spec)
        elif model_ref and Path(model_ref).exists():
            # 回退库存 model_ref：与 AI 模特分支统一走 _matte_to_transparent
            # （rembg 软发丝边→BFS 回退），与「模特调整」编辑器同源，消除出图毛糙、
            # 编辑器干净的不一致。仅用户上传透明 PNG 才 preserve_alpha 直贴。
            logger.info("AI 模特不可用，回退使用原始 model_ref + 统一抠图（_matte_to_transparent）")
            canvas = _paste_corner_model_im(canvas, model_ref, pi=pi, use_white_removal=True, layout=layout, model_spec=model_spec, safe_fit=True)

    # 突破式内嵌半身人像（阶段一）：三者齐全时把半身人像按「框底对齐 + 水平居中 +
    # 顶部冲出」叠到最终画布——放在角落模特之后、贴纸之前。突破与角落模特互斥（上游
    # 已保证 force_corner_overlay=False），三者全 None 时该段不触发（零回归）。
    if (
        breakout_model_path
        and breakout_box_px is not None
        and breakout_shot_size is not None
        and app_frame is not None
        and Path(breakout_model_path).exists()
    ):
        try:
            # 机身倾斜角与 _composite_app_layer_im 同源解析，保证人像与斜置的框同角同心。
            breakout_angle = _resolve_phone_angle(app_box, layout, pi)
            _ov, _ha, _sm = _clamp_breakout_params(
                breakout_overshoot, breakout_h_align, breakout_scale_mul,
            )
            canvas = _paste_breakout_model_im(
                canvas, breakout_model_path, breakout_box_px,
                breakout_shot_size, app_frame, overshoot=_ov, angle=breakout_angle,
                h_align=_ha, scale_mul=_sm,
            )
        except Exception as be:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning(
                f"突破式半身人像叠加失败（仅保留框内场景）: {type(be).__name__}: {be}"
            )

    # 突破式内嵌单图人像（阶段一，默认路径）：一张图 = 上半去背透明冲出框顶 + 下半场景
    # 铺满框内。与上面两图路径的 _paste_breakout_model_im 互斥（上游同一时刻只有一条
    # 路径提供数据），三者全 None 时该段不触发（零回归）。
    elif (
        breakout_single_path
        and breakout_box_px is not None
        and breakout_shot_size is not None
        and app_frame is not None
        and Path(breakout_single_path).exists()
    ):
        try:
            breakout_angle = _resolve_phone_angle(app_box, layout, pi)
            _ov, _ha, _sm = _clamp_breakout_params(
                breakout_overshoot, breakout_h_align, breakout_scale_mul,
            )
            canvas = _paste_breakout_single_im(
                canvas, breakout_single_path, breakout_box_px,
                breakout_shot_size, app_frame, top_frac=_ov, angle=breakout_angle,
                h_align=_ha, scale_mul=_sm,
            )
        except Exception as be:  # noqa: BLE001
            import logging
            logging.getLogger(__name__).warning(
                f"突破式单图人像叠加失败（仅保留框内截图）: {type(be).__name__}: {be}"
            )

    # 贴纸：优先用 AI 生图图层（sticker_specs + product_id/stem 齐全）；
    # 否则保持无贴纸（旧手绘路径已废弃）。show_stickers=False 时全隐藏。
    if show_stickers and sticker_specs and product_id and stem:
        canvas, _ = _composite_sticker_layers_im(canvas, product_id, stem, sticker_specs)

    # 标题文案（可选）：在同一张内存画布上叠加，避免调用方再开/存一次整图。
    if headline and (headline.get("title") or "").strip():
        from .prompt_builder import PALETTE_ACCENTS
        import text_overlay as _to
        accent = PALETTE_ACCENTS[pi % len(PALETTE_ACCENTS)]
        app_size = None
        if app_layer_path and Path(app_layer_path).exists():
            try:
                with Image.open(app_layer_path) as _a:
                    app_size = _a.size
            except Exception:  # noqa: BLE001
                app_size = None
        canvas = _to.add_headline_im(
            canvas, headline["title"], accent_rgb=accent,
            layout_obj=layout, app_size=app_size,
            style=headline.get("style"),
        )

    # 末尾一次性存盘（整条管线唯一一次 PNG 编码）。
    canvas.convert("RGB").save(image_path)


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
