"""Prepare the user-supplied hero mockup as a transparent wide-canvas layer.

The source composition is deliberately not rotated, cropped, or perspective-corrected:
the user confirmed its current perspective and placement are final.
"""
from pathlib import Path

from PIL import Image


ROOT = Path(__file__).resolve().parents[2]
SOURCE = Path("/Users/hql/Downloads/图片/新模板/模板5/20260804-195309.png")
TITLE_SOURCE = Path("/Users/hql/Downloads/图片/新模板/模板5/20260805-103000.png")
OUT = Path(__file__).with_name("hero_mockup_layer.png")
RAW_OUT = Path(__file__).with_name("hero_mockup_source.png")
TITLE_OUT = Path(__file__).with_name("title-style-reference.png")
CANVAS = (1290 * 5, 2796)


def main() -> None:
    source = Image.open(SOURCE).convert("RGBA")
    source.save(RAW_OUT)
    Image.open(TITLE_SOURCE).convert("RGBA").save(TITLE_OUT)
    # Keep the supplied mockup's own perspective and visual orientation intact.
    # Fit it into tile 0 only, retaining alpha and leaving the rest transparent.
    max_size = (1210, 2796)
    source.thumbnail(max_size, Image.Resampling.LANCZOS)
    layer = Image.new("RGBA", CANVAS, (0, 0, 0, 0))
    x = (1290 - source.width) // 2
    y = max(0, 2796 - source.height)
    layer.alpha_composite(source, (x, y))
    layer.save(OUT)
    print(OUT)
    print(RAW_OUT)
    print(TITLE_OUT)


if __name__ == "__main__":
    main()
