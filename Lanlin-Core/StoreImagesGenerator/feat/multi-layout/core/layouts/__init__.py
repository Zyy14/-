"""布局策略包：集中管理上架图的摆位/文案带/背景提示等布局假设。

对外只暴露 get_layout / list_layouts / DEFAULT_LAYOUT_ID。
"""

from __future__ import annotations

from .base import Layout, frame_offset_for_width
from .registry import LAYOUTS, DEFAULT_LAYOUT_ID

_INSTANCES: dict[str, Layout] = {}


def get_layout(layout_id: str | None) -> Layout:
    """按 id 取布局实例（带缓存）。未知 id 回退到默认布局。"""
    lid = (layout_id or "").strip() or DEFAULT_LAYOUT_ID
    if lid not in LAYOUTS:
        lid = DEFAULT_LAYOUT_ID
    if lid not in _INSTANCES:
        _INSTANCES[lid] = LAYOUTS[lid]()
    return _INSTANCES[lid]


def list_layouts() -> list[dict[str, str]]:
    """返回 [{id, label}, ...]，供前端下拉框使用。顺序即注册顺序，第一项为默认。"""
    return [{"id": cls.id, "label": cls.label} for cls in LAYOUTS.values()]


__all__ = [
    "Layout",
    "frame_offset_for_width",
    "get_layout",
    "list_layouts",
    "DEFAULT_LAYOUT_ID",
]
