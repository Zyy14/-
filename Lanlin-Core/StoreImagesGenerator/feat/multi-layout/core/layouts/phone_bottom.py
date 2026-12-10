"""布局：手机吸底，文案占据顶部更大区域。

复用 BaseSingleColumn 的吸底逻辑（phone_anchor="bottom"）。手机被推到画布底部，
顶部腾出更大的空间给标题，适合标题较长或想强调文案的页面。
"""

from __future__ import annotations

import config
from .base import BaseSingleColumn, frame_offset_for_width


class PhoneBottomLayout(BaseSingleColumn):
    id = "phone_bottom"
    label = "手机吸底"

    phone_anchor = "bottom"
    # 手机缩小到画布高度的 ~68%，把顶部留给更大的标题区。
    phone_height_frac = 0.68

    def headline_box(
        self, canvas_size: tuple[int, int], frame: tuple[int, int, int, int]
    ) -> tuple[int, int, int]:
        # 文案带 = 画布顶部到「手机外框顶部上方留 40px 呼吸间距」。
        # 这里用真实 frame（已吸底），文案带自然比吸顶布局高得多。
        W, H = canvas_size
        ax, ay, aw, ah = frame
        phone_top_outer = ay - frame_offset_for_width(aw)
        band_bottom = phone_top_outer - 40
        band_top = int(H * 0.04)
        return band_top, band_bottom, W // 2

    def background_hint(self) -> str:
        return (
            "TOP 45%: spacious, clean title area with soft studio-quality glow "
            "(no text, no faces, no UI). Keep the BOTTOM half calm so a phone "
            "mockup placed near the bottom edge reads clearly."
        )
