"""place_phone handler 单测：composite 几何逐像素可复现、ai 模式合成位置正确。

composite：喂固定 PIL 图，断言与 renderer.compose_phone 逐像素一致且可复现
（复刻旧 test_pipeline 对确定性的断言）。另有 geom 路：inputs 第三位给
resolve_layout 的产出时，落点/尺寸按 frame 换算、倾斜角走 layout.phone_rotation。
ai：monkeypatch 掉 ctx.ai.phone_screen_replace（抠屏那步），断言合成落点与
renderer.compose_ai_phone 一致（底边中点对锚点角）。
运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_handler_place_phone.py
"""
from __future__ import annotations

import pytest
from PIL import Image, ImageChops

from core import layouts
from core.image_utils import _app_box_to_xywh
from demo.collage_poster import renderer
from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.place_phone import handle_place_phone
from demo.collage_poster.handlers.resolve_layout import handle_resolve_layout


def _shared() -> ProjectInput:
    return ProjectInput(
        project_name="Glow", app_desc="desc", slogan="slo",
        screenshots=("s.png",), canvas=Canvas(1284, 2778),
    )


def _bg(w=1284, h=2778):
    return Image.new("RGB", (w, h), (250, 246, 238))


def _shot(w=1080, h=2340):
    return Image.new("RGBA", (w, h), (232, 236, 244, 255))


def _phone(w=800, h=1600, color=(200, 40, 60, 255)):
    return Image.new("RGBA", (w, h), color)


class _AIStub:
    """ai 模式的抠屏替身：恒返回固定「透明底手机」，记录调用参数。"""

    def __init__(self):
        self.calls = []
        self.backends = []  # 记录每次贴屏收到的 backend（None=未指定/走默认）
        self.temps = []     # 记录每次贴屏收到的 temperature（None=未指定/走默认）
        self.generation_sizes = []
        self.models = []

    def phone_screen_replace(self, mockup, screenshot, prompt_extra="",
                             backend=None, temperature=None, generation_size=None,
                             model=None):
        self.calls.append((mockup.size, screenshot.size))
        self.backends.append(backend)
        self.temps.append(temperature)
        self.generation_sizes.append(generation_size)
        self.models.append(model)
        return _phone()


def _ctx(ai=None) -> Context:
    return Context(shared=_shared(), ai=ai or object(),
                   resolve_asset=lambda r: r, seed=1)


def _geom(layout_id="centered_top", shot=None):
    """走真实 resolve_layout 拿 geom，保证测的是端到端同一份几何（不手搓字典）。"""
    return handle_resolve_layout(_ctx(), [shot or _shot()], {"layout_id": layout_id})


# ---- composite 模式：逐像素可复现，与 renderer.compose_phone 一致 ----

def test_composite_matches_renderer_and_reproducible():
    cfg = {"mode": "composite", "anchor": "bottom", "tilt": 6.0,
           "top_frac": 0.35, "height_frac": 0.62}
    out = handle_place_phone(_ctx(), [_bg(), _shot()], cfg)
    ref = renderer.compose_phone(_bg(), _shot(), cfg)
    assert out.size == ref.size == (1284, 2778)
    assert out.mode == "RGBA"
    # 与 renderer 直调逐像素一致
    assert ImageChops.difference(out, ref).getbbox() is None
    # 复跑逐像素一致
    again = handle_place_phone(_ctx(), [_bg(), _shot()], cfg)
    assert ImageChops.difference(out, again).getbbox() is None


def test_composite_is_default_mode():
    # 不给 mode，回退 composite
    out = handle_place_phone(_ctx(), [_bg(), _shot()], {"height_frac": 0.6})
    ref = renderer.compose_phone(_bg(), _shot(), {"height_frac": 0.6})
    assert ImageChops.difference(out, ref).getbbox() is None


# ---- ai 模式：monkeypatch 抠屏，断言合成落点 ----

