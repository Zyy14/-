from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


TILE_W = 1290
HEIGHT = 2796
TILES = 5


def load_font(size: int) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    candidates = (
        "/System/Library/Fonts/Supplemental/Times New Roman.ttf",
        "/System/Library/Fonts/NewYork.ttf",
    )
    for path in candidates:
        try:
            return ImageFont.truetype(path, size)
        except OSError:
            pass
    return ImageFont.load_default()


def draw_step(draw: ImageDraw.ImageDraw, tile: int, center_y: int, number: str) -> None:
    center_x = tile * TILE_W + 105
    radius = 74
    color = (255, 255, 255, 245)
    draw.ellipse(
        (center_x - radius, center_y - radius, center_x + radius, center_y + radius),
        outline=color,
        width=7,
    )
    font = load_font(102)
    bbox = draw.textbbox((0, 0), number, font=font)
    x = center_x - (bbox[2] - bbox[0]) / 2
    y = center_y - (bbox[3] - bbox[1]) / 2 - bbox[1]
    draw.text((x, y), number, font=font, fill=color)


def main() -> None:
    image = Image.new("RGBA", (TILE_W * TILES, HEIGHT), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    for tile in range(1, TILES):
        x = tile * TILE_W
        draw.rectangle((x - 9, 0, x + 9, HEIGHT), fill=(245, 249, 251, 255))

    draw_step(draw, 2, 125, "1")
    draw_step(draw, 3, 2240, "2")
    draw_step(draw, 4, 125, "3")

    output = Path(__file__).with_name("structural-overlay.png")
    image.save(output)
    print(output)


if __name__ == "__main__":
    main()
