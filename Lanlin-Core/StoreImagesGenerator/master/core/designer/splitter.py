"""参考图切分：宽幅合成图 → 多张独立商店图。"""
from __future__ import annotations

import logging

import numpy as np
from PIL import Image

logger = logging.getLogger(__name__)


def detect_split_points(image: Image.Image, expected_count: int) -> list[int]:
    """列方差扫描检测切分点；失败时等宽切分兜底。

    返回 expected_count + 1 个切分坐标（含首尾 0 和 width）。
    """
    width = image.width

    if expected_count <= 0:
        return [0, width]
    if expected_count == 1:
        return [0, width]

    rgb = np.asarray(image.convert("RGB"))
    gray = np.array(image.convert("L"), dtype=np.float32)
    col_std = np.std(gray, axis=0)

    threshold = col_std.mean() * 0.3
    low_mask = col_std < threshold
    # 斜折页只在列的一段是白纸，整列方差仍然高，列方差扫不到。
    # 连续白纸超过约 12% 画布高的列也当作缝。
    curl_run = max(40, int(image.height * 0.12))
    low_mask = low_mask | (_longest_white_run(rgb) >= curl_run)

    gaps: list[tuple[int, int]] = []
    start = None
    for i, low in enumerate(low_mask):
        if low:
            if start is None:
                start = i
        else:
            if start is not None:
                if i - start > 5:
                    gaps.append((start, i))
                start = None
    if start is not None and width - start > 5:
        gaps.append((start, width))

    # 折页白边常被一条细尖峰切成左右两段低方差。间隔小于约 1.5% 画布宽的段
    # 属于同一条缝，合成一个中点，避免切出十几像素的窄条。
    max_bridge = max(8, int(width * 0.015))
    candidates = _cluster_gap_midpoints(gaps, max_bridge)
    # 过滤掉太靠近边缘的候选（距边 < 2% 宽度）
    margin = max(10, int(width * 0.02))
    candidates = [c for c in candidates if margin < c < width - margin]

    needed = expected_count - 1
    if len(candidates) >= needed:
        candidates.sort()
        min_distance = max(max_bridge + 1, width // (expected_count * 4))
        selected = _select_evenly_spaced(candidates, needed, width, min_distance)
        points = sorted([0] + selected + [width])
        if len(points) == expected_count + 1:
            logger.info(f"列方差扫描成功，切分点：{points}")
            return points

    points = [i * width // expected_count for i in range(expected_count + 1)]
    logger.info(f"列方差扫描未满足 {expected_count} 张需求，等宽切分兜底：{points}")
    return points


def _longest_white_run(rgb: np.ndarray) -> np.ndarray:
    """每列最长的一段近白像素。rgb 形状为 (高, 宽, 3)。"""
    white = np.all(rgb >= 245, axis=2)
    height, width = white.shape
    run_id = np.cumsum(~white, axis=0)
    key = np.where(white, run_id + np.arange(width)[None, :] * (height + 1), -1)
    valid = key[key >= 0]
    runs = np.zeros(width, dtype=np.int32)
    if valid.size == 0:
        return runs
    counts = np.bincount(valid)
    cols = np.arange(counts.size) // (height + 1)
    np.maximum.at(runs, cols, counts)
    return runs


def _cluster_gap_midpoints(gaps: list[tuple[int, int]], max_bridge: int) -> list[int]:
    """把被短尖峰隔开的低方差段合成一个切分点。"""
    if not gaps:
        return []
    clusters: list[list[int]] = [[gaps[0][0], gaps[0][1]]]
    for start, end in gaps[1:]:
        if start - clusters[-1][1] <= max_bridge:
            clusters[-1][1] = max(clusters[-1][1], end)
        else:
            clusters.append([start, end])
    return [(start + end) // 2 for start, end in clusters]


def _select_evenly_spaced(
    candidates: list[int], needed: int, width: int, min_distance: int = 0,
) -> list[int]:
    """从候选切分点中选出 needed 个，优先保证间距均匀分布。

    已选点附近 min_distance 以内的候选不再使用。不够选时返回较短列表，
    调用方会退回等宽切分，而不是留下一条窄页。
    """
    if needed <= 0:
        return []
    if len(candidates) <= needed and min_distance <= 0:
        return candidates[:needed]

    ideal_gap = width / (needed + 1)
    selected: list[int] = []
    used: set[int] = set()

    for k in range(1, needed + 1):
        target = int(ideal_gap * k)
        t = target
        remaining = [
            c for c in candidates
            if c not in used and all(abs(c - chosen) >= min_distance for chosen in selected)
        ]
        if not remaining:
            break
        best = min(remaining, key=lambda c, _t=t: abs(c - _t))
        selected.append(best)
        used.add(best)

    return sorted(selected)


def split_image(
    image: Image.Image, split_points: list[int],
) -> list[Image.Image]:
    """按 split_points 裁切出子图列表。"""
    sub_images: list[Image.Image] = []
    for i in range(len(split_points) - 1):
        left = split_points[i]
        right = split_points[i + 1]
        cropped = image.crop((left, 0, right, image.height))
        sub_images.append(cropped)
    return sub_images
