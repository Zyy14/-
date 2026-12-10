"""Render the fixed tile-0 composition guide used by pink-journal AI layers."""
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1290, 2796
OUT = Path(__file__).with_name("03-hero-composition-guide.png")


def font(size: int):
    try:
        return ImageFont.truetype("/System/Library/Fonts/Supplemental/Arial Bold.ttf", size)
    except OSError:
        return ImageFont.load_default()


def label(draw: ImageDraw.ImageDraw, xy: tuple[int, int], text: str, fill: str) -> None:
    draw.text(xy, text, fill=fill, font=font(30), stroke_width=2, stroke_fill="#FFFFFF")


def main() -> None:
    im = Image.new("RGB", (W, H), "#00ff00")
    draw = ImageDraw.Draw(im, "RGBA")
    draw.rectangle((52, 56, 1239, 447), fill=(255, 255, 255, 40), outline="#FFFFFF", width=8)
    label(draw, (86, 90), "TOP TITLE SAFE ZONE", "#7C1951")
    draw.rectangle((0, 300, 1289, 1930), fill=(255, 130, 190, 145), outline="#8A174F", width=10)
    label(draw, (42, 350), "FULL-WIDTH EDITORIAL HERO PHOTO", "#8A174F")
    draw.rectangle((0, 300, 1289, 544), fill=(255, 255, 255, 90))
    label(draw, (510, 395), "PIL TOP 15% FADE", "#8A174F")
    draw.rectangle((0, 1686, 1289, 1930), fill=(255, 255, 255, 90))
    label(draw, (490, 1780), "PIL BOTTOM 15% FADE", "#8A174F")
    draw.rectangle((52, 1930, 1239, 2795), fill=(255, 228, 90, 115), outline="#E28B00", width=8)
    label(draw, (86, 1970), "LOWER DECORATION BAND", "#8A5600")
    draw.rounded_rectangle((129, 2195, 1161, 2531), radius=32, fill=(255, 255, 255, 210), outline="#7C1951", width=8)
    label(draw, (420, 2325), "TITLE CENTER Y = 2363", "#7C1951")
    im.save(OUT)


if __name__ == "__main__":
    main()
