"""贴纸生成 + 纯色抠图单测：不调真 AI（mock client），验证 prompt 拼接、抠图、裁剪。"""

from __future__ import annotations

import io

from PIL import Image

from core import sticker_gen
from core.image_utils import _remove_solid_background


# ---------- _remove_solid_background ----------

def test_remove_solid_green_background():
    # 绿底 + 中央红色方块 → 绿色应被清成透明，红块保留。
    img = Image.new("RGBA", (40, 40), (0, 177, 64, 255))  # #00B140
    for y in range(15, 25):
        for x in range(15, 25):
            img.putpixel((x, y), (220, 30, 30, 255))
    out = _remove_solid_background(img)
    # 四角透明
    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((39, 39))[3] == 0
    # 中央不透明且仍是红色系
    cx = out.getpixel((20, 20))
    assert cx[3] == 255 and cx[0] > 150 and cx[1] < 100


def test_remove_solid_background_detects_key_from_corners():
    # 洋红底（非白非绿）也应被采样为 key 并清除。
    img = Image.new("RGBA", (30, 30), (255, 0, 255, 255))
    for y in range(12, 18):
        for x in range(12, 18):
            img.putpixel((x, y), (30, 30, 200, 255))
    out = _remove_solid_background(img)
    assert out.getpixel((0, 0))[3] == 0
    assert out.getpixel((15, 15))[3] == 255


# ---------- build_sticker_prompt ----------

def test_build_sticker_prompt_known_type():
    # 预设 type id 仍被 subjects 字典展开（向后兼容）。
    p = sticker_gen.build_sticker_prompt("lipstick")
    assert "lipstick" in p.lower()
    assert "{subject}" not in p  # 占位符已替换
    assert "green" in p.lower()  # 绿底约束在


def test_build_sticker_prompt_free_subject():
    # 自由主体文本直接进 prompt（非预设 id），支持主题相关 emoji（如蜥蜴）。
    p = sticker_gen.build_sticker_prompt("a cute glossy 3D lizard")
    assert "{subject}" not in p
    assert "lizard" in p.lower()
    assert "green" in p.lower()


def test_build_sticker_prompt_empty_falls_back():
    p = sticker_gen.build_sticker_prompt("")
    assert "{subject}" not in p
    assert "star" in p.lower()  # 回退 DEFAULT_SUBJECT


def test_sanitize_subject_strips_and_truncates():
    assert sticker_gen.sanitize_subject("  ") == sticker_gen.DEFAULT_SUBJECT
    assert sticker_gen.sanitize_subject("a\n{lizard}") == "a lizard"
    assert len(sticker_gen.sanitize_subject("x" * 500)) <= 120


# ---------- generate_sticker_bytes（mock client）----------

class _FakeInline:
    def __init__(self, data):
        self.data = data


class _FakePart:
    def __init__(self, data):
        self.inline_data = _FakeInline(data)


class _FakeContent:
    def __init__(self, data):
        self.parts = [_FakePart(data)]


class _FakeCandidate:
    def __init__(self, data):
        self.content = _FakeContent(data)


class _FakeResp:
    def __init__(self, data):
        self.candidates = [_FakeCandidate(data)]


def _green_png_bytes() -> bytes:
    img = Image.new("RGBA", (40, 40), (0, 177, 64, 255))
    for y in range(15, 25):
        for x in range(15, 25):
            img.putpixel((x, y), (220, 30, 30, 255))
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


class _FakeModels:
    def __init__(self, data):
        self._data = data

    def generate_content(self, **kwargs):
        return _FakeResp(self._data)


class _FakeClient:
    def __init__(self, data):
        self.models = _FakeModels(data)


def test_generate_sticker_bytes_returns_cropped_transparent_png():
    client = _FakeClient(_green_png_bytes())
    out = sticker_gen.generate_sticker_bytes("heart", client=client, model_id="fake")
    assert out is not None
    with Image.open(io.BytesIO(out)) as im:
        im = im.convert("RGBA")
        # 抠图后裁剪到红块附近，尺寸应远小于 40x40 原图。
        assert im.width <= 14 and im.height <= 14
        # 仍有不透明像素。
        assert im.getextrema()[3][1] == 255


def test_generate_sticker_bytes_returns_none_when_no_image():
    class _EmptyResp:
        candidates = []

    class _EmptyModels:
        def generate_content(self, **kwargs):
            return _EmptyResp()

    class _EmptyClient:
        models = _EmptyModels()

    out = sticker_gen.generate_sticker_bytes(
        "star", client=_EmptyClient(), model_id="fake", max_retries=0,
    )
    assert out is None
