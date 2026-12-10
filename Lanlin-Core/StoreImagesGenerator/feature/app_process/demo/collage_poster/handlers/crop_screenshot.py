"""crop_screenshot handler：把截图规整到目标尺寸，支持多种适配方式与对齐锚点。

用途：card-fan 等模板在套机模/送进 AI 出图前，先把用户截图统一到某个像素尺寸，
避免截图原始比例与机模比例不符导致的形变或错位。

inputs 契约：
  - 第 1 张 **Image**：待处理的截图。多于一张时取第 1 张，其余忽略。

params：
  - `target_size`（必填）：`[w, h]` 目标像素尺寸。
  - `fit`（可选，默认 `"cover"`）：适配方式
      - `"cover"`   等比缩放铺满目标，溢出按 `anchor` 裁掉（不变形、不留空）。
      - `"contain"` 等比缩放完整放入目标，不足处用 `pad_color` 补边（不变形、不裁切）。
      - `"stretch"` 直接拉伸到目标尺寸（会变形）。
  - `anchor`（可选，默认 `"center"`）：cover 裁切 / contain 补边的对齐方式
      - 纵向：`"top"` / `"center"` / `"bottom"`
      - 横向：`"left"` / `"center"` / `"right"`
      可写单值（如 `"top"` = 纵 top、横 center）或 `"top-left"` 这类组合。
  - `pad_color`（可选，仅 contain 用，默认透明 `[0,0,0,0]`）：`[r,g,b]` 或 `[r,g,b,a]`。

产物：目标尺寸的 RGBA `Image`。
"""
from __future__ import annotations

from typing import Any

from PIL import Image

_V_ANCHORS = {"top", "center", "bottom"}
_H_ANCHORS = {"left", "center", "right"}


def handle_crop_screenshot(ctx, inputs: Any, params: dict) -> Image.Image:
    """把截图规整到 params.target_size：fit 决定 cover/contain/stretch，anchor 决定对齐。"""
    shot = _first_image(inputs)
    tw, th = _target_size(params)
    fit = str(params.get("fit", "cover") or "cover").strip().lower()
    va, ha = _parse_anchor(params.get("anchor", "center"))

    shot = shot.convert("RGBA")
    if fit == "stretch":
        return shot.resize((tw, th), Image.LANCZOS)
    if fit == "contain":
        return _contain(shot, tw, th, va, ha, params.get("pad_color"))
    if fit == "cover":
        return _cover(shot, tw, th, va, ha)
    raise ValueError(f"crop_screenshot params.fit 非法：{fit!r}（cover/contain/stretch）")


def _cover(im: Image.Image, tw: int, th: int, va: str, ha: str) -> Image.Image:
    """等比缩放铺满目标，按锚点裁掉溢出。不变形、不留空。"""
    w, h = im.size
    scale = max(tw / w, th / h)
    rw, rh = max(tw, round(w * scale)), max(th, round(h * scale))
    resized = im.resize((rw, rh), Image.LANCZOS)
    left = _offset(rw - tw, ha, "left", "right")
    top = _offset(rh - th, va, "top", "bottom")
    return resized.crop((left, top, left + tw, top + th))


def _contain(im: Image.Image, tw: int, th: int, va: str, ha: str, pad_color: Any) -> Image.Image:
    """等比缩放完整放入目标，不足处按锚点补边。不变形、不裁切。"""
    w, h = im.size
    scale = min(tw / w, th / h)
    rw, rh = max(1, round(w * scale)), max(1, round(h * scale))
    resized = im.resize((rw, rh), Image.LANCZOS)
    canvas = Image.new("RGBA", (tw, th), _pad_rgba(pad_color))
    left = _offset(tw - rw, ha, "left", "right")
    top = _offset(th - rh, va, "top", "bottom")
    canvas.alpha_composite(resized, (left, top))
    return canvas


def _offset(delta: int, anchor: str, low: str, high: str) -> int:
    """按锚点把 delta（正=有余量）分配成偏移：low→0、high→delta、否则居中。"""
    if delta <= 0:
        return 0
    if anchor == low:
        return 0
    if anchor == high:
        return delta
    return delta // 2


def _parse_anchor(raw: Any) -> tuple[str, str]:
    """解析 anchor：单值或 'v-h' 组合，返回 (纵, 横)，缺省 center。"""
    va, ha = "center", "center"
    for tok in str(raw or "center").lower().replace("_", "-").split("-"):
        tok = tok.strip()
        if tok in _V_ANCHORS:
            va = tok
        elif tok in _H_ANCHORS:
            ha = tok
        elif tok:
            raise ValueError(f"crop_screenshot anchor 非法片段：{tok!r}")
    return va, ha


def _first_image(inputs: Any) -> Image.Image:
    items = inputs if isinstance(inputs, list) else [inputs]
    for it in items:
        if isinstance(it, Image.Image):
            return it
    raise ValueError("crop_screenshot 需要 1 张 Image 输入")


def _target_size(params: dict) -> tuple[int, int]:
    ts = params.get("target_size")
    if not isinstance(ts, (list, tuple)) or len(ts) != 2:
        raise ValueError("crop_screenshot 需要 params.target_size=[w, h]")
    tw, th = int(ts[0]), int(ts[1])
    if tw <= 0 or th <= 0:
        raise ValueError(f"crop_screenshot target_size 必须为正：{(tw, th)}")
    return tw, th


def _pad_rgba(pad_color: Any) -> tuple[int, int, int, int]:
    if pad_color is None:
        return (0, 0, 0, 0)
    if not isinstance(pad_color, (list, tuple)) or len(pad_color) not in (3, 4):
        raise ValueError("crop_screenshot pad_color 需为 [r,g,b] 或 [r,g,b,a]")
    vals = [int(v) for v in pad_color]
    if len(vals) == 3:
        vals.append(255)
    return tuple(vals)  # type: ignore[return-value]
