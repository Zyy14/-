"""Render a wide-canvas geometry preview for the pink-journal template."""

from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


W, H, TILES = 1290, 2796, 5
OUT = Path(__file__).with_name("01-layout-wide-skeleton.png")


def font(size: int):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial.ttf", size)
    except OSError:
        return ImageFont.load_default()


def box(draw, xy, fill, outline, label, label_xy=None):
    draw.rounded_rectangle(xy, radius=36, fill=fill, outline=outline, width=8)
    x, y = label_xy or (xy[0] + 24, xy[1] + 24)
    draw.text((x, y), label, fill=outline, font=font(34))


def rotated_phone(canvas, tile, center, size, angle, label):
    phone = Image.new("RGBA", size, (224, 234, 247, 255))
    d = ImageDraw.Draw(phone)
    d.rounded_rectangle((0, 0, size[0] - 1, size[1] - 1), radius=48, outline=(49, 98, 184), width=10)
    d.text((35, 45), label, fill=(49, 98, 184), font=font(32))
    rotated = phone.rotate(angle, resample=Image.Resampling.BICUBIC, expand=True)
    canvas.alpha_composite(rotated, (tile * W + center[0] - rotated.width // 2, center[1] - rotated.height // 2))


def main():
    image = Image.new("RGBA", (W * TILES, H), (250, 250, 252, 255))
    draw = ImageDraw.Draw(image)
    for tile in range(TILES):
        x = tile * W
        draw.rectangle((x, 0, x + W, H), outline=(46, 55, 64), width=10)
        draw.text((x + 30, 30), f"tile {tile}", fill=(46, 55, 64), font=font(34))

    # Tile 0: two independent AI layers overlap; PIL places all readable text.
    box(draw, (100, 505, 1190, 1960), (255, 238, 215), (225, 145, 34), "AI local-model hero; PIL alpha fade top + bottom")
    box(draw, (65, 1735, 1225, 2575), (255, 246, 225), (225, 145, 34), "AI decorations only; overlaps hero")
    box(draw, (130, 2000, 1160, 2340), (244, 233, 252), (150, 79, 191), "PIL explanatory copy")
    box(draw, (65, 60, 1225, 500), (244, 233, 252), (150, 79, 191), "slogan title")

    # Tile 1: the phone extends 20% of its own width into tile 2.
    rotated_phone(image, 1, (980, 1600), (1031, 2236), 0, "deterministic phone")
    for y in (900, 1450, 2000):
        card = Image.new("RGBA", (180, 420), (221, 246, 243, 255))
        cd = ImageDraw.Draw(card)
        cd.rounded_rectangle((0, 0, 299, 519), radius=24, outline=(36, 163, 154), width=7)
        image.alpha_composite(card, (W + 80, y))
    box(draw, (W + 65, 60, W + 1225, 500), (244, 233, 252), (150, 79, 191), "slogan title")
    draw.text((W + 580, 2580), "phone crosses into tile 2", fill=(49, 98, 184), font=font(28))

    # Tile 2: no title; phone is top-overflow and tilted right by 8 degrees.
    rotated_phone(image, 2, (645, 880), (1031, 2236), 8, "deterministic phone")
    box(draw, (2 * W + 700, 2320, 2 * W + 1220, 2680), (255, 232, 238), (239, 85, 113), "No.1 laurel")

    # Tile 3: both UI fragments are deterministic, with a middle title.
    box(draw, (3 * W + 129, 0, 3 * W + 1160, 970), (224, 234, 247), (49, 98, 184), "deterministic top UI")
    box(draw, (3 * W + 65, 925, 3 * W + 1225, 1370), (244, 233, 252), (150, 79, 191), "slogan title")
    box(draw, (3 * W + 60, 1420, 3 * W + 1230, 2920), (255, 232, 238), (239, 85, 113), "deterministic detail UI; bottom bleed")

    # Tile 4: no AI foreground; all content lives inside the phone UI.
    box(draw, (4 * W + 129, 503, 4 * W + 1160, 2739), (224, 234, 247), (49, 98, 184), "deterministic feed phone")
    box(draw, (4 * W + 65, 60, 4 * W + 1225, 500), (244, 233, 252), (150, 79, 191), "slogan title")

    image.convert("RGB").save(OUT)


if __name__ == "__main__":
    main()
