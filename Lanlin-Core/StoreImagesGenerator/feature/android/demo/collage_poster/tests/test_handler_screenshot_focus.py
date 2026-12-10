"""运行时截图功能读取与真实像素 callout 的单测。"""
from __future__ import annotations

from PIL import Image

from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers.analyze_screenshot_features import handle_analyze_screenshot_features
from demo.collage_poster.handlers.compose_focus_callout import handle_compose_focus_callout


class _AI:
    def __init__(self, result=None, exc=None):
        self.result, self.exc, self.calls = result, exc, []

    def analyze_images(self, images, prompt, schema):
        self.calls.append((images, prompt, schema))
        if self.exc:
            raise self.exc
        return self.result


class _FlakyAI(_AI):
    def analyze_images(self, images, prompt, schema):
        self.calls.append((images, prompt, schema))
        if len(self.calls) == 1:
            raise RuntimeError("temporary")
        return self.result


def _ctx(ai):
    shared = ProjectInput(project_name="Focus", app_desc="A goal tracker", slogan="Focus now",
                          screenshots=("a.png",), canvas=Canvas(1290, 2796))
    return Context(shared=shared, ai=ai, resolve_asset=lambda path: path, seed=1)


def _shot():
    image = Image.new("RGBA", (100, 200), (0, 0, 255, 255))
    image.paste((255, 0, 0, 255), (20, 40, 80, 130))
    return image


def test_analysis_normalizes_candidates_sorts_and_passes_one_image():
    ai = _AI({"candidates": [
        {"id": "lower", "bbox_norm": [0.2, 0.2, 0.4, 0.3], "summary": "progress", "visual_type": "progress", "importance": 50, "safe_to_enlarge": True},
        {"id": "upper", "bbox_norm": [0.1, 0.1, 0.5, 0.3], "summary": "status", "visual_type": "status", "importance": 90, "safe_to_enlarge": True},
    ]})
    out = handle_analyze_screenshot_features(_ctx(ai), [_shot()], {"max_candidates": 2})
    assert [item["id"] for item in out["candidates"]] == ["upper", "lower"]
    assert ai.calls[0][0][0].size == (100, 200)
    assert "goal tracker" in ai.calls[0][1]
    assert out["_fallback"] is False


def test_analysis_falls_back_to_safe_primary_content():
    out = handle_analyze_screenshot_features(_ctx(_AI(exc=RuntimeError("nope"))), [_shot()], {})
    assert out["_fallback"] is True
    assert out["candidates"][0]["bbox_norm"] == [0.08, 0.16, 0.84, 0.64]


def test_analysis_retries_transient_failure_when_requested():
    ai = _FlakyAI({"candidates": [{"id": "result", "bbox_norm": [0.2, 0.2, 0.6, 0.3], "summary": "result", "visual_type": "result", "importance": 9, "safe_to_enlarge": True}]})
    out = handle_analyze_screenshot_features(_ctx(ai), [_shot()], {"max_attempts": 2})
    assert out["_fallback"] is False
    assert out["candidates"][0]["id"] == "result"
    assert len(ai.calls) == 2


def test_analysis_rejects_generic_whole_page_primary_content():
    ai = _AI({"candidates": [{"id": "primary_content", "bbox_norm": [0.08, 0.16, 0.84, 0.64], "summary": "primary visible app content", "visual_type": "primary_content", "presentation": "framed_zoom", "importance": 1, "safe_to_enlarge": True}]})
    out = handle_analyze_screenshot_features(_ctx(ai), [_shot()], {})
    assert out["_fallback"] is True


def test_analysis_can_reject_thin_strip_for_template_visual_quality():
    ai = _AI({"candidates": [{"id": "thin", "bbox_norm": [0.05, 0.2, 0.9, 0.08], "summary": "thin status", "visual_type": "status", "presentation": "framed_zoom", "importance": 9, "safe_to_enlarge": True}]})
    out = handle_analyze_screenshot_features(_ctx(ai), [_shot()], {"min_height_frac": 0.12})
    assert out["_fallback"] is True


