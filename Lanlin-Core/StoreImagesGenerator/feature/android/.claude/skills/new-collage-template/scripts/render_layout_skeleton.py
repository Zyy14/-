#!/usr/bin/env python3
"""Render deterministic P0/P1 layout evidence from a template-read manifest."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


COLORS = {
    "P0": (232, 74, 95, 255),
    "P1": (22, 151, 142, 255),
    "frame": (51, 94, 168, 255),
    "title_zone": (143, 71, 181, 255),
    "ai_region": (225, 145, 42, 255),
}


def rect_for(element: dict, width: int, height: int) -> tuple[int, int, int, int]:
    rect = element.get("rect")
    if rect is None:
        normalized = element.get("rect_norm")
        if normalized is None:
            raise ValueError(f"{element.get('id', '<unnamed>')} is missing rect or rect_norm")
        rect = [normalized[0] * width, normalized[1] * height,
                normalized[2] * width, normalized[3] * height]
    if len(rect) != 4:
        raise ValueError(f"{element.get('id', '<unnamed>')} rect must have four values")
    x, y, w, h = (round(value) for value in rect)
    return x, y, x + w, y + h


def render_scene(scene: dict, reference: Path | None) -> tuple[Image.Image, Image.Image]:
    canvas = scene.get("canvas", {})
    width, height = canvas.get("w"), canvas.get("h")
    if not isinstance(width, int) or not isinstance(height, int):
        raise ValueError(f"{scene.get('id', '<unnamed scene>')} is missing integer canvas.w/canvas.h")

    elements = scene.get("elements", [])
    if not elements:
        raise ValueError(f"{scene.get('id', '<unnamed scene>')} has no elements")
    for item in elements:
        if item.get("role") not in {"P0", "P1"}:
            raise ValueError(f"{item.get('id', '<unnamed>')} must be P0 or P1")
        if "z_order" not in item:
            raise ValueError(f"{item.get('id', '<unnamed>')} is missing z_order")

    skeleton = Image.new("RGBA", (width, height), (248, 250, 252, 255))
    draw = ImageDraw.Draw(skeleton, "RGBA")
    font = ImageFont.load_default()
    draw.rectangle((0, 0, width - 1, height - 1), outline=(38, 50, 56, 255), width=4)
    draw.text((18, 18), scene.get("id", "scene"), fill=(38, 50, 56, 255), font=font)

    for item in sorted(elements, key=lambda value: value["z_order"]):
        x0, y0, x1, y1 = rect_for(item, width, height)
        color = COLORS.get(item.get("kind"), COLORS[item["role"]])
        fill = (*color[:3], 32) if item.get("kind") != "ai_region" else (*color[:3], 56)
        draw.rounded_rectangle((x0, y0, x1, y1), radius=10, fill=fill, outline=color, width=5)
        label = f"{item['role']} {item.get('id', '')} z{item['z_order']}"
        draw.rectangle((x0, max(0, y0 - 19), x0 + max(100, len(label) * 7), y0), fill=(255, 255, 255, 220))
        draw.text((x0 + 3, max(1, y0 - 17)), label, fill=color, font=font)

    overlay = skeleton.copy()
    if reference:
        with Image.open(reference) as source:
            source = source.convert("RGBA")
            source.thumbnail((width, height))
            background = Image.new("RGBA", (width, height), (255, 255, 255, 255))
            background.alpha_composite(source, ((width - source.width) // 2, (height - source.height) // 2))
        overlay = Image.blend(background, skeleton, 0.48)
    return skeleton, overlay


def contact_sheet(images: list[Image.Image]) -> Image.Image:
    max_w = max(image.width for image in images)
    max_h = max(image.height for image in images)
    sheet = Image.new("RGBA", (max_w * len(images), max_h), (255, 255, 255, 255))
    for index, image in enumerate(images):
        sheet.alpha_composite(image, (index * max_w, 0))
    return sheet


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--manifest", required=True, type=Path)
    parser.add_argument("--output-dir", required=True, type=Path)
    parser.add_argument("--references", nargs="*", default=[], type=Path)
    args = parser.parse_args()

    manifest = json.loads(args.manifest.read_text())
    scenes = manifest.get("scenes", [])
    if not scenes:
        raise ValueError("manifest must contain non-empty scenes")
    if args.references and len(args.references) != len(scenes):
        raise ValueError("--references must provide one image per scene, or be omitted")

    rendered = [render_scene(scene, args.references[index] if args.references else None)
                for index, scene in enumerate(scenes)]
    args.output_dir.mkdir(parents=True, exist_ok=True)
    contact_sheet([item[0] for item in rendered]).convert("RGB").save(args.output_dir / "01-layout-skeleton.png")
    contact_sheet([item[1] for item in rendered]).convert("RGB").save(args.output_dir / "01-layout-overlay.png")


if __name__ == "__main__":
    main()
