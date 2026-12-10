"""标题文案叠加（第六步）。

AI 图像模型直接渲染文字不可靠（拼写错误、字体不圆润、看不清）。
因此采用混合方案：模型只生成场景（不画标题），标题由本模块用 PIL 精确叠加。

风格对齐『最终产物参考』（StoreImages/StoreImages03、04）：
  - 圆润粗体字（Arial Rounded MT Bold / SF Rounded）
  - 首单词霓虹发光强调色 + 白色描边（neon glow + white outline）
  - 副标题放进白色圆角胶囊，文字用跟随主题强调色派生的深色（白底可读）
  - 浮起的玻璃质感投影（drop shadow），而非平淡半透明条

样式参数全部收口到 core.text_style.TextStyle（与 core.layouts 对称）：
本模块只负责「按 style 把文字画到画布上」，不再散落魔法数字。
"""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, ImageFilter

from core.text_style import DEFAULT_TEXT_STYLE, TextStyle, readable_on_white


def _font_path(candidates) -> str:
    for p in candidates:
        if Path(p).exists():
            return p
    return ""


def _load_font(size: int, candidates) -> ImageFont.FreeTypeFont:
    fp = _font_path(candidates)
    if fp:
        return ImageFont.truetype(fp, size)
    return ImageFont.load_default()


def _shear_layer(layer: "Image.Image", shear: float, pivot_y: float) -> "Image.Image":
    """对整张透明图层做水平错切（伪斜体），绕垂直坐标 pivot_y 旋转，保持原尺寸。

    Arial Rounded / SF Rounded 无内置斜体字体，故用仿射错切模拟倾斜：
    每一行 y 相对 pivot_y 水平平移 shear*(y - pivot_y)，pivot_y 处零位移。
    正 shear → 顶部右倾（参考图 en1/en6 的前倾斜体观感）。

    AFFINE 反向映射：输出 (x,y) 采样输入 (a*x+b*y+c, d*x+e*y+f)。
    取 a=1,b=shear,c=-shear*pivot_y,d=0,e=1,f=0 → 输入 x = x + shear*(y - pivot_y)。
    图层为整画布尺寸且文本居中带侧边距，小幅 shear 不会溢出。
    """
    if not shear:
        return layer
    return layer.transform(
        layer.size,
        Image.AFFINE,
        (1.0, shear, -shear * pivot_y, 0.0, 1.0, 0.0),
        resample=Image.BICUBIC,
    )


