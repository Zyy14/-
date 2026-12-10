"""屏内换图新流程·回填：replace_photo_in_box + _cover_into。

monkeypatch 框内生成（不触网），验证：
- _cover_into 不拉伸（等比 cover 后尺寸精确等于框）；
- 回填后框外像素 == 原图（逐像素保留）；
- 框内中心被替换成生成内容；
- 圆角 mask 生效（框角仍是原图）；
- 生成失败 → None（让上层回退 OVERLAY）。
"""
from __future__ import annotations

import io

from PIL import Image

import core.photo_locator as pl
from core.photo_locator import replace_photo_in_box, _cover_into


def _png_bytes(w, h, color):
    buf = io.BytesIO()
    Image.new("RGB", (w, h), color).save(buf, format="PNG")
    return buf.getvalue()


def _orig(tmp_path, w=400, h=800, color=(30, 60, 90)):
    p = tmp_path / "orig.png"
    Image.new("RGB", (w, h), color).save(p)
    return str(p)


def test_cover_into_no_stretch_exact_size():
    # 源 200x100（2:1），目标框 100x100 → cover 后精确 100x100，且不压扁（裁切而非拉伸）。
    src = Image.new("RGBA", (200, 100), (255, 0, 0, 255))
    out = _cover_into(src, 100, 100)
    assert out.size == (100, 100)


def test_replace_fills_box_keeps_outside(tmp_path, monkeypatch):
    orig_color = (30, 60, 90)
    gen_color = (220, 40, 40)
    orig = _orig(tmp_path, 400, 800, orig_color)
    box = (100, 200, 300, 500)  # x0,y0,x1,y1

    monkeypatch.setattr(
        pl, "_gen_photo_bytes",
        lambda *a, **k: _png_bytes(200, 300, gen_color),
    )

    out = replace_photo_in_box(
        object(), "gemini-3.1-flash-image", orig, box,
        model_ref=orig,  # 任意存在的路径即可（生成已被 mock）
        page={"index": 1}, scene="a dog",
    )
    assert out is not None
    with Image.open(out) as im:
        res = im.convert("RGB")
        assert res.size == (400, 800)
        # 框外四个角 → 仍是原图底色。
        for x, y in [(10, 10), (390, 10), (10, 790), (390, 790)]:
            assert res.getpixel((x, y)) == orig_color, f"框外 {(x, y)} 被改"
        # 框内中心 → 换成生成色。
        cx, cy = (box[0] + box[2]) // 2, (box[1] + box[3]) // 2
        r, g, b = res.getpixel((cx, cy))
        assert r > 180 and g < 90 and b < 90, f"框内中心未换: {(r, g, b)}"


def test_rounded_corner_keeps_original_at_box_corner(tmp_path, monkeypatch):
    orig_color = (30, 60, 90)
    gen_color = (220, 40, 40)
    orig = _orig(tmp_path, 400, 800, orig_color)
    box = (100, 200, 300, 500)

    monkeypatch.setattr(
        pl, "_gen_photo_bytes",
        lambda *a, **k: _png_bytes(200, 300, gen_color),
    )
    out = replace_photo_in_box(
        object(), "gemini-3.1-flash-image", orig, box,
        model_ref=orig, page={"index": 1}, scene="",
    )
    assert out is not None
    with Image.open(out) as im:
        res = im.convert("RGB")
        # 框的左上角像素（圆角外侧）→ 圆角 mask 透明，应仍为原图底色。
        assert res.getpixel((box[0], box[1])) == orig_color


def test_gen_failure_returns_none(tmp_path, monkeypatch):
    orig = _orig(tmp_path)
    monkeypatch.setattr(pl, "_gen_photo_bytes", lambda *a, **k: None)
    out = replace_photo_in_box(
        object(), "gemini-3.1-flash-image", orig, (50, 50, 200, 300),
        model_ref=orig, page={"index": 1}, scene="x",
    )
    assert out is None


def test_missing_shot_returns_none(tmp_path):
    out = replace_photo_in_box(
        object(), "gemini-3.1-flash-image", str(tmp_path / "nope.png"),
        (10, 10, 100, 100), model_ref=str(tmp_path / "nope.png"),
        page={"index": 1}, scene="",
    )
    assert out is None
