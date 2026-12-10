#!/usr/bin/env python3
"""Create isolated scene and coordinate-grid evidence without interpreting the design."""

from __future__ import annotations

import argparse
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


def grid(image: Image.Image) -> Image.Image:
    out = image.convert("RGB")
    draw = ImageDraw.Draw(out)
    font = ImageFont.load_default()
    for i in range(1, 10):
        x = round(out.width * i / 10)
        y = round(out.height * i / 10)
        draw.line((x, 0, x, out.height), fill=(0, 180, 220), width=1)
        draw.line((0, y, out.width, y), fill=(0, 180, 220), width=1)
        draw.text((x + 2, 2), f".{i}", fill=(0, 70, 90), font=font)
        draw.text((2, y + 2), f".{i}", fill=(0, 70, 90), font=font)
    return out


def content_spans(image: Image.Image, expected: int) -> list[tuple[int, int]]:
    """Detect full-height, near-uniform separator columns and return content spans."""
    sample = image.resize((image.width, min(160, image.height)), Image.Resampling.BILINEAR)
    separators = []
    for x in range(sample.width):
        pixels = [sample.getpixel((x, y)) for y in range(sample.height)]
        channels = list(zip(*pixels))
        means = [sum(channel) / len(channel) for channel in channels]
        variances = [sum((value - mean) ** 2 for value in channel) / len(channel)
                     for channel, mean in zip(channels, means)]
        separators.append(max(variances) < 16 and max(means) - min(means) < 8)
    runs = []
    start = None
    for x, is_separator in enumerate(separators + [False]):
        if is_separator and start is None:
            start = x
        elif not is_separator and start is not None:
            if x - start >= 2:
                runs.append((start, x))
            start = None
    spans = []
    cursor = 0
    for left, right in runs:
        if left > cursor:
            spans.append((cursor, left))
        cursor = right
    if cursor < image.width:
        spans.append((cursor, image.width))
    spans = [(left, right) for left, right in spans if right - left >= image.width / (expected * 2)]
    if len(spans) != expected:
        return [(round(image.width * index / expected), round(image.width * (index + 1) / expected))
                for index in range(expected)]
    return spans


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--reference", required=True, type=Path)
    parser.add_argument("--tiles", required=True, type=int)
    parser.add_argument("--output-dir", required=True, type=Path)
    args = parser.parse_args()
    if args.tiles < 1:
        raise ValueError("--tiles must be positive")
    args.output_dir.mkdir(parents=True, exist_ok=True)
    with Image.open(args.reference) as source:
        overview = source.convert("RGB")
    overview.save(args.output_dir / "overview.png")
    spans = content_spans(overview, args.tiles)
    for index, (left, right) in enumerate(spans):
        tile = overview.crop((left, 0, right, overview.height))
        tile.save(args.output_dir / f"tile-{index}.png")
        grid(tile).save(args.output_dir / f"tile-{index}-grid.png")
        tile.resize((tile.width * 2, tile.height * 2), Image.Resampling.LANCZOS).save(
            args.output_dir / f"tile-{index}-2x.png"
        )
    (args.output_dir / "spans.json").write_text(
        __import__("json").dumps({"reference_size": overview.size, "content_spans": spans}, indent=2),
        encoding="utf-8",
    )
    print(f"OK {args.tiles} tiles {spans} -> {args.output_dir}")


if __name__ == "__main__":
    main()
