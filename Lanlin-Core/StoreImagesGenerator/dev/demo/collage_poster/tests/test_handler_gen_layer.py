"""gen_layer handler 单测：只测「拆 inputs + 出图档取法 + 等比 contain 到 out_size」，不打真实 AI。

ctx.ai 用替身，断言：
  - 唯一 str 当 prompt、所有 Image 当 refs（本 handler 无 base 概念，图全是参考图）；
  - 缺省按 out_size 问 canvas_to_size 取合法档；给了 params.size 则透传、不问；
  - 产物尺寸**恰为 out_size**（模型离散宽高比以透明 padding 保留，不双轴拉伸）；
  - 不裁切：抠绿层贴边的不透明像素在缩放后仍在边上（区别于 _fit_cover 会裁边）；
  - out_size 缺失/形状错/非正数当场报错；
  - keep_debug_layers 才挂 greenscreen_raw，且缺省路径不给 ai 传 keep_raw。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_gen_layer.py
"""
from __future__ import annotations

import pytest
from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.gen_layer import (
    _apply_post_shadow,
    _place_alpha_content,
    handle_gen_layer,
)


class _AIStub:
    """记录调用的 AI 替身：恒返回一张「四角不透明、中间透明」的绿幕抠图产物。

    刻意**不接受** keep_raw：钉住 handler 只在要 debug 时才传它，不给既有注入实现强加新参数。
    """

    def __init__(self, out_size=(2576, 3152)):
        self.out_size = out_size
        self.calls = []
        self.backends = []  # 记录每次出图收到的 backend（None=未指定/走默认）
        self.models = []

    def canvas_to_size(self, w, h):
        self.calls.append(("canvas_to_size", w, h))
        return "2576x3152"

    def _fg(self):
        w, h = self.out_size
        fg = Image.new("RGBA", self.out_size, (0, 0, 0, 0))
        # 四角各一块不透明红：验证「不裁边」——_fit_cover 会把长边多出的部分裁掉。
        blk = Image.new("RGBA", (max(1, w // 8), max(1, h // 8)), (200, 30, 40, 255))
        fg.paste(blk, (0, 0))
        fg.paste(blk, (w - blk.width, 0))
        fg.paste(blk, (0, h - blk.height))
        fg.paste(blk, (w - blk.width, h - blk.height))
        return fg

    def foreground_on_greenscreen(self, refs, prompt, size=None, backend=None,
                                  temperature=None, model=None):
        self.calls.append(("foreground_on_greenscreen", len(refs), prompt, size))
        self.backends.append(backend)
        self.models.append(model)
        return self._fg()


class _AIStubKeepRaw(_AIStub):
    """支持 keep_raw 的替身：模拟真实 ai_client 把抠绿前原图挂在 .info 上。"""

    def foreground_on_greenscreen(self, refs, prompt, size=None, *, keep_raw=False,
                                  backend=None, temperature=None):
        self.calls.append(("foreground_on_greenscreen", len(refs), prompt, size, keep_raw))
        self.backends.append(backend)
        fg = self._fg()
        if keep_raw:
            fg.info["greenscreen_raw"] = Image.new("RGBA", self.out_size, (0, 255, 0, 255))
        return fg


def _ctx(ai, canvas=Canvas(1290, 2796, tiles=4)) -> Context:
    shared = ProjectInput(
        project_name="Snaply", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=canvas,
    )
    return Context(shared=shared, ai=ai, resolve_asset=lambda r: r, seed=1)


def _ref(size=(100, 200)):
    return Image.new("RGBA", size, (7, 7, 7, 255))


# —— inputs 拆分 ——

def test_splits_prompt_and_all_images_as_refs():
    """唯一 str 是 prompt，其余 Image 全是 refs（无 base 概念，与 overlay_foreground 不同）。"""
    ai = _AIStub()
    handle_gen_layer(
        _ctx(ai), [_ref(), "一句 prompt", _ref(), _ref()], {"out_size": [2051, 2516]},
    )
    call = next(c for c in ai.calls if c[0] == "foreground_on_greenscreen")
    assert call[1] == 3, "三张图应全部作为参考图喂 AI"
    assert call[2] == "一句 prompt"


def test_missing_prompt_raises():
    with pytest.raises(ValueError, match="缺少非空 prompt"):
        handle_gen_layer(_ctx(_AIStub()), [_ref()], {"out_size": [2051, 2516]})


def test_no_refs_pure_prompt_ok():
    """纯 prompt、无参考图现在**允许**（如主题贴纸自由散布层）：refs=0 照样出图。

    gen_layer 按 out_size 折出合法档并显式传 size，故无参考图也能定尺寸；产物仍恰为 out_size。
    """
    ai = _AIStub(out_size=(1548, 2796))
    out = handle_gen_layer(_ctx(ai), ["只画贴纸的 prompt"], {"out_size": [1548, 2796]})
    assert out.size == (1548, 2796)
    # AI 收到的 refs 数为 0，且 size 由 out_size 折算后显式传入（非 None）。
    fg_calls = [c for c in ai.calls if c[0] == "foreground_on_greenscreen"]
    assert fg_calls and fg_calls[0][1] == 0 and fg_calls[0][3] is not None


def test_two_strings_raises():
    with pytest.raises(ValueError, match="多个字符串"):
        handle_gen_layer(_ctx(_AIStub()), [_ref(), "p1", "p2"], {"out_size": [2051, 2516]})


# —— 出图档取法 ——

def test_legal_size_from_out_size_by_default():
    """缺省按 out_size（而非 shared.canvas）问 canvas_to_size 取合法档。"""
    ai = _AIStub()
    handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516]})
    assert ("canvas_to_size", 2051, 2516) in ai.calls
    # 刻意不读画布：不该出现按整幅/单格宽取档的调用。
    assert all(c[1:] != (5160, 2796) for c in ai.calls if c[0] == "canvas_to_size")
    assert all(c[1:] != (1290, 2796) for c in ai.calls if c[0] == "canvas_to_size")


