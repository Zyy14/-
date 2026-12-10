"""overlay_foreground handler 单测：只测「拆 inputs + 背景像素级保留」，不打真实 AI。

ctx.ai 用替身：foreground_on_greenscreen 恒返回一张「部分透明」的前景（一半不透明、
一半全透明），断言：
  - 唯一 str 当 prompt、第 1 张 Image 当 base、其余当 refs（AI 只吃 refs、不吃 base）；
  - size=="canvas" 时按画布**整幅**宽高（full_w × h）取合法档传给 AI，不写 tiles 时
    即单格宽（零漂移）；
  - 合成结果尺寸 = base 尺寸，且**透明处像素 == base 原像素**（背景像素级保留）。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_overlay_foreground.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.overlay_foreground import handle_overlay_foreground


class _AIStub:
    """记录调用的 AI 替身：出前景恒返回「左半不透明红、右半全透明」的图。

    刻意**不接受** keep_raw 参数：钉住 handler 只在要 debug 时才传它，不给既有注入实现
    强加新参数（缺省路径必须能跑在老签名的 ai 上）。
    """

    def __init__(self, out_size=(1290, 2796)):
        self.out_size = out_size
        self.calls = []
        self.backends = []  # 记录每次出图收到的 backend（None=未指定/走默认）
        self.temps = []     # 记录每次出图收到的 temperature（None=未指定/走默认）

    def canvas_to_size(self, w, h):
        self.calls.append(("canvas_to_size", w, h))
        return "1456x3152"

    def _fg(self):
        fg = Image.new("RGBA", self.out_size, (200, 30, 40, 255))
        w, h = self.out_size
        # 右半置全透明，用于验证透明处透出底图。
        fg.paste((0, 0, 0, 0), (w // 2, 0, w, h))
        return fg

    def foreground_on_greenscreen(self, refs, prompt, size=None, backend=None,
                                  temperature=None):
        self.calls.append(("foreground_on_greenscreen", len(refs), prompt, size))
        self.backends.append(backend)
        self.temps.append(temperature)
        return self._fg()


class _AIStubKeepRaw(_AIStub):
    """支持 keep_raw 的替身：模拟真实 ai_client 把抠绿前原图挂在 .info 上。"""

    def foreground_on_greenscreen(self, refs, prompt, size=None, *, keep_raw=False,
                                  backend=None, temperature=None):
        self.calls.append(("foreground_on_greenscreen", len(refs), prompt, size, keep_raw))
        self.backends.append(backend)
        self.temps.append(temperature)
        fg = self._fg()
        if keep_raw:
            fg.info["greenscreen_raw"] = Image.new("RGBA", self.out_size, (0, 255, 0, 255))
        return fg


def _shared(canvas=Canvas(1290, 2796)) -> ProjectInput:
    return ProjectInput(
        project_name="Snaply", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=canvas,
    )


def _ctx(ai, canvas=Canvas(1290, 2796)) -> Context:
    return Context(shared=_shared(canvas), ai=ai, resolve_asset=lambda r: r, seed=1)


def _base(color=(12, 34, 56, 255), size=(1290, 2796)):
    return Image.new("RGBA", size, color)


def _ref():
    return Image.new("RGBA", (100, 200), (7, 7, 7, 255))


def test_splits_base_prompt_refs_and_ai_gets_only_refs():
    ai = _AIStub()
    base, r1, r2 = _base(), _ref(), _ref()
    handle_overlay_foreground(_ctx(ai), [base, "一句 prompt", r1, r2], {"size": "canvas"})
    call = next(c for c in ai.calls if c[0] == "foreground_on_greenscreen")
    # AI 只吃 refs（base 不进 AI）：2 张
    assert call[1] == 2
    assert call[2] == "一句 prompt"
    # size=="canvas" → 按画布取合法档传给 AI
    assert ("canvas_to_size", 1290, 2796) in ai.calls
    assert call[3] == "1456x3152"


def test_background_pixels_preserved_where_fg_transparent():
    ai = _AIStub()
    base = _base((12, 34, 56, 255))
    out = handle_overlay_foreground(_ctx(ai), [base, "p", _ref()], {"size": "canvas"})
    assert out.size == (1290, 2796)
    # 右半（前景透明）应等于底图原像素
    assert out.getpixel((1000, 1400)) == (12, 34, 56, 255)
    # 左半（前景不透明红）应是前景色
    assert out.getpixel((200, 1400)) == (200, 30, 40, 255)


@pytest.mark.parametrize(("anchor", "foreground_y", "background_y"), [
    ("bottom", 250, 50),
    ("top", 50, 250),
])
def test_width_fit_preserves_full_foreground_and_honors_vertical_anchor(
    anchor, foreground_y, background_y,
):
    """按宽等比缩放留下透明上下余量，top/bottom 决定主体的 PIL 落点。"""
    ai = _AIStub(out_size=(100, 200))
    base = _base(size=(100, 300))
    out = handle_overlay_foreground(
        _ctx(ai, Canvas(100, 300)), [base, "p", _ref()],
        {"size": "100x200", "fit": "width", "foreground_anchor": anchor},
    )
    assert out.getpixel((10, foreground_y)) == (200, 30, 40, 255)
    assert out.getpixel((10, background_y)) == (12, 34, 56, 255)


def test_no_refs_falls_back_to_base_as_ref():
    """只给 base（无额外 refs）时，AI 至少拿到 base 作参考图，不空手。"""
    ai = _AIStub()
    handle_overlay_foreground(_ctx(ai), [_base(), "p"], {"size": "canvas"})
    call = next(c for c in ai.calls if c[0] == "foreground_on_greenscreen")
    assert call[1] == 1


def test_missing_prompt_raises():
    ai = _AIStub()
    with pytest.raises(ValueError, match="缺少非空 prompt"):
        handle_overlay_foreground(_ctx(ai), [_base(), _ref()], {"size": "canvas"})


def test_missing_base_raises():
    ai = _AIStub()
    with pytest.raises(ValueError, match="缺少底图"):
        handle_overlay_foreground(_ctx(ai), ["p"], {"size": "canvas"})


def test_two_strings_raises():
    ai = _AIStub()
    with pytest.raises(ValueError, match="多个字符串"):
        handle_overlay_foreground(_ctx(ai), [_base(), "p1", "p2"], {"size": "canvas"})


# —— 宽画布（tiles>1）：整幅前景按 full_w 取档 ——

def test_wide_canvas_takes_legal_size_from_full_w():
    """tiles=4：取档按整幅宽高 5160×2796 问 canvas_to_size，不是单格宽。"""
    canvas = Canvas(1290, 2796, tiles=4)
    assert (canvas.w, canvas.full_w) == (1290, 5160)
    ai = _AIStub()
    handle_overlay_foreground(
        _ctx(ai, canvas), [_base(size=(5160, 2796)), "p", _ref()], {"size": "canvas"},
    )
    assert ("canvas_to_size", 5160, 2796) in ai.calls
    assert all(c != ("canvas_to_size", 1290, 2796) for c in ai.calls)


def test_wide_canvas_output_width_is_full_w():
    """宽 base 进来 → 合成产物宽 == 整幅宽（compose_foreground 按 base 尺寸归一贴合）。"""
    canvas = Canvas(1290, 2796, tiles=4)
    ai = _AIStub()
    out = handle_overlay_foreground(
        _ctx(ai, canvas), [_base(size=(5160, 2796)), "p", _ref()], {"size": "canvas"},
    )
    assert out.size == (canvas.full_w, canvas.h) == (5160, 2796)


def test_default_tiles_keeps_single_tile_width():
    """不写 tiles → 取档与产物宽仍为单格宽 1290（逐值钉死零漂移）。"""
    canvas = Canvas(1290, 2796)
    assert canvas.full_w == canvas.w == 1290
    ai = _AIStub()
    out = handle_overlay_foreground(_ctx(ai, canvas), [_base(), "p", _ref()], {"size": "canvas"})
    assert ("canvas_to_size", 1290, 2796) in ai.calls
    assert out.size == (1290, 2796)


# —— keep_debug_layers：中间态挂 .info 供落盘 ——

def test_debug_layers_absent_by_default():
    """缺省不带中间态：产物 .info 干净，且**不给** ai 传 keep_raw（老签名替身能跑）。"""
    ai = _AIStub()
    out = handle_overlay_foreground(_ctx(ai), [_base(), "p", _ref()], {"size": "canvas"})
    assert "foreground_layer" not in out.info
    assert "foreground_mask" not in out.info
    assert "greenscreen_raw" not in out.info
    call = next(c for c in ai.calls if c[0] == "foreground_on_greenscreen")
    assert len(call) == 4, "缺省路径不该给 foreground_on_greenscreen 传 keep_raw"


def test_debug_layers_attach_fg_and_raw():
    """keep_debug_layers=True → 抠绿后前景层 + 抠绿前 AI 原图都挂到产物 .info。"""
    ai = _AIStubKeepRaw()
    out = handle_overlay_foreground(
        _ctx(ai), [_base(), "p", _ref()], {"size": "canvas", "keep_debug_layers": True})
    fg = out.info.get("foreground_layer")
    raw = out.info.get("greenscreen_raw")
    mask = out.info.get("foreground_mask")
    assert isinstance(fg, Image.Image) and fg.mode == "RGBA"
    assert isinstance(mask, Image.Image) and mask.mode == "L"
    # 挂的是抠绿后的前景层本身（右半透明），不是合成结果。
    assert fg.getpixel((1000, 1400))[3] == 0
    assert mask.getpixel((1000, 1400)) == 0
    assert mask.getpixel((100, 1400)) == 255
    assert isinstance(raw, Image.Image) and raw.getpixel((0, 0)) == (0, 255, 0, 255)
    # 合成结果本身不受影响：透明处仍透出底图。
    assert out.getpixel((1000, 1400)) == (12, 34, 56, 255)


def test_debug_layers_tolerate_ai_without_raw():
    """ai 收下 keep_raw 但不回 greenscreen_raw → 只挂前景层，不报错（不强求上游支持）。"""

    class _NoRaw(_AIStub):
        def foreground_on_greenscreen(self, refs, prompt, size=None, *, keep_raw=False,
                                      backend=None, temperature=None):
            return self._fg()

    out = handle_overlay_foreground(
        _ctx(_NoRaw()), [_base(), "p", _ref()], {"size": "canvas", "keep_debug_layers": True})
    assert isinstance(out.info.get("foreground_layer"), Image.Image)
    assert "greenscreen_raw" not in out.info


# —— backend 透传（plan 162）——

def test_backend_passthrough():
    """params.backend 透传给 foreground_on_greenscreen。"""
    ai = _AIStub()
    handle_overlay_foreground(_ctx(ai), [_base(), "p", _ref()],
                              {"size": "canvas", "backend": "gemini"})
    assert ai.backends == ["gemini"]


def test_backend_default_none_when_unset():
    """不写 backend → 替身收到 None（门面走默认）。"""
    ai = _AIStub()
    handle_overlay_foreground(_ctx(ai), [_base(), "p", _ref()], {"size": "canvas"})
    assert ai.backends == [None]


# —— temperature 透传（装饰层 gemini+0.2 路径）——

def test_temperature_passthrough():
    """params.temperature 透传给 foreground_on_greenscreen。"""
    ai = _AIStub()
    handle_overlay_foreground(_ctx(ai), [_base(), "p", _ref()],
                              {"size": "canvas", "backend": "gemini", "temperature": 0.2})
    assert ai.temps == [0.2]


def test_temperature_default_none_when_unset():
    """不写 temperature → 替身收到 None（门面走模型默认）。"""
    ai = _AIStub()
    handle_overlay_foreground(_ctx(ai), [_base(), "p", _ref()], {"size": "canvas"})
    assert ai.temps == [None]
