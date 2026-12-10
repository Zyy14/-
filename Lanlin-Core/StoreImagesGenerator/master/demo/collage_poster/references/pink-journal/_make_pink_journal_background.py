"""Render the fixed pink journal background used by every output tile."""
from pathlib import Path
import random

from PIL import Image, ImageDraw, ImageFilter

W, H = 1290, 2796
OUT = Path(__file__).with_name("pink-journal-background.png")


def blend(a: tuple[int, int, int], b: tuple[int, int, int], amount: float) -> tuple[int, int, int]:
    return tuple(round(x + (y - x) * amount) for x, y in zip(a, b))


def main() -> None:
    image = Image.new("RGB", (W, H))
    pixels = image.load()
    top, bottom = (249, 160, 195), (255, 224, 232)
    for y in range(H):
        color = blend(top, bottom, y / max(1, H - 1))
        for x in range(W):
            pixels[x, y] = color

    glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    glow_draw = ImageDraw.Draw(glow)
    glow_draw.ellipse((-380, 520, 560, 1480), fill=(255, 249, 252, 78))
    glow_draw.ellipse((760, -300, 1620, 560), fill=(255, 238, 246, 68))
    glow_draw.ellipse((300, 2080, 1550, 3250), fill=(255, 249, 251, 88))
    image = Image.alpha_composite(image.convert("RGBA"), glow.filter(ImageFilter.GaussianBlur(130)))

    rng = random.Random(20260812)
    draw = ImageDraw.Draw(image, "RGBA")
    for _ in range(240):
        x, y = rng.randrange(W), rng.randrange(H)
        radius = rng.choice((1, 1, 1, 2, 2, 3))
        draw.ellipse((x - radius, y - radius, x + radius, y + radius), fill=(255, 255, 255, rng.randrange(55, 145)))
    for x, y, radius in ((105, 195, 20), (1145, 310, 15), (210, 1050, 17), (1080, 1530, 18), (150, 2260, 19), (1120, 2440, 15)):
        draw.line((x - radius, y, x + radius, y), fill=(255, 255, 255, 190), width=3)
        draw.line((x, y - radius, x, y + radius), fill=(255, 255, 255, 190), width=3)
        draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=(255, 255, 255, 220))
    image.convert("RGB").save(OUT)


if __name__ == "__main__":
    main()
