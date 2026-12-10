"""文字渲染视觉回归：渲染产物 ≈ 存档基线，守护内核改动不引入结构性视觉漂移。

基线 PNG（tests/_baseline/）由当前 text_effects 渲染内核生成存档（plan 24 重构链
收口时全量重生，不再与旧版做像素 diff）。本测试用 add_headline_im 重新渲染同一批
用例，与基线做容差比对：尺寸必须一致、逐通道像素差异均值 < 阈值。允许极小漂移
（抗锯齿/合成顺序的亚像素差），但不允许结构性变化。
"""

from __future__ import annotations

import pathlib

import pytest
from PIL import Image, ImageChops

import text_overlay
from tests._baseline_cases import APP_SIZE, BG_RGB, CANVAS, CASES, style_for

BASELINE_DIR = pathlib.Path(__file__).parent / "_baseline"
# 逐通道平均绝对差阈值（0~255）。容差守护，给抗锯齿/合成顺序的亚像素漂移留余量。
MEAN_DIFF_THRESHOLD = 2.0


def _mean_abs_diff(a: "Image.Image", b: "Image.Image") -> float:
    diff = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    hist = diff.histogram()  # 3 通道各 256 桶
    total = 0.0
    count = 0
    for ch in range(3):
        bucket = hist[ch * 256:(ch + 1) * 256]
        for value, n in enumerate(bucket):
            total += value * n
            count += n
    return total / count if count else 0.0


@pytest.mark.parametrize("name,style_id,title,accent", CASES)
def test_visual_regression_against_baseline(name, style_id, title, accent, monkeypatch):
    # plan 59 [2] 零漂移守护：显式关掉 LLM 智能配色开关，断言 builtin 渲染与基线逐像素
    # 一致（容差内）。智能配色只在 orchestrator 的渲染接入点注入、不侵入 text_overlay
    # 的 add_headline_im 本身，故开关关闭时（及本测试根本不经 orchestrator 时）渲染
    # 必与引入该特性前一致。这里显式置 False 把「零漂移」语义钉死在用例里。
    import config
    monkeypatch.setattr(config, "ENABLE_LLM_TEXT_PALETTE", False)

    baseline_path = BASELINE_DIR / f"{name}.png"
    assert baseline_path.exists(), f"缺基线 {baseline_path}（需先用当前内核重生）"

    base = Image.new("RGBA", CANVAS, BG_RGB + (255,))
    produced = text_overlay.add_headline_im(
        base, title, accent_rgb=accent, app_size=APP_SIZE,
        style=style_for(style_id),
    )

    with Image.open(baseline_path) as baseline:
        assert produced.size == baseline.size, f"{name} 尺寸漂移"
        mad = _mean_abs_diff(produced, baseline)

    assert mad < MEAN_DIFF_THRESHOLD, (
        f"{name} 与基线像素均值差 {mad:.3f} ≥ 阈值 {MEAN_DIFF_THRESHOLD}"
    )
