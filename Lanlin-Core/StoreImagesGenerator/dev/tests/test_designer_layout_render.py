"""布局贴图：背景 → 贴机模截图 → 贴标题 → 最后一次 AI 改装饰/人物。

不打真实出图。贴手机的像素断言走真实合成。
"""
from __future__ import annotations

import io

import pytest
from PIL import Image

from core.ai_providers.errors import AIGenerationError
from core.designer import generator, layout_render
from core.frame_style import get_frame_style
from core.image_utils import _phone_frame_geometry
from core.layouts import DEFAULT_LAYOUT_ID


def _png_bytes(color, size=(8, 8)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _solid(color, size=(24, 40)) -> Image.Image:
    return Image.new("RGBA", size, color)


def _count_near(image: Image.Image, rgb: tuple[int, int, int], tol: int = 12) -> int:
    im = image.convert("RGBA")
    px = im.load()
    width, height = im.size
    count = 0
    for y in range(height):
        for x in range(width):
            r, g, b, _a = px[x, y]
            if abs(r - rgb[0]) <= tol and abs(g - rgb[1]) <= tol and abs(b - rgb[2]) <= tol:
                count += 1
    return count


class _Gen:
    def __init__(self, *, bg_error=None, decorate_error=None, bg_size=(200, 434)):
        self.calls = []
        self.bg_error = bg_error
        self.decorate_error = decorate_error
        self.bg_size = bg_size

    def __call__(self, prompt, target_wh, ref_images=None, prefer="gemini", **_kwargs):
        refs = list(ref_images or [])
        self.calls.append({
            "prompt": prompt,
            "target_wh": target_wh,
            "refs": refs,
            "prefer": prefer,
        })
        if not refs:
            if self.bg_error:
                raise self.bg_error
            return [_png_bytes((0, 0, 255, 255), self.bg_size)]
        if self.decorate_error:
            raise self.decorate_error
        return [_png_bytes((255, 0, 255, 255))]


def _patch_gen(monkeypatch, gen: _Gen):
    monkeypatch.setattr(layout_render, "generate_image_with_fallback", gen)

    def _redraw(prompt, target_wh, refs, **kwargs):
        return gen(prompt, target_wh, refs, **kwargs)[0]

    monkeypatch.setattr("core.model_redraw.generate_image_redrawing_model", _redraw)


def _render(monkeypatch, gen: _Gen, **overrides):
    _patch_gen(monkeypatch, gen)
    title_calls = []

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        title_calls.append({"text": text, "style_id": style_id, "has_ref": reference_image is not None})
        return _solid((0, 255, 0, 255), (8, 8))

    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    kwargs = dict(
        bg_prompt="deep forest field",
        screenshot=_solid((255, 0, 0, 255), (40, 80)),
        reference_image=_solid((128, 0, 128, 255)),
        slogan="你好",
        title_style_source="library",
        title_style="chat_bubble",
        title_x=0,
        title_y=0,
        model_image=None,
        model_gender="female",
        model_theme="",
        layout_id="centered_top",
        frame_style_id="white",
    )
    kwargs.update(overrides)
    result = layout_render.render_layout_page(**kwargs)
    result["_title_calls"] = title_calls
    result["_gen"] = gen
    return result


def test_background_request_size_fits_1k_and_keeps_aspect():
    """背景按成图比例缩小，长边落在 1K 竖图 1024×1536 内。"""
    from core.ai_providers.openai_image import _route

    size = layout_render.background_request_size()
    full_w, full_h = 1290, 2796
    width, height = size
    assert _route(width, height)[0] == "1k"
    assert abs(width / height - full_w / full_h) < 0.01
    assert width <= 1024 and height <= 1536


def test_layout_page_pastes_screenshot_and_title_before_decorate(monkeypatch):
    """最后一次 AI 看到的中间图里，屏幕是截图色，标题贴在手机之后、出装饰之前。"""
    gen = _Gen()
    result = _render(monkeypatch, gen)

    assert result["title_status"] == "pasted"
    assert result["image"].size == (1290, 2796)
    assert result["image"].getpixel((0, 0))[:3] == (0, 255, 0)
    assert result["intermediate"].getpixel((0, 0))[:3] == (0, 255, 0)
    assert len(gen.calls) == 2
    bg, deco = gen.calls
    assert bg["refs"] == []
    assert bg["target_wh"] == layout_render.background_request_size()
    assert bg["target_wh"] != (1290, 2796)
    assert bg["prefer"] == "openai"
    assert "deep forest field" in bg["prompt"]
    assert result["sent_prompts"][0]["text"] == bg["prompt"]
    assert result["sent_prompts"][1]["text"] == deco["prompt"]
    assert deco["prefer"] == "openai"
    assert deco["target_wh"] == (1290, 2796)
    mid = deco["refs"][0]
    assert mid.getpixel((0, 0))[:3] == (0, 0, 255)
    assert _count_near(mid, (255, 0, 0)) > 50
    assert deco["refs"][1].getpixel((0, 0))[:3] == (128, 0, 128)
    assert len(deco["refs"]) == 2
    assert "Do not add a person" in deco["prompt"]
    assert "where a person should sit" not in deco["prompt"]
    assert "background" in deco["prompt"].lower()


def test_decorate_prompt_keeps_body_proportions_and_male_presentation():
    """改中间图和绿幕都带身材比例；只有男模特才要求不要女性化。"""
    edit = layout_render._decorate_prompt(
        has_model=True,
        model_gender="male",
        model_theme="pastel cropped sweater",
        decor_theme="",
        overlay=False,
        page_prompt="Full-body person inside the oval.",
    ).lower()
    assert "natural adult body proportions" in edit
    assert "do not squash, shorten, or compress the height" in edit
    assert "squeeze the main person into a shape" in edit
    assert "do not apply this proportion rule to small portraits" in edit
    assert "the attached model is a man" in edit
    assert "do not feminize a man" in edit

    female = layout_render._decorate_prompt(
        has_model=True,
        model_gender="female",
        model_theme="",
        decor_theme="",
        overlay=False,
        page_prompt="Full-body person inside the oval.",
    ).lower()
    assert "natural adult body proportions" in female
    assert "do not feminize a man" not in female


def test_overlay_male_prompt_does_not_call_the_body_hers():
    prompt = layout_render._decorate_prompt(
        has_model=True,
        model_gender="male",
        model_theme="linen shirt",
        decor_theme="",
        overlay=True,
        page_prompt="Half-body man overlapping the phone.",
    ).lower()
    assert "extend her" not in prompt
    assert "on her body" not in prompt
    assert "the person herself" not in prompt
    assert "do not extend the person" in prompt
    assert "do not feminize a man" in prompt


def test_layout_page_sends_model_as_third_image(monkeypatch):
    gen = _Gen()
    model = _solid((255, 128, 0, 255))
    result = _render(
        monkeypatch, gen,
        model_image=model,
        model_gender="male",
        model_theme="linen shirt at a cafe",
        page_prompt="Floating photo cards overlap the device.",
    )

    deco = gen.calls[1]
    assert len(deco["refs"]) == 3
    assert deco["refs"][2].getpixel((0, 0))[:3] == (255, 128, 0)
    assert "linen shirt at a cafe" in deco["prompt"]
    assert "man" in deco["prompt"]
    assert "bottom corner" not in deco["prompt"]
    assert "Floating photo cards overlap the device." in deco["prompt"]


def test_overlay_model_is_the_person_only(monkeypatch):
    calls = []

    def capture(prompt, target_wh, ref_images=None, prefer="gemini", **_kwargs):
        calls.append(prompt)
        if "decoration layer" not in prompt.lower():
            return [_png_bytes((0, 0, 255, 255), (200, 434))]
        return [_png_bytes((0, 255, 0, 255), (32, 32))]

    monkeypatch.setattr(layout_render, "generate_image_with_fallback", capture)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    layout_render.render_layout_page(
        bg_prompt="aqua",
        screenshot=_solid((255, 0, 0, 255), (40, 80)),
        reference_image=_solid((1, 2, 3, 255)),
        slogan="",
        layout_id="centered_top",
        frame_style_id="white",
        decorate_mode="overlay",
        model_image=_solid((9, 9, 9, 255)),
        model_theme="standing beside an open wooden wardrobe",
        page_prompt="Half-body woman overlapping the lower phone.",
    )

    prompt = calls[1].lower()
    assert "half-body crop stays half-body" in prompt
    assert "do not add a room, wardrobe, closet, furniture" in prompt
    assert "ignore that part" in prompt


def test_layout_prompts_forbid_generated_chinese(monkeypatch):
    """布局贴图的纯背景和装饰文案都禁止中文。工具流和设计台走同一条。"""
    gen = _Gen()
    _render(monkeypatch, gen, decorate_mode="edit", page_prompt="stickers around the phone")
    background, decorate = (call["prompt"] for call in gen.calls)
    assert "do not generate any chinese characters" in background.lower()
    assert "do not generate any chinese characters" in decorate.lower()
    assert "do not copy the faces, bodies, or clothing" in background.lower()
    assert "do not copy the faces, bodies, or clothing" in decorate.lower()
    assert "each get a newly drawn face" in decorate.lower()
    assert "newly drawn face" not in background.lower()


def test_decorate_prompt_restyles_only_the_main_person():
    """换装只作用于主要人物。同一次出图里的小图沿用新脸和原裁切。"""
    edit = layout_render._decorate_prompt(
        has_model=True,
        model_gender="female",
        model_theme="linen apron",
        decor_theme="",
        overlay=False,
        page_prompt="Main person beside circular headshots.",
    ).lower()
    assert "for the page's main person only" in edit
    assert "restyle only the main person's outfit, props and activity to:" in edit
    assert (
        "this outfit, these props, and this activity do not enter small portraits, "
        "circular headshots, thumbnails, or photo cards."
    ) in edit
    assert "restyle outfit, props and activity to:" not in edit
    assert "each get a newly drawn face" in edit
    assert "a face-filling crop stays a face" in edit

    overlay = layout_render._decorate_prompt(
        has_model=True,
        model_gender="female",
        model_theme="beige trousers and white sneakers",
        decor_theme="",
        overlay=True,
        page_prompt="Half-body woman overlapping the lower phone.",
    ).lower()
    assert "for the page's main person only" in overlay
    assert "change only the clothes on the main person's body" in overlay
    assert "do not enter small portraits" in overlay
    assert "half-body crop stays half-body" in overlay

    multi = layout_render._decorate_prompt(
        has_model=True,
        model_gender="female",
        model_theme="linen apron",
        decor_theme="",
        overlay=False,
        page_prompt="Two people and a row of circular headshots.",
        model_genders=["female", "male"],
    ).lower()
    assert "main person of the same gender already in image 2" in multi
    assert "restyle only those main people's outfit, props and activity to:" in multi
    assert "do not enter small portraits" in multi
    assert "keep the look from image 2" in multi


def test_overlay_prompt_keeps_crop_and_elements_inside_the_frame():
    """换装说明不能把半身拉长，装饰也不能画出画布。"""
    prompt = layout_render._decorate_prompt(
        has_model=True,
        model_gender="female",
        model_theme="beige trousers and white sneakers",
        decor_theme="closet app",
        overlay=True,
        page_prompt="Head to waist, about 24% of canvas height.",
    ).lower()
    assert "do not lengthen the person" in prompt
    assert "shoes" in prompt
    assert "fully inside the canvas" in prompt


def test_layout_page_skips_title_generation_when_slogan_empty(monkeypatch):
    gen = _Gen()
    result = _render(monkeypatch, gen, slogan="  ")

    assert result["title_status"] == "skipped_empty"
    assert result["_title_calls"] == []
    assert gen.calls[1]["refs"][0].getpixel((0, 0))[:3] == (0, 0, 255)


def test_layout_page_skips_title_when_placements_empty(monkeypatch):
    """空的 title_placements 表示不贴标题，即使文案非空也不标生成失败。"""
    gen = _Gen()
    result = _render(monkeypatch, gen, slogan="你好", title_placements=[])

    assert result["title_status"] == layout_render.TITLE_SKIPPED_EMPTY
    assert result["title_status"] != layout_render.TITLE_SKIPPED_FAILED
    assert result["title_failures"] == []
    assert result["_title_calls"] == []


def test_layout_page_still_decorates_when_title_image_fails(monkeypatch):
    gen = _Gen()
    _patch_gen(monkeypatch, gen)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    result = layout_render.render_layout_page(
        bg_prompt="deep forest field",
        screenshot=_solid((255, 0, 0, 255), (40, 80)),
        reference_image=_solid((128, 0, 128, 255)),
        slogan="你好",
        title_style_source="library",
        title_style="chat_bubble",
        title_x=0,
        title_y=0,
        layout_id="centered_top",
        frame_style_id="white",
    )

    assert result["title_status"] == "skipped_failed"
    assert len(gen.calls) == 2
    assert _count_near(gen.calls[1]["refs"][0], (255, 0, 0)) > 50
    assert gen.calls[1]["refs"][0].getpixel((0, 0))[:3] != (0, 255, 0)


def test_layout_page_requires_screenshot():
    with pytest.raises(RuntimeError):
        layout_render.render_layout_page(
            bg_prompt="bg",
            screenshot=None,
            reference_image=_solid((1, 2, 3, 255)),
            slogan="",
        )


def test_layout_page_fails_when_background_fails(monkeypatch):
    gen = _Gen(bg_error=AIGenerationError("bg down"))
    _patch_gen(monkeypatch, gen)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: _solid((0, 255, 0, 255)))

    with pytest.raises(RuntimeError):
        layout_render.render_layout_page(
            bg_prompt="bg",
            screenshot=_solid((255, 0, 0, 255)),
            reference_image=_solid((1, 2, 3, 255)),
            slogan="你好",
        )
    assert len(gen.calls) == 1


