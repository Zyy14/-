"""步骤2 的薄封装：把 pack 的 phone 姿态转成 core 的叠手机入参并合成。

单向依赖 core，纯内存、不读写文件。核心是把 pack 里以人话描述的手机姿态
（anchor / tilt / top_frac / height_frac）翻译成 `_composite_app_layer_im`
能吃的归一化 `app_box`（x_frac / y_frac / w_frac / angle），几何零方差。

两条几何入口（都只折算、不新增摆位假设）：
  - `phone_cfg_to_app_box`：老路，pack 姿态字段 → app_box（含 angle=tilt）。
  - `geom_to_app_box`：新路，`resolve_layout` 产出的画布绝对像素 frame → app_box
    （不给 angle，倾斜角交给 layout.phone_rotation），使手机与标题共用同一份几何。
"""
from __future__ import annotations

import math

from PIL import Image

from core.image_utils import _build_phone_sprite, _composite_app_layer_im


def phone_cfg_to_app_box(
    phone_cfg: dict,
    canvas_size: tuple[int, int],
    shot_size: tuple[int, int],
) -> dict:
    """把 pack 的 phone 姿态解析成归一化 app_box。

    - height_frac → 手机屏区高占画布高的比例；反推 w_frac（截图不变形，宽由高按原始
      宽高比 aw/ah 推回），与 `_app_box_to_xywh` 里 target_h = target_w*ah/aw 对偶。
    - 水平永远居中（pack 未给横向位，居中最稳）。
    - anchor：'bottom' 把手机底边对齐到 (top_frac+height_frac)*ch；否则 top_frac 直接作顶边。
    - tilt → angle（CSS 顺时针为正，与编辑器一致；core 内部再取负对齐 PIL）。
    纯几何、确定性：同入参恒等出参。
    """
    cw, ch = canvas_size
    aw, ah = shot_size
    top_frac = float(phone_cfg.get("top_frac", 0.0))
    height_frac = float(phone_cfg.get("height_frac", 0.6))
    anchor = str(phone_cfg.get("anchor", "top")).lower()
    tilt = float(phone_cfg.get("tilt", 0.0))

    # 由目标屏区高反推屏区宽，再折成 w_frac；复刻 core 侧的 int 截断以对齐像素。
    target_h = height_frac * ch
    target_w = target_h * aw / ah
    w_frac = target_w / cw

    tw = int(w_frac * cw)
    th = int(tw * ah / aw)  # core 实际会算出的屏区高，用于底部锚定

    x = (cw - tw) // 2
    x_frac = x / cw

    if anchor == "bottom":
        y = int((top_frac + height_frac) * ch) - th
    else:
        y = int(top_frac * ch)
    y_frac = y / ch

    return {
        "x_frac": x_frac,
        "y_frac": y_frac,
        "w_frac": w_frac,
        "angle": tilt,
    }


def _px_to_frac(px: int, total: int) -> float:
    """像素 → 归一化比例，且保证 core 侧 `int(frac * total)` 能还原回同一个像素。

    `_app_box_to_xywh` 用 `int()` 截断（向零取整），直接 px/total 的浮点误差可能让
    还原值差 1 像素（如 int(3/1284*1284) == 2）。补半像素后截断必回原值；负坐标
    （溢出布局的 y 可为负）向负方向补，以对齐 int() 的「向零截断」。
    """
    if total < 1:
        return 0.0
    return (px + (0.5 if px >= 0 else -0.5)) / total