def test_explicit_size_passes_through_without_asking():
    """给了 params.size → 直接透传给 AI，且完全不问 canvas_to_size。"""
    ai = _AIStub()
    handle_gen_layer(
        _ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516], "size": "1456x3152"},
    )
    call = next(c for c in ai.calls if c[0] == "foreground_on_greenscreen")
    assert call[3] == "1456x3152"
    assert all(c[0] != "canvas_to_size" for c in ai.calls)


# —— 产物尺寸恰为 out_size ——

def test_output_size_is_exactly_out_size_shrink():
    """AI 出 2576×3152 → 缩到 2051×2516（缩小路）。"""
    ai = _AIStub(out_size=(2576, 3152))
    out = handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516]})
    assert out.size == (2051, 2516)
    assert out.mode == "RGBA"


def test_output_size_is_exactly_out_size_enlarge():
    """out_size 大于同画幅 AI 实出尺寸 → 等比例放大到它。"""
    ai = _AIStub(out_size=(1000, 1200))
    out = handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [3000, 3600]})
    assert out.size == (3000, 3600)


@pytest.mark.parametrize("raw_size", [(1254, 1254), (1402, 1122)])
def test_preserves_nearest_provider_aspect_ratio_within_out_mask(raw_size):
    """模型只回方图/横图时允许继续运行，主体等比放入精确 mask。"""
    out = handle_gen_layer(
        _ctx(_AIStub(out_size=raw_size)), [_ref(), "p"],
        {"out_size": [1290, 2796], "size": "1456x3152"},
    )
    bbox = out.getchannel("A").getbbox()
    assert out.size == (1290, 2796)
    assert bbox is not None
    raw_ratio = raw_size[0] / raw_size[1]
    bbox_ratio = (bbox[2] - bbox[0]) / (bbox[3] - bbox[1])
    assert bbox_ratio == pytest.approx(raw_ratio, rel=0.02)


