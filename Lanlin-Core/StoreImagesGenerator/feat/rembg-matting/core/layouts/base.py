"""布局策略基类。

把原本散落在 image_utils / text_overlay / prompt_builder 里的「手机摆位、贴纸锚点、
模特锚点、文案带、背景提示」等硬编码假设，集中到一个 Layout 抽象里。

约定：
- 所有坐标都以最终画布（config.CANVAS_WIDTH x CANVAS_HEIGHT）为基准。
- frame 指「截图内屏区」矩形 (ax, ay, aw, ah)，不含手机黑边/金属边。
- 本模块只依赖 config，绝不 import image_utils，避免与 image_utils 形成循环依赖。
"""

from __future__ import annotations

import config


def frame_offset_for_width(target_w: int) -> int:
    """外框相对截图的单侧 inset（黑边 + 金属边）。

    与 image_utils._composite_app_layer 的合成必须保持一致，因此作为唯一真源放在这里，
    image_utils 通过 import 复用它。
    """
    bezel_w = max(4, int(target_w * config.BEZEL_WIDTH_FRAC))
    metal_w = max(4, int(target_w * config.METAL_WIDTH_FRAC))
    return bezel_w + metal_w


class Layout:
    """布局接口。子类按需重写各方法。"""

    id: str = "base"
    label: str = "Base"

    def app_frame(
        self, canvas_size: tuple[int, int], app_size: tuple[int, int]
    ) -> tuple[int, int, int, int]:
        """返回截图内屏区矩形 (ax, ay, aw, ah)。"""
        raise NotImplementedError

    def sticker_slots(
        self, frame: tuple[int, int, int, int], sz: int
    ) -> dict[str, tuple[int, int]]:
        """返回贴纸/装饰锚点（相对手机外框）。"""
        raise NotImplementedError

    def model_anchor(
        self, canvas_size: tuple[int, int], model_size: tuple[int, int]
    ) -> tuple[int, int] | None:
        """返回右下角模特粘贴的左上角坐标；None 表示该布局不贴角模特。"""
        return None

    def headline_box(
        self, canvas_size: tuple[int, int], frame: tuple[int, int, int, int]
    ) -> tuple[int, int, int]:
        """返回文案带 (band_top, band_bottom, center_x)。

        文案按 band_bottom 底对齐排版，并被钳制到不低于 band_top。
        """
        raise NotImplementedError

    def background_hint(self) -> str:
        """返回背景提示词里「TOP 标题带」那条规则的正文（不含序号）。仅 AI 背景生效。"""
        raise NotImplementedError

    def compose(self, ctx: dict) -> bool:
        """完全自定义模板的逃生通道。返回 True 表示该布局已自行完成合成，
        调度器将跳过标准流水线。批次一的所有布局都返回 False。
        """
        return False

    def phone_rotation(self, page_index: int) -> float:
        """返回该页手机倾斜角度（度，逆时针为正）。默认 0.0 = 正放，不触发倾斜分支。"""
        return 0.0


class BaseSingleColumn(Layout):
    """单列单手机的通用布局。

    通过 phone_anchor（"top" / "bottom"）决定手机吸顶还是吸底；
    其余尺寸/贴纸/模特逻辑与历史实现保持一致。
    """

    phone_anchor: str = "top"
    # 仅 phone_anchor == "top" 时使用：手机外框顶部相对画布高度的占比。
    phone_top_frac: float = config.PHONE_TOP_FRAC
    # 手机屏高占画布高度的偏好比例（搜索上限）。默认与全局 PHONE_HEIGHT_FRAC 一致；
    # 吸底布局通常调小，给顶部标题腾出更大空间。
    phone_height_frac: float = config.PHONE_HEIGHT_FRAC

    def _fit_phone_height(
        self, canvas_size: tuple[int, int], app_size: tuple[int, int], limit_h: int
    ) -> tuple[int, int]:
        """在 limit_h 高度上限内，等比挑选最大的 (target_w, target_h)。

        逻辑与历史 _calc_app_frame 的搜索循环逐字一致。
        """
        cw, ch = canvas_size
        aw, ah = app_size
        max_outer_w = int(cw * config.APP_WIDTH_FRAC)
        pref_h = int(ch * self.phone_height_frac)

        target_h = 1
        for candidate in range(min(pref_h, limit_h), 0, -1):
            target_w = max(1, int(aw * candidate / ah))
            fo = frame_offset_for_width(target_w)
            if target_w + 2 * fo <= max_outer_w and candidate + fo <= limit_h:
                target_h = candidate
                break

        target_w = max(1, int(aw * target_h / ah))
        return target_w, target_h

    def app_frame(
        self, canvas_size: tuple[int, int], app_size: tuple[int, int]
    ) -> tuple[int, int, int, int]:
        cw, ch = canvas_size
        bottom_pad = int(ch * config.SCREEN_BOTTOM_MARGIN_FRAC)

        if self.phone_anchor == "bottom":
            # 吸底：可用高度从画布顶到底边距，挑尺寸后把外框底边贴到 (ch - bottom_pad)。
            limit_h = max(1, ch - bottom_pad)
            target_w, target_h = self._fit_phone_height(canvas_size, app_size, limit_h)
            fo = frame_offset_for_width(target_w)
            # 外框底边 = y + target_h + fo = ch - bottom_pad  =>  y = ch - bottom_pad - fo - target_h
            y = ch - bottom_pad - fo - target_h
            x = (cw - target_w) // 2
            return x, y, target_w, target_h

        # 吸顶（默认）：完全复刻历史 _calc_app_frame。
        top = int(ch * self.phone_top_frac)
        limit_h = max(1, ch - top - bottom_pad)
        target_w, target_h = self._fit_phone_height(canvas_size, app_size, limit_h)
        x = (cw - target_w) // 2
        y = top
        return x, y, target_w, target_h

    def sticker_slots(
        self, frame: tuple[int, int, int, int], sz: int
    ) -> dict[str, tuple[int, int]]:
        ax, ay, aw, ah = frame
        outer = frame_offset_for_width(aw)
        phone_x, phone_y = ax - outer, ay - outer
        phone_w, phone_h = aw + outer * 2, ah + outer * 2
        return {
            "left_top": (phone_x - int(sz * 0.92), phone_y + int(phone_h * 0.10)),
            "left_mid": (phone_x - int(sz * 0.95), phone_y + int(phone_h * 0.40)),
            "right_top": (phone_x + phone_w + int(sz * 0.06), phone_y + int(phone_h * 0.10)),
            "bezel_left": (ax - outer - int(sz * 0.62), ay + int(ah * 0.32)),
            "bezel_right": (ax + aw + outer - int(sz * 0.48), ay + int(ah * 0.14)),
        }

    def model_anchor(
        self, canvas_size: tuple[int, int], model_size: tuple[int, int]
    ) -> tuple[int, int] | None:
        bw, bh = canvas_size
        target_w, target_h = model_size
        x_shift = int(target_w * 0.35)
        x = bw - target_w + x_shift
        y = bh - target_h
        return x, y
