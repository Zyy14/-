"""默认布局：手机吸顶居中，文案在顶部标题带。

这是对历史实现（image_utils._calc_app_frame + text_overlay 顶部估算 +
_theme_sticker_slots）的等价重构，必须做到像素级一致，由 golden 回归测试守护。
"""

from __future__ import annotations

import config
from .base import BaseSingleColumn, frame_offset_for_width


class CenteredTopLayout(BaseSingleColumn):
    id = "centered_top"
    label = "居中吸顶（默认）"

    phone_anchor = "top"
    phone_top_frac = config.PHONE_TOP_FRAC

    def headline_box(
        self, canvas_size: tuple[int, int], frame: tuple[int, int, int, int]
    ) -> tuple[int, int, int]:
        # 逐字复刻历史 text_overlay.add_headline 的顶部估算，保证像素级一致：
        # 历史代码用「估算手机宽度」而非真实截图宽度来推导外框顶部，与截图实际尺寸无关。
        W, H = canvas_size
        phone_top = int(H * config.PHONE_TOP_FRAC)
        target_h_est = int(H * config.PHONE_HEIGHT_FRAC)
        target_w_est = int(target_h_est * 0.4615)
        max_w = int(W * config.APP_WIDTH_FRAC)
        if target_w_est > max_w:
            target_w_est = max_w
        phone_top_outer = phone_top - frame_offset_for_width(target_w_est)
        band_bottom = phone_top_outer - 40
        band_top = int(H * 0.02)  # 约 38 像素，绝不贴顶
        return band_top, band_bottom, W // 2

    def background_hint(self) -> str:
        top_pct = int(config.HEADLINE_BAND_FRAC * 100)
        return (
            f"TOP {top_pct}%: clean but vibrant title band with soft "
            "studio-quality glow (no text, no faces, no UI)."
        )