def test_ai_mode_composites_at_anchor():
    ai = _AIStub()
    bg_color = (250, 246, 238)
    bg = Image.new("RGB", (1284, 2778), bg_color)
    mockup = Image.new("RGBA", (900, 1900), (0, 255, 0, 255))
    cfg = {"mode": "ai", "scale": 0.33, "anchor": "bottom-left", "rotate": 0.0}

    out = handle_place_phone(_ctx(ai), [bg, _shot(), mockup], cfg)

    # 抠屏那步确被调用，且顺序契约是 (mockup, screenshot)
    assert ai.calls == [((900, 1900), (1080, 2340))]
    assert out.size == (1284, 2778)

    # 落点应与直接用 renderer.compose_ai_phone 一致（底边中点对左下角）
    ref = renderer.compose_ai_phone(bg, _phone(), cfg)
    assert ImageChops.difference(out, ref).getbbox() is None

    rgb = out.convert("RGB")
    assert rgb.getpixel((1283, 0)) == bg_color        # 右上角留白
    assert rgb.getpixel((5, 2600)) != bg_color        # 左下角上方被手机覆盖


def test_ai_mode_target_size_overrides_scale_and_keeps_exact_pixels():
    """特殊机模可钉死贴回尺寸，不受 AI 返回档位与 scale 的影响。"""
    bg = _bg()
    cfg = {
        "mode": "ai", "scale": 0.33, "target_size": [500, 1000],
        "anchor": "bottom-left", "offset_x": 500 / 2 / bg.width,
        "offset_y": (400 + 1000 - bg.height) / bg.height,
    }
    out = handle_place_phone(_ctx(_AIStub()), [bg, _shot(), Image.new("RGBA", (900, 1900))], cfg)
    ref = renderer.compose_ai_phone(bg, _phone(), cfg)
    assert ImageChops.difference(out, ref).getbbox() is None
    diff = ImageChops.difference(out.convert("RGB"), bg.convert("RGB"))
    assert diff.getbbox() == (0, 400, 500, 1400)


def test_ai_mode_backend_passthrough():
    """ai 模式 params.backend 透传给 phone_screen_replace。"""
    ai = _AIStub()
    mockup = Image.new("RGBA", (900, 1900), (0, 255, 0, 255))
    handle_place_phone(_ctx(ai), [_bg(), _shot(), mockup], {"mode": "ai", "backend": "gemini"})
    assert ai.backends == ["gemini"]


def test_ai_mode_backend_default_none_when_unset():
    """不写 backend → 替身收到 None（门面走默认）。"""
    ai = _AIStub()
    mockup = Image.new("RGBA", (900, 1900), (0, 255, 0, 255))
    handle_place_phone(_ctx(ai), [_bg(), _shot(), mockup], {"mode": "ai"})
    assert ai.backends == [None]


def test_ai_mode_temperature_passthrough():
    """ai 模式 params.temperature 透传给 phone_screen_replace（仰视手机 gemini+0.2 路径）。"""
    ai = _AIStub()
    mockup = Image.new("RGBA", (900, 1900), (0, 255, 0, 255))
    handle_place_phone(_ctx(ai), [_bg(), _shot(), mockup],
                       {"mode": "ai", "backend": "gemini", "temperature": 0.2})
    assert ai.temps == [0.2]


def test_ai_mode_temperature_default_none_when_unset():
    """不写 temperature → 替身收到 None（门面走模型默认）。"""
    ai = _AIStub()
    mockup = Image.new("RGBA", (900, 1900), (0, 255, 0, 255))
    handle_place_phone(_ctx(ai), [_bg(), _shot(), mockup], {"mode": "ai"})
    assert ai.temps == [None]


def test_ai_mode_model_passthrough():
    """仰视贴手机可以把生图模型传给 phone_screen_replace。"""
    ai = _AIStub()
    handle_place_phone(
        _ctx(ai), [_bg(), _shot(), Image.new("RGBA", (900, 1900))],
        {"mode": "ai", "backend": "gemini", "model": "gemini-3.1-flash-image"},
    )
    assert ai.models == ["gemini-3.1-flash-image"]


