"""参考图切分：折页白边不能被当成两张图之间的两条缝。"""
from __future__ import annotations

import numpy as np
from PIL import Image

from core.designer.splitter import detect_split_points


def _strip(width: int, gutters: list[tuple[int, int]], height: int = 40) -> Image.Image:
    """噪声内容 + 若干纯色低方差缝。gutters 为闭开区间。"""
    rng = np.random.default_rng(0)
    arr = rng.integers(0, 255, size=(height, width), dtype=np.uint8)
    for start, end in gutters:
        arr[:, start:end] = 240
    return Image.fromarray(arr, mode="L").convert("RGB")


def _widths(points: list[int]) -> list[int]:
    return [points[i + 1] - points[i] for i in range(len(points) - 1)]


def test_page_curl_double_edge_is_one_seam_when_first_panel_is_wide():
    """第一条折页左右两条白边只隔十几像素，不能切出一条窄条。"""
    image = _strip(1000, [(400, 410), (420, 430), (640, 660), (870, 890)])

    points = detect_split_points(image, 4)

    assert len(points) == 5
    assert min(_widths(points)) > 80
    assert points[1] == 415
    assert abs(points[2] - 650) <= 5
    assert abs(points[3] - 880) <= 5


def test_diagonal_page_curl_is_a_seam_even_when_column_variance_stays_high():
    """斜折页只在列的下半段是白纸，整列方差不低，仍然要切开。"""
    height, width = 100, 900
    rng = np.random.default_rng(1)
    arr = rng.integers(0, 255, size=(height, width, 3), dtype=np.uint8)
    arr[60:, 250:270, :] = 255
    arr[:, 600:620, :] = 250
    image = Image.fromarray(arr, mode="RGB")

    points = detect_split_points(image, 3)

    assert len(points) == 4
    assert abs(points[1] - 260) <= 8
    assert abs(points[2] - 610) <= 8


def test_separate_gutters_stay_separate():
    """间隔足够的空白缝仍然各自成一条切分点。"""
    image = _strip(900, [(200, 220), (450, 470), (700, 720)])

    points = detect_split_points(image, 4)

    assert points[0] == 0
    assert points[-1] == 900
    assert abs(points[1] - 210) <= 5
    assert abs(points[2] - 460) <= 5
    assert abs(points[3] - 710) <= 5
