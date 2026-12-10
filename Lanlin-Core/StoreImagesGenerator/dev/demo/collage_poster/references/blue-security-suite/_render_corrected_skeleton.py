"""Render the user-confirmed intermediate layout skeleton with rotations."""

import json
import math
from pathlib import Path

from PIL import Image, ImageColor, ImageDraw, ImageFont

ROOT = Path(__file__).parent
MANIFEST = ROOT / "01-layout-manifest.json"
OUT = ROOT / "01-layout-skeleton.png"
P12_OUT = ROOT / "p12-layout-guide.png"
LAYER_GUIDES = {
    2: ROOT / "p3-layer-guide.png",
    3: ROOT / "p4-layer-guide.png",
    4: ROOT / "p5-layer-guide.png",
}
W, H = 1290, 2796
COLORS = {"frame": "#3561ae", "title_zone": "#8f47b5", "ai_region": "#e1912a", "P0": "#e84a5f", "P1": "#16978e"}


def box(element):
    if "rect" in element:
        return element["rect"]
    x, y, w, h = element["rect_norm"]
    return [round(x * W), round(y * H), round(w * W), round(h * H)]


def rotated_points(x, y, w, h, deg):
    cx, cy = x + w / 2, y + h / 2
    rad = math.radians(deg)
    points = []
    for px, py in ((x, y), (x + w, y), (x + w, y + h), (x, y + h)):
        dx, dy = px - cx, py - cy
        points.append((cx + dx * math.cos(rad) - dy * math.sin(rad), cy + dx * math.sin(rad) + dy * math.cos(rad)))
    return points


manifest = json.loads(MANIFEST.read_text())
sheet = Image.new("RGBA", (W * 5, H), "#f8fafc")
font = ImageFont.load_default()
shared_drawn = set()
for index, scene in enumerate(manifest["scenes"]):
    draw = ImageDraw.Draw(sheet, "RGBA")
    ox = index * W
    draw.rectangle((ox, 0, ox + W - 1, H - 1), outline="#263238", width=4)
    draw.text((ox + 18, 18), f"p{index + 1}", fill="#263238", font=font)
    for item in sorted(scene["elements"], key=lambda v: v["z_order"]):
        shared_id = item.get("shared_id")
        if shared_id:
            if shared_id in shared_drawn:
                continue
            shared_drawn.add(shared_id)
            x, y, width, height = item["source_frame_full"]
            x += ox
        else:
            x, y, width, height = box(item)
            x += ox
        color = COLORS.get(item.get("kind"), COLORS[item["role"]])
        pts = rotated_points(x, y, width, height, item.get("rotation_deg", 0))
        draw.polygon(pts, fill=(*ImageColor.getrgb(color), 32))
        draw.line(pts + [pts[0]], fill=color, width=5, joint="curve")
        label = item["label"]
        draw.text((min(p[0] for p in pts), max(0, min(p[1] for p in pts) - 18)), label, fill=color, font=font)
background = Image.new("RGBA", sheet.size, "#f8fafc")
background.alpha_composite(sheet)
background.convert("RGB").save(OUT)

# p1/p2 的 AI 前景只能看一张局部指引：不带 p1/p2 标题或 p3–p5 信息，保留被冻结的共享手机和
# 两个由 AI 决定内部视觉、但 bbox 已确定的节点。正角度在此 PIL 预览里是顺时针（顶部向右）。
p12 = Image.new("RGBA", (W * 2, H), "#f8fafc")
draw = ImageDraw.Draw(p12, "RGBA")
for x, label in ((0, "p1"), (W, "p2")):
    draw.rectangle((x, 0, x + W - 1, H - 1), outline="#263238", width=4)
    draw.text((x + 18, 18), label, fill="#263238", font=font)

phone = next(item for item in manifest["scenes"][0]["elements"]
             if item.get("shared_id") == "shared_phone_01")
x, y, width, height = phone["source_frame_full"]
pts = rotated_points(x, y, width, height, phone["rotation_deg"])
draw.polygon(pts, fill=(*ImageColor.getrgb(COLORS["frame"]), 32))
draw.line(pts + [pts[0]], fill=COLORS["frame"], width=5, joint="curve")
draw.text((x, max(0, y - 18)), "frozen shared phone · top leans right", fill=COLORS["frame"], font=font)

# p1 容许一到两张独立的内容放大说明卡；两张之间固定留白，且仅轻碰手机边缘。
for index, (ex, ey, ew, eh) in enumerate(((85, 1170, 330, 700), (930, 570, 255, 510)), start=1):
    pts = rotated_points(ex, ey, ew, eh, 20)
    draw.polygon(pts, fill=(225, 145, 42, 48))
    draw.line(pts + [pts[0]], fill="#e1912a", width=5, joint="curve")
    draw.text((min(p[0] for p in pts), max(0, min(p[1] for p in pts) - 18)), f"p1 card {index}",
              fill="#e1912a", font=font)

# p2 只容许一张小型概览卡，保留大面积共享手机可见。
ex, ey, ew, eh = 1600, 1000, 530, 340
pts = rotated_points(ex, ey, ew, eh, 20)
draw.polygon(pts, fill=(151, 101, 207, 64))
draw.line(pts + [pts[0]], fill="#9765cf", width=5, joint="curve")
draw.text((min(p[0] for p in pts), max(0, min(p[1] for p in pts) - 18)), "p2 one overview card",
          fill="#9765cf", font=font)

p12.convert("RGB").save(P12_OUT)

# 单格 AI 层必须看到单格坐标系，不能把五格总骨架缩进一张参考图。蓝色是冻结手机，
# 橙色是小型摄影情境图的最大边界。全部只画轮廓线，避免模型把引导色复制成实心卡片。
PERIPHERAL_PHOTO_TARGETS = {
    2: [
        ((18, 880, 335, 430), "small photo A · upper-left edge"),
        ((970, 1510, 295, 405), "small photo B · right edge"),
    ],
    3: [
        ((980, 900, 285, 420), "small photo A · upper-right edge"),
        ((20, 1700, 315, 410), "small photo B · lower-left edge"),
    ],
    4: [
        ((18, 1060, 330, 455), "main context photo · left edge"),
        ((995, 1840, 260, 330), "tiny supporting photo · right edge"),
    ],
}
for scene_index, output_path in LAYER_GUIDES.items():
    guide = Image.new("RGBA", (W, H), "#f8fafc")
    draw = ImageDraw.Draw(guide, "RGBA")
    draw.rectangle((0, 0, W - 1, H - 1), outline="#263238", width=4)
    draw.rectangle((75, 65, W - 75, 510), outline=COLORS["title_zone"], width=5)
    draw.text((90, 82), "reserved title zone - leave empty", fill=COLORS["title_zone"], font=font)
    phone = next(item for item in manifest["scenes"][scene_index]["elements"] if item["id"] == "phone")
    px, py, pw, ph = box(phone)
    phone_pts = rotated_points(px, py, pw, ph, phone.get("rotation_deg", 0))
    draw.line(phone_pts + [phone_pts[0]], fill=COLORS["frame"], width=5, joint="curve")
    draw.text((max(0, px), max(520, py - 20)), "frozen phone - do not redraw", fill=COLORS["frame"], font=font)

    for (tx, ty, tw, th), label in PERIPHERAL_PHOTO_TARGETS[scene_index]:
        draw.rounded_rectangle((tx, ty, tx + tw, ty + th), radius=28,
                               outline=COLORS["ai_region"], width=6)
        draw.text((tx + 14, ty + 14), label, fill=COLORS["ai_region"], font=font)
    guide.convert("RGB").save(output_path)
