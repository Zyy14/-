"""add_frame handler：给一张截图套上边框，边框色可按背景「和谐同系」自动反推。

链路：拿一张背景底图 + 一张截图 → 按 `params.frame_style` 解析边框预设 → 用 renderer 的
`frame_screenshot` 套框（复用主工具流同款机身 sprite）→ 返回带框截图。后续 `overlay_foreground`
用这张带框截图去出图，卡片就自带边框、不再是「裸截图直接贴」。

边框色来源（对齐主工具「合成期按背景挑框」）：
  - `params.frame_style` 给了具体预设 id（如 `"amber_yellow"`）→ 直接用该预设。
  - 缺省 / `"auto"` → 采样背景底图主色（`sample_bg_dominant`），再 `pick_frame_style_id_by_bg`
    挑一个与背景同系且对比足够的框色。四张展示图共用同一张背景 → 反推出同一框色 → 框色一致。

inputs 契约（按类型自动分，顺序无所谓）：
  - 第 1 张 **Image**：背景底图 base（仅作取色源，不改动它）。
  - 第 2 张 **Image**：要套框的截图 shot。
  两张都必须是 Image；多于两张时取前两张（base, shot），其余忽略。

params：
  - `frame_style`（可选 str）：边框预设 id；缺省 / `"auto"` 走背景反推。

产物：RGBA `Image`（带框截图，尺寸略大于入参截图——多出描边 + 机身外扩一圈）。
"""
from __future__ import annotations

import logging
from typing import Any

from PIL import Image

from core.frame_style import (
    AUTO_FRAME_STYLE_ID,
    get_frame_style,
    pick_frame_style_id_by_bg,
)
from core.text_palette import sample_bg_dominant

from ..renderer import frame_screenshot

_logger = logging.getLogger("collage_poster.add_frame")


def _split_base_shot(inputs: Any) -> tuple[Image.Image, Image.Image]:
    """把 inputs 拆成 (base, shot)：按出现顺序，第 1 张 Image=base（取色源），第 2 张=shot。"""
    items = inputs if isinstance(inputs, list) else [inputs]
    images = [it for it in items if isinstance(it, Image.Image)]
    if len(images) < 2:
        raise ValueError(
            f"add_frame 需要两张 Image 输入（第1张背景取色源、第2张待套框截图），得到 {len(images)} 张"
        )
    return images[0], images[1]


def handle_add_frame(ctx, inputs: Any, params: dict) -> Image.Image:
    """给截图套框：frame_style 指定则用之，缺省/auto 按背景主色反推和谐同系框色。产出带框 RGBA。"""
    base, shot = _split_base_shot(inputs)

    style_id = str(params.get("frame_style", "") or "").strip() or AUTO_FRAME_STYLE_ID
    if style_id == AUTO_FRAME_STYLE_ID:
        bg_rgb = sample_bg_dominant(base)
        style_id = pick_frame_style_id_by_bg(bg_rgb)
        _logger.info("[add_frame] auto 反推：背景主色=%s → 框预设=%s", bg_rgb, style_id)
    else:
        _logger.info("[add_frame] 指定框预设=%s", style_id)

    frame_style = get_frame_style(style_id)
    return frame_screenshot(shot, frame_style)