def _vertical_gradient(size, top_rgb, bottom_rgb) -> "Image.Image":
    """生成竖直线性渐变 RGBA 图（顶→底），用作文字/胶囊填充贴图。

    顶部 top_rgb、底部 bottom_rgb，逐行线性插值，alpha 全 255（透明度由 mask 控制）。
    实现：先做 1px 宽的竖条渐变再水平拉伸，避免逐像素 Python 循环。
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


def _draw_pill(pill_layer, pill_shadow_draw, box, radius, pill):
    """把圆角胶囊（投影 + 本体 + 可选竖直渐变 + 可选立体高光）画到 pill_layer。

    fill_gradient 为 None → 纯色 fill_rgba（旧行为，与原两行直绘像素级一致）；
    否则用圆角形状当 mask 裁出竖直渐变贴图（顶→底，不透明）。
    bevel_highlight_rgba 不为 None → 沿内侧描一圈浅色高光（rim light），模拟立体玻璃质感。
    box=(px0,py0,px1,py1)。投影固定向下偏移 2px（与历史一致）。
    """
    px0, py0, px1, py1 = box
    pill_shadow_draw.rounded_rectangle(
        [px0, py0 + 2, px1, py1 + 2], radius=radius,
        fill=(0, 0, 0, pill.shadow_alpha),
    )
    pd = ImageDraw.Draw(pill_layer)
    if pill.fill_gradient is None:
        pd.rounded_rectangle([px0, py0, px1, py1], radius=radius, fill=pill.fill_rgba)
    else:
        # 渐变本体：圆角形状 mask 裁竖直渐变贴图，paste 进胶囊层（保留已画其它胶囊）。
        bw = int(px1 - px0) + 1
        bh = int(py1 - py0) + 1
        shape = Image.new("L", (bw, bh), 0)
        ImageDraw.Draw(shape).rounded_rectangle(
            [0, 0, bw - 1, bh - 1], radius=radius, fill=255,
        )
        grad = _vertical_gradient((bw, bh), pill.fill_gradient[0], pill.fill_gradient[1])
        pill_layer.paste(grad, (int(px0), int(py0)), shape)
    if pill.bevel_highlight_rgba is not None:
        # 立体高光：内侧 rim light（PIL 无 bevel 滤镜，用浅色内描边模拟玻璃质感）。
        inset = max(1, int((py1 - py0) * 0.06))
        pd.rounded_rectangle(
            [px0 + inset, py0 + inset, px1 - inset, py1 - inset],
            radius=max(1, radius - inset),
            outline=pill.bevel_highlight_rgba,
            width=max(1, int((py1 - py0) * 0.045)),
        )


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


def add_headline(
    image_path: str,
    title: str,
    accent_rgb=(255, 238, 88),
    out_path: str | None = None,
    layout_obj=None,
    app_size: tuple[int, int] | None = None,
    style: "TextStyle | None" = None,
    show_subtitle: bool = True,
) -> str:
    """
    叠加高级 App Store 风格文案：
    - 首单词大标题：霓虹强调色 + 白描边 + 高斯模糊投影。
    - 副标题：白色圆角胶囊（带投影）+ readable_on_white(accent) 派生的深色文字。
    - 阴影用独立高斯模糊层合成，保证在任何渐变底色上的清晰度与高级感。

    所有样式参数读自 style（默认 DEFAULT_TEXT_STYLE），向后兼容旧调用。
    """
    title = (title or "").strip()
    if not title:
        return image_path

    style = style or DEFAULT_TEXT_STYLE

    base = Image.open(image_path).convert("RGBA")
    W, H = base.size

    words = title.split()
    first_word = words[0]
    rest_words = words[1:] if show_subtitle else []

    # 大标题与副标题字号，匹配 App Store 上架大图规格
    main_size = max(style.min_main, int(W * style.main_size_frac))
    sub_size = max(style.min_sub, int(W * style.sub_size_frac))

    font_main = _load_font(main_size, style.font_candidates)
    font_sub = _load_font(sub_size, style.font_candidates)

    draw0 = ImageDraw.Draw(base)
    line_gap = int(sub_size * style.line_gap_frac)
    max_text_w = W - int(W * style.side_margin_frac)

    if style.title_mode == "block":
        # 整句同字号大标题（en2/en4/en5）：所有词用 main 字号按可用宽换行，
        # 全部当大字渲染（霓虹填充 + 描边 + 阴影）。最长行超宽则整体等比缩小字号，
        # 直到不溢出侧边距或触底 min_main，避免长句撑破画面。
        block_words = words if show_subtitle else [first_word]
        block_size = main_size
        while True:
            block_font = _load_font(block_size, style.font_candidates)
            wrapped = _wrap_words(block_words, block_font, max_text_w, draw0)
            widest = max(
                (draw0.textlength(" ".join(ln), font=block_font) for ln in wrapped),
                default=0,
            )
            if widest <= max_text_w or block_size <= style.min_main:
                break
            block_size = max(style.min_main, int(block_size * 0.92))
        # block 模式行距以大字号为基准（沿用 sub 基准会让大字挤在一起）。
        line_gap = int(block_size * style.line_gap_frac)
        layout = [[(w, block_font, block_size, True) for w in ln] for ln in wrapped]
    else:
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

    # 副标题胶囊里的文字颜色：强调色派生的「白底可读」深色版本
    pill = style.pill
    # 副标题色：预设固定覆盖优先，否则按 accent_rgb 自动派生「白底可读」深色。
    sub_rgb = style.sub_color_rgb or readable_on_white(accent_rgb)

    # 独立的图层：胶囊投影 / 胶囊本体 / 文字阴影 / 文字
    pill_shadow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    pill_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    shadow_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    text_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
    psd = ImageDraw.Draw(pill_shadow_layer)
    pd = ImageDraw.Draw(pill_layer)
    sd = ImageDraw.Draw(shadow_layer)
    td = ImageDraw.Draw(text_layer)

    # 主标题渐变填充 / 外发光：仅在激活时累积字形 mask，循环后统一处理；
    # 两者都未激活时主标题完全走原 td.text 直绘路径（零漂移）。
    gradient_on = style.main_fill_gradient is not None
    glow_on = style.main_glow_rgba is not None and style.main_glow_blur > 0
    main_fill_mask = Image.new("L", base.size, 0)   # 主标题字形主体（无描边）→ 渐变裁切
    main_glow_mask = Image.new("L", base.size, 0)   # 主标题字形+描边 → 外发光形状
    mfd = ImageDraw.Draw(main_fill_mask)
    mgd = ImageDraw.Draw(main_glow_mask)

    pad_x = int(sub_size * pill.pad_x_frac)
    pad_y = int(sub_size * pill.pad_y_frac)

    y = card_y
    for line, lw in zip(layout, line_widths):
        lh = line_height(line)
        is_sub_line = not line[0][3]

        # 副标题行：先画白色圆角胶囊（含投影），文字稍后画在其上。
        if is_sub_line and pill.enabled:
            px0 = (W - lw) / 2 - pad_x
            px1 = (W + lw) / 2 + pad_x
            py0 = y - pad_y
            py1 = y + lh + pad_y
            radius = int((py1 - py0) * pill.radius_frac)
            _draw_pill(pill_layer, psd, (px0, py0, px1, py1), radius, pill)

        # 主标题行：main_pill 激活时也画胶囊（en6 白字嵌紫色立体胶囊）。
        # 内边距以本行字号 lh 为基准（主标题字大，沿用 sub_size 会过窄）。
        elif (not is_sub_line) and style.main_pill is not None:
            mp = style.main_pill
            mpad_x = int(lh * mp.pad_x_frac)
            mpad_y = int(lh * mp.pad_y_frac)
            px0 = (W - lw) / 2 - mpad_x
            px1 = (W + lw) / 2 + mpad_x
            py0 = y - mpad_y
            py1 = y + lh + mpad_y
            radius = int((py1 - py0) * mp.radius_frac)
            _draw_pill(pill_layer, psd, (px0, py0, px1, py1), radius, mp)

        x = (W - lw) / 2
        for (w, f, sz, is_first) in line:
            ww = td.textlength(w, font=f)
            wy = y + (lh - sz)

            if is_first:
                # 首单词/block 霓虹大字：阴影层 + 强调色填充 + 白描边。
                stroke_w = max(1, int(sz * style.main_stroke_frac))
                for dx, dy in style.shadow_offsets:
                    sd.text((x + dx, wy + dy), w, font=f,
                            fill=(0, 0, 0, style.shadow_alpha))
                if gradient_on or glow_on:
                    # 渐变/发光激活：字形主体累积到 fill mask（无描边）、
                    # 字形+描边累积到 glow mask；描边环此刻画到 text_layer，
                    # 填充留待循环后用渐变贴图刷入（或在仅发光时用 accent 直填）。
                    mfd.text((x, wy), w, font=f, fill=255)
                    mgd.text((x, wy), w, font=f, fill=255,
                             stroke_width=stroke_w, stroke_fill=255)
                    # 先画描边环（描边色），填充区随后由渐变/纯色覆盖。
                    td.text((x, wy), w, font=f, fill=(0, 0, 0, 0),
                            stroke_width=stroke_w,
                            stroke_fill=style.main_stroke_rgba)
                    if not gradient_on:
                        # 仅发光、无渐变：填充仍用 accent 纯色（描边已画）。
                        td.text((x, wy), w, font=f,
                                fill=tuple(accent_rgb) + (255,))
                else:
                    td.text((x, wy), w, font=f, fill=tuple(accent_rgb) + (255,),
                            stroke_width=stroke_w,
                            stroke_fill=style.main_stroke_rgba)
            elif pill.enabled:
                # 副标题在白胶囊上：深色文字，无需阴影描边
                td.text((x, wy), w, font=f, fill=tuple(sub_rgb) + (255,))
            else:
                # 无胶囊兜底：纯白文字 + 阴影（接近历史行为）
                for dx, dy in style.shadow_offsets:
                    sd.text((x + dx, wy + dy), w, font=f,
                            fill=(0, 0, 0, style.shadow_alpha))
                td.text((x, wy), w, font=f, fill=(255, 255, 255, 255))

            x += ww + td.textlength(" ", font=f)
        y += lh + line_gap

    # 胶囊投影模糊后合成在最底层；文字阴影同样模糊。
    # 副标题胶囊（pill.enabled）与主标题胶囊（main_pill）共用 pill_shadow_layer/
    # pill_layer，任一激活就合成；模糊半径取激活者（都激活取较大，避免一糊一锐）。
    main_pill = style.main_pill
    if pill.enabled or main_pill is not None:
        blurs = []
        if pill.enabled:
            blurs.append(pill.shadow_blur)
        if main_pill is not None:
            blurs.append(main_pill.shadow_blur)
        pill_shadow_layer = pill_shadow_layer.filter(
            ImageFilter.GaussianBlur(max(blurs))
        )
        base = Image.alpha_composite(base, pill_shadow_layer)
        base = Image.alpha_composite(base, pill_layer)

    # 主标题渐变填充：用字形主体 mask 把竖直渐变贴入 text_layer（填充描边环内部）。
    # 渐变按字形 bbox 高度展开（而非整画布），保证字内顶→底色彩对比充分。
    if gradient_on:
        bbox = main_fill_mask.getbbox()
        if bbox is not None:
            bx0, by0, bx1, by1 = bbox
            grad = _vertical_gradient(
                (bx1 - bx0, by1 - by0),
                style.main_fill_gradient[0], style.main_fill_gradient[1],
            )
            fill_layer = Image.new("RGBA", base.size, (0, 0, 0, 0))
            fill_layer.paste(grad, (bx0, by0))
            fill_layer.putalpha(main_fill_mask)
            text_layer = Image.alpha_composite(text_layer, fill_layer)

    # 主标题外发光：字形+描边 mask 染发光色、按 alpha 缩放后高斯模糊成光晕，
    # 合成在 text 之下、shadow 之上（en1 粉光晕）。
    glow_layer = None
    if glow_on:
        ga = style.main_glow_rgba[3] if len(style.main_glow_rgba) >= 4 else 255
        glow_layer = Image.new(
            "RGBA", base.size, tuple(style.main_glow_rgba[:3]) + (0,)
        )
        glow_layer.putalpha(main_glow_mask.point(lambda v: v * ga // 255))
        glow_layer = glow_layer.filter(
            ImageFilter.GaussianBlur(style.main_glow_blur)
        )

    # 伪斜体：仅对文字层与文字阴影层做水平错切，胶囊层保持直立（字斜胶囊正，
    # 对齐 en1/en6 观感）。绕文本块垂直中心错切，整体仍居中。发光层随文字一起错切。
    if style.italic_shear:
        pivot_y = card_y + total_h / 2
        shadow_layer = _shear_layer(shadow_layer, style.italic_shear, pivot_y)
        text_layer = _shear_layer(text_layer, style.italic_shear, pivot_y)
        if glow_layer is not None:
            glow_layer = _shear_layer(glow_layer, style.italic_shear, pivot_y)

    shadow_blur = shadow_layer.filter(ImageFilter.GaussianBlur(style.shadow_blur))
    base = Image.alpha_composite(base, shadow_blur)
    if glow_layer is not None:
        base = Image.alpha_composite(base, glow_layer)
    base = Image.alpha_composite(base, text_layer)

    target = out_path or image_path
    base.convert("RGB").save(target)
    return target