def geom_to_app_box(geom: dict, canvas_size: tuple[int, int]) -> dict:
    """把 resolve_layout 的 `geom.frame`（画布绝对像素）折成归一化 app_box。

    与 phone_cfg_to_app_box 并列的第二条入口，区别在几何真源：这里的 frame 来自
    `core.layouts` 的**一次** app_frame 计算（与标题中心同源），本函数只做「像素 →
    比例」的无损折算，不再引入任何摆位假设。

    不产出 `angle`：让 core 的 `_resolve_phone_angle` 落到 `layout.phone_rotation`
    （调用方需把同一个 layout 传给 compose_phone），倾斜角同样只有布局这一个真源。

    还原精度：x / y / 宽为**精确**还原（_px_to_frac 的补半像素保证）。屏区高不精确
    —— app_box 无 h_frac 字段，core 恒按截图原始宽高比从 target_w 反推
    `int(target_w * ah/aw)`，而布局是反向从高推宽，两次截断方向不同，故实际屏高比
    frame 的 ah 小若干像素（量级 ≈ ah/aw + 1，1284x2778 画布配 1080x2340 截图实测差
    2px）。手机整体落点与宽度不受影响。
    """
    frame = (geom or {}).get("frame")
    if not isinstance(frame, (tuple, list)) or len(frame) != 4:
        raise ValueError(
            f"place_phone 的 geom 需含 4 元 frame=(ax, ay, aw, ah)，得到 {frame!r}"
        )
    try:
        ax, ay, aw, ah = (int(v) for v in frame)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"place_phone 的 geom.frame 必须是 4 个数字，得到 {frame!r}") from exc
    if aw < 1 or ah < 1:
        raise ValueError(f"place_phone 的 geom.frame 宽高须为正，得到 {frame!r}")

    cw, ch = canvas_size
    return {
        "x_frac": _px_to_frac(ax, cw),
        "y_frac": _px_to_frac(ay, ch),
        "w_frac": _px_to_frac(aw, cw),
    }


def compose_phone(
    bg_im: Image.Image,
    screenshot_im: Image.Image,
    phone_cfg: dict,
    *,
    app_box: dict | None = None,
    layout=None,
    wrap_period: tuple[int, int] | None = None,
) -> Image.Image:
    """在背景上叠好带机身/辉光的倾斜手机，返回 RGBA 图。纯内存，不落盘。

    bg_im 决定画布尺寸；screenshot_im 是手机屏内容；phone_cfg 是 pack 的 phone 段。

    app_box / layout 均缺省时行为与历史逐像素一致（app_box 由 phone_cfg 折算、
    倾斜角取 app_box.angle）。显式传入时：
      - app_box：直接用这份归一化几何（如 geom_to_app_box 的产出），不读 phone_cfg 姿态。
      - layout：透传给 core，使 app_box 未给 angle 时倾斜角落到 layout.phone_rotation。
    """
    canvas = bg_im.convert("RGBA")
    app = screenshot_im.convert("RGBA")
    if app_box is None:
        app_box = phone_cfg_to_app_box(phone_cfg, canvas.size, app.size)
    spec = getattr(layout, "spec", None)
    wrap_axes = getattr(spec, "wrap_axes", ())
    out, _frame = _composite_app_layer_im(
        canvas, app, app_box=app_box, layout=layout, wrap_axes=wrap_axes,
        wrap_period=wrap_period,
    )
    return out


