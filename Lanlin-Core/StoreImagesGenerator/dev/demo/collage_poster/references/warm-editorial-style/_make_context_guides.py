"""Generate line-only guides for the three phone-surrounding context collages."""
from pathlib import Path

from PIL import Image, ImageDraw


HERE = Path(__file__).parent
SIZE = (1290, 2796)


def _guide(name: str, slots: list[tuple[str, tuple[int, int, int, int]]]) -> None:
    image = Image.new("RGB", SIZE, "white")
    draw = ImageDraw.Draw(image)

    # Line-only safe zones: title above, dominant phone below. No fills are used,
    # so the reference cannot be mistaken for a colored poster panel.
    draw.rounded_rectangle((90, 95, 1200, 500), radius=44, outline=(176, 181, 187), width=6)
    draw.rounded_rectangle((125, 650, 1165, 2770), radius=118, outline=(82, 88, 96), width=10)

    for shape, box in slots:
        if shape == "circle":
            draw.ellipse(box, outline=(220, 92, 122), width=12)
        else:
            draw.rounded_rectangle(box, radius=42, outline=(220, 92, 122), width=12)

    image.save(HERE / name)


def main() -> None:
    _guide(
        "08-context-guide-tile1.png",
        [
            ("square", (105, 820, 390, 1105)),
            ("circle", (100, 1840, 440, 2180)),
            ("square", (875, 1180, 1185, 1490)),
        ],
    )
    _guide(
        "09-context-guide-tile2.png",
        [
            ("circle", (95, 1240, 425, 1570)),
            ("square", (860, 790, 1185, 1115)),
            ("circle", (920, 1900, 1185, 2165)),
        ],
    )
    _guide(
        "10-context-guide-tile3.png",
        [
            ("circle", (95, 800, 390, 1095)),
            ("square", (90, 1830, 440, 2180)),
            ("square", (835, 1220, 1170, 1555)),
        ],
    )


if __name__ == "__main__":
    main()