def test_contain_anchor_top_keeps_a_wide_title_at_mask_top():
    """顶部标题不能因透明补边被默认居中；overlay 的 Y 才应成为可控位置。"""
    out = handle_gen_layer(
        _ctx(_AIStub(out_size=(1981, 793))), [_ref(), "p"],
        {"out_size": [1290, 2796], "contain_anchor": "top"},
    )
    assert out.getchannel("A").getbbox()[1] == 0


def test_content_bounds_places_actual_alpha_bbox_in_fixed_rect():
    layer = Image.new("RGBA", (300, 500), (0, 0, 0, 0))
    layer.paste((200, 30, 40, 255), (50, 120, 250, 420))
    out = _place_alpha_content(layer, (400, 600), [0, 100, 400, 500])
    assert out.size == (400, 600)
    assert out.getchannel("A").getbbox() == (0, 100, 400, 500)


def test_handler_content_bounds_overrides_ai_content_position():
    out = handle_gen_layer(
        _ctx(_AIStub(out_size=(1000, 1200)), canvas=Canvas(400, 600)),
        [_ref(), "p"],
        {"out_size": [400, 600], "content_bounds": [0, 100, 400, 500]},
    )
    assert out.getchannel("A").getbbox() == (0, 100, 400, 500)


def test_output_wider_than_tile_is_allowed():
    """out_size 宽 2051 > 单格宽 1290：本 handler 不夹取、不读画布，如实产出。"""
    ai = _AIStub()
    out = handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516]})
    assert out.size[0] > 1290


def test_tile_scope_requires_a_full_single_tile_mask():
    out = handle_gen_layer(
        _ctx(_AIStub(out_size=(1290, 2796))), [_ref(), "p"],
        {"out_size": [1290, 2796], "layer_scope": {"kind": "tile", "tile": 2}},
    )
    assert out.size == (1290, 2796)
    with pytest.raises(ValueError, match="tile scope.*out_size"):
        handle_gen_layer(
            _ctx(_AIStub()), [_ref(), "p"],
            {"out_size": [1290, 780], "layer_scope": {"kind": "tile", "tile": 2}},
        )


def test_span_scope_allows_a_tightly_bounded_partial_cross_tile_mask():
    out = handle_gen_layer(
        _ctx(_AIStub(out_size=(1935, 820))), [_ref(), "p"],
        {"out_size": [1935, 820], "layer_scope": {"kind": "span", "tiles": [1, 2]}},
    )
    assert out.size == (1935, 820)
    with pytest.raises(ValueError, match="span scope.*连续范围"):
        handle_gen_layer(
            _ctx(_AIStub()), [_ref(), "p"],
            {"out_size": [1935, 820], "layer_scope": {"kind": "span", "tiles": [2, 1]}},
        )


def test_no_resize_when_ai_size_already_matches():
    """AI 出的尺寸恰等于 out_size → 不再 resize（省一次重采样，像素原样）。"""
    ai = _AIStub(out_size=(2051, 2516))
    out = handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516]})
    assert out.size == (2051, 2516)
    assert out.getpixel((0, 0)) == (200, 30, 40, 255)


def test_edges_are_not_cropped_when_aspects_match():
    """同画幅时四角仍保留；不同画幅则允许透明 padding，绝不裁切或拉伸。"""
    ai = _AIStub(out_size=(2051, 2516))
    out = handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516]})
    w, h = out.size
    for xy in ((2, 2), (w - 3, 2), (2, h - 3), (w - 3, h - 3)):
        assert out.getpixel(xy)[3] > 0, f"角点 {xy} 的不透明像素被裁掉了"


def test_post_shadow_is_added_after_the_transparent_layer():
    """本地阴影基于 alpha 生成，不含绿色像素也不依赖绿幕。"""
    layer = Image.new("RGBA", (30, 30), (0, 0, 0, 0))
    layer.paste(Image.new("RGBA", (10, 10), (255, 255, 255, 255)), (5, 5))
    out = _apply_post_shadow(layer, {
        "color": [72, 72, 78], "opacity": 235, "blur": 0, "offset": [10, 10],
    })
    assert out.getpixel((7, 7)) == (255, 255, 255, 255)  # 原标题层仍在最上方
    assert out.getpixel((17, 17)) == (72, 72, 78, 235)  # 阴影由 PIL 本地生成


