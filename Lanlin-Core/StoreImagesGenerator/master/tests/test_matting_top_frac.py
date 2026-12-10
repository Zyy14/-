"""半图抠图（cutout top_frac）：只对上半去背景、下半原样保留。

rembg/BiRefNet 需联网下载权重、CPU 推理慢，测试不跑真模型：注入一个假 rembg
模块，其 remove() 返回「全透明」RGBA（模拟抠图把整张背景都去掉）。这样就能纯几何地
验证 cutout 的半图合成——上半应变透明、下半应贴回原始不透明像素。
"""
import sys
import types

import pytest
from PIL import Image

from core import matting


@pytest.fixture
def fake_rembg(monkeypatch):
    """注入假 rembg：remove() 返回与入参同尺寸的全透明 RGBA（模拟去掉全部背景）。"""
    mod = types.ModuleType("rembg")

    def remove(img, session=None, alpha_matting=False):
        return Image.new("RGBA", img.size, (0, 0, 0, 0))

    mod.remove = remove
    mod.new_session = lambda *a, **k: None
    monkeypatch.setitem(sys.modules, "rembg", mod)
    # session 非 BiRefNet → 走 remove() 分支（不碰 _cutout_shrink 的后处理复刻）。
    monkeypatch.setattr(matting, "_session", lambda: None)
    return mod


def _solid(w=100, h=100, color=(255, 0, 0, 255)):
    return Image.new("RGBA", (w, h), color)


def test_top_frac_half_keeps_bottom_opaque(fake_rembg):
    """top_frac=0.5：上半透明（抠图结果），下半保留原始不透明红色。"""
    src = _solid()
    out = matting.cutout(src, top_frac=0.5)
    assert out.size == src.size
    px = out.load()
    # 上半（y<50）应为全透明
    assert px[50, 10][3] == 0
    # 下半（y>=50）应为原始不透明红色
    assert px[50, 90] == (255, 0, 0, 255)


def test_top_frac_none_full_cutout(fake_rembg):
    """top_frac=None：整张抠图，下半也应透明（不做半图合成）。"""
    out = matting.cutout(_solid(), top_frac=None)
    px = out.load()
    assert px[50, 10][3] == 0
    assert px[50, 90][3] == 0


def test_top_frac_out_of_range_disables(fake_rembg):
    """top_frac 越界（0 / 1 / 负数）= 关闭，整张抠图。"""
    for bad in (0.0, 1.0, -0.2, 1.5):
        px = matting.cutout(_solid(), top_frac=bad).load()
        assert px[50, 90][3] == 0, f"top_frac={bad} 不应触发半图合成"


def test_boundary_ratio_position(fake_rembg):
    """分界按整图高度：top_frac=0.3 时约 30% 高度处为界，上透明下不透明。"""
    src = _solid(h=200)
    out = matting.cutout(src, top_frac=0.3)
    px = out.load()
    assert px[50, 40][3] == 0        # y=40 < 60，上半透明
    assert px[50, 120] == (255, 0, 0, 255)  # y=120 > 60，下半原样
