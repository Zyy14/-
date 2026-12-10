"""ai_image handler 单测：只测分派与尺寸归一，不打真实 AI。

ctx.ai 用记录调用的假对象替身（stub），断言：refs 空走 text_to_image、非空走
image_to_image；size=="canvas" 时按画布档生成并 _fit_cover 归一到精确画布；宽画布
（tiles>1）下取档与归一都按整幅宽 full_w，不写 tiles 时按单格宽（零漂移）。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_ai_image.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.ai_image import handle_ai_image


class _AIStub:
    """记录调用的 AI 替身：出图恒返回一张「非画布尺寸」的图以检验 _fit_cover 归一。"""

    def __init__(self, out_size=(1456, 3152)):
        self.out_size = out_size
        self.calls = []
        self.backends = []  # 记录每次出图调用收到的 backend（None=未指定/走默认）
        self.temps = []     # 记录每次出图调用收到的 temperature（None=未指定/走默认）

    def canvas_to_size(self, w, h):
        self.calls.append(("canvas_to_size", w, h))
        return "1456x3152"

    def text_to_image(self, prompt, canvas_wh, backend=None, temperature=None):
        self.calls.append(("text_to_image", prompt, canvas_wh))
        self.backends.append(backend)
        self.temps.append(temperature)
        return Image.new("RGBA", self.out_size, (5, 6, 7, 255))

    def image_to_image(self, refs, prompt, size=None, backend=None, temperature=None):
        self.calls.append(("image_to_image", len(refs), prompt, size))
        self.backends.append(backend)
        self.temps.append(temperature)
        return Image.new("RGBA", self.out_size, (8, 9, 10, 255))


def _shared(canvas=Canvas(1290, 2796)) -> ProjectInput:
    return ProjectInput(
        project_name="Glow", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=canvas,
    )


def _ctx(ai, canvas=Canvas(1290, 2796)) -> Context:
    return Context(shared=_shared(canvas), ai=ai, resolve_asset=lambda r: r, seed=1)


def _kinds(ai):
    return [c[0] for c in ai.calls]


def test_no_refs_goes_text_to_image_and_fit_cover():
    ai = _AIStub(out_size=(1456, 3152))
    im = handle_ai_image(_ctx(ai), "一句 prompt", {"size": "canvas"})
    assert "text_to_image" in _kinds(ai)
    assert "image_to_image" not in _kinds(ai)
    # _fit_cover 归一到精确画布
    assert im.size == (1290, 2796)


def test_with_refs_goes_image_to_image_and_fit_cover():
    ai = _AIStub(out_size=(1456, 3152))
    ref = Image.new("RGB", (100, 200), (1, 1, 1))
    im = handle_ai_image(_ctx(ai), ["一句 prompt", ref], {"size": "canvas"})
    kinds = _kinds(ai)
    assert "image_to_image" in kinds
    assert "text_to_image" not in kinds
    # size=="canvas" 且有 refs → 先按画布取合法档
    assert ("canvas_to_size", 1290, 2796) in ai.calls
    i2i = next(c for c in ai.calls if c[0] == "image_to_image")
    assert i2i[1] == 1  # 一张 ref
    assert i2i[3] == "1456x3152"  # 传入的是画布合法档
    assert im.size == (1290, 2796)


def test_multiple_refs_passed_in_order():
    ai = _AIStub()
    r1 = Image.new("RGB", (10, 10), (0, 0, 0))
    r2 = Image.new("RGB", (10, 10), (1, 1, 1))
    handle_ai_image(_ctx(ai), ["p", r1, r2], {"size": "canvas"})
    i2i = next(c for c in ai.calls if c[0] == "image_to_image")
    assert i2i[1] == 2


def test_size_1k_requests_proportional_box_then_fits_canvas():
    """size=1k 按画布比例缩进 1024×1536，再铺回整页。"""
    ai = _AIStub(out_size=(709, 1536))
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    im = handle_ai_image(_ctx(ai), ["p", ref], {"size": "1k"})
    i2i = next(c for c in ai.calls if c[0] == "image_to_image")
    assert i2i[3] == "709x1536"
    assert all(c[0] != "canvas_to_size" for c in ai.calls)
    assert im.size == (1290, 2796)


def test_size_1k_wide_canvas_uses_landscape_box_then_fits_full_width():
    """宽画布的 1K 走横图档，再铺回整幅。"""
    canvas = Canvas(1290, 2796, tiles=4)
    ai = _AIStub(out_size=(1536, 832))
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    im = handle_ai_image(_ctx(ai, canvas), ["p", ref], {"size": "1k"})
    i2i = next(c for c in ai.calls if c[0] == "image_to_image")
    assert i2i[3] == "1536x832"
    assert im.size == (5160, 2796)


def test_specific_size_passthrough_no_fit_cover():
    ai = _AIStub(out_size=(1456, 3152))
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    im = handle_ai_image(_ctx(ai), ["p", ref], {"size": "1456x3152"})
    i2i = next(c for c in ai.calls if c[0] == "image_to_image")
    assert i2i[3] == "1456x3152"
    # 具体档不 _fit_cover：保留 AI 出图原尺寸
    assert im.size == (1456, 3152)
    # 未按画布取档
    assert all(c[0] != "canvas_to_size" for c in ai.calls)


def test_missing_prompt_raises():
    ai = _AIStub()
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    with pytest.raises(ValueError, match="缺少非空 prompt"):
        handle_ai_image(_ctx(ai), [ref], {"size": "canvas"})


def test_two_strings_raises():
    ai = _AIStub()
    with pytest.raises(ValueError, match="多个字符串"):
        handle_ai_image(_ctx(ai), ["p1", "p2"], {"size": "canvas"})


def test_default_size_is_canvas():
    ai = _AIStub(out_size=(1456, 3152))
    im = handle_ai_image(_ctx(ai), "prompt", {})
    assert "text_to_image" in _kinds(ai)
    assert im.size == (1290, 2796)


# —— 宽画布（tiles>1）：整幅出图按 full_w ——

def test_wide_canvas_txt2img_normalizes_to_full_w():
    """tiles=4：文生图的 canvas_wh 与 _fit_cover 目标都按整幅宽 5160。"""
    canvas = Canvas(1290, 2796, tiles=4)
    assert (canvas.w, canvas.full_w) == (1290, 5160)
    ai = _AIStub(out_size=(1456, 3152))
    im = handle_ai_image(_ctx(ai, canvas), "prompt", {"size": "canvas"})
    t2i = next(c for c in ai.calls if c[0] == "text_to_image")
    assert t2i[2] == (5160, 2796)  # 传给出图层的是整幅宽高
    assert im.size == (5160, 2796)  # AI 出合法档后放大到整幅宽


def test_wide_canvas_img2img_takes_legal_size_from_full_w():
    """tiles=4：图生图取档按整幅宽高问 canvas_to_size，归一后为整幅尺寸。"""
    canvas = Canvas(1290, 2796, tiles=4)
    ai = _AIStub(out_size=(1456, 3152))
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    im = handle_ai_image(_ctx(ai, canvas), ["p", ref], {"size": "canvas"})
    assert ("canvas_to_size", 5160, 2796) in ai.calls
    assert all(c != ("canvas_to_size", 1290, 2796) for c in ai.calls)
    assert im.size == (5160, 2796)


def test_default_tiles_keeps_single_tile_width():
    """不写 tiles → 取档与归一仍按单格宽 1290（逐值钉死零漂移）。"""
    canvas = Canvas(1290, 2796)
    assert canvas.full_w == canvas.w == 1290
    ai = _AIStub(out_size=(1456, 3152))
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    im = handle_ai_image(_ctx(ai, canvas), ["p", ref], {"size": "canvas"})
    assert ("canvas_to_size", 1290, 2796) in ai.calls
    assert im.size == (1290, 2796)


# —— backend 透传（plan 162）——

def test_backend_passthrough_txt2img():
    """params.backend 透传给 text_to_image。"""
    ai = _AIStub()
    handle_ai_image(_ctx(ai), "p", {"size": "canvas", "backend": "gemini"})
    assert ai.backends == ["gemini"]


def test_backend_passthrough_img2img():
    """params.backend 透传给 image_to_image（canvas 与具体档两分支）。"""
    ai = _AIStub()
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    handle_ai_image(_ctx(ai), ["p", ref], {"size": "canvas", "backend": "gemini"})
    assert ai.backends == ["gemini"]

    ai2 = _AIStub()
    handle_ai_image(_ctx(ai2), ["p", ref], {"size": "1456x3152", "backend": "gemini"})
    assert ai2.backends == ["gemini"]


def test_backend_default_none_when_unset():
    """不写 backend → 替身收到 None（门面走默认）。"""
    ai = _AIStub()
    handle_ai_image(_ctx(ai), "p", {"size": "canvas"})
    assert ai.backends == [None]

    ai2 = _AIStub()
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    handle_ai_image(_ctx(ai2), ["p", ref], {"size": "1456x3152"})
    assert ai2.backends == [None]


# —— temperature 透传（bg 走 gemini+0.2 时）——

def test_temperature_passthrough_txt2img():
    """params.temperature 透传给 text_to_image。"""
    ai = _AIStub()
    handle_ai_image(_ctx(ai), "p", {"size": "canvas", "backend": "gemini", "temperature": 0.2})
    assert ai.temps == [0.2]


def test_temperature_passthrough_img2img():
    """params.temperature 透传给 image_to_image（canvas 与具体档两分支）。"""
    ai = _AIStub()
    ref = Image.new("RGB", (10, 10), (0, 0, 0))
    handle_ai_image(_ctx(ai), ["p", ref], {"size": "canvas", "backend": "gemini", "temperature": 0.2})
    assert ai.temps == [0.2]

    ai2 = _AIStub()
    handle_ai_image(_ctx(ai2), ["p", ref], {"size": "1456x3152", "backend": "gemini", "temperature": 0.2})
    assert ai2.temps == [0.2]


def test_temperature_default_none_when_unset():
    """不写 temperature → 替身收到 None（门面走模型默认）。"""
    ai = _AIStub()
    handle_ai_image(_ctx(ai), "p", {"size": "canvas"})
    assert ai.temps == [None]