def test_layout_page_fails_when_decorate_fails(monkeypatch):
    gen = _Gen(decorate_error=AIGenerationError("deco down"))
    with pytest.raises(RuntimeError):
        _render(monkeypatch, gen)
    assert len(gen.calls) == 2


def test_unknown_layout_or_frame_or_extend_uses_default(monkeypatch, caplog):
    """三种非法输入都把贴手机用的布局和机模一起收回默认。"""
    captured = []

    def fake_composite(canvas, app, layout=None, frame_style=None, **_kwargs):
        captured.append((getattr(layout, "id", None), frame_style))
        return canvas, None

    monkeypatch.setattr(layout_render, "_composite_app_layer_im", fake_composite)

    cases = [
        {"layout_id": "not-a-layout", "frame_style_id": "white"},
        {"layout_id": "phone_bottom_extend_tilt_left", "frame_style_id": "white"},
        {"layout_id": "centered_top", "frame_style_id": "no-such-frame"},
    ]
    for overrides in cases:
        captured.clear()
        _render(monkeypatch, _Gen(), **overrides)
        assert captured == [(DEFAULT_LAYOUT_ID, "auto")]

    assert "not-a-layout" in caplog.text
    assert "phone_bottom_extend_tilt_left" in caplog.text
    assert "no-such-frame" in caplog.text