def test_ai_mode_generation_size_passthrough():
    ai = _AIStub()
    handle_place_phone(
        _ctx(ai), [_bg(), _shot(), Image.new("RGBA", (900, 1900))],
        {"mode": "ai", "generation_size": "2656x3120"},
    )
    assert ai.generation_sizes == ["2656x3120"]


def test_ai_mode_debug_keeps_generated_phone_layer():
    class DebugAI(_AIStub):
        def phone_screen_replace(self, mockup, screenshot, prompt_extra="",
                                 backend=None, temperature=None, *, keep_raw=False):
            phone = _phone()
            if keep_raw:
                phone.info["greenscreen_raw"] = Image.new("RGBA", (8, 9), (0, 255, 0, 255))
            return phone

    out = handle_place_phone(
        _ctx(DebugAI()), [_bg(), _shot(), Image.new("RGBA", (900, 1900))],
        {"mode": "ai", "target_size": [500, 1000], "keep_debug_layers": True},
    )
    assert out.info["foreground_layer"].size == (500, 1000)
    assert out.info["greenscreen_raw"].size == (8, 9)


def test_ai_mode_missing_mockup_raises():
    with pytest.raises(ValueError, match=r"\[base, screenshot, mockup\]"):
        handle_place_phone(_ctx(_AIStub()), [_bg(), _shot()], {"mode": "ai"})


def test_ai_raw_returns_gemini_image_without_key_or_place():
    """审核要看的是 Gemini 原图：这一步不抠绿、不贴背景。"""
    seen = {}

    class _RawAI:
        def phone_screen_replace(self, mockup, screenshot, prompt_extra="",
                                 backend=None, temperature=None, generation_size=None,
                                 model=None, *, keyed=True):
            seen["keyed"] = keyed
            seen["mockup"] = mockup
            seen["shot"] = screenshot
            return Image.new("RGBA", (12, 8), (0, 255, 0, 255))

    mockup = Image.new("RGBA", (10, 6), (1, 2, 3, 255))
    shot = _shot(9, 20)
    out = handle_place_phone(
        _ctx(_RawAI()), [shot, mockup],
        {"mode": "ai_raw", "backend": "gemini", "model": "gemini-3.1-flash-image",
         "generation_size": "1024x778"},
    )
    assert seen["keyed"] is False
    assert seen["mockup"] is mockup
    assert seen["shot"] is shot
    assert out.getpixel((0, 0)) == (0, 255, 0, 255)


def test_ai_place_keys_then_composes_without_generating():
    """原图过审之后才抠绿并贴上；这一步不再调 Gemini。"""
    bg = _bg(40, 80)
    raw = Image.new("RGBA", (20, 10), (0, 255, 0, 255))
    raw.putpixel((10, 5), (200, 40, 60, 255))
    out = handle_place_phone(
        _ctx(object()), [bg, raw],
        {"mode": "ai_place", "scale": 0.5, "anchor": "bottom-left", "rotate": 0},
    )
    assert out.size == bg.size
    # 纯绿被抠掉，不该整张铺满绿色。
    assert out.getpixel((0, 0))[:3] != (0, 255, 0)


def test_composite_missing_screenshot_raises():
    with pytest.raises(ValueError, match=r"\[base, screenshot\]"):
        handle_place_phone(_ctx(), [_bg()], {"mode": "composite"})


# ---- composite + geom：读 resolve_layout 的几何，与标题同源 ----

def _frame_of(out_geom, canvas=(1284, 2778), shot=(1080, 2340)):
    """geom → core 实际会用的屏区 (x, y, w, h)（复用 core 自己的解析函数，不复刻算式）。"""
    box = renderer.geom_to_app_box(out_geom, canvas)
    return _app_box_to_xywh(box, canvas[0], canvas[1], shot[0], shot[1])


