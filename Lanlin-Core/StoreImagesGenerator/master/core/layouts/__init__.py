"""布局策略包：集中管理上架图的摆位/文案带/背景提示等布局假设。

对外只暴露 get_layout / list_layouts / DEFAULT_LAYOUT_ID。
"""

from __future__ import annotations

from .base import (
    Layout,
    frame_offset_for_width,
    text_pos_to_xy,
    resolve_headline_center,
    resolve_extend_receive_geometry,
    sticker_corner_centers,
    rotate_point_around,
)
from .configurable import ConfigurableLayout
from .spec import LayoutSpec
from .registry import LAYOUTS, DEFAULT_LAYOUT_ID


def get_layout(layout_id: str | None) -> Layout:
    """按 id 取布局实例。未知 id 回退到默认布局。"""
    lid = (layout_id or "").strip() or DEFAULT_LAYOUT_ID
    if lid not in LAYOUTS:
        lid = DEFAULT_LAYOUT_ID
    return LAYOUTS[lid]


def make_layout(spec_fields: dict, *, layout_id: str = "_inline", label: str = "内联布局") -> Layout:
    """由**内联参数**构造一个一次性布局实例（不进注册表、不入 list_layouts）。

    给「某个模板需要一组独特摆位参数、但这套参数不该出现在主工具布局下拉框」的场景用：
    调用方直接传 LayoutSpec 的字段子集（phone_anchor / phone_top_frac / phone_height_frac /
    phone_h_shift / tilt_angles / title_center 等），缺省字段走 LayoutSpec 默认值。产出的
    实例与注册预设同型（ConfigurableLayout），app_frame / headline_box / phone_rotation
    行为一致，故下游 resolve_layout / place_phone / gen_title 一行不用改。

    与 get_layout 的分工：get_layout 只认注册过的命名预设（主工具下拉框那批）；本工厂
    不碰 LAYOUTS，构造出的布局不会污染 list_layouts()。未知字段当场点名报错（防拼写）。
    """
    fields = dict(spec_fields or {})
    allowed = set(LayoutSpec.__dataclass_fields__)
    unknown = set(fields) - allowed
    if unknown:
        raise ValueError(
            f"make_layout 收到未知布局字段 {sorted(unknown)}；可用字段：{sorted(allowed)}"
        )
    # tilt_angles 若传成 list（JSON 无 tuple），转 tuple 对齐 LayoutSpec 类型约定。
    if isinstance(fields.get("tilt_angles"), list):
        fields["tilt_angles"] = tuple(fields["tilt_angles"])
    if isinstance(fields.get("wrap_axes"), list):
        fields["wrap_axes"] = tuple(fields["wrap_axes"])
    if isinstance(fields.get("title_center"), list):
        fields["title_center"] = tuple(fields["title_center"])
    return ConfigurableLayout(layout_id, label, LayoutSpec(**fields))


def list_layouts() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，供前端下拉框使用。顺序即注册顺序，第一项为默认。"""
    return [{"id": lay.id, "label": lay.label} for lay in LAYOUTS.values()]


__all__ = [
    "Layout",
    "frame_offset_for_width",
    "text_pos_to_xy",
    "resolve_headline_center",
    "resolve_extend_receive_geometry",
    "sticker_corner_centers",
    "rotate_point_around",
    "get_layout",
    "make_layout",
    "list_layouts",
    "DEFAULT_LAYOUT_ID",
]