def test_known_layout_and_frame_are_passed_to_composite(monkeypatch):
    captured = {}

    def fake_composite(canvas, app, layout=None, frame_style=None, **_kwargs):
        captured["layout_id"] = getattr(layout, "id", None)
        captured["frame_style"] = frame_style
        captured["shot"] = app.getpixel((0, 0))[:3]
        return canvas, None

    monkeypatch.setattr(layout_render, "_composite_app_layer_im", fake_composite)
    _render(monkeypatch, _Gen(), layout_id="centered_top", frame_style_id="white")

    assert captured == {
        "layout_id": "centered_top",
        "frame_style": get_frame_style("white"),
        "shot": (255, 0, 0),
    }


def test_layout_options_route_omits_cross_page_extend():
    from flask import Flask

    from web.designer import bp

    app = Flask(__name__)
    app.register_blueprint(bp)
    resp = app.test_client().get("/api/designer/layout-options")

    assert resp.status_code == 200
    ids = [item["id"] for item in resp.get_json()["layouts"]]
    assert "centered_top_bleed" in ids
    assert "phone_bottom_extend_tilt_left" not in ids


def test_overlay_keeps_intermediate_background(monkeypatch):
    """绿幕贴层抠掉绿底后叠回，中间图的背景像素还在。"""

    calls = []

    def green_when_editing(prompt, target_wh, ref_images=None, prefer="gemini", **_kwargs):
        refs = list(ref_images or [])
        calls.append({"prompt": prompt, "refs": refs})
        if "decoration layer" not in prompt.lower():
            return [_png_bytes((0, 0, 255, 255), (200, 434))]
        return [_png_bytes((0, 255, 0, 255), (32, 32))]

    monkeypatch.setattr(layout_render, "generate_image_with_fallback", green_when_editing)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    result = layout_render.render_layout_page(
        bg_prompt="deep forest field",
        screenshot=_solid((255, 0, 0, 255), (40, 80)),
        reference_image=_solid((128, 0, 128, 255)),
        slogan="",
        layout_id="centered_top",
        frame_style_id="white",
        decorate_mode="overlay",
        decor_theme="a pet care routine",
    )

    assert result["intermediate"].getpixel((0, 0))[:3] == (0, 0, 255)
    assert result["image"].getpixel((0, 0))[:3] == (0, 0, 255)
    assert _count_near(result["image"], (255, 0, 0)) > 50
    assert "a pet care routine" in result["prompt"]
    deco = calls[1]
    assert len(deco["refs"]) == 2
    assert deco["refs"][1].getpixel((0, 0))[:3] == (128, 0, 128)
    assert "do not draw a phone" in deco["prompt"].lower()
    assert "do not draw any shadow" in deco["prompt"].lower()
    assert "hard constraint" in deco["prompt"].lower()
    assert "do not draw any text" in deco["prompt"].lower()
    assert deco["prompt"].lower().rfind("do not draw a phone") > deco["prompt"].lower().rfind("this page's layout")


