"""Render the original V/slash artwork with optical padding for desktop icons.

Requires Pillow. The app identifier and data directories are independent of
the public product name; generating artwork never touches application data.
"""
from pathlib import Path
import subprocess
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
SCALE = 4
master = Image.new("RGBA", (1024 * SCALE, 1024 * SCALE), (0, 0, 0, 0))
draw = ImageDraw.Draw(master)
draw.rounded_rectangle((0, 0, 1024 * SCALE - 1, 1024 * SCALE - 1), radius=240 * SCALE, fill="#213A30")
draw.polygon([(x * SCALE, y * SCALE) for x, y in [(260, 250), (390, 250), (505, 600), (620, 250), (750, 250), (560, 750), (445, 750)]], fill="#A0EBCB")
draw.polygon([(x * SCALE, y * SCALE) for x, y in [(727, 666), (782, 666), (690, 850), (635, 850)]], fill="#679B85")

# 81.25% optical size: transparent padding is not a painted frame or border.
iconset = ROOT / "native/StudioLogo.iconset"
iconset.mkdir(exist_ok=True)
for size in (16, 32, 128, 256, 512):
    for factor in (1, 2):
        pixels = size * factor
        body = round(pixels * 832 / 1024)
        icon = Image.new("RGBA", (pixels, pixels), (0, 0, 0, 0))
        icon.alpha_composite(master.resize((body, body), Image.Resampling.LANCZOS), ((pixels - body) // 2, (pixels - body) // 2))
        suffix = "@2x" if factor == 2 else ""
        icon.save(iconset / f"icon_{size}x{size}{suffix}.png")

subprocess.run(["iconutil", "-c", "icns", str(iconset), "-o", str(ROOT / "native/StudioLogo.icns")], check=True)
windows_icon = Image.open(iconset / "icon_512x512.png")
windows_icon.save(ROOT / "windows/assets/logo.png")
windows_icon.save(ROOT / "windows/assets/icon.ico", sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])

largest = Image.open(iconset / "icon_512x512@2x.png")
bounds = largest.getchannel("A").getbbox()
assert bounds == (96, 96, 928, 928), bounds
assert largest.getpixel((512, 96))[:3] == (33, 58, 48)
print("Generated borderless icons; 1024px canvas, 832px artwork, 96px transparent padding on each side.")
