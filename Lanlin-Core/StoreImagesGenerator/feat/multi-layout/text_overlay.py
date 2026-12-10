"""
标题文案叠加（第六步）。

AI 图像模型直接渲染文字不可靠（拼写错误、字体不圆润、看不清）。
因此采用混合方案：模型只生成场景（不画标题），标题由本模块用 PIL 精确叠加。

风格对齐『最终产物参考』：
  - 圆润粗体字（Arial Rounded MT Bold / SF Rounded）
  - 首单词霓虹发光强调色 + 白色描边（neon glow + white outline）
  - 其余白色粗体 + 描边
  - 浮起的玻璃质感圆角卡片（带投影 drop shadow），而非平淡半透明条
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter


# 圆润字体候选（按优先级）
_FONT_CANDIDATES = [
    "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
    "/System/Library/Fonts/SFCompactRounded.ttf",
    "/System/Library/Fonts/SFNSRounded.ttf",
]


def _font_path() -> str:
    for p in _FONT_CANDIDATES:
        if Path(p).exists():
            return p
    return ""


def _load_font(size: int) -> ImageFont.FreeTypeFont:
    fp = _font_path()
    if fp:
        return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def _wrap_words(words, font, max_width, draw):
    """按可用宽度把单词分行。"""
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


def _lighten(rgb, f=0.5):
    return tuple(int(c + (255 - c) * f) for c in rgb)


def add_headline(
    image_path: str,
    title: str,
    accent_rgb=(255, 238, 88),
    out_path: str | None = None,
    layout_obj=None,
    app_size: tuple[int, int] | None = None,
) -> str:
    """
    叠加高级 App Store 风格文案：
    - 大标题更醒目（首单词），副标题更轻，无生硬大黑胶囊背景。
    - 采用高精度的高斯模糊阴影层（Drop Shadow），保证在任何渐变底色上的完美清晰度与高级感。
    """
    title = (title or "").strip()
    if not title:
        return image_path

    base = Image.open(image_path).convert("RGBA")
    W, H = base.size

    words = title.split()
    first_word = words[0]
    rest_words = words[1:]

    # 大标题与副标题字号，匹配 App Store 上架大图规格
    main_size = max(36, int(W * 0.115))  # 大标题极醒目
    sub_size = max(18, int(W * 0.052))   # 副标题更轻盈
    
    font_main = _load_font(main_size)
    font_sub = _load_font(sub_size)

    draw0 = ImageDraw.Draw(base)
    line_gap = int(sub_size * 0.25)
    max_text_w = W - int(W * 0.12)

    # 布局：第一行大标题，后续行副标题
    layout = [[(first_word, font_main, main_size, True)]]
    if rest_words:
        for ln in _wrap_words(rest_words, font_sub, max_text_w, draw0):
            layout.append([(w, font_sub, sub_size, False) for w in ln])

    def line_height(line):
        return max(sz for _, _, sz, _ in line)

    total_h = sum(line_height(ln) for ln in layout) + line_gap * (len(layout) - 1)

    # 文案带由布局决定：(band_top, band_bottom, center_x)。
    # 文案块底对齐到 band_bottom，并被钳制到不低于 band_top。
    # layout_obj 为 None 时回退默认布局（centered_top），与历史输出像素级一致。
    from core.layouts import get_layout
    lay = layout_obj if layout_obj is not None else get_layout(None)
    if app_size is not None:
        frame = lay.app_frame((W, H), app_size)
    else:
        # 无截图尺寸（极少数纯文案路径）时，用默认竖屏比例兜底估算 frame。
        frame = lay.app_frame((W, H), (1179, 2556))
    band_top, band_bottom, _cx = lay.headline_box((W, H), frame)

    card_y = band_bottom - total_h
    if card_y < band_top:
        card_y = band_top

    # 计算每行的水平宽度，以便居中对齐
    line_widths = []
    for line in layout:
        widths = [draw0.textlength(w, font=f) for w, f, _, _ in line]
        space_w = draw0.textlength(" ", font=line[0][1])
        line_widths.append(sum(widths) + space_w * (len(line) - 1))

    # 创建独立的阴影层与文字层
    shadow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    text_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    sd = ImageDraw.Draw(shadow_layer)
    td = ImageDraw.Draw(text_layer)

    y = card_y
    for line, lw in zip(layout, line_widths):
        lh = line_height(line)
        x = (W - lw) / 2
        for (w, f, sz, is_first) in line:
            ww = td.textlength(w, font=f)
            wy = y + (lh - sz)
            
            # 1. 绘制阴影层（全黑色，带透明度，稍后模糊）
            # 对大标题和副标题均绘制阴影
            for dx, dy in [(-1, -1), (1, -1), (-1, 1), (1, 1), (0, 2)]:
                sd.text((x + dx, wy + dy), w, font=f, fill=(0, 0, 0, 160))
            
            # 2. 绘制文字层
            if is_first:
                # 霓虹首字：使用渐变/霓虹色彩高亮，配超细精致白描边
                td.text((x, wy), w, font=f, fill=accent_rgb + (255,),
                        stroke_width=max(1, int(main_size * 0.03)),
                        stroke_fill=(255, 255, 255, 255))
            else:
                # 优雅副标题：纯白文字，配微弱深色描边
                td.text((x, wy), w, font=f, fill=(255, 255, 255, 255),
                        stroke_width=1, stroke_fill=(30, 20, 40, 120))
                
            x += ww + td.textlength(" ", font=f)
        y += lh + line_gap

    # 对阴影层应用高斯模糊，创造极具质感和高级感的自然文字投影
    shadow_blur = shadow_layer.filter(ImageFilter.GaussianBlur(5))
    
    # 复合：阴影层在下，文字层在上
    base = Image.alpha_composite(base, shadow_blur)
    base = Image.alpha_composite(base, text_layer)

    target = out_path or image_path
    base.convert("RGB").save(target)
    return target