def test_overlay_page_layout_does_not_redraw_background_or_phone(monkeypatch):
    """绿幕公共约束已经定了绿底和不画手机，页内版式不能再把这两样交给出图层。"""
    calls = []

    def capture(prompt, target_wh, ref_images=None, prefer="gemini", **_kwargs):
        calls.append(prompt)
        if "decoration layer" not in prompt.lower():
            return [_png_bytes((0, 0, 255, 255), (200, 434))]
        return [_png_bytes((0, 255, 0, 255), (32, 32))]

    monkeypatch.setattr(layout_render, "generate_image_with_fallback", capture)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    layout_render.render_layout_page(
        bg_prompt="deep forest field",
        screenshot=_solid((255, 0, 0, 255), (40, 80)),
        reference_image=_solid((1, 2, 3, 255)),
        slogan="",
        layout_id="centered_top",
        frame_style_id="white",
        decorate_mode="overlay",
        page_prompt=(
            "Background: pink gradient. Place a smartphone device frame in the center. "
            "Add two photo stickers over the lower half."
        ),
    )

    prompt = calls[1]
    lowered = prompt.lower()
    assert "deep forest field" not in lowered
    assert "add two photo stickers over the lower half." in lowered
    assert "ignore any background, gradient, scenery, phone, device frame, screen, or app ui" in lowered
    layout_at = lowered.find("this page's layout")
    assert layout_at >= 0
    assert lowered.find("ignore any background") > layout_at
    assert lowered.rfind("do not draw a phone") > layout_at


