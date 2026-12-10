from pathlib import Path

from PIL import Image, ImageDraw


W, H = 1290, 2796
OUT = Path(__file__).with_name("06-title-plaque.png")

image = Image.new("RGBA", (W, H), (0, 0, 0, 0))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle(
    (70, 52, 1220, 560),
    radius=220,
    fill=(58, 31, 20, 255),
)
image.save(OUT)
print(OUT)