def compose_ai_phone(
    bg_im: Image.Image,
    phone_im: Image.Image,
    phone_cfg: dict,
) -> Image.Image:
    """把（已抠成透明底的）手机图按几何叠到背景，返回 RGBA。纯内存不落盘。

    定位口径（对话定稿，像素级可控）：
      - scale：手机高占画布高的比例（默认 0.33，约 1/3）；宽按原图宽高比等比推回，不变形。
      - anchor：默认 "bottom-left"。手机**底边中点**对准该锚点角——'right' 贴右、否则贴左；
        'top' 贴顶、否则贴底。机身主体自然向画面内侧延伸。
      - rotate：平躺倾斜角（CSS 顺时针为正）。绕缩放框中心旋转、expand 保全整机，
        旋转后按新 bbox 反推左上角，使底边中点仍锚在原角。
      - offset_x / offset_y：锚定后再平移，按画布宽/高比例（正右 / 正下），微调用。
    出界部分（如底边中点贴在画布角、机身一半探出画布）由画布边界自然裁掉。
    """
    canvas = bg_im.convert("RGBA")
    phone = phone_im.convert("RGBA")
    cw, ch = canvas.size
    pw, ph = phone.size

    anchor = str(phone_cfg.get("anchor", "bottom-left")).lower()
    rotate = float(phone_cfg.get("rotate", 0.0))

    # 特殊机模的 AI 返回档位会随 provider 变化；target_size 可把最终贴回尺寸钉死。
    # 不给时保留历史 scale 语义。
    target_size = phone_cfg.get("target_size")
    if target_size is not None:
        if not isinstance(target_size, (list, tuple)) or len(target_size) != 2:
            raise ValueError("place_phone(ai) params.target_size 须为 [w, h]")
        try:
            sw, sh = int(target_size[0]), int(target_size[1])
        except (TypeError, ValueError) as e:
            raise ValueError("place_phone(ai) params.target_size 两项须为整数") from e
        if sw <= 0 or sh <= 0:
            raise ValueError("place_phone(ai) params.target_size 两项须为正整数")
    else:
        # 手机高 = scale * 画布高；宽按原图宽高比等比推回（不变形）。
        scale = float(phone_cfg.get("scale", 0.33))
        sh = max(1, round(scale * ch))
        sw = max(1, round(sh * pw / ph))
    scaled = phone.resize((sw, sh), Image.LANCZOS)

    # 绕缩放框中心旋转；expand 保全整机。旋转后整机 bbox 变大，记录中心以便反推。
    if rotate:
        # CSS 顺时针为正 → PIL rotate 逆时针为正，取负对齐。
        placed = scaled.rotate(-rotate, resample=Image.BICUBIC, expand=True)
    else:
        placed = scaled
    ppw, pph = placed.size

    # 锚点角坐标（底边中点要对准这里）。
    ax = cw if "right" in anchor else 0
    ay = 0 if "top" in anchor else ch

    # 「底边中点」在未旋转缩放图里的局部坐标是 (sw/2, sh)；旋转后该点随中心旋转。
    # 缩放框中心 (sw/2, sh/2) 旋转后落在 placed 的中心 (ppw/2, pph/2)。
    # 底边中点相对中心的偏移向量 (0, sh/2) 需按旋转角一起转，得到它在 placed 内的位置。
    rad = math.radians(rotate)  # CSS 顺时针为正；屏幕坐标 y 向下，顺时针即标准数学正向
    dx = -(sh / 2) * math.sin(rad)
    dy = (sh / 2) * math.cos(rad)
    bottom_mid_x = ppw / 2 + dx
    bottom_mid_y = pph / 2 + dy

    # 让 placed 内的底边中点对齐到锚点角：paste 左上角 = 锚点 - 底边中点局部坐标。
    # offset_x / offset_y：在锚定基础上再平移（按画布宽/高比例，正右/正下）。
    off_x = round(float(phone_cfg.get("offset_x", 0.0)) * cw)
    off_y = round(float(phone_cfg.get("offset_y", 0.0)) * ch)
    px = round(ax - bottom_mid_x) + off_x
    py = round(ay - bottom_mid_y) + off_y

    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.paste(placed, (px, py), placed)
    return Image.alpha_composite(canvas, layer)


def compose_foreground(
    bg_im: Image.Image,
    fg_im: Image.Image,
    *,
    fit: str = "cover",
    anchor: str = "center",
) -> Image.Image:
    """把（已抠成透明底的）整幅前景层按 alpha 叠到背景上，返回 RGBA。纯内存不落盘。

    与 `compose_ai_phone` 的区别：那个针对「单台手机」按 scale/anchor/rotate 摆位；这里
    前景已是整幅画布尺度的构图（扇形卡片 / 手捏卡片，由 AI 出、已抠绿），只需对齐尺寸后
    整幅叠上——摆位是前景自带的，本函数不再引入任何摆位假设。

    `fit="cover"`（默认）将 fg 等比铺满画布；`fit="width"` 则只按画布宽等比缩放，
    由 anchor（`top` / `bottom` / `center`）决定其在垂直方向的落点。后者适合竖向
    前景比画布更窄的情况，可保留完整主体而不强制裁边。

    背景**像素级保留**：fg 归一到目标坐标后再 `alpha_composite`——透明处透出原背景，
    不透明处覆盖，背景其余像素一动不动。
    """
    from .handlers._common import _fit_cover  # 延迟导入避开 handlers↔renderer 循环

    canvas = bg_im.convert("RGBA")
    fg = fg_im.convert("RGBA")
    if fit == "cover":
        if fg.size != canvas.size:
            fg = _fit_cover(fg, canvas.size)
        return Image.alpha_composite(canvas, fg)
    if fit != "width":
        raise ValueError("compose_foreground.fit 只能是 'cover' 或 'width'")

    scaled_h = max(1, round(fg.height * canvas.width / fg.width))
    scaled = fg.resize((canvas.width, scaled_h), Image.Resampling.LANCZOS)
    key = (anchor or "center").lower()
    y = 0 if "top" in key else canvas.height - scaled.height if "bottom" in key else (canvas.height - scaled.height) // 2
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    layer.alpha_composite(scaled, (0, y))
    return Image.alpha_composite(canvas, layer)