def test_overlay_returns_raw_green_and_keyed_sticker(monkeypatch):
    """绿幕原图保留绿底，抠图只去掉绿、留下贴纸。"""
    sticker = Image.new("RGBA", (32, 32), (0, 255, 0, 255))
    sticker.putpixel((8, 8), (255, 0, 0, 255))
    buf = io.BytesIO()
    sticker.save(buf, format="PNG")
    sticker_bytes = buf.getvalue()

    def green_with_sticker(prompt, target_wh, ref_images=None, prefer="gemini", **_kwargs):
        if "decoration layer" not in prompt.lower():
            return [_png_bytes((0, 0, 255, 255), (200, 434))]
        return [sticker_bytes]

    monkeypatch.setattr(layout_render, "generate_image_with_fallback", green_with_sticker)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    result = layout_render.render_layout_page(
        bg_prompt="aqua",
        screenshot=_solid((255, 0, 0, 255), (40, 80)),
        reference_image=_solid((1, 2, 3, 255)),
        slogan="",
        layout_id="centered_top",
        frame_style_id="white",
        decorate_mode="overlay",
    )

    raw = result["greenscreen_raw"]
    keyed = result["greenscreen_keyed"]
    assert raw.size == (32, 32)
    assert raw.getpixel((0, 0))[:3] == (0, 255, 0)
    assert raw.getpixel((8, 8))[:3] == (255, 0, 0)
    assert keyed.size == raw.size
    assert keyed.getpixel((0, 0))[3] == 0
    assert keyed.getpixel((8, 8)) == (255, 0, 0, 255)


