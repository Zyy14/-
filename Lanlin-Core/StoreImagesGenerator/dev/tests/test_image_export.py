"""图片导出压缩测试（compress_under）。

覆盖：
- 造一张 >1M 的大图，断言压缩输出 <1M 且可被 PIL 正常打开
- 造一张已 <1M 的图，断言原样返回（字节完全一致）
"""
from __future__ import annotations

import io

from PIL import Image
import pytest

from core.image_export import compress_under


def _noisy_png_bytes(w: int, h: int) -> bytes:
    """造一张高熵（随机噪声）大图，PNG 难压缩，容易超 1M。"""
    import os
    im = Image.frombytes("RGB", (w, h), os.urandom(w * h * 3))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    return buf.getvalue()


def test_compress_large_image_under_1m():
    """>1M 的图压缩后 <1M 且仍是合法图片。"""
    raw = _noisy_png_bytes(1200, 1200)
    assert len(raw) > 1024 * 1024, "测试前置：造出的图应 >1M"

    out = compress_under(raw, max_bytes=1024 * 1024)
    assert len(out) < 1024 * 1024

    # 输出可被 PIL 正常打开
    im = Image.open(io.BytesIO(out))
    im.load()
    assert im.size[0] > 0 and im.size[1] > 0


def test_compress_small_image_returned_unchanged():
    """已 <1M 的图原样返回（字节完全一致）。"""
    im = Image.new("RGB", (32, 32), (10, 20, 30))
    buf = io.BytesIO()
    im.save(buf, format="PNG")
    raw = buf.getvalue()
    assert len(raw) < 1024 * 1024

    out = compress_under(raw, max_bytes=1024 * 1024)
    assert out == raw


def test_compress_accepts_path(tmp_path):
    """接受磁盘路径入参，读盘后压缩。"""
    raw = _noisy_png_bytes(1100, 1100)
    p = tmp_path / "big.png"
    p.write_bytes(raw)

    out = compress_under(p, max_bytes=1024 * 1024)
    assert len(out) < 1024 * 1024
    Image.open(io.BytesIO(out)).load()


def test_compress_corrupt_bytes_returns_original():
    """非法图字节：无法打开时兜底返回原字节，不抛。"""
    junk = b"not-an-image" * 100000  # >1M 触发压缩路径
    assert len(junk) > 1024 * 1024
    out = compress_under(junk, max_bytes=1024 * 1024)
    assert out == junk
