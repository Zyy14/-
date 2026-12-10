"""布局注册表：由 LayoutSpec 预设字典动态生成 ConfigurableLayout 实例。

新增布局 = 在 core/layouts/spec.py 的 _LAYOUT_PRESETS 加一行数据，
不再写新类、不再改本文件。第一项即默认布局。
"""

from __future__ import annotations

from .configurable import ConfigurableLayout
from .spec import _LAYOUT_PRESETS, DEFAULT_LAYOUT_ID  # 单一真源：DEFAULT 来自 spec

# id -> ConfigurableLayout 实例。顺序即 _LAYOUT_PRESETS 插入顺序，第一项为默认。
LAYOUTS: dict[str, ConfigurableLayout] = {
    lid: ConfigurableLayout(lid, label, spec)
    for lid, (label, spec) in _LAYOUT_PRESETS.items()
}
