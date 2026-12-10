"""_normalize_canvas 归一化：cover 等比缩放 + 居中裁切，绝不拉伸变形。"""

from __future__ import annotations

from PIL import Image

import config
from core.image_utils import _normalize_canvas


def _make(tmp_path, w, h):
    p = tmp_path / f"bg_{w}x{h}.png"
    Image.new("RGB", (w, h), (40, 80, 160)).save(p)
    return str(p)


def test_output_is_exact_canvas_size(tmp_path):
    # 任意来源尺寸都归一化到精确画布尺寸。
    for w, h in [(1024, 1024), (1080, 1920), (2796, 1290), (900, 1600)]:
        p = _make(tmp_path, w, h)
        _normalize_canvas(p)
        with Image.open(p) as im:
            assert im.size == (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)


def test_cover_no_distortion_keeps_center_pixels(tmp_path):
    # 用上下两个色带的图：cover 裁切后中心带必须保持原色（未被纵向拉伸/挤压串色）。
    w, h = 1290, 1290  # 方形源，比画布更"扁"，cover 会按宽放大并裁掉上下
    p = tmp_path / "split.png"
    im = Image.new("RGB", (w, h), (255, 0, 0))
    im.paste(Image.new("RGB", (w, h // 2), (0, 0, 255)), (0, 0))  # 上半蓝、下半红
    im.save(p)

    _normalize_canvas(str(p))
    with Image.open(p) as out:
        assert out.size == (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
        # 顶部中心应是纯蓝、底部中心应是纯红——色带边界清晰说明没变形串色。
        cx = config.CANVAS_WIDTH // 2
        assert out.getpixel((cx, 5))[2] > 200          # 顶部偏蓝
        assert out.getpixel((cx, config.CANVAS_HEIGHT - 5))[0] > 200  # 底部偏红


def test_idempotent_on_canvas_sized_input(tmp_path):
    # 已是画布尺寸的图再归一化一次应保持不变（无多余缩放）。
    p = _make(tmp_path, config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
    _normalize_canvas(p)
    with Image.open(p) as im:
        assert im.size == (config.CANVAS_WIDTH, config.CANVAS_HEIGHT)
