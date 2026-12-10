"""handler 之间共享的中性工具（对业务零假设，纯确定性）。

从 pipeline.py 原样搬拷，不改行为——迁移期让 handler 与旧管线共用同一份几何逻辑，
避免两处漂移。目前只含 `_fit_cover`（cover 归一）。绿幕抠图仍留在 ai_client
（`phone_screen_replace` 内部 `_chroma_key_green`），demo 自留、不用 core/matting。
"""
from __future__ import annotations

from PIL import Image


def _fit_cover(im: Image.Image, target_wh: tuple[int, int]) -> Image.Image:
    """等比缩放铺满目标尺寸再居中裁切（cover），绝不拉伸变形、绝不留空。

    gpt-image 只出合法档尺寸（如 1456×3152），与上架画布（1290×2796）比例极近但不等。
    按 max(宽比, 高比) 等比放大到「短边刚好盖住目标」，溢出部分居中裁掉——保证：
      - 不变形（等比缩放）
      - 上下左右都不留空（铺满后裁切，而非 letterbox 留边）
    比例接近时只牺牲个位数像素边缘，视觉无损。
    """
    tw, th = target_wh
    if im.size == (tw, th):
        return im
    w, h = im.size
    scale = max(tw / w, th / h)
    rw, rh = max(tw, round(w * scale)), max(th, round(h * scale))
    resized = im.resize((rw, rh), Image.LANCZOS)
    left, top = (rw - tw) // 2, (rh - th) // 2
    return resized.crop((left, top, left + tw, top + th))
