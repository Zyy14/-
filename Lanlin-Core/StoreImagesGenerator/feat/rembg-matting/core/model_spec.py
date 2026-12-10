"""模特预设：上架图右下角真人模特的位置/大小，作为独立于布局的命名维度。

与 core/text_style.py / core/layouts 同构：frozen dataclass + 预设字典 +
get_/list_ 查找。加新模特摆位 = 字典加一行数据，前端下拉自动带出。

约定：
- side: "left" / "center" / "right"，决定水平锚点；right=历史右下角（含向右溢出）。
- scale: 相对历史基准尺寸的倍率，1.0 = 历史行为（不改大小）。
- 本模块只依赖标准库，不 import image_utils / PIL，保持纯数据抽象。
- 显隐仍由每页 override 的 corner_model(auto/on/off) 控制，不在此处。
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ModelSpec:
    """右下角模特的摆位与大小。"""

    side: str = "right"      # left / center / right
    scale: float = 1.0       # 相对历史基准尺寸的倍率（1.0=历史）
    # 向右/左溢出画布边缘的比例（相对模特宽）。right 默认 0.35 复刻历史 x_shift。
    overflow_frac: float = 0.35
    # 自由定位（前端拖拽/缩放）。三者齐全 → 凌驾 side/scale/overflow_frac。
    # 默认 None = 走上面的预设几何（零漂移，老路径一字不改）。
    # x_frac/y_frac = 模特左上角占画布宽/高（x 可负=向左溢出）；
    # w_frac = 模特宽占画布宽（高按模特原始宽高比推导，保持不变形）。
    x_frac: float | None = None
    y_frac: float | None = None
    w_frac: float | None = None

    @property
    def is_free(self) -> bool:
        """是否为自由定位（三个 *_frac 齐全）。"""
        return (
            self.x_frac is not None
            and self.y_frac is not None
            and self.w_frac is not None
        )


# ---- 命名预设：加预设只改这一个 dict（key=id，value=(中文label, ModelSpec)）----
# 顺序即前端下拉顺序，第一项为默认。
_MODEL_PRESETS: dict[str, tuple[str, ModelSpec]] = {
    "right_large": ("右侧大（默认）", ModelSpec(side="right", scale=1.0)),
    "right_small": ("右侧小", ModelSpec(side="right", scale=0.78)),
    "left_large": ("左侧大", ModelSpec(side="left", scale=1.0, overflow_frac=0.35)),
    "center_large": ("居中大", ModelSpec(side="center", scale=1.0, overflow_frac=0.0)),
}

DEFAULT_MODEL_SPEC_ID = "right_large"
# 向后兼容别名：等于默认预设。
DEFAULT_MODEL_SPEC = _MODEL_PRESETS[DEFAULT_MODEL_SPEC_ID][1]


def get_model_spec(spec_id: str | None) -> ModelSpec:
    """按 id 取预设；None / 空 / 未知一律回退默认（仿 text_style.get_text_style）。"""
    sid = (spec_id or "").strip() or DEFAULT_MODEL_SPEC_ID
    return _MODEL_PRESETS.get(sid, _MODEL_PRESETS[DEFAULT_MODEL_SPEC_ID])[1]


def list_model_specs() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，顺序即注册顺序，第一项为默认。"""
    return [{"id": sid, "label": label} for sid, (label, _) in _MODEL_PRESETS.items()]