def test_geom_path_lands_at_frame_xywh():
    """给定 geom → 落点/宽精确等于 frame，屏高按 core 的宽高比反推（差值有界）。"""
    geom = _geom("centered_top")
    fx, fy, fw, fh = geom["frame"]
    x, y, tw, th = _frame_of(geom)

    # 换算无损：x / y / 宽逐像素等于布局给的 frame。
    assert (x, y, tw) == (fx, fy, fw)
    # 高由 core 按截图原始宽高比从宽反推，与 frame 的高差值有界（app_box 无 h_frac）。
    assert 0 <= fh - th <= 3

    # 钉死具体值，防几何静默漂移（centered_top + 1080x2340 截图 + 1284x2778 画布）。
    assert (fx, fy, fw, fh) == (129, 500, 1025, 2222)
    assert (x, y, tw, th) == (129, 500, 1025, 2220)

    out = handle_place_phone(_ctx(), [_bg(), _shot(), geom], {"mode": "composite"})
    assert out.size == (1284, 2778)
    assert out.mode == "RGBA"

    # 合成产物落点自证：屏区中心被覆盖，而 frame 之外的画布上缘仍是背景。
    rgb = out.convert("RGB")
    assert rgb.getpixel((fx + fw // 2, fy + th // 2)) != (250, 246, 238)
    assert rgb.getpixel((fx + fw // 2, 5)) == (250, 246, 238)


def test_geom_path_matches_renderer_with_layout_and_reproducible():
    """与 renderer 直调（同 app_box + 同 layout）逐像素一致，且复跑一致。"""
    geom = _geom("centered_top")
    cfg = {"mode": "composite"}

    out = handle_place_phone(_ctx(), [_bg(), _shot(), geom], cfg)
    ref = renderer.compose_phone(
        _bg(), _shot(), cfg,
        app_box=renderer.geom_to_app_box(geom, (1284, 2778)),
        layout=layouts.get_layout(geom["layout_id"]),
    )
    assert ImageChops.difference(out, ref).getbbox() is None

    again = handle_place_phone(_ctx(), [_bg(), _shot(), geom], cfg)
    assert ImageChops.difference(out, again).getbbox() is None


def test_geom_path_ignores_params_pose_fields():
    """有 geom 时 params 的 top_frac/height_frac/tilt 不再参与几何（布局才是真源）。"""
    geom = _geom("centered_top")
    bare = handle_place_phone(_ctx(), [_bg(), _shot(), geom], {"mode": "composite"})
    noisy = handle_place_phone(
        _ctx(), [_bg(), _shot(), geom],
        {"mode": "composite", "top_frac": 0.05, "height_frac": 0.3, "tilt": 20.0,
         "anchor": "bottom"},
    )
    assert ImageChops.difference(bare, noisy).getbbox() is None


def test_geom_path_tilt_follows_layout_phone_rotation():
    """倾斜角走 layout.phone_rotation：同 frame、不同旋转的布局产物必不同。"""
    flat = layouts.get_layout("centered_top")
    tilted = layouts.get_layout("centered_top_tilt_left")
    assert flat.phone_rotation(0) == 0.0
    assert tilted.phone_rotation(0) == 4.0
    # 两布局 frame 相同，唯一差异就是 phone_rotation，故像素差异只能来自倾斜。
    g_flat, g_tilt = _geom("centered_top"), _geom("centered_top_tilt_left")
    assert g_flat["frame"] == g_tilt["frame"]

    out_flat = handle_place_phone(_ctx(), [_bg(), _shot(), g_flat], {"mode": "composite"})
    out_tilt = handle_place_phone(_ctx(), [_bg(), _shot(), g_tilt], {"mode": "composite"})
    assert ImageChops.difference(out_flat, out_tilt).getbbox() is not None


def test_geom_path_y_wrap_reappears_at_opposite_edge():
    """单手机下出血时，完整 sprite 的连续部分在顶部出现，不产生第二个截图框。"""
    inline = {
        "phone_anchor": "top", "phone_top_frac": 0.54,
        "phone_height_frac": 0.80, "phone_overflow": True,
        "wrap_axes": ["y"], "title_center": [0.5, 0.42],
    }
    geom = handle_resolve_layout(
        _ctx(), _shot(), {"layout": inline, "title_center": [0.5, 0.42]},
    )
    wrapped = handle_place_phone(_ctx(), [_bg(), _shot(), geom], {"mode": "composite"})

    plain_geom = handle_resolve_layout(
        _ctx(), _shot(),
        {"layout": {**inline, "wrap_axes": []}, "title_center": [0.5, 0.42]},
    )
    plain = handle_place_phone(_ctx(), [_bg(), _shot(), plain_geom], {"mode": "composite"})
    # 主手机仍在下半，环绕副本只改变顶部区域。
    assert ImageChops.difference(wrapped.convert("RGB"), plain.convert("RGB")).getbbox()[1] == 0
    assert wrapped.getpixel((642, 300)) != plain.getpixel((642, 300))
    assert geom["headline_center"] == (642, round(2778 * 0.42))


def test_geom_path_wrap_supports_both_axes_and_rotation():
    """x/y 同时环绕时，旋转后的同一 sprite 会在四边和角落连续贴出。"""
    inline = {
        "phone_anchor": "top", "phone_top_frac": 0.54,
        "phone_height_frac": 0.80, "phone_overflow": True,
        "phone_h_shift": 0.48, "tilt_angles": [8.0],
        "wrap_axes": ["x", "y"],
    }
    geom = handle_resolve_layout(_ctx(), _shot(), {"layout": inline})
    wrapped = handle_place_phone(_ctx(), [_bg(), _shot(), geom], {"mode": "composite"})
    plain_geom = handle_resolve_layout(
        _ctx(), _shot(), {"layout": {**inline, "wrap_axes": []}},
    )
    plain = handle_place_phone(_ctx(), [_bg(), _shot(), plain_geom], {"mode": "composite"})
    # 顶左和顶右都由周期副本覆盖；非环绕版本留为背景。
    assert wrapped.getpixel((25, 260)) != plain.getpixel((25, 260))
    assert wrapped.getpixel((1250, 260)) != plain.getpixel((1250, 260))


def test_geom_path_respects_layout_differences():
    """不同布局（吸顶 vs 吸底）经 geom 摆出的落点确实不同，且各自等于自己的 frame。"""
    for lid in ("centered_top", "phone_bottom"):
        geom = _geom(lid)
        x, y, tw, _th = _frame_of(geom)
        assert (x, y, tw) == geom["frame"][:3]
    assert _geom("centered_top")["frame"] != _geom("phone_bottom")["frame"]


def test_geom_bad_frame_raises():
    with pytest.raises(ValueError, match="frame"):
        handle_place_phone(
            _ctx(), [_bg(), _shot(), {"layout_id": "centered_top", "frame": (1, 2, 3)}],
            {"mode": "composite"},
        )
    with pytest.raises(ValueError, match="正"):
        handle_place_phone(
            _ctx(), [_bg(), _shot(), {"layout_id": "centered_top", "frame": (0, 0, 0, 10)}],
            {"mode": "composite"},
        )


# ---- 向后兼容：未给 geom 时旧 top_frac/height_frac 行为一字不变 ----

def test_no_geom_falls_back_to_params_pose():
    cfg = {"mode": "composite", "anchor": "bottom", "tilt": 6.0,
           "top_frac": 0.35, "height_frac": 0.62}
    out = handle_place_phone(_ctx(), [_bg(), _shot()], cfg)
    ref = renderer.compose_phone(_bg(), _shot(), cfg)
    assert ImageChops.difference(out, ref).getbbox() is None
    # 换成 geom 路后落点确实变了（证明上面那条不是恰好同解）。
    with_geom = handle_place_phone(_ctx(), [_bg(), _shot(), _geom("centered_top")], cfg)
    assert ImageChops.difference(out, with_geom).getbbox() is not None


def test_non_dict_third_input_falls_back_to_params_pose():
    """未迁移模板若在第三位塞了别的产物（如图），不当 geom，仍走旧路。"""
    cfg = {"mode": "composite", "top_frac": 0.30, "height_frac": 0.68}
    out = handle_place_phone(_ctx(), [_bg(), _shot(), _phone()], cfg)
    ref = renderer.compose_phone(_bg(), _shot(), cfg)
    assert ImageChops.difference(out, ref).getbbox() is None