def test_overlay_logs_background_and_greenscreen_duration(monkeypatch, caplog):
    import logging

    caplog.set_level(logging.INFO)

    def green_when_editing(prompt, target_wh, ref_images=None, prefer="gemini", **_kwargs):
        if "decoration layer" not in prompt.lower():
            return [_png_bytes((0, 0, 255, 255), (200, 434))]
        return [_png_bytes((0, 255, 0, 255), (32, 32))]

    monkeypatch.setattr(layout_render, "generate_image_with_fallback", green_when_editing)
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)
    from core.designer.gen_mark import bind_designer_page

    with bind_designer_page(2):
        layout_render.render_layout_page(
            bg_prompt="aqua",
            screenshot=_solid((255, 0, 0, 255), (40, 80)),
            reference_image=_solid((1, 2, 3, 255)),
            slogan="",
            layout_id="centered_top",
            frame_style_id="white",
            decorate_mode="overlay",
        )

    assert "生图开始 P3 背景" in caplog.text
    assert "生图结束 P3 背景" in caplog.text
    assert "生图开始 P3 绿幕" in caplog.text
    assert "生图结束 P3 绿幕" in caplog.text
    assert "耗时=" in caplog.text


def test_edit_mode_does_not_return_greenscreen_layers(monkeypatch):
    result = _render(monkeypatch, _Gen(), decorate_mode="edit")
    assert result["greenscreen_raw"] is None
    assert result["greenscreen_keyed"] is None


def test_overlay_ai_integrated_draws_the_title_and_still_bans_phones(monkeypatch):
    calls = []

    def capture(prompt, target_wh, ref_images=None, prefer="gemini", **_kwargs):
        calls.append(prompt)
        if "decoration layer" not in prompt.lower():
            return [_png_bytes((0, 0, 255, 255), (200, 434))]
        return [_png_bytes((0, 255, 0, 255), (32, 32))]

    monkeypatch.setattr(layout_render, "generate_image_with_fallback", capture)
    monkeypatch.setattr(
        generator, "generate_title_image",
        lambda *_a, **_k: (_ for _ in ()).throw(AssertionError("AI 直出不应再贴艺术字")),
    )

    result = layout_render.render_layout_page(
        bg_prompt="aqua",
        screenshot=_solid((255, 0, 0, 255), (40, 80)),
        reference_image=_solid((1, 2, 3, 255)),
        slogan="KEEP YOUR SWIM JOURNAL CLOSE",
        title_mode="ai_integrated",
        layout_id="centered_top",
        frame_style_id="white",
        decorate_mode="overlay",
    )

    prompt = calls[1]
    assert result["title_status"] == layout_render.TITLE_INTEGRATED
    assert "KEEP YOUR SWIM JOURNAL CLOSE" in prompt
    assert "do not draw a phone" in prompt.lower()
    assert "do not draw any text or title" not in prompt.lower()


def test_assign_fan_reuses_when_fewer_than_seven():
    shots = ["a", "b", "c"]
    assert layout_render.assign_fan_screenshots(shots) == ["a", "b", "c", "a", "b", "c", "a"]


