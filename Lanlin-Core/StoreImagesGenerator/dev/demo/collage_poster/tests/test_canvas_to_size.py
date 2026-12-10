"""canvas_to_size 单测：把任意画布宽高折到 gpt-image-2 三条硬约束内的就近合法档。

真实实现过去零直接单测（handler 测试全用假桩），徽章(方形)/宽扁标题条这类新形状
把「只缩最长边、不查比例与像素」的老逻辑撞破。本文件把三条硬约束逐条钉死，并锁住
细长竖图老行为逐像素不漂：

  ① 单边 16 倍数、≤3840          —— 每个用例都验
  ② 长宽比 ≤ 3:1                 —— 宽扁标题条曾破 3.23:1
  ③ 总像素 ≤ 8.29M               —— 方形徽章曾爆 9.93M

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_canvas_to_size.py
"""
from __future__ import annotations

import pytest

from demo.collage_poster import ai_client
from demo.collage_poster.providers import openai_image

_MAX_RATIO = 3.0
_MAX_PIXELS = 8_294_400


def _wh(size: str) -> tuple[int, int]:
    w, h = size.lower().split("x")
    return int(w), int(h)


def _assert_all_constraints(size: str) -> tuple[int, int]:
    """三条硬约束一次全验，返回解析出的 (w, h) 供调用方再断言具体值。"""
    w, h = _wh(size)
    assert w % 16 == 0 and h % 16 == 0, f"{size} 非 16 倍数"
    assert 16 <= w <= 3840 and 16 <= h <= 3840, f"{size} 单边越界 [16,3840]"
    ratio = max(w, h) / min(w, h)
    assert ratio <= _MAX_RATIO + 1e-9, f"{size} 长宽比 {ratio:.3f} 破 3:1"
    assert w * h <= _MAX_PIXELS, f"{size} 总像素 {w*h} 爆 8.29M"
    return w, h


# ---- 锁老行为：细长竖图仍出 1456x3152，两道新闸都不触发 ----

def test_tall_portrait_still_1456x3152():
    """demo 主场景细长竖图：改动前后逐字不变，是老行为的回归锚点。"""
    assert openai_image.canvas_to_size(1290, 2796) == "1456x3152"
    assert openai_image.canvas_to_size(1284, 2778) == "1456x3152"


def test_facade_reexport_matches_provider():
    """门面薄壳与 provider 真身同结果（handler 都走门面 ctx.ai.canvas_to_size）。"""
    for w, h in [(1290, 2796), (640, 640), (1290, 399), (5160, 2796)]:
        assert ai_client.canvas_to_size(w, h) == openai_image.canvas_to_size(w, h)


# ---- 闸③总像素：近方形小图不再被无脑抬到 3152² 爆表 ----

def test_square_badge_does_not_exceed_max_pixels():
    """640×640 老逻辑 → 3152×3152=9.93M 爆表；新逻辑须落在 8.29M 内且仍近方形。"""
    size = openai_image.canvas_to_size(640, 640)
    w, h = _assert_all_constraints(size)
    assert abs(w - h) <= 16, f"方形入图应仍近方形，得 {size}"
    # 该吃满像素预算（不该保守缩太多）：至少用到上限的 9 成
    assert w * h >= _MAX_PIXELS * 0.9, f"{size} 未充分利用像素预算"


def test_various_squares_all_legal():
    for edge in (256, 640, 1024, 2000, 3000):
        _assert_all_constraints(openai_image.canvas_to_size(edge, edge))


# ---- 闸②长宽比：宽扁/瘦高条不再破 3:1 ----

def test_wide_title_bar_ratio_capped_at_3to1():
    """标题条 1290×399 老逻辑 → 3152×976=3.23:1 破线；新逻辑须 ≤3:1。"""
    w, h = _assert_all_constraints(openai_image.canvas_to_size(1290, 399))
    assert w > h, "宽扁入图产物应仍是宽图"


def test_tall_thin_ratio_capped():
    """转置同样成立：瘦高条 399×1290 产物应 ≤3:1 且仍是高图。"""
    w, h = _assert_all_constraints(openai_image.canvas_to_size(399, 1290))
    assert h > w, "瘦高入图产物应仍是高图"


def test_exactly_3to1_stays_legal():
    """恰好 3:1（如 3000×1000）不该被误收窄，产物比例仍 ≤3:1。"""
    _assert_all_constraints(openai_image.canvas_to_size(3000, 1000))


# ---- 综合扫描：一批真实会用到的形状全部满足三条约束 ----

@pytest.mark.parametrize("w,h", [
    (1290, 2796), (1284, 2778),   # 手机竖图
    (5160, 2796), (6450, 2796),   # 宽画布整幅（4/5 格）
    (640, 640), (1024, 1024),     # 徽章方形
    (1290, 399), (1290, 519),     # 标题条（扁 / 略高）
    (2051, 2516),                 # gen_layer 典型 out_size
    (16, 16), (3840, 1280),       # 极端边界
])
def test_output_always_satisfies_all_three_constraints(w, h):
    _assert_all_constraints(openai_image.canvas_to_size(w, h))
