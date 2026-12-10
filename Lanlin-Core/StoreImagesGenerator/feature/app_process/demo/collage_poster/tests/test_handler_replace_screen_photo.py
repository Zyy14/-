from __future__ import annotations

from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.replace_screen_photo import handle_replace_screen_photo


class _AI:
    def __init__(self, analysis):
        self.analysis = analysis
        self.image_calls = []

    def analyze_images(self, images, prompt, schema):
        return self.analysis

    def canvas_to_size(self, w, h):
        return f"{w}x{h}"

    def image_to_image(self, refs, prompt, size=None, backend=None, temperature=None):
        self.image_calls.append((refs, prompt, size, backend, temperature))
        return Image.new("RGBA", (40, 20), (220, 30, 40, 255))


def _ctx(ai):
    return Context(
        shared=ProjectInput("App", "goal app", "goal", ("s.png",), Canvas(100, 200)),
        ai=ai, resolve_asset=lambda value: value, seed=1,
    )


def _shot():
    return Image.new("RGBA", (100, 200), (10, 20, 30, 255))


def _model():
    return Image.new("RGBA", (50, 50), (255, 255, 255, 255))


def test_replaces_only_the_detected_photo_box():
    ai = _AI({"found": True, "bbox_norm": [0.2, 0.25, 0.5, 0.4], "scene": "a sunny park"})
    out = handle_replace_screen_photo(_ctx(ai), [_shot(), _model()], {"min_area_frac": 0.05})
    assert out.getpixel((10, 10)) == (10, 20, 30, 255)  # 框外 UI 原样保留
    assert out.getpixel((50, 80)) == (220, 30, 40, 255)  # 框内回填新照片
    assert ai.image_calls[0][2] == "50x80"
    assert "sunny park" in ai.image_calls[0][1]
    assert out.info["screen_photo_debug"]["status"] == "replaced"
    assert out.info["screen_photo_debug"]["bbox"] == [20, 50, 70, 130]
    assert out.info["screen_photo_generated"].size == (40, 20)


def test_returns_the_original_screenshot_when_no_real_photo_exists():
    ai = _AI({"found": False, "bbox_norm": [], "scene": ""})
    shot = _shot()
    out = handle_replace_screen_photo(_ctx(ai), [shot, _model()], {})
    assert out.tobytes() == shot.tobytes()
    assert not ai.image_calls
    assert out.info["screen_photo_debug"]["status"] == "no_qualifying_photo"


def test_returns_the_original_when_photo_is_below_minimum_area():
    ai = _AI({"found": True, "bbox_norm": [0.1, 0.1, 0.1, 0.1], "scene": "tiny photo"})
    shot = _shot()
    out = handle_replace_screen_photo(_ctx(ai), [shot, _model()], {"min_area_frac": 0.05})
    assert out.tobytes() == shot.tobytes()
    assert not ai.image_calls


def test_returns_the_original_when_bbox_starts_in_protected_top_ui():
    ai = _AI({"found": True, "bbox_norm": [0.2, 0.05, 0.5, 0.4], "scene": "a sunny park"})
    shot = _shot()
    out = handle_replace_screen_photo(_ctx(ai), [shot, _model()], {"safe_top_frac": 0.1})
    assert out.tobytes() == shot.tobytes()
    assert not ai.image_calls
    assert out.info["screen_photo_debug"]["safe_top_frac"] == 0.1