def test_assign_fan_keeps_only_seven_when_more():
    shots = ["a", "b", "c", "d", "e", "f", "g", "h"]
    assert layout_render.assign_fan_screenshots(shots) == ["a", "b", "c", "d", "e", "f", "g"]


def test_assign_fan_requires_one_screenshot():
    with pytest.raises(RuntimeError):
        layout_render.assign_fan_screenshots([])


def test_fan_pastes_seven_upright_phones_then_tilts_the_group(monkeypatch):
    """七台都直立贴上，第 4 台起复用。倾斜是整组一次，不是每台各自转角。"""
    pasted = []

    def fake_composite(canvas, app, app_box=None, frame_style=None, **_kwargs):
        pasted.append((app.getpixel((0, 0))[:3], app_box["angle"], app.size))
        return canvas, None

    monkeypatch.setattr(layout_render, "_composite_app_layer_im", fake_composite)
    monkeypatch.setattr(layout_render, "generate_image_with_fallback", _Gen())
    monkeypatch.setattr(generator, "generate_title_image", lambda *_a, **_k: None)

    colors = [(10, 0, 0, 255), (20, 0, 0, 255), (30, 0, 0, 255)]
    result = layout_render.render_layout_page(
        bg_prompt="aqua",
        screenshot=None,
        screenshots=[_solid(c, (20, 40)) for c in colors],
        reference_image=_solid((1, 2, 3, 255)),
        slogan="",
        fan=True,
        decorate_mode="edit",
    )

    assert [item[0][0] for item in pasted] == [10, 20, 30, 10, 20, 30, 10]
    assert [item[1] for item in pasted] == [0.0] * 7
    assert [item[2] for item in pasted] == [(20, 32)] * 7
    assert result["intermediate"] is not None


def test_fan_auto_frame_is_the_same_on_every_phone(monkeypatch):
    seen = []

    def fake_composite(canvas, app, app_box=None, frame_style=None, **_kwargs):
        seen.append(frame_style)
        return canvas, None

    monkeypatch.setattr(layout_render, "_composite_app_layer_im", fake_composite)
    monkeypatch.setattr(layout_render, "pick_frame_style_id_by_bg", lambda _rgb: "white")
    canvas = Image.new("RGBA", (80, 160), (20, 30, 80, 255))
    shots = [Image.new("RGBA", (20, 40), (i, 0, 0, 255)) for i in (10, 20, 30)]
    layout_render.paste_fan(canvas, shots, "auto")
    assert len(seen) == 7
    assert all(item is seen[0] for item in seen)
    assert seen[0] is get_frame_style("white")


def test_fan_columns_are_staggered_then_tilted_as_a_group():
    """左 2、中 3、右 2。同一列 y 不齐，单台不倾斜，整组有一个倾角。"""
    columns = []
    for slot in layout_render.FAN_SLOTS:
        assert slot["angle"] == 0.0
        if columns and columns[-1][0] == slot["x_frac"]:
            columns[-1][1].append(slot["y_frac"])
        else:
            columns.append((slot["x_frac"], [slot["y_frac"]]))
    assert [len(ys) for _x, ys in columns] == [2, 3, 2]
    height = layout_render._FAN_SCREEN_H
    xs = [x for x, _ys in columns]
    for i in range(len(xs) - 1):
        assert abs((xs[i + 1] - xs[i]) - (layout_render.FAN_PHONE_W + layout_render.FAN_COL_BOX_GAP)) < 0.002
    for _x, ys in columns:
        ordered = sorted(ys)
        for top, nxt in zip(ordered, ordered[1:]):
            assert abs((nxt - top) - (height + layout_render.FAN_ROW_BOX_GAP)) < 0.002
    target_w = int(round(0.4 * 1290))
    shot_h = int(round(2532 * layout_render.FAN_SHOT_HEIGHT_SCALE))
    target_h = int(round(target_w * shot_h / 1170))
    geom = _phone_frame_geometry(target_w, target_h, get_frame_style("white"))
    assert abs(layout_render.FAN_COL_BOX_GAP - (0.01 + 2 * geom.inner_off / 1290)) < 1e-6
    assert layout_render.FAN_GROUP_ANGLE != 0


