"""overlay_layer handler：把一张透明底图层按 alpha 叠到底图上（纯 PIL，不调 AI）。

与 `overlay_foreground` 的区别：那个内部要调 AI 出图再抠绿；本 handler **完全不碰 AI**，
只做确定性合成——上游已经产出透明底图层（如 `gen_cards` 的卡片层），这里叠上即可。
把「出素材」与「叠合」分成两个 step，好处是中间态（纯卡片层）作为独立产物留在黑板上，
可单独落盘查看，且叠合这步可反复重跑而不重新烧 AI 额度。

inputs 契约（按出现顺序）：
  - 第 1 张 **Image**：底图 base（像素级保留）。
  - 第 2 张 **Image**：要叠上去的透明底图层 layer。
  多于两张时取前两张，其余忽略。

params：
  - `anchor`（可选，str）：给定时走**锚点定位**——图层**保持自身尺寸不缩不裁**，按锚点角
    与底图对齐后 alpha 合成，超出底图的部分由 PIL 自动裁掉。取值由「含 top/bottom/center」
    与「含 left/right/center」两维组合（如 `"bottom-left"` / `"top-right"` / `"bottom"` /
    `"center"` / `"center-bottom"`），缺哪维按 `top` / `left` 兜底。配 `gen_layer` 用：
    那个产出的层尺寸是模板指定的（可以大于单格宽，故意压进下一格），必须原尺寸贴上，
    不能被归一。
    **不给 `anchor` 时逐字保持历史行为**（`compose_foreground` 把层 `_fit_cover` 归一到
    底图尺寸再整幅叠）——既有模板零影响。
  - `offset`（可选，`[dx, dy]`，默认 `[0, 0]`）：锚点定位后再平移的像素量，正右/正下。
    只在给了 `anchor` 时生效。

产物：RGBA `Image`（尺寸 = 底图尺寸，两条路都是）。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from ..renderer import compose_foreground

_logger = logging.getLogger("collage_poster.overlay_layer")


def _anchor_offset(params: dict) -> tuple[int, int]:
    """读 params.offset 成 (dx, dy)；缺省 (0, 0)，形状/类型不对当场点名报错。"""
    raw = (params or {}).get("offset")
    if raw is None:
        return 0, 0
    if not isinstance(raw, (list, tuple)) or len(raw) != 2:
        raise ValueError(f"overlay_layer params.offset 须为 [dx, dy] 两项，得到 {raw!r}")
    try:
        return int(raw[0]), int(raw[1])
    except (TypeError, ValueError) as e:
        raise ValueError(f"overlay_layer params.offset 两项须为整数，得到 {raw!r}") from e


def _anchor_xy(anchor: str, base_wh: tuple[int, int], layer_wh: tuple[int, int]) -> tuple[int, int]:
    """按锚点算图层左上角在底图里的像素坐标。

    两维独立解析（与 `renderer.compose_ai_phone` 的 anchor 口径一致——按子串判断而非枚举
    全部组合，故 `"bottom"` / `"bottom-left"` / `"left-bottom"` 都认得）：
      - 含 `right` → 图层右边贴底图右边；否则含 `center` → 水平居中；否则左边贴左边（默认）。
      - 含 `bottom` → 图层底边贴底图底边；否则含 `center` → 垂直居中；否则顶边贴顶边（默认）。
    故 `"center"` 单给 = 双向居中，`"center-bottom"` = 水平居中 + 底边贴底。居中时若层比
    底图大，坐标为负——超出的部分由调用侧 paste 自然裁掉，两侧各裁一半（对称）。
    """
    bw, bh = base_wh
    lw, lh = layer_wh
    a = anchor.lower()
    centered = "center" in a
    if "right" in a:
        x = bw - lw
    else:
        x = (bw - lw) // 2 if centered else 0
    if "bottom" in a:
        y = bh - lh
    else:
        y = (bh - lh) // 2 if centered else 0
    return x, y


def handle_overlay_layer(ctx, inputs: Any, params: dict) -> Image.Image:
    """把第 2 张图（透明底图层）按 alpha 叠到第 1 张图（底图）上，产出 RGBA。

    给 `params.anchor` 走锚点定位（层保持原尺寸）；不给则整幅归一叠（历史行为）。
    """
    items = inputs if isinstance(inputs, list) else [inputs]
    images = [it for it in items if isinstance(it, Image.Image)]
    if len(images) < 2:
        raise ValueError(
            f"overlay_layer 需要两张 Image 输入（第1张底图、第2张透明底图层），得到 {len(images)} 张"
        )
    base, layer = images[0], images[1]

    anchor = (params or {}).get("anchor")
    if not anchor:
        _logger.info("[overlay_layer] base=%s layer=%s mode=fit", base.size, layer.size)
        return compose_foreground(base, layer)

    dx, dy = _anchor_offset(params)
    canvas = base.convert("RGBA")
    lay = layer.convert("RGBA")
    degrees = _rotation_degrees(params or {})
    if degrees:
        # Pillow 正角度为逆时针；模板几何与卡片口径正值均为顺时针。
        lay = lay.rotate(-degrees, resample=Image.Resampling.BICUBIC,
                         expand=False, fillcolor=(0, 0, 0, 0))
    x, y = _anchor_xy(str(anchor), canvas.size, lay.size)
    x, y = x + dx, y + dy
    _logger.info(
        "[overlay_layer] base=%s layer=%s mode=anchor(%s) offset=(%d,%d) → 贴于 (%d,%d)",
        canvas.size, lay.size, anchor, dx, dy, x, y,
    )
    # alpha_composite 要求两图同尺寸，故把层放进一张底图大小的透明画布再合成——
    # paste 到画布上时超出边界的部分由 PIL 自动裁掉（层比底图宽是本 handler 的正常用法）。
    slab = Image.new("RGBA", canvas.size, (0, 0, 0, 0))
    slab.paste(lay, (x, y))
    return Image.alpha_composite(canvas, slab)


def _rotation_degrees(params: dict) -> float:
    raw = params.get("rotation_deg", 0)
    try:
        return float(raw)
    except (TypeError, ValueError) as e:
        raise ValueError(f"overlay_layer params.rotation_deg 须为数字，得到 {raw!r}") from e
