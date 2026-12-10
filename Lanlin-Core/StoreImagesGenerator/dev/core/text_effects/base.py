"""文字效果内核的几何层与协议（text_effects 重构地基）。

把「文字放哪、长啥样、每个字形在哪」从 text_overlay 的过程式渲染里抽出来，做成
一个可被各种声明式效果（描边/发光/阴影/装饰…）复用的只读几何对象 Geometry，
再配一个 Effect 协议 + 调色板 + 语义化 z 段常量，让效果只描述「画什么」而不关心
「在哪、多大、怎么居中底对齐」。

约定：
- 本模块只依赖 PIL + 标准库 + core.fonts / core.text_style，**不** import image_utils，
  避免与合成层形成硬依赖（与 core.layouts / core.text_style 的纯净约定一致）。
- 排版逻辑（分行 / 字号 / 居中 / 底对齐 / block 整句缩放）逐字沿用 text_overlay，
  保证几何与既有渲染口径一致。
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from core.fonts import get_font_candidates
from core.text_style import readable_on_white

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------- 语义化 z 段
# 效果 handler 返回 (z, RGBA层)，render_text_layer 按 z 升序 alpha_composite。
# 这些常量给「同类效果落在哪一档」一个约定俗成的默认，效果可在此基础上微调（如 z-1）。
Z_BG_DECOR = -30   # 背景装饰（文字块后方的形状/光斑）
Z_GLOW = -10       # 外发光（垫在描边/填充之下）
Z_SHADOW = -5      # 文字阴影
Z_STROKE = 10      # 描边环
Z_FILL = 20        # 文字填充（纯色 / 渐变）
Z_FG_DECOR = 30    # 前景装饰（盖在文字之上的高光/贴花）


# ---------------------------------------------------------------- 渲染工具
# 复刻 text_overlay 的竖直渐变 / 错切工具，供 fill 效果与默认渲染复用，保持像素口径一致。

def _vertical_gradient(size, top_rgb, bottom_rgb) -> "Image.Image":
    """生成竖直线性渐变 RGBA 图（顶→底），alpha 全 255（透明度交给 mask 控制）。

    与 text_overlay._vertical_gradient 逐像素一致：先做 1px 宽竖条渐变再水平拉伸。
    """
    W, H = size
    col = Image.new("RGB", (1, max(1, H)))
    pix = col.load()
    tr, tg, tb = top_rgb[:3]
    br, bg, bb = bottom_rgb[:3]
    h = max(1, H)
    for y in range(h):
        t = y / (h - 1) if h > 1 else 0.0
        pix[0, y] = (
            int(tr + (br - tr) * t),
            int(tg + (bg - tg) * t),
            int(tb + (bb - tb) * t),
        )
    return col.resize((max(1, W), h)).convert("RGBA")


def _shear_layer(layer: "Image.Image", shear: float, pivot_y: float) -> "Image.Image":
    """对整张透明图层做水平错切（伪斜体），绕 pivot_y 旋转，保持原尺寸。

    与 text_overlay._shear_layer 逐字一致：输入 x = x + shear*(y - pivot_y)。
    """
    if not shear:
        return layer
    return layer.transform(
        layer.size,
        Image.AFFINE,
        (1.0, shear, -shear * pivot_y, 0.0, 1.0, 0.0),
        resample=Image.BICUBIC,
    )


def _rotate_layer(layer: "Image.Image", deg: float, center: tuple[float, float]) -> "Image.Image":
    """对整张透明图层绕 center 旋转 deg 度，保持原尺寸（expand=False）。

    区别于 _shear_layer（字形错切，字仍水平排布）：本函数把整张文字层作为一个整体
    绕文字块中心旋转，行与行一起倾斜。角度沿用 PIL 约定：正值=逆时针（向左倾），
    负值=顺时针（向右倾），与 block_rotate_deg 的语义一致。deg=0 原样返回。
    """
    if not deg:
        return layer
    return layer.rotate(
        deg, resample=Image.BICUBIC, center=center, expand=False,
    )


def select_mask(geometry, which):
    """按 which 选字形并集 mask：main→emphasis_mask / sub→normal_mask / all→text_mask。

    只读 geometry、不改任何状态。未知值回落 emphasis_mask（与旧「只画强调段」口径一致，
    守零漂移）。供 fill 等按 mask 裁切的 handler 用来渲染主/副标题或全部。
    """
    w = (which or "main").lower()
    if w == "sub":
        return geometry.normal_mask
    if w == "all":
        return geometry.text_mask
    return geometry.emphasis_mask


def select_words(geometry, which):
    """按 which 过滤 word_draws 子集：main→emphasis 为真 / sub→emphasis 为假 / all→全部。

    只读 geometry、不改任何状态。未知值回落 main（只取强调段，守零漂移）。供
    stroke/glow/shadow 等按词逐个重绘的 handler 遍历主/副标题或全部字形。
    """
    w = (which or "main").lower()
    if w == "sub":
        return [wd for wd in geometry.word_draws if not wd["emphasis"]]
    if w == "all":
        return list(geometry.word_draws)
    return [wd for wd in geometry.word_draws if wd["emphasis"]]


def _as_tuple(color):
    """把颜色值（list / tuple / None）归一化为 tuple；None 原样返回。

    JSON 反序列化出的颜色是 list，而 PIL 的 fill/outline 只接受 int 或 tuple——直接
    把 list 传进 rounded_rectangle 会抛 TypeError。这里在入口统一转 tuple，修掉带
    bevel_highlight_rgba 的胶囊被整层静默跳过的 bug。
    """
    if color is None:
        return None
    if isinstance(color, (list, tuple)):
        return tuple(color)
    return color


def _horizontal_gradient(size, left_rgb, right_rgb) -> "Image.Image":
    """生成水平线性渐变 RGBA 图（左→右），alpha 全 255（透明度交给 mask 控制）。

    与 _vertical_gradient 对称：先做 1px 高横条渐变再竖直拉伸。
    """
    W, H = size
    row = Image.new("RGB", (max(1, W), 1))
    pix = row.load()
    lr, lg, lb = left_rgb[:3]
    rr, rg, rb = right_rgb[:3]
    w = max(1, W)
    for x in range(w):
        t = x / (w - 1) if w > 1 else 0.0
        pix[x, 0] = (
            int(lr + (rr - lr) * t),
            int(lg + (rg - lg) * t),
            int(lb + (rb - lb) * t),
        )
    return row.resize((w, max(1, H))).convert("RGBA")


def _alpha_ramp_mask(size, start, end, horizontal=True) -> "Image.Image":
    """生成一张线性 alpha 斜坡 L 图（start→end），横向或竖向。

    用于给胶囊本体叠加「一侧透明→另一侧不透明」的 alpha 渐变（与 RGB 渐变正交）。
    """
    W, H = size
    W, H = max(1, W), max(1, H)
    if horizontal:
        line = Image.new("L", (W, 1))
        px = line.load()
        n = W
        for i in range(n):
            t = i / (n - 1) if n > 1 else 0.0
            px[i, 0] = int(start + (end - start) * t)
        return line.resize((W, H))
    else:
        line = Image.new("L", (1, H))
        px = line.load()
        n = H
        for i in range(n):
            t = i / (n - 1) if n > 1 else 0.0
            px[0, i] = int(start + (end - start) * t)
        return line.resize((W, H))


def _corner_spec(corner_radii, pill_h) -> "tuple":
    """把 corner_radii（相对胶囊高的 frac 四元组 [tl,tr,br,bl]）换算成 PIL 参数。

    返回 (radius_px, corners_bool)。PIL 的 rounded_rectangle 只支持「统一 radius + 四角
    各自开关」，无法逐角给不同半径。故约定：radius_px = max(非零 frac) * 胶囊高，某角
    frac>0 则圆角、frac<=0 则直角。这覆盖真实诉求（如左直角右圆角），但「各角不同半径」
    不支持（所有圆角共用 max 半径）——docs 已写明。
    """
    fracs = [max(0.0, float(f)) for f in corner_radii[:4]]
    while len(fracs) < 4:
        fracs.append(0.0)
    r = int(max(fracs) * pill_h)
    # PIL 在 radius==高/2 且同侧两角都关闭时会内部报错（y1<y0），把半径夹到严格小于半高。
    r = min(r, max(0, pill_h // 2 - 1))
    corners = tuple(f > 0 for f in fracs)  # (tl, tr, br, bl)
    return max(0, r), corners


def _round_polygon(verts, radii, samples: int = 8):
    """把尖角多边形每个顶点换成与两条邻边相切的圆弧，返回加密点序列。

    用于给 quad_offsets 的斜四边形倒圆（PIL 的 rounded_rectangle 只能倒轴对齐矩形）。
    对每个顶点 P（前一点 A、后一点 B）：取切角距离 r，clamp 到相邻两条边长的一半（防
    大半径 + 短边时相邻角互相穿插）；r<=0 时保留尖点 P；否则求切点 P1=P+u*r（u 为
    P→A 单位向量）、P2=P+v*r（v 为 P→B 单位向量），在 P1→P2 之间以原尖点 P 为控制点
    做二次贝塞尔采样近似圆弧。顺序拼接所有角 → 闭合圆角多边形点序列。

    radii 与 verts 等长（[tl,tr,br,bl]，像素单位）。全 0/空 → 返回等于原 verts。
    """
    n = len(verts)
    if n < 3:
        return list(verts)
    out = []
    for i in range(n):
        P = verts[i]
        A = verts[(i - 1) % n]
        B = verts[(i + 1) % n]
        r = float(radii[i]) if i < len(radii) else 0.0
        vax, vay = A[0] - P[0], A[1] - P[1]
        vbx, vby = B[0] - P[0], B[1] - P[1]
        la = math.hypot(vax, vay)
        lb = math.hypot(vbx, vby)
        if r <= 0 or la <= 1e-6 or lb <= 1e-6:
            out.append((P[0], P[1]))
            continue
        # 切角距离夹到相邻两条边长的一半，避免相邻圆角互相穿插。
        r = min(r, la / 2.0, lb / 2.0)
        ux, uy = vax / la, vay / la
        vx, vy = vbx / lb, vby / lb
        p1 = (P[0] + ux * r, P[1] + uy * r)
        p2 = (P[0] + vx * r, P[1] + vy * r)
        # 二次贝塞尔（控制点=原尖点 P）从 p1 采样到 p2 近似相切圆弧。
        for s in range(samples + 1):
            t = s / float(samples)
            mt = 1.0 - t
            bx = mt * mt * p1[0] + 2 * mt * t * P[0] + t * t * p2[0]
            by = mt * mt * p1[1] + 2 * mt * t * P[1] + t * t * p2[1]
            out.append((bx, by))
    return out


def _draw_pill(pill_layer, pill_shadow_draw, box, radius, pill) -> None:
    """把圆角胶囊（投影 + 本体 + 可选竖直渐变 + 可选立体高光）画到 pill_layer。

    默认路径与 text_overlay._draw_pill 逐字一致：fill_gradient=None → 纯色 fill_rgba；
    否则用圆角形状 mask 裁竖直渐变贴图；bevel_highlight_rgba 不为 None 则描内侧高光。
    投影固定向下偏移 2px。

    可选增量能力（全部默认关闭，不传时逐像素等价旧行为）：
    - fill_gradient_angle："vertical"（默认，顶→底，旧行为零漂移）/ "horizontal"（左→右）：
      仅决定 fill_gradient 的 RGB 渐变方向，三条渲染路径（polygon / 旧 rounded_rect /
      增量本体）都遵从。与 alpha_gradient 的 angle 正交（那个控透明度斜坡）。
    - alpha_gradient={"start","end","angle"}：给本体叠一层线性 alpha 斜坡（左透右实等）。
      angle 取 "horizontal"（默认）/ "vertical"。与 RGB 的 fill_gradient 正交可叠加。
    - edge_blur>0：对本体 mask 做高斯模糊得到羽化柔边（投影模糊仍由 shadow_blur 独立控制）。
    - corner_radii=[tl,tr,br,bl]（相对胶囊高的 frac）：非对称圆角（如左直角右圆角）。
    - shadow_offset=[dx, dy] / shadow_color：自定义投影位移与颜色（默认黑、向下 2px）。
      配合 decor 的 shadow_blur=0 可得「白色实心错位边」的贴纸投影。
    - quad_offsets=[[dx,dy] x4]（角序 tl/tr/br/bl，dx/dy 相对胶囊高的 frac，正 y 向下）：
      给四角各自加位移，用 polygon 画不规则四边形（如「左高右低」梯形）。本体与投影
      同形（投影按 shadow_offset 整体错位复制）。传了 quad_offsets 时优先走 polygon 分支
      并直接返回。**可叠加** corner_radii → 把斜四边形每个尖角替换成相切圆弧 →「圆角
      斜四边形」（radii[i]=corner_radii[i]*pill_h，独立半径，投影同形倒圆）；不传或全 0
      时保持锐角尖点、逐像素等价。仍**互斥忽略** alpha_gradient / edge_blur /
      bevel_highlight_rgba；仅纯色 fill_rgba 与 fill_gradient（竖直/水平，见 fill_gradient_angle）生效。
    """
    px0, py0, px1, py1 = box
    pill_h = py1 - py0

    fill_rgba = _as_tuple(pill.fill_rgba)
    fill_gradient = pill.fill_gradient
    # 渐变方向：默认竖直（顶→底，旧行为零漂移）；"horizontal" → 水平（左→右）。
    # 与 alpha_gradient 的 angle 正交（那个控透明度斜坡，这个控 RGB 双色渐变）。
    grad_horizontal = (
        str(getattr(pill, "fill_gradient_angle", None) or "vertical").lower()
        == "horizontal"
    )

    def _fill_grad(size):
        """按 fill_gradient_angle 选水平/竖直渐变贴图（两者签名同：(size, c0, c1)）。"""
        if grad_horizontal:
            return _horizontal_gradient(size, fill_gradient[0], fill_gradient[1])
        return _vertical_gradient(size, fill_gradient[0], fill_gradient[1])

    bevel = _as_tuple(getattr(pill, "bevel_highlight_rgba", None))
    alpha_gradient = getattr(pill, "alpha_gradient", None)
    edge_blur = int(getattr(pill, "edge_blur", 0) or 0)
    corner_radii = getattr(pill, "corner_radii", None)
    quad_offsets = getattr(pill, "quad_offsets", None)

    # 是否走增量路径：任一新能力开启即走「本体 mask 合成」通道；否则保持旧的直绘路径。
    use_advanced = bool(alpha_gradient) or edge_blur > 0 or bool(corner_radii)

    # 非对称圆角换算成 PIL 参数（统一半径 + 四角开关，见 _corner_spec）。
    cr_radius, cr_corners = (
        _corner_spec(corner_radii, pill_h) if corner_radii else (radius, None)
    )

    # ---- 投影偏移 / 颜色（默认黑色、向下 2px，与旧行为逐像素一致）：
    # shadow_offset=[dx, dy] 自定义投影位移；shadow_color 给非黑投影（如白色实心投影，
    # 配合 decor 的 shadow_blur=0 得到「错位实心边」的贴纸感）。二者不传即旧行为。
    shadow_dx, shadow_dy = 0, 2
    shadow_off = getattr(pill, "shadow_offset", None)
    if isinstance(shadow_off, (list, tuple)) and len(shadow_off) >= 2:
        shadow_dx, shadow_dy = int(shadow_off[0]), int(shadow_off[1])
    shadow_color = _as_tuple(getattr(pill, "shadow_color", None))
    if shadow_color is not None:
        if len(shadow_color) >= 4:
            shadow_fill = tuple(int(c) for c in shadow_color[:4])
        else:
            shadow_fill = tuple(int(c) for c in shadow_color[:3]) + (pill.shadow_alpha,)
    else:
        shadow_fill = (0, 0, 0, pill.shadow_alpha)

    # ---- polygon 分支（优先）：quad_offsets 非空 → 不规则四边形。
    # 四角 tl/tr/br/bl 各加 [dx,dy]*pill_h 位移，本体与投影同形（投影整体错位复制）。
    # corner_radii 非空可叠加 → 每个尖角换成相切圆弧（圆角斜四边形）；仍忽略
    # alpha_gradient / edge_blur / bevel（docstring 已注明互斥）。
    if isinstance(quad_offsets, (list, tuple)) and len(quad_offsets) >= 4:
        def _off(i):
            o = quad_offsets[i]
            if isinstance(o, (list, tuple)) and len(o) >= 2:
                return float(o[0]) * pill_h, float(o[1]) * pill_h
            return 0.0, 0.0

        # 角序：tl / tr / br / bl，对应 box 的四角。
        corners_xy = [(px0, py0), (px1, py0), (px1, py1), (px0, py1)]
        verts = []
        for i, (cx, cy) in enumerate(corners_xy):
            dx, dy = _off(i)
            verts.append((cx + dx, cy + dy))

        # corner_radii 叠加：尖角 → 相切圆弧（radii 相对 pill_h 的 frac）。空/未传 → 保持尖点。
        if corner_radii:
            radii_px = [
                float(corner_radii[i]) * pill_h if i < len(corner_radii) else 0.0
                for i in range(4)
            ]
            poly = _round_polygon(verts, radii_px)
        else:
            poly = verts

        # 投影：本体多边形整体加 (shadow_dx, shadow_dy) 错位复制（天然同形倒圆）。
        shadow_poly = [(vx + shadow_dx, vy + shadow_dy) for (vx, vy) in poly]
        pill_shadow_draw.polygon(shadow_poly, fill=shadow_fill)

        pd = ImageDraw.Draw(pill_layer)
        if fill_gradient is None:
            pd.polygon(poly, fill=fill_rgba)
        else:
            # 竖直渐变裁进 polygon 形状 mask：按顶点包围盒取尺寸生成渐变贴图。
            xs = [vx for (vx, _) in poly]
            ys = [vy for (_, vy) in poly]
            bx0, by0 = int(min(xs)), int(min(ys))
            bx1, by1 = int(max(xs)) + 1, int(max(ys)) + 1
            bw = max(1, bx1 - bx0)
            bh = max(1, by1 - by0)
            shape = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(shape).polygon(
                [(vx - bx0, vy - by0) for (vx, vy) in poly], fill=255,
            )
            grad = _fill_grad((bw, bh))
            pill_layer.paste(grad, (bx0, by0), shape)
        return

    # ---- 投影：非对称圆角时投影跟随四角开关，否则沿用标量 radius（旧行为像素不变）。
    if corner_radii:
        pill_shadow_draw.rounded_rectangle(
            [px0 + shadow_dx, py0 + shadow_dy, px1 + shadow_dx, py1 + shadow_dy],
            radius=cr_radius, corners=cr_corners,
            fill=shadow_fill,
        )
    else:
        pill_shadow_draw.rounded_rectangle(
            [px0 + shadow_dx, py0 + shadow_dy, px1 + shadow_dx, py1 + shadow_dy],
            radius=radius,
            fill=shadow_fill,
        )

    pd = ImageDraw.Draw(pill_layer)

    if not use_advanced:
        # ---- 旧路径（逐像素不变）：纯色或竖直 RGB 渐变。
        if fill_gradient is None:
            pd.rounded_rectangle([px0, py0, px1, py1], radius=radius, fill=fill_rgba)
        else:
            bw = int(px1 - px0) + 1
            bh = int(py1 - py0) + 1
            shape = Image.new("L", (bw, bh), 0)
            ImageDraw.Draw(shape).rounded_rectangle(
                [0, 0, bw - 1, bh - 1], radius=radius, fill=255,
            )
            grad = _fill_grad((bw, bh))
            pill_layer.paste(grad, (int(px0), int(py0)), shape)
    else:
        # ---- 增量路径：先建本体 RGB 贴图 + 形状 mask，再按 alpha_gradient/edge_blur 调制。
        # 留 pad 边距，让 edge_blur 的高斯模糊能向外羽化（不被裁在盒子内缘）。
        bw = int(px1 - px0) + 1
        bh = int(py1 - py0) + 1
        pad = edge_blur * 3 if edge_blur > 0 else 0
        cw, ch = bw + 2 * pad, bh + 2 * pad

        # RGB 来源：fill_gradient（竖直/水平）或纯色。必须铺满整块画布（含 pad）——否则
        # edge_blur 的高斯模糊把 alpha 向外糊到 pad 区时，那里的黑色 RGB 会合成出灰黑影。
        if fill_gradient is not None:
            body_rgb = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
            c0 = tuple(int(c) for c in fill_gradient[0][:3]) + (255,)
            c1 = tuple(int(c) for c in fill_gradient[1][:3]) + (255,)
            if grad_horizontal:
                # 水平渐变按全高 ch 生成 → 上下 pad 天然有色；左/右 pad 用端点色补满。
                grad = _horizontal_gradient((bw, ch), fill_gradient[0], fill_gradient[1])
                body_rgb.paste(grad, (pad, 0))
                if pad > 0:
                    body_rgb.paste(Image.new("RGBA", (pad, ch), c0), (0, 0))
                    body_rgb.paste(Image.new("RGBA", (pad, ch), c1), (pad + bw, 0))
            else:
                # 竖直渐变按全宽 cw 生成 → 左右 pad 天然有色；上/下 pad 用端点色补满。
                grad = _vertical_gradient((cw, bh), fill_gradient[0], fill_gradient[1])
                body_rgb.paste(grad, (0, pad))
                if pad > 0:
                    body_rgb.paste(Image.new("RGBA", (cw, pad), c0), (0, 0))
                    body_rgb.paste(Image.new("RGBA", (cw, pad), c1), (0, pad + bh))
        else:
            body_rgb = Image.new("RGBA", (cw, ch), tuple(fill_rgba[:3]) + (255,))

        # 形状 mask（画在 pad 内区域）：非对称圆角或标量圆角。
        shape = Image.new("L", (cw, ch), 0)
        sd = ImageDraw.Draw(shape)
        if corner_radii:
            sd.rounded_rectangle(
                [pad, pad, pad + bw - 1, pad + bh - 1],
                radius=cr_radius, corners=cr_corners, fill=255,
            )
        else:
            sd.rounded_rectangle(
                [pad, pad, pad + bw - 1, pad + bh - 1], radius=radius, fill=255,
            )

        # 基础 alpha：纯色 fill 的第 4 位（默认 255），渐变则 255（RGB 已在贴图里）。
        base_a = fill_rgba[3] if (fill_gradient is None and len(fill_rgba) >= 4) else 255
        alpha = shape.point(lambda v: v * base_a // 255)

        # alpha 渐变斜坡（左透右实等），乘进 alpha（斜坡也铺在 pad 内区域）。
        if alpha_gradient:
            start = int(alpha_gradient.get("start", 0))
            end = int(alpha_gradient.get("end", 255))
            horizontal = (alpha_gradient.get("angle", "horizontal") != "vertical")
            ramp_inner = _alpha_ramp_mask((bw, bh), start, end, horizontal=horizontal)
            ramp = Image.new("L", (cw, ch), 0)
            ramp.paste(ramp_inner, (pad, pad))
            alpha = ImageChops.multiply(alpha, ramp)

        # 边缘羽化：对 alpha（含形状轮廓）做高斯模糊得到柔边（pad 给了向外扩散空间）。
        if edge_blur > 0:
            alpha = alpha.filter(ImageFilter.GaussianBlur(edge_blur))

        body_rgb.putalpha(alpha)
        pill_layer.alpha_composite(body_rgb, (int(px0) - pad, int(py0) - pad))

    if bevel is not None:
        inset = max(1, int((py1 - py0) * 0.06))
        if corner_radii:
            pd.rounded_rectangle(
                [px0 + inset, py0 + inset, px1 - inset, py1 - inset],
                radius=max(1, cr_radius - inset), corners=cr_corners, outline=bevel,
                width=max(1, int((py1 - py0) * 0.045)),
            )
        else:
            pd.rounded_rectangle(
                [px0 + inset, py0 + inset, px1 - inset, py1 - inset],
                radius=max(1, radius - inset),
                outline=bevel,
                width=max(1, int((py1 - py0) * 0.045)),
            )


# ---------------------------------------------------------------- 字体加载
# 复刻 text_overlay 的私有 _font_path / _load_font（保持几何与渲染口径一致）。

def _font_path(candidates) -> str:
    for p in candidates:
        if Path(p).exists():
            return p
    return ""


def _load_font(size: int, candidates) -> "ImageFont.FreeTypeFont":
    fp = _font_path(candidates)
    if fp:
        return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


# 取样字符串：含大写、有升部/降部、含数字，尽量覆盖该字体的墨迹上下极值。
_FONT_INK_SAMPLE = "ABCEHMgjpqy0"


def _font_ink_band(font) -> tuple[float, float]:
    """量出该字体（在其自身字号下）相对绘制基线原点 y=0 的墨迹上下沿。

    只由字体 metrics 决定，与实际要渲染的文字内容无关，故同字体同字号恒定——
    胶囊用它做垂直定位时「不管打什么字，高度/位置都稳」，不随有无降部而上下跳。
    返回 (top, bottom)：相对 ImageDraw.text((0,0), ...) 落点的墨迹顶/底 y。
    """
    scratch = ImageDraw.Draw(Image.new("L", (1, 1)))
    b = scratch.textbbox((0, 0), _FONT_INK_SAMPLE, font=font)
    if b[3] <= b[1]:
        # 极端兜底（空墨迹）：退回字体名义 metrics。
        asc, desc = font.getmetrics()
        return 0.0, float(asc + desc)
    return float(b[1]), float(b[3])


def _wrap_words(words, font, max_width, draw):
    """按可用宽度把单词分行（复刻 text_overlay._wrap_words）。"""
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur + [w])
        if draw.textlength(trial, font=font) <= max_width or not cur:
            cur.append(w)
        else:
            lines.append(cur)
            cur = [w]
    if cur:
        lines.append(cur)
    return lines


# ---------------------------------------------------------------- 调色板
# 语义键 → (resolved dict 键, 取值方式)。取值方式：
#   None       → 直接取 resolved[dict键]（RGB 三元组或 RGBA 四元组，按库字段原样）；
#   0 / 1      → resolved[dict键] 是渐变两色 ((r,g,b),(r,g,b))，取第 0 / 1 个。
# resolved 缺该 dict 键、或值形状不符时，回落 accent（不抛，声明式容错）。
_PALETTE_SEMANTIC = {
    "palette.main_fill_top": ("main_fill_gradient", 0),
    "palette.main_fill_bottom": ("main_fill_gradient", 1),
    "palette.main_stroke": ("main_stroke_rgba", None),
    "palette.sub_color": ("sub_color_rgb", None),
    "palette.sub_stroke": ("sub_stroke_rgba", None),
    "palette.shadow": ("shadow_rgb", None),
    "palette.banner_fill": ("banner_fill_rgba", None),
}


def _resolve_palette_semantic(key, resolved, accent_rgb):
    """解析 `palette.*` 语义键 → 从 resolved（选中配色 overrides）取对应色。

    RGBA 键（main_stroke / sub_stroke / banner_fill）保留第 4 位 alpha
    （供 stroke/shadow/decor 填充用），RGB 键返回三元组。resolved 为 None、缺键或
    形状不符时回落 accent 三元组。
    """
    accent = tuple(int(c) for c in accent_rgb[:3])
    if not isinstance(resolved, dict):
        return accent
    dict_key, idx = _PALETTE_SEMANTIC[key]
    val = resolved.get(dict_key)
    if val is None:
        return accent
    if idx is not None:
        # 渐变两色 ((r,g,b),(r,g,b))，取第 idx 个。
        if isinstance(val, (list, tuple)) and len(val) > idx:
            comp = val[idx]
            if isinstance(comp, (list, tuple)) and len(comp) >= 3:
                return tuple(int(c) for c in comp[:3])
        return accent
    # 直接取：RGBA（>=4 位）保留 alpha，RGB 取前三位。
    if isinstance(val, (list, tuple)) and len(val) >= 4:
        return tuple(int(c) for c in val[:4])
    if isinstance(val, (list, tuple)) and len(val) >= 3:
        return tuple(int(c) for c in val[:3])
    return accent


def resolve_color(value, accent_rgb, resolved=None) -> tuple:
    """把声明式颜色值解析为 RGB 三元组（或 RGBA 四元组，见 palette.* 语义键）。

    支持取值：
      - "accent"             → 当前页强调色 accent_rgb；
      - "readable_on_white"  → accent_rgb 经 readable_on_white 压暗（白底可读）；
      - "palette.*"          → 从 resolved（本页选中配色 overrides）取具名语义色，
                               resolved=None 或该键缺失时回落 accent；
      - [r, g, b] / (r,g,b)  → 直接取前三个分量。
    其余取值回落 accent_rgb（不抛异常，配合声明式数据的容错）。

    resolved：选中配色的 overrides dict（键同 TextPalette.to_style_overrides()：
    main_fill_gradient / main_stroke_rgba / sub_color_rgb / sub_stroke_rgba /
    shadow_rgb）。仅 palette.* 语义键消费它。
    """
    if isinstance(value, str):
        key = value.strip().lower()
        if key == "accent":
            return tuple(int(c) for c in accent_rgb[:3])
        if key == "readable_on_white":
            return tuple(readable_on_white(accent_rgb))
        if key in _PALETTE_SEMANTIC:
            return _resolve_palette_semantic(key, resolved, accent_rgb)
        return tuple(int(c) for c in accent_rgb[:3])
    if isinstance(value, (list, tuple)) and len(value) >= 3:
        return tuple(int(c) for c in value[:3])
    return tuple(int(c) for c in accent_rgb[:3])


@dataclass(frozen=True)
class Palette:
    """调色板：携带本页 accent_rgb + 选中配色 resolved，按需解析声明式颜色值。"""

    accent_rgb: tuple = (255, 238, 88)
    # 本页选中配色的 overrides dict（键同 TextPalette.to_style_overrides()）；
    # None = 未选色，palette.* 语义键回落 accent。
    resolved: dict | None = None

    def resolve(self, value) -> tuple:
        return resolve_color(value, self.accent_rgb, self.resolved)


# ---------------------------------------------------------------- 字形 / 协议
@dataclass(frozen=True)
class Glyph:
    """单个字形的几何与 mask。

    mask 为字形局部的 L 图（不透明=字形覆盖），按 (x, y) paste 到画布即落到正确位置。
    """

    char: str
    x: int            # 画布绝对左上角 X
    y: int            # 画布绝对左上角 Y
    advance: float    # 该字形水平步进（含字间，用于排布）
    size: int         # 字号
    is_main: bool     # True=主标题大字，False=副标题
    mask: "Image.Image"  # L 模式局部 mask


class Effect(Protocol):
    """效果 handler 协议：吃几何 + 调色板 + 参数，产出若干 (z, RGBA层)。

    层尺寸应与 geometry.base_size 一致，由 render_text_layer 按 z 排序后合成。
    """

    def __call__(
        self, geometry: "Geometry", palette: "Palette", params: dict
    ) -> list[tuple[int, "Image.Image"]]:
        ...


# ---------------------------------------------------------------- Geometry
class Geometry:
    """文字块几何：排版 + 每字形 mask + 锚点字典。

    入参：
      - base_size : (W, H) 画布尺寸
      - title     : 标题文案
      - style     : core.text_style.TextStyle
      - center    : layout 给的文字块几何中心 (center_x, center_y)（画布绝对像素）
      - app_size  : 截图原始尺寸（供效果按需取用；几何本身已由 center 决定，不强依赖）

    分段由 style.emphasis_mode / emphasis_n 声明（不再接收 show_subtitle 入参）：
      - first_word          → 强调段=首词（与历史首词大字完全等价）；
      - first_n             → 强调段=前 emphasis_n 个词；
      - uniform / none      → 无强调段，整句等大、按可用宽自动换行。

    产出（只读属性）：
      - lines       : [{words, font, size, is_main, top, bottom, left, right, width}]
      - glyphs      : list[Glyph]
      - emphasis_mask / normal_mask / text_mask : 全画布 L mask（强调段 / 普通段 / 全部）；
        main_mask / sub_mask 作为历史别名指向 emphasis_mask / normal_mask（仅兼容旧测试）
      - anchors     : 扁平字典，键如 "block.center" / "main.top" / "sub.left"
                      / "glyph.first" / "glyph.last"，值为画布绝对坐标 (x, y)
      - total_h / card_y / block_box : 排版中间量（供测试与效果取用）
    """

    def __init__(
        self,
        base_size: tuple[int, int],
        title: str,
        style,
        center: tuple[int, int],
        app_size: tuple[int, int] | None = None,
    ):
        self.base_size = base_size
        self.W, self.H = base_size
        self.title = (title or "").strip()
        self.style = style
        self.center = center
        self.app_size = app_size

        self.font_candidates = get_font_candidates(
            getattr(style, "font_id", None), style.font_candidates
        )

        self.lines: list[dict] = []
        self.glyphs: list[Glyph] = []
        # 每个词的绝对绘制信息（word, font, x, wy, size, is_main），供效果用与
        # text_overlay 完全一致的 ImageDraw.text 调用重绘描边/填充/阴影，保证像素口径。
        self.word_draws: list[dict] = []
        self.anchors: dict[str, tuple[int, int]] = {}
        self.total_h = 0
        self.card_y = 0
        self.block_box = (0, 0, 0, 0)

        # 全画布 mask（字形并集），供填充/发光等效果直接取用。
        self.text_mask = Image.new("L", base_size, 0)
        # 分段语义 mask（plan 20）：emphasis=强调段、normal=普通段。
        self.emphasis_mask = Image.new("L", base_size, 0)
        self.normal_mask = Image.new("L", base_size, 0)
        # 历史别名：main_mask/sub_mask 指向同一对象（emphasis/normal），
        # 仅为兼容仍读旧名的测试（如 test_text_effects_*）。handler 层一律读新名。
        self.main_mask = self.emphasis_mask
        self.sub_mask = self.normal_mask

        if self.title:
            self._build()

    # ----- 内部排版（逐字沿用 text_overlay add_headline_im 的算法）-----
    def _build(self) -> None:
        style = self.style
        W, H = self.W, self.H
        center_x, center_y = self.center

        scratch = ImageDraw.Draw(Image.new("RGBA", (1, 1)))

        words = self.title.split()

        main_size = max(style.min_main, int(W * style.main_size_frac))
        sub_size = max(style.min_sub, int(W * style.sub_size_frac))

        line_gap = int(sub_size * style.line_gap_frac)
        max_text_w = W - int(W * style.side_margin_frac)

        # 分段：强调段 = 前 n 个词，由 style.emphasis_mode / emphasis_n 声明。
        #   first_word → n=1（与历史首词大字完全等价）
        #   first_n    → n=emphasis_n
        #   uniform / none / 其它 → n=0（无强调段，整句等大、自动换行）
        mode = getattr(style, "emphasis_mode", "first_n")
        if mode == "first_word":
            n = 1
        elif mode == "first_n":
            n = max(0, int(getattr(style, "emphasis_n", 1) or 0))
        else:  # uniform / none / 未知 → 整句等大无强调
            n = 0
        n = min(n, len(words))
        emphasis_words = words[:n]
        normal_words = words[n:]

        # layout: list of lines, each line = list of (word, font, size, is_main)
        if not emphasis_words:
            # 无强调段（uniform / none）：整句统一字号，最长行超宽则等比缩小、按宽换行。
            # 逐字沿用旧 block 模式（is_main 全 True：整句皆以「强调段口径」渲染，与历史
            # block 视觉一致；plan 20 再正式统一语义）。
            block_size = main_size
            while True:
                block_font = _load_font(block_size, self.font_candidates)
                wrapped = _wrap_words(normal_words, block_font, max_text_w, scratch)
                widest = max(
                    (scratch.textlength(" ".join(ln), font=block_font) for ln in wrapped),
                    default=0,
                )
                if widest <= max_text_w or block_size <= style.min_main:
                    break
                block_size = max(style.min_main, int(block_size * 0.92))
            line_gap = int(block_size * style.line_gap_frac)
            layout = [
                [(w, block_font, block_size, True) for w in ln] for ln in wrapped
            ]
        else:
            # 有强调段：强调段 main_size（is_main=True），普通段 sub_size（is_main=False），
            # 两段各自按 max_text_w 自动换行。n=1 时退化为旧 first_word 分支（单行首词 + 副标题）。
            font_main = _load_font(main_size, self.font_candidates)
            font_sub = _load_font(sub_size, self.font_candidates)
            layout = []
            for ln in _wrap_words(emphasis_words, font_main, max_text_w, scratch):
                layout.append([(w, font_main, main_size, True) for w in ln])
            for ln in _wrap_words(normal_words, font_sub, max_text_w, scratch):
                layout.append([(w, font_sub, sub_size, False) for w in ln])

        def line_height(line):
            return max(sz for _, _, sz, _ in line)

        total_h = sum(line_height(ln) for ln in layout) + line_gap * (len(layout) - 1)
        self.total_h = total_h

        # 中心点居中：文字块垂直中心对齐 center_y → 顶 = center_y - total_h/2。
        # （替代历史「band_bottom 底对齐 + band_top 钳制」；中心点定位无需上界钳制。）
        card_y = int(round(center_y - total_h / 2.0))
        self.card_y = card_y

        # 每行宽度（与 text_overlay 一致：词宽和 + 空格 *(n-1)）。
        line_widths = []
        for line in layout:
            widths = [scratch.textlength(w, font=f) for w, f, _, _ in line]
            space_w = scratch.textlength(" ", font=line[0][1])
            line_widths.append(sum(widths) + space_w * (len(line) - 1))

        text_md = ImageDraw.Draw(self.text_mask)
        main_md = ImageDraw.Draw(self.emphasis_mask)
        sub_md = ImageDraw.Draw(self.normal_mask)

        # 普通段（副标题）水平偏移：>0 右移、<0 左移，相对画布宽 W。默认 0 → 逐行仍居中于
        # center_x（旧行为零漂移）。只作用于普通段行，强调段（主标题）恒居中。
        sub_dx = int(round(W * float(getattr(style, "sub_offset_x_frac", 0.0) or 0.0)))

        y = card_y
        for line, lw in zip(layout, line_widths):
            lh = line_height(line)
            is_main_line = line[0][3]
            line_cx = center_x + (0 if is_main_line else sub_dx)
            line_left = line_cx - lw / 2.0
            line_right = line_cx + lw / 2.0
            line_dict = {
                "words": [w for w, _, _, _ in line],
                "font": line[0][1],
                "size": lh,
                # 新分段语义（plan 19/20）：强调段 / 普通段。is_main 作为兼容别名保留。
                "emphasis": is_main_line,
                "is_main": is_main_line,
                "top": int(round(y)),
                "bottom": int(round(y + lh)),
                "left": int(round(line_left)),
                "right": int(round(line_right)),
                "width": lw,
                # 浮点原值（pill 框等需精确坐标，避免 round 漂移）。
                "y_top": float(y),
                "lh": int(lh),
                # 该行水平中心（浮点，画布绝对）：强调段=center_x，普通段=center_x+sub_dx。
                # 供胶囊带按行真实中心裁框，副标题偏移时胶囊跟随不错位。
                "cx": float(line_cx),
            }
            self.lines.append(line_dict)

            # 该行真实墨迹上下沿（画布绝对 y，随字体/内容自动量出，供胶囊垂直居中用）。
            # 每个词画进 mask 前顺带累积 textbbox 的 y 范围，取并集即整行墨迹带。
            ink_top_abs: float | None = None
            ink_bot_abs: float | None = None

            x = line_left
            for (w, f, sz, is_first) in line:
                wy = y + (lh - sz)
                space_w = scratch.textlength(" ", font=f)
                # 累积真实墨迹带（content-fit）：字体内部留白、有无降部都被如实量进去。
                wb = scratch.textbbox((x, wy), w, font=f)
                if wb[3] > wb[1]:  # 非空墨迹（跳过纯空白）
                    ink_top_abs = wb[1] if ink_top_abs is None else min(ink_top_abs, wb[1])
                    ink_bot_abs = wb[3] if ink_bot_abs is None else max(ink_bot_abs, wb[3])
                # 整词画进全画布 mask（与 text_overlay 落点一致）。
                target_mask = main_md if is_first else sub_md
                target_mask.text((x, wy), w, font=f, fill=255)
                text_md.text((x, wy), w, font=f, fill=255)
                # 记录该词的绘制落点（原始浮点 x/wy，与 text_overlay 直绘口径一致），
                # 供 fill/stroke 等 handler 用同一组 PIL 调用逐词重绘，保证零漂移。
                self.word_draws.append({
                    "word": w,
                    "font": f,
                    "x": x,
                    "y": wy,
                    "size": sz,
                    # 新分段语义：强调段=True。is_main 兼容别名保留。
                    "emphasis": is_first,
                    "is_main": is_first,
                    "line_height": lh,
                })
                # 逐字形拆出局部 mask + 锚点（字内按 textlength 累进）。
                cx = x
                for ch in w:
                    cw = scratch.textlength(ch, font=f)
                    gw = max(1, int(math.ceil(cw)) + 1)
                    gh = max(1, int(lh) + 1)
                    gmask = Image.new("L", (gw, gh), 0)
                    ImageDraw.Draw(gmask).text((0, lh - sz), ch, font=f, fill=255)
                    self.glyphs.append(Glyph(
                        char=ch,
                        x=int(round(cx)),
                        y=int(round(y)),
                        advance=cw,
                        size=sz,
                        is_main=is_first,
                        mask=gmask,
                    ))
                    cx += cw
                x += scratch.textlength(w, font=f) + space_w

            # ---- 写回该行的垂直墨迹信息（供胶囊 optical_v_center 用）----
            # content-fit：本行实际墨迹带（随内容/降部变化，胶囊裹得最紧但会随字跳）。
            if ink_top_abs is None:
                ink_top_abs, ink_bot_abs = float(y), float(y + lh)
            line_dict["ink_top"] = float(ink_top_abs)
            line_dict["ink_bot"] = float(ink_bot_abs)
            # font-stable：只由字体 metrics 决定的墨迹带（同字体同字号恒定，不随内容跳）。
            # 用最大字号词的字体量 ascender/descender 的真实墨迹范围（cap 顶 ~ descent 底），
            # 使「不管打什么字，胶囊高度/位置都稳」。取样字含降部字母，覆盖字体极值。
            main_font = max(line, key=lambda t: t[2])[1]
            cap_top, cap_bot = _font_ink_band(main_font)
            line_dict["ink_top_stable"] = float(y + cap_top)
            line_dict["ink_bot_stable"] = float(y + cap_bot)

            y += lh + line_gap

        self._build_anchors(center_x)

    def _build_anchors(self, center_x: int) -> None:
        """由各行 bbox 推出 block / main / sub / glyph 锚点（画布绝对坐标）。"""
        if not self.lines:
            return

        def bbox_of(lines):
            top = min(l["top"] for l in lines)
            bottom = max(l["bottom"] for l in lines)
            left = min(l["left"] for l in lines)
            right = max(l["right"] for l in lines)
            return left, top, right, bottom

        def nine(prefix, box):
            left, top, right, bottom = box
            midx = (left + right) // 2
            midy = (top + bottom) // 2
            self.anchors[f"{prefix}.top_left"] = (left, top)
            self.anchors[f"{prefix}.top"] = (midx, top)
            self.anchors[f"{prefix}.top_right"] = (right, top)
            self.anchors[f"{prefix}.left"] = (left, midy)
            self.anchors[f"{prefix}.center"] = (midx, midy)
            self.anchors[f"{prefix}.right"] = (right, midy)
            self.anchors[f"{prefix}.bottom_left"] = (left, bottom)
            self.anchors[f"{prefix}.bottom"] = (midx, bottom)
            self.anchors[f"{prefix}.bottom_right"] = (right, bottom)

        block_box = bbox_of(self.lines)
        self.block_box = block_box
        nine("block", block_box)

        # 锚点命名沿用 main/sub（强调段/普通段），值读新分段字段 emphasis。
        main_lines = [l for l in self.lines if l["emphasis"]]
        if main_lines:
            nine("main", bbox_of(main_lines))
        sub_lines = [l for l in self.lines if not l["emphasis"]]
        if sub_lines:
            nine("sub", bbox_of(sub_lines))

        if self.glyphs:
            first = self.glyphs[0]
            last = self.glyphs[-1]
            # 首字形左上、末字形右上（含步进宽）。
            self.anchors["glyph.first"] = (first.x, first.y)
            self.anchors["glyph.last"] = (
                int(round(last.x + last.advance)), last.y,
            )