def test_selectable_layouts_omit_cross_page_extend():
    ids = [item["id"] for item in layout_render.list_selectable_layouts()]
    assert "centered_top_bleed" in ids
    assert "phone_bottom_extend_tilt_left" not in ids
    assert "phone_bottom_extend_receive_tilt_right" not in ids
    assert all("label" in item for item in layout_render.list_selectable_layouts())
    text_bottom = next(
        item for item in layout_render.list_selectable_layouts()
        if item["id"] == "centered_top_text_bottom"
    )
    assert text_bottom["phone"]["y"] < 0.15
    assert text_bottom["phone"]["h"] > 0.5
    tilt_left = next(
        item for item in layout_render.list_selectable_layouts()
        if item["id"] == "centered_top_tilt_left"
    )
    assert tilt_left["phone"]["angle"] == 4.0
    tilt_right_small = next(
        item for item in layout_render.list_selectable_layouts()
        if item["id"] == "centered_top_tilt_right_small"
    )
    assert tilt_right_small["phone"]["angle"] == -20.0
    assert tilt_right_small["phone"]["h"] < tilt_left["phone"]["h"]


def test_layout_page_generates_each_placement_and_keeps_a_failed_one(monkeypatch):
    gen = _Gen()
    _patch_gen(monkeypatch, gen)
    sizes = []

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        sizes.append(out_size)
        if len(sizes) == 2:
            return None
        return _solid((0, 255, 0, 255), out_size or (8, 8))

    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    woman = _solid((1, 0, 0, 255), (4, 4))
    man = _solid((0, 0, 1, 255), (4, 4))
    result = layout_render.render_layout_page(
        bg_prompt="field",
        screenshot=_solid((9, 9, 9, 255), (40, 80)),
        reference_image=_solid((2, 2, 2, 255)),
        slogan="Track\nDaily",
        title_style_source="library",
        title_style="clean",
        title_placements=[
            {"x": 0, "y": 0, "scale": 1},
            {"x": 20, "y": 30, "scale": 0.5},
        ],
        model_images=[woman, man],
        model_genders=["female", "male"],
        layout_id="centered_top",
        frame_style_id="white",
    )
    assert sizes == [(1290, 543), (645, 272)]
    assert result["title_status"] == layout_render.TITLE_PASTED
    assert result["title_failures"] == [2]
    deco = gen.calls[1]
    assert deco["refs"][2] is woman
    assert deco["refs"][3] is man
    assert deco["refs"][0].getpixel((0, 0))[:3] != (0, 255, 0)
    assert result["image"].getpixel((0, 0))[:3] == (0, 255, 0)
    prompt = deco["prompt"]
    assert "Image 2" in prompt
    assert "already in Image 2" in prompt
    assert "keep the look from Image 2" in prompt
    assert "already in this page's layout" not in prompt
    assert "keep the look from the layout" not in prompt


def test_layout_page_uses_each_title_line(monkeypatch):
    """两条标题各自的文案和尺寸，空文案的条不生成。"""
    gen = _Gen()
    _patch_gen(monkeypatch, gen)
    calls = []

    def fake_title(text, style_id=None, reference_image=None, out_size=None):
        calls.append((text, out_size))
        return _solid((0, 255, 0, 255), out_size or (8, 8))

    monkeypatch.setattr(generator, "generate_title_image", fake_title)
    result = layout_render.render_layout_page(
        bg_prompt="field",
        screenshot=_solid((9, 9, 9, 255), (40, 80)),
        reference_image=_solid((2, 2, 2, 255)),
        title_style="clean",
        title_lines=[
            {"text": "First", "x": 0, "y": 0, "scale": 1},
            {"text": "", "x": 10, "y": 10, "scale": 1},
            {"text": "Third", "x": 20, "y": 30, "scale": 0.5},
        ],
        layout_id="centered_top",
        frame_style_id="white",
    )
    assert calls == [("First", (1290, 543)), ("Third", (645, 272))]
    assert result["title_failures"] == []
    assert result["title_status"] == layout_render.TITLE_PASTED
