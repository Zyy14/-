"""生成 pixelart-cards 的版式示意图 hero.png（线框占位，不含真实内容）。

用途：喂给 overlay_foreground 当版式参考。新链路下手机已由 place_phone 用 PIL 精确贴到
底图上，AI 在这一步**只画三张作品卡**。故本示意图里：
  - 手机只画一个**淡色轮廓**，仅供 AI 对位（说明卡片压在手机中部前面），AI 不画它。
  - 三张作品卡画成**实心占位块**，钉死它们的位置 / 大小 / 倾斜，AI 严格照此画三张卡。

几何与 place_phone(height_frac=0.70, top_frac=0.24, anchor=bottom) 的实测机身框对齐：
在 1290×2796 画布上机身 bbox≈(99,575)-(1192,2746)，本图取其半尺寸 645×1398 同比映射。

确定性纯 PIL：随时可重跑覆盖。
"""
from __future__ import annotations

from PIL import Image, ImageDraw

W, H = 645, 1398
BG = (245, 245, 247, 255)
CARD_BODY = (252, 252, 253, 255)     # 卡片本体（白底，明确「这是一张卡」）
CARD_FILL = (205, 208, 214, 255)     # 卡内作品缩略图区（灰）
CARD_EDGE = (120, 124, 132, 255)     # 占位卡描边
PHONE_OUTLINE = (200, 203, 210, 255)  # 手机参考轮廓（淡，AI 不画它）
NAME_BAR = (170, 174, 182, 255)      # 卡片底部作品名占位条

# —— place_phone 实测机身框（1290×2796）→ 本图半尺寸映射 ——
PH_X0, PH_Y0, PH_X1, PH_Y1 = 99, 575, 1192, 2746          # 机身 bbox（全尺寸）
SC = W / 1290.0                                            # 半尺寸缩放
phone_box = (int(PH_X0 * SC), int(PH_Y0 * SC), int(PH_X1 * SC), int(PH_Y1 * SC))
phone_mid_y = (phone_box[1] + phone_box[3]) // 2           # 机身垂直中点 ≈ 830
phone_cx = (phone_box[0] + phone_box[2]) // 2
phone_w = phone_box[2] - phone_box[0]


def rounded_card(size, fill, edge, radius, edge_w=4, with_name_bar=True):
    """一张作品卡占位。返回 RGBA。

    画成「白底卡 + 内部作品缩略图区 + 底部作品名条」的真实卡片结构，而不是一整块实心灰
    ——实心块会被出图模型误读成「这片区域要填满内容」，进而画出一整幅铺满的大作品。
    """
    w, h = size
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    # 卡片本体：白底 + 描边（明确这是一张卡，不是一块内容区）
    d.rounded_rectangle([0, 0, w - 1, h - 1], radius=radius, fill=CARD_BODY, outline=edge, width=edge_w)
    # 内部作品缩略图区：卡片上部的一个方形灰块，四周留出卡片白边
    pad = max(4, int(w * 0.08))
    thumb_h = int(h * 0.66)
    d.rounded_rectangle(
        [pad, pad, w - 1 - pad, pad + thumb_h],
        radius=max(2, int(radius * 0.5)), fill=fill,
    )
    if with_name_bar:
        # 底部作品名占位条（居中短横条，落在缩略图下方的白边区）
        bar_w, bar_h = int(w * 0.5), max(6, int(h * 0.05))
        bx = (w - bar_w) // 2
        by = pad + thumb_h + max(6, int(h * 0.06))
        d.rounded_rectangle([bx, by, bx + bar_w, by + bar_h], radius=bar_h // 2, fill=NAME_BAR)
    return im


def paste_rot(canvas, sprite, center_xy, angle_deg):
    """把 sprite 旋转后按中心点贴到 canvas（RGBA over）。"""
    rot = sprite.rotate(angle_deg, expand=True, resample=Image.BICUBIC)
    cx, cy = center_xy
    x = int(cx - rot.width / 2)
    y = int(cy - rot.height / 2)
    canvas.alpha_composite(rot, (x, y))


def main():
    canvas = Image.new("RGBA", (W, H), BG)
    d = ImageDraw.Draw(canvas)

    # —— 手机参考轮廓（淡；仅对位用，AI 不画）——
    d.rounded_rectangle(list(phone_box), radius=int(phone_w * 0.14), outline=PHONE_OUTLINE, width=3)

    # —— 三张作品卡（实心占位，钉死位置/大小/倾斜；三张大小完全一致）——
    card_w = int(W * 0.34)
    card_h = int(card_w * 1.28)
    card_radius = int(card_w * 0.10)

    row_cy = phone_mid_y                    # 卡片行 = 手机垂直中部
    side_dx = int(phone_w * 0.32)           # 左右卡向中间靠拢
    left_center = (phone_cx - side_dx, row_cy)
    right_center = (phone_cx + side_dx, row_cy)
    front_center = (phone_cx, int(row_cy - card_h * 0.18))  # 中间卡上移

    # 绘制顺序即层叠：左右卡 → 中间卡（最前，端正）
    left_card = rounded_card((card_w, card_h), CARD_FILL, CARD_EDGE, card_radius)
    right_card = rounded_card((card_w, card_h), CARD_FILL, CARD_EDGE, card_radius)
    paste_rot(canvas, left_card, left_center, +11)    # 向左微倾
    paste_rot(canvas, right_card, right_center, -11)  # 向右微倾

    front_card = rounded_card((card_w, card_h), CARD_FILL, CARD_EDGE, card_radius)
    paste_rot(canvas, front_card, front_center, 0)    # 最前，端正

    out = "references/pixelart-cards/hero.png"
    canvas.convert("RGB").save(out)
    print("saved", out, canvas.size)
    print(f"  phone_box={phone_box} mid_y={phone_mid_y}")
    print(f"  cards: left={left_center} right={right_center} front={front_center} size=({card_w}x{card_h})")


if __name__ == "__main__":
    main()
