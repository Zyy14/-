"""单个可参数化布局实现：所有坐标方法读 LayoutSpec。

替代原先一个 look 一个类（centered_top.py / phone_bottom.py）的写法。
app_frame / sticker_slots / model_anchor 继承 BaseSingleColumn（已 golden 绿）；
本类只覆盖随 spec 变化的 headline_box / background_hint / phone_rotation，
并把 phone_anchor / phone_top_frac / phone_height_frac 从 spec 注入实例属性，
让继承来的 BaseSingleColumn.app_frame 读到正确的吸顶/吸底参数。
"""

from __future__ import annotations

import config
from .base import BaseSingleColumn, frame_offset_for_width
from .spec import LayoutSpec


class ConfigurableLayout(BaseSingleColumn):
    """由 LayoutSpec 驱动的布局。id/label 由 registry 注册时注入。"""

    def __init__(self, layout_id: str, label: str, spec: LayoutSpec):
        self.id = layout_id
        self.label = label
        self.spec = spec
        # 把 spec 的手机摆位参数注入实例属性，供继承的 BaseSingleColumn.app_frame 读取。
        self.phone_anchor = spec.phone_anchor
        self.phone_top_frac = spec.phone_top_frac
        self.phone_height_frac = spec.phone_height_frac

    def headline_box(
        self, canvas_size: tuple[int, int], frame: tuple[int, int, int, int]
    ) -> tuple[int, int, int]:
        W, H = canvas_size
        if self.spec.headline_anchor == "bottom":
            # 文案带 = 手机外框下方留 40px 呼吸间距 → 到画布底部上方留白。
            ax, ay, aw, ah = frame
            phone_bottom_outer = ay + ah + frame_offset_for_width(aw)
            band_top = phone_bottom_outer + 40
            band_bottom = H - int(H * 0.04)
            return band_top, band_bottom, W // 2
        if self.spec.headline_basis == "estimated":
            # 逐字复刻历史 centered_top：用估算手机宽推外框顶，与真实截图尺寸无关。
            phone_top = int(H * config.PHONE_TOP_FRAC)
            target_h_est = int(H * config.PHONE_HEIGHT_FRAC)
            target_w_est = int(target_h_est * 0.4615)
            max_w = int(W * config.APP_WIDTH_FRAC)
            if target_w_est > max_w:
                target_w_est = max_w
            phone_top_outer = phone_top - frame_offset_for_width(target_w_est)
        else:
            # real：用真实 frame（吸底等布局），逐字复刻历史 phone_bottom。
            ax, ay, aw, ah = frame
            phone_top_outer = ay - frame_offset_for_width(aw)
        band_bottom = phone_top_outer - 40
        band_top = int(H * self.spec.headline_top_frac)
        return band_top, band_bottom, W // 2

    def background_hint(self) -> str:
        return self.spec.background_hint

    def phone_rotation(self, page_index: int) -> float:
        angles = self.spec.tilt_angles or (0.0,)
        return float(angles[page_index % len(angles)])