def split_sprites(
    fg_im: Image.Image,
    *,
    min_area_frac: float = 0.005,
    expect: int | None = None,
) -> list[Image.Image]:
    """把一张「透明底、含多个互不相连主体」的前景图切成若干独立 sprite，返回 RGBA 列表。

    配 `_chroma_key_green` 的产出用：抠绿后每张卡片各自是一块不透明连通域，这里用
    `scipy.ndimage.label` 求域、按 bbox 裁出单张卡，交给 `compose_cards` 逐张摆位。
    这样「AI 画什么」与「卡片摆在哪」彻底解耦——位置/间距/倾斜由 PIL 定，可精确调。

    - `min_area_frac`：小于全图该比例的域视为噪点丢弃（抠绿毛边、零散像素）。
    - `expect`：期望张数；实际多于它时按面积取最大的前 N 个（AI 偶尔多画碎块）。
    返回顺序按 bbox 中心 x 从左到右排序（与「左/中/右」直觉一致，调用方好对位）。
    确定性：同入参恒等出参。
    """
    import numpy as np
    from scipy import ndimage

    rgba = fg_im.convert("RGBA")
    alpha = np.asarray(rgba)[..., 3]
    solid = alpha > 16  # 阈值略高于 0，避开抗锯齿半透明毛边
    labeled, n = ndimage.label(solid)
    if n == 0:
        return []

    total = solid.shape[0] * solid.shape[1]
    boxes: list[tuple[int, tuple[int, int, int, int]]] = []
    for sl_y, sl_x in ndimage.find_objects(labeled):
        area = int(solid[sl_y, sl_x].sum())
        if area < min_area_frac * total:
            continue
        boxes.append((area, (sl_x.start, sl_y.start, sl_x.stop, sl_y.stop)))
    if not boxes:
        return []

    # 多于期望张数：按面积保留最大的前 N 个（丢掉 AI 多画的碎块）。
    if expect is not None and len(boxes) > expect:
        boxes.sort(key=lambda t: t[0], reverse=True)
        boxes = boxes[:expect]

    # 统一按 bbox 中心 x 从左到右返回。
    boxes.sort(key=lambda t: (t[1][0] + t[1][2]) / 2)
    return [rgba.crop(box) for _area, box in boxes]


