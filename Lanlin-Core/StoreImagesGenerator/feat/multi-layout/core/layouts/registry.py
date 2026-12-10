"""布局注册表。新增布局只需在这里登记一行。"""

from __future__ import annotations

from .base import Layout
from .centered_top import CenteredTopLayout
from .phone_bottom import PhoneBottomLayout

# id -> Layout 子类。第一项即默认布局。
LAYOUTS: dict[str, type[Layout]] = {
    CenteredTopLayout.id: CenteredTopLayout,
    PhoneBottomLayout.id: PhoneBottomLayout,
}

DEFAULT_LAYOUT_ID = CenteredTopLayout.id
