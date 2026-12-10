from pathlib import Path

from PIL import Image, ImageDraw


TILE_W, H, TILES = 1290, 2796, 4
W = TILE_W * TILES
OUT = Path(__file__).with_name("07-clean-background.png")

# One quiet continuous editorial field. The single chocolate support mass is
# deliberately deterministic: runtime theme analysis must not add scenery,
# grids, motifs, glows, or extra competing shapes to the background.
image = Image.new("RGB", (W, H), (255, 247, 235))
draw = ImageDraw.Draw(image)
draw.rounded_rectangle(
    (TILE_W + 55, 650, W + 520, 2680),
    radius=720,
    fill=(58, 31, 20),
)
image.save(OUT)
print(OUT)
