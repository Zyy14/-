#!/usr/bin/env python3
"""通用离线布局预览器：喂本地假截图、跳过 AI 背景 → 只跑 PIL 合成 → 拼图落盘供肉眼验收。

真实批量出图要调 Vertex AI，慢且烧配额，不适合反复看布局效果。本脚本绕开所有 AI 环节
（背景/模特/贴纸生图），只用「纯色渐变底 + 本地截图 + core 合成内核」把一套布局逐页渲染，
把 N 页**边到边**横向拼成一张长图落盘，肉眼即可验收「跨页接缝 / 辉光 / 倾斜方向」。

通用性是重点：布局套由 `--layouts` 参数化，不写死延伸套——以后测任何布局套换参数即可，
延伸套只是缺省值。当某页布局声明 `phone_extends_from_prev` 且上一页布局 `phone_extends_next`
时，自动组装 prev_extend 让跨页接续在预览里可见（复用 core.orchestrator 同一条判据）。

用法（仓库根目录）：
    .venv/bin/python -m scripts.preview_layouts
    .venv/bin/python -m scripts.preview_layouts --layouts centered_top,centered_top,centered_top,centered_top
    .venv/bin/python -m scripts.preview_layouts --layouts a,b,c --shots x.png,y.png,z.png --out outputs/preview
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from PIL import Image

import config
from core.image_utils import _finalize_composite
from core.layouts import get_layout
from core.frame_style import get_frame_style

_ROOT = Path(__file__).resolve().parent.parent
_SHOTS_DIR = _ROOT / "assets" / "screenshots"

# 缺省延伸套：延伸页 → 接收页成对，让「第 N 页右溢、第 N+1 页左缘接续」在拼图里可见。
_DEFAULT_LAYOUTS = [
    "phone_extend_right_tilt_left",
    "phone_extend_receive_tilt_left",
    "phone_extend_right_flat",
    "phone_extend_receive_flat",
]

# 每页渐变底色（顶→底），逐页换色系让页与页的接缝在拼图里一眼可辨。
_PAGE_GRADIENTS = [
    ((32, 54, 92), (14, 22, 44)),      # 深蓝
    ((92, 40, 60), (40, 16, 28)),      # 酒红
    ((30, 78, 66), (12, 34, 30)),      # 墨绿
    ((86, 66, 30), (38, 28, 12)),      # 琥珀
    ((60, 42, 92), (24, 16, 42)),      # 紫
]


def _vertical_gradient(size: tuple[int, int], top_rgb, bottom_rgb) -> Image.Image:
    """生成顶→底垂直渐变 RGB 底图（跳过 AI 背景，纯合成用）。

    先造 1×H 的窄条（逐行算色，只 H 次），再横向拉伸到整宽——避免逐像素双重循环
    在 3.6MP 画布上卡顿。
    """
    w, h = size
    strip = Image.new("RGB", (1, h))
    px = strip.load()
    for y in range(h):
        t = y / max(1, h - 1)
        r = round(top_rgb[0] + (bottom_rgb[0] - top_rgb[0]) * t)
        g = round(top_rgb[1] + (bottom_rgb[1] - top_rgb[1]) * t)
        b = round(top_rgb[2] + (bottom_rgb[2] - top_rgb[2]) * t)
        px[0, y] = (r, g, b)
    return strip.resize((w, h))


def _default_shots(n: int) -> list[str]:
    """从 assets/screenshots 挑现成截图凑够 n 页（不足则循环复用）。"""
    found: list[str] = []
    if _SHOTS_DIR.is_dir():
        for app_dir in sorted(p for p in _SHOTS_DIR.iterdir() if p.is_dir()):
            for shot in sorted(app_dir.glob("*.png")):
                found.append(str(shot))
    if not found:
        return []
    return [found[i % len(found)] for i in range(n)]


def _stitch_horizontal(pages: list[Image.Image]) -> Image.Image:
    """把各页 RGB 图**边到边**横向拼成一张长图（不留间隔，接缝直接可见）。"""
    total_w = sum(p.width for p in pages)
    max_h = max(p.height for p in pages)
    strip = Image.new("RGB", (total_w, max_h), (0, 0, 0))
    x = 0
    for p in pages:
        strip.paste(p, (x, 0))
        x += p.width
    return strip


def _build_page(
    layout_id: str,
    shot_path: str,
    page_index: int,
    out_path: Path,
    prev_extend: dict | None,
) -> None:
    """渲染单页：渐变底 → core 合成内核（跳过 AI 背景/模特/贴纸）→ 存 out_path。"""
    layout_obj = get_layout(layout_id)
    grad_top, grad_bottom = _PAGE_GRADIENTS[(page_index - 1) % len(_PAGE_GRADIENTS)]
    bg = _vertical_gradient((config.CANVAS_WIDTH, config.CANVAS_HEIGHT), grad_top, grad_bottom)
    bg.save(out_path)

    _finalize_composite(
        str(out_path), shot_path, "overlay", None,
        force_corner_overlay=False,
        variant=0,
        layout=layout_obj,
        show_stickers=False,               # 跳过 AI 贴纸
        frame_style=get_frame_style(None),
        prev_extend=prev_extend,
    )


def _resolve_prev_extend(
    layouts: list[str], shots: list[str], idx: int
) -> dict | None:
    """按 core.orchestrator 同一判据组装接收页的 prev_extend：本页声明 from_prev、
    且上一页布局声明 extends_next → 传上一页布局对象 + 上一页截图 + 上一页页索引。否则 None。
    """
    if idx == 0:
        return None
    cur = get_layout(layouts[idx])
    prev = get_layout(layouts[idx - 1])
    if getattr(cur, "phone_extends_from_prev", False) and getattr(prev, "phone_extends_next", False):
        prev_shot = shots[idx - 1]
        if Path(prev_shot).exists():
            return {"shot": prev_shot, "layout": prev, "page_index": idx}  # 上一页页索引=idx（1-based）
    return None


def main() -> int:
    ap = argparse.ArgumentParser(
        description="通用离线布局预览器：本地截图 + 纯色底 → PIL 合成 → 拼图落盘。",
    )
    ap.add_argument(
        "--layouts", default=",".join(_DEFAULT_LAYOUTS),
        help="按页顺序的布局 id，逗号分隔（缺省=内置延伸套）。",
    )
    ap.add_argument(
        "--shots", default="",
        help="本地截图路径，逗号分隔（缺省=从 assets/screenshots 挑现成的，按页循环复用）。",
    )
    ap.add_argument(
        "--out", default=str(_ROOT / "outputs" / "preview"),
        help="输出目录（默认 outputs/preview/）。",
    )
    args = ap.parse_args()

    layouts = [s.strip() for s in args.layouts.split(",") if s.strip()]
    if not layouts:
        print("错误：--layouts 至少要有一个布局 id", file=sys.stderr)
        return 2

    if args.shots.strip():
        shots = [s.strip() for s in args.shots.split(",") if s.strip()]
        # 截图数不足页数时循环复用，让页数由 --layouts 决定。
        shots = [shots[i % len(shots)] for i in range(len(layouts))]
    else:
        shots = _default_shots(len(layouts))

    if not shots:
        print(
            f"错误：未提供 --shots 且 {_SHOTS_DIR} 下无可用截图",
            file=sys.stderr,
        )
        return 2

    missing = [s for s in shots if not Path(s).exists()]
    if missing:
        print(f"错误：以下截图不存在：{missing}", file=sys.stderr)
        return 2

    out_dir = Path(args.out)
    out_dir.mkdir(parents=True, exist_ok=True)

    pages: list[Image.Image] = []
    manifest_pages: list[dict] = []
    for i, layout_id in enumerate(layouts):
        page_index = i + 1
        shot_path = shots[i]
        prev_extend = _resolve_prev_extend(layouts, shots, i)
        page_path = out_dir / f"page_{page_index:02d}.png"
        _build_page(layout_id, shot_path, page_index, page_path, prev_extend)
        with Image.open(page_path) as im:
            pages.append(im.convert("RGB").copy())
        manifest_pages.append({
            "page_index": page_index,
            "layout_id": layout_id,
            "shot": shot_path,
            "png": page_path.name,
            "prev_extend_from": (
                {"layout_id": layouts[i - 1], "shot": shots[i - 1], "page_index": i}
                if prev_extend else None
            ),
        })
        print(f"第 {page_index} 页 → 布局 {layout_id} / 截图 {Path(shot_path).name}"
              + ("（接续上一页右溢半边）" if prev_extend else ""))

    strip = _stitch_horizontal(pages)
    strip_path = out_dir / "preview_strip.png"
    strip.save(strip_path)

    manifest = {
        "canvas": [config.CANVAS_WIDTH, config.CANVAS_HEIGHT],
        "pages": manifest_pages,
        "strip": strip_path.name,
    }
    (out_dir / "manifest.json").write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8",
    )

    print(f"\n拼图落盘：{strip_path}")
    print(f"单页 PNG：{out_dir}/page_*.png")
    print(f"清单：{out_dir / 'manifest.json'}")
    print("评估提示：延伸套下第 N 页手机右溢、第 N+1 页左缘应接续出现同一手机右半（含辉光）。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
