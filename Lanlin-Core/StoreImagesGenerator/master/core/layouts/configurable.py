"""单个可参数化布局实现：所有坐标方法读 LayoutSpec。

替代原先一个 look 一个类（centered_top.py / phone_bottom.py）的写法。
app_frame / sticker_slots / model_anchor 继承 BaseSingleColumn（已 golden 绿）；
本类只覆盖随 spec 变化的 headline_box / background_hint / phone_rotation，
并把 phone_anchor / phone_top_frac / phone_height_frac 从 spec 注入实例属性，
让继承来的 BaseSingleColumn.app_frame 读到正确的吸顶/吸底参数。
"""

from __future__ import annotations

from .base import BaseSingleColumn, resolve_headline_center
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
        self.phone_overflow = spec.phone_overflow
        # 水平偏移：注入实例属性，供继承的 BaseSingleColumn.app_frame 读取（0.0=居中不变）。
        self.phone_h_shift = spec.phone_h_shift
        # 跨页延伸标记（方案 B）：注入实例属性，供编排层识别延伸页 / 接收页。
        self.phone_extends_next = spec.phone_extends_next
        self.phone_extends_from_prev = spec.phone_extends_from_prev

    def headline_box(
        self,
        canvas_size: tuple[int, int],
        frame: tuple[int, int, int, int],
        text_pos=None,
        block_h=None,
    ) -> tuple[int, int]:
        """返回文字块几何中心点 (center_x, center_y)。

        委托 resolve_headline_center（标题中心唯一真源）：
          - 有 text_pos 覆盖 → 解析为画布绝对中心（用户拖拽，行为不变）；
          - 无覆盖 → 用 frame 算上/下两条空位带，取更大一条的垂直中点（x 恒画布中心）；
          - 传入 block_h 且文字块装不下选中带 → 回退 spec.title_center 折算的绝对中心。
        block_h 缺省 None 时仅承担「有覆盖/选带」；渲染路径的真实高度回退在
        core/text_effects 渲染调用处二次定中心时传入。
        """
        return resolve_headline_center(
            canvas_size, frame, spec=self.spec, text_pos=text_pos, block_h=block_h
        )

    def background_hint(self) -> str:
        return self.spec.background_hint

    def phone_rotation(self, page_index: int) -> float:
        angles = self.spec.tilt_angles or (0.0,)
        return float(angles[page_index % len(angles)])