def _card_shadow(
    sprite: Image.Image,
    *,
    blur: int,
    opacity: int,
    grow: int,
    color: tuple[int, int, int] = (0, 0, 0),
) -> Image.Image:
    """按卡片 alpha 形状生成一张模糊的暗色投影图，返回 RGBA（比 sprite 四边各大 pad）。

    取 sprite 自身 alpha 当形状（故旋转后的卡投影也跟着倾斜，天然贴合），可选 `grow`
    像素膨胀让投影比卡略大一圈，再高斯模糊出柔边。四周留 pad 画布避免模糊被裁硬边。
    """
    from PIL import ImageFilter

    pad = blur * 3 + grow + 2
    w, h = sprite.width + pad * 2, sprite.height + pad * 2
    alpha = sprite.convert("RGBA").getchannel("A")

    canvas_a = Image.new("L", (w, h), 0)
    canvas_a.paste(alpha, (pad, pad))
    if grow > 0:
        canvas_a = canvas_a.filter(ImageFilter.MaxFilter(grow * 2 + 1))
    canvas_a = canvas_a.filter(ImageFilter.GaussianBlur(blur))

    # 投影强度整体缩放到 opacity（0~255）
    canvas_a = canvas_a.point(lambda v: v * opacity // 255)

    shadow = Image.new("RGBA", (w, h), (*color, 0))
    shadow.putalpha(canvas_a)
    return shadow


def compose_cards(
    base_im: Image.Image,
    cards: list[Image.Image],
    centers: list[tuple[float, float]],
    angles: list[float],
    card_w_frac: float,
    *,
    card_w_fracs: list[float] | None = None,
    shadow: dict | None = None,
) -> Image.Image:
    """把若干卡片 sprite 按「归一化中心点 + 倾斜角 + 指定宽度」逐张叠到底图，返回 RGBA。

    与 `compose_foreground` 的分工：那个整幅叠上、摆位由 AI 自带；这里**摆位全由 PIL 决定**
    ——默认每张卡先等比缩到 `card_w_frac * 画布宽`；传入 `card_w_fracs` 时则逐张使用
    对应宽度（可实现递增/递减卡片序列），然后绕自身中心旋转
    （CSS 顺时针为正，与项目其余几何口径一致），再把旋转后的中心对齐到 `centers[i]`
    （x_frac / y_frac，相对画布宽高）。故卡片行的 Y、左右间距、压叠顺序都是可调数字。

    层叠顺序 = 列表顺序，**后画的压在前面**（调用方把最前那张放最后）。
    底图像素级保留：只在卡片不透明处覆盖。

    `shadow` 给定时给每张卡加投影（按卡自身 alpha 形状生成，旋转后自动跟着倾斜）：
      - `blur`（默认 18）：柔边模糊半径，按画布宽等比缩放的像素值。
      - `opacity`（默认 110）：投影最浓处 alpha（0~255）。
      - `color`（默认 [0,0,0]）：投影 RGB；可设为机模辉光同系色。
      - `offset`（默认 [6, 14]）：投影相对卡片的偏移 [dx, dy]，正右/正下。
      - `grow`（默认 2）：投影比卡片外扩的像素数，让边缘更饱满。
    投影**逐张紧跟在本卡之前绘制**，故后画的卡的投影会自然落在先画的卡上面，
    形成「中间卡投影压在左右卡上」的真实层次。
    """
    canvas = base_im.convert("RGBA")
    cw, ch = canvas.size
    widths = card_w_fracs if card_w_fracs is not None else [card_w_frac] * len(cards)
    if len(widths) != len(cards):
        raise ValueError(
            f"compose_cards 的 card_w_fracs 须与 cards 等长，实得 {len(widths)} != {len(cards)}"
        )
    if any(float(width) <= 0 for width in widths):
        raise ValueError("compose_cards 的卡片宽度比例必须全部大于 0")
    layer = Image.new("RGBA", canvas.size, (0, 0, 0, 0))

    sh_cfg = shadow or {}
    sh_on = bool(shadow)
    sh_blur = int(sh_cfg.get("blur", 18))
    sh_opacity = int(sh_cfg.get("opacity", 110))
    sh_dx, sh_dy = sh_cfg.get("offset", (6, 14))
    sh_grow = int(sh_cfg.get("grow", 2))
    raw_sh_color = sh_cfg.get("color", (0, 0, 0))
    if (not isinstance(raw_sh_color, (list, tuple)) or len(raw_sh_color) != 3
            or any(not isinstance(value, int) or isinstance(value, bool) or not 0 <= value <= 255
                   for value in raw_sh_color)):
        raise ValueError("compose_cards shadow.color 须为 3 个 0..255 整数")
    sh_color = tuple(raw_sh_color)

    for card, (cx_frac, cy_frac), angle, width_frac in zip(cards, centers, angles, widths):
        sprite = card.convert("RGBA")
        # 按模板宽度归一；默认统一宽度，也可逐卡指定以形成尺寸节奏。
        tw = max(1, round(float(width_frac) * cw))
        th = max(1, round(sprite.height * tw / sprite.width))
        sprite = sprite.resize((tw, th), Image.LANCZOS)
        if angle:
            # CSS 顺时针为正 → PIL rotate 逆时针为正，取负对齐。
            sprite = sprite.rotate(-angle, resample=Image.BICUBIC, expand=True)
        # 旋转后 bbox 变大；按新尺寸把中心对齐到目标中心点。
        px = round(cx_frac * cw - sprite.width / 2)
        py = round(cy_frac * ch - sprite.height / 2)

        # 先投影后卡本体：本卡的投影只压在**已画的**卡上，不会盖住自己。
        if sh_on and sh_blur >= 0 and sh_opacity > 0:
            shadow_im = _card_shadow(
                sprite, blur=sh_blur, opacity=sh_opacity, grow=sh_grow, color=sh_color,
            )
            # _card_shadow 四周留了 pad，贴图时减去 pad 才能与卡对位，再加偏移。
            pad = (shadow_im.width - sprite.width) // 2
            layer.alpha_composite(
                shadow_im, (px - pad + int(sh_dx), py - pad + int(sh_dy)),
            )

        layer.alpha_composite(sprite, (px, py))

    return Image.alpha_composite(canvas, layer)


def frame_screenshot(shot_im: Image.Image, frame_style) -> Image.Image:
    """给一张截图套上主工具流同款边框（圆角描边框 + 机身 + 状态栏/灵动岛），返回 RGBA。

    复用 core 的 `_build_phone_sprite`——上架图里截图呈现的就是它画的那套机身框，故此处
    与主工具流像素级一致，不另造描边逻辑。`angle=0` 出正放机身；机身几何由 `frame_style`
    的厚度倍率派生，比截图屏区略大一圈（描边 + 机身外扩），故产物尺寸 > 入参截图尺寸。

    纯内存、不落盘：截图先转 RGBA 交给 sprite（sprite 内部会就地画状态栏遮罩并圆角化）。
    """
    app = shot_im.convert("RGBA")
    sprite, _paste = _build_phone_sprite(
        app, app.size, angle=0.0, frame_style=frame_style, top_left=(0, 0),
    )
    return sprite


def overlay_bottom_mask(
    base_im: Image.Image,
    color: tuple[int, int, int],
    *,
    height_frac: float = 0.22,
    max_alpha: int = 200,
) -> Image.Image:
    """在成图底部叠一层竖直渐变的主题色蒙版（底边最浓、向上渐隐到全透明），返回 RGBA。

    确定性 PIL 合成，不走 AI：故四张图给同色即像素级一致、必然出现。渐变只作用 alpha，
    颜色恒为 `color`；底部 `height_frac` 高度带内 alpha 由底边的 `max_alpha` 线性降到顶端的 0。

    入参：
      base_im     —— 待叠蒙版的成图（任意模式，内部转 RGBA）。
      color       —— 蒙版颜色 (r,g,b)，一般取主题主色/强调色。
      height_frac —— 蒙版带高占画布高的比例（默认 0.22，落在设计的 20%~25%）。
      max_alpha   —— 底边最浓处 alpha（0~255）。
    """
    base = base_im.convert("RGBA")
    w, h = base.size
    band_h = max(1, int(h * height_frac))
    r, g, b = color

    # 构造 1×band_h 的竖直 alpha 渐变列（顶=0 全透明 → 底=max_alpha 最浓），再横向拉伸到整宽。
    grad = Image.new("L", (1, band_h))
    grad.putdata([int(round(max_alpha * i / max(1, band_h - 1))) for i in range(band_h)])
    alpha = grad.resize((w, band_h))

    mask_band = Image.new("RGBA", (w, band_h), (r, g, b, 0))
    mask_band.putalpha(alpha)

    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    overlay.paste(mask_band, (0, h - band_h), mask_band)
    return Image.alpha_composite(base, overlay)
