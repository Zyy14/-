"""从原始白底位置图生成绿幕版位置图；圆形几何完全保持不变。"""
from pathlib import Path

from PIL import Image


HERE = Path(__file__).parent
SOURCE = HERE / "03-hero-composition-guide.png"
OUT = HERE / "05-hero-greenscreen-composition-guide.png"


def main() -> None:
    image = Image.open(SOURCE).convert("RGBA")
    pixels = image.load()
    for y in range(image.height):
        for x in range(image.width):
            r, g, b, a = pixels[x, y]
            # 原 guide 的留白是近白色；只替换它，保留橙色圆形和粉色边缘的原始几何。
            if a and r >= 245 and g >= 245 and b >= 245:
                pixels[x, y] = (0, 255, 0, 255)
    image.save(OUT)


if __name__ == "__main__":
    main()
