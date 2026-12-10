"""突破式内嵌人像 · 组件 1：框内「无人纯场景背景」生成 + 回填 的单测。

覆盖 plan 92 验收点：
  (a) build_scene_fill_prompt 带 scene → 含 scene 关键词 + 去人措辞；空 → 含通用氛围文案。
  (b) fill_scene_in_box 回填后框外逐像素 = 原截图，框内被替换。
  (c) _gen_scene_bytes 返回空 → fill_scene_in_box 返回 None（兜底）。
"""
from io import BytesIO
from pathlib import Path

from PIL import Image

from core import photo_locator


# ---------------------------------------------------------------------------
# (a) build_scene_fill_prompt
# ---------------------------------------------------------------------------

def test_build_scene_fill_prompt_with_scene():
    scene = "a cozy reptile terrarium with lush plants"
    prompt = photo_locator.build_scene_fill_prompt({"index": 1}, scene=scene)
    # 含传入 scene 关键词
    assert "reptile terrarium" in prompt
    # 含去人措辞
    low = prompt.lower()
    assert "no people" in low
    assert "no person" in low


def test_build_scene_fill_prompt_empty_uses_generic():
    prompt = photo_locator.build_scene_fill_prompt({"index": 2}, scene="")
    # 空 scene 回退固定通用氛围文案
    assert photo_locator.GENERIC_SCENE_PROMPT in prompt
    assert "no people" in prompt.lower()


def test_build_scene_fill_prompt_whitespace_scene_uses_generic():
    prompt = photo_locator.build_scene_fill_prompt({"index": 1}, scene="   ")
    assert photo_locator.GENERIC_SCENE_PROMPT in prompt


# ---------------------------------------------------------------------------
# (b) fill_scene_in_box 框外逐像素 = 原图
# ---------------------------------------------------------------------------

def _make_shot(tmp_path: Path, size=(200, 300)) -> str:
    """造一张彩色渐变原截图，框外像素好比对。"""
    img = Image.new("RGB", size)
    px = img.load()
    w, h = size
    for y in range(h):
        for x in range(w):
            px[x, y] = (x % 256, y % 256, (x + y) % 256)
    p = tmp_path / "shot.png"
    img.save(p)
    return str(p)


def _fill_bytes(color=(255, 0, 0), size=(64, 64)) -> bytes:
    buf = BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def test_fill_scene_in_box_keeps_outside_pixels(tmp_path, monkeypatch):
    shot = _make_shot(tmp_path)
    orig = Image.open(shot).convert("RGB")

    box = (40, 60, 140, 200)  # x0,y0,x1,y1

    monkeypatch.setattr(
        photo_locator, "_gen_scene_bytes",
        lambda *a, **k: _fill_bytes(),
    )

    out = photo_locator.fill_scene_in_box(
        client=object(), model_id="m", shot_path=shot, box_px=box,
        page={"index": 1}, scene="test scene",
    )
    assert out is not None
    result = Image.open(out).convert("RGB")
    assert result.size == orig.size

    x0, y0, x1, y1 = box
    ow, oh = orig.size
    changed_inside = 0
    for y in range(oh):
        for x in range(ow):
            inside = x0 <= x < x1 and y0 <= y < y1
            if inside:
                if result.getpixel((x, y)) != orig.getpixel((x, y)):
                    changed_inside += 1
            else:
                # 框外必须逐像素相等
                assert result.getpixel((x, y)) == orig.getpixel((x, y)), (
                    f"框外像素 ({x},{y}) 被改动"
                )
    # 框内应被大面积替换（圆角外沿可能保留少量原像素，但主体必变）
    assert changed_inside > 0


# ---------------------------------------------------------------------------
# (c) 生成失败兜底
# ---------------------------------------------------------------------------

def test_fill_scene_in_box_returns_none_on_empty_gen(tmp_path, monkeypatch):
    shot = _make_shot(tmp_path)
    monkeypatch.setattr(photo_locator, "_gen_scene_bytes", lambda *a, **k: None)
    out = photo_locator.fill_scene_in_box(
        client=object(), model_id="m", shot_path=shot, box_px=(10, 10, 100, 100),
        page={"index": 1}, scene="x",
    )
    assert out is None


def test_fill_scene_in_box_missing_shot_returns_none(monkeypatch):
    monkeypatch.setattr(photo_locator, "_gen_scene_bytes", lambda *a, **k: _fill_bytes())
    out = photo_locator.fill_scene_in_box(
        client=object(), model_id="m", shot_path="/nonexistent/xxx.png",
        box_px=(10, 10, 100, 100), page={"index": 1},
    )
    assert out is None