# —— out_size 校验 ——

@pytest.mark.parametrize("bad", [None, [2051], [2051, 2516, 1], "2051x2516", {"w": 1}])
def test_bad_out_size_raises(bad):
    params = {} if bad is None else {"out_size": bad}
    with pytest.raises(ValueError, match="out_size"):
        handle_gen_layer(_ctx(_AIStub()), [_ref(), "p"], params)


@pytest.mark.parametrize("bad", [[0, 100], [100, 0], [-5, 100]])
def test_non_positive_out_size_raises(bad):
    with pytest.raises(ValueError, match="正整数"):
        handle_gen_layer(_ctx(_AIStub()), [_ref(), "p"], {"out_size": bad})


# —— keep_debug_layers ——

def test_debug_layer_absent_by_default():
    """缺省不带中间态，且**不给** ai 传 keep_raw（老签名替身能跑）。"""
    ai = _AIStub()
    out = handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516]})
    assert "greenscreen_raw" not in out.info
    assert "foreground_layer" not in out.info
    assert "foreground_mask" not in out.info
    call = next(c for c in ai.calls if c[0] == "foreground_on_greenscreen")
    assert len(call) == 4, "缺省路径不该给 foreground_on_greenscreen 传 keep_raw"


def test_debug_layer_attaches_raw():
    """keep_debug_layers=True → 抠绿前 AI 原图挂到产物 .info（供 server 落 dbg_*.raw.png）。"""
    out = handle_gen_layer(
        _ctx(_AIStubKeepRaw()), [_ref(), "p"],
        {"out_size": [2051, 2516], "keep_debug_layers": True},
    )
    raw = out.info.get("greenscreen_raw")
    fg = out.info.get("foreground_layer")
    mask = out.info.get("foreground_mask")
    assert isinstance(raw, Image.Image)
    assert raw.getpixel((0, 0)) == (0, 255, 0, 255)
    assert isinstance(fg, Image.Image) and fg.mode == "RGBA"
    assert isinstance(mask, Image.Image) and mask.mode == "L"
    assert mask.getbbox() is not None
    assert mask.getextrema()[1] == 255


def test_debug_tolerates_ai_without_raw():
    """ai 收下 keep_raw 但不回 greenscreen_raw → 不报错（不强求上游支持）。"""

    class _NoRaw(_AIStub):
        def foreground_on_greenscreen(self, refs, prompt, size=None, *, keep_raw=False,
                                      backend=None, temperature=None):
            return self._fg()

    out = handle_gen_layer(
        _ctx(_NoRaw()), [_ref(), "p"],
        {"out_size": [2051, 2516], "keep_debug_layers": True},
    )
    assert out.size == (2051, 2516)
    assert "greenscreen_raw" not in out.info


# —— backend 透传（plan 162）——

def test_backend_passthrough():
    """params.backend 透传给 foreground_on_greenscreen。"""
    ai = _AIStub()
    handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516], "backend": "gemini"})
    assert ai.backends == ["gemini"]


def test_model_passthrough():
    """params.model 透传给前景生图，用来指定 Flash。"""
    ai = _AIStub()
    handle_gen_layer(
        _ctx(ai), [_ref(), "p"],
        {"out_size": [2051, 2516], "model": "gemini-3.1-flash-image"},
    )
    assert ai.models == ["gemini-3.1-flash-image"]


def test_backend_default_none_when_unset():
    """不写 backend → 替身收到 None（门面走默认）。"""
    ai = _AIStub()
    handle_gen_layer(_ctx(ai), [_ref(), "p"], {"out_size": [2051, 2516]})
    assert ai.backends == [None]