def test_callout_crops_real_focus_pixels_and_keeps_transparent_corners():
    analysis = {"candidates": [{"id": "red", "bbox_norm": [0.2, 0.2, 0.6, 0.45]}]}
    out = handle_compose_focus_callout(_ctx(None), [_shot(), analysis], {"out_size": [120, 90], "padding_frac": 0})
    assert out.size == (120, 90)
    assert out.getpixel((60, 45))[0] > 220  # 中心来自原截图红色功能区，而非 AI 重画
    assert out.getpixel((0, 0))[3] < 15  # 圆角外仅允许极淡投影，不存在实心底板
    assert out.info["focus_candidate"]["id"] == "red"


def test_callout_selects_candidate_by_id():
    analysis = {"candidates": [
        {"id": "first", "bbox_norm": [0.2, 0.2, 0.6, 0.45]},
        {"id": "second", "bbox_norm": [0.0, 0.0, 0.2, 0.2]},
    ]}
    out = handle_compose_focus_callout(_ctx(None), [_shot(), analysis], {"out_size": [80, 80], "candidate_id": "second"})
    assert out.info["focus_candidate"]["id"] == "second"


def test_callout_auto_uses_runtime_presentation_and_magnifier_is_not_a_plain_rectangle():
    analysis = {"candidates": [{"id": "tool", "bbox_norm": [0.2, 0.2, 0.6, 0.45], "presentation": "magnifier"}]}
    out = handle_compose_focus_callout(_ctx(None), [_shot(), analysis], {"out_size": [120, 120], "padding_frac": 0})
    assert out.info["focus_style"] == "magnifier"
    assert out.getpixel((3, 3))[3] == 0  # 镜头不是退化成矩形截图卡
    assert out.getpixel((60, 60))[0] > 220


def test_callout_contain_keeps_the_whole_candidate_visible():
    analysis = {"candidates": [{"id": "red", "bbox_norm": [0.2, 0.2, 0.6, 0.45]}]}
    out = handle_compose_focus_callout(_ctx(None), [_shot(), analysis], {"out_size": [80, 160], "fit": "contain", "padding_frac": 0})
    assert out.info["focus_fit"] == "contain"
    assert out.getpixel((40, 80))[0] > 220


def test_framed_callout_keeps_shadow_and_border_inside_output_canvas():
    analysis = {"candidates": [{"id": "red", "bbox_norm": [0.2, 0.2, 0.6, 0.45]}]}
    out = handle_compose_focus_callout(_ctx(None), [_shot(), analysis], {"out_size": [160, 120], "padding_frac": 0})
    alpha = out.getchannel("A")
    bbox = alpha.getbbox()
    assert bbox is not None
    assert bbox[0] > 0 and bbox[1] > 0
    assert bbox[2] < out.width and bbox[3] < out.height


def test_callout_can_hide_unreliable_fallback_instead_of_showing_whole_page():
    analysis = {"candidates": [{"id": "primary_content", "bbox_norm": [0.08, 0.16, 0.84, 0.64]}], "_fallback": True}
    out = handle_compose_focus_callout(_ctx(None), [_shot(), analysis], {"out_size": [160, 120], "hide_on_fallback": True})
    assert out.getbbox() is None
    assert out.info["focus_style"] == "hidden_fallback"


def test_callout_uses_contextual_photo_on_fallback_with_inset_shadow():
    analysis = {"candidates": [{"id": "primary_content", "bbox_norm": [0.08, 0.16, 0.84, 0.64]}], "_fallback": True}
    context = Image.new("RGBA", (90, 90), (220, 80, 70, 255))
    out = handle_compose_focus_callout(_ctx(None), [_shot(), analysis, context], {"out_size": [160, 120], "fit": "cover", "hide_on_fallback": True})
    assert out.info["focus_style"] == "contextual_fallback"
    assert out.getpixel((80, 60))[0] > 180
    bbox = out.getchannel("A").getbbox()
    assert bbox is not None and bbox[0] > 0 and bbox[1] > 0


def test_callout_contextual_only_never_uses_app_focus_pixels():
    context = Image.new("RGBA", (90, 90), (220, 80, 70, 255))
    out = handle_compose_focus_callout(_ctx(None), [_shot(), context], {"out_size": [160, 120], "contextual_only": True, "context_fit": "cover"})
    assert out.info["focus_style"] == "contextual_only"
    assert out.info["focus_candidate"] is None
    assert out.getpixel((80, 60))[0] > 180
