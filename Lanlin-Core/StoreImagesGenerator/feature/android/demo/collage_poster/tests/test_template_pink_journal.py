import json
from pathlib import Path

from core import text_style


ROOT = Path(__file__).resolve().parents[3]
TEMPLATE_PATH = ROOT / "demo/collage_poster/templates/pink-journal.json"


def _steps():
    template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    return {step["id"]: step for step in template["steps"]}


def test_pil_titles_use_a_crisp_non_blurred_style():
    steps = _steps()

    for step_id in ("title0", "title1", "title3", "title4"):
        params = steps[step_id]["params"]
        style = text_style.get_text_style(params["text_style_id"])
        assert params["text_style_id"] == "big_first_crisp"
        assert style.font_id == "MontserratAlternates-BoldItalic"
        assert style.shadow_blur == 0, (
            f"{step_id} uses {params['text_style_id']!r} with "
            f"shadow_blur={style.shadow_blur}; the small subtitle reads as blurry"
        )


def test_badge_uses_horizontal_generation_geometry_without_stretching():
    params = _steps()["no1_badge"]["params"]

    assert "size" not in params, "let gen_badge derive a horizontal size from out_size"
    assert params["fit_mode"] == "alpha_contain"


def test_badge_debug_layers_are_enabled_for_shape_diagnosis():
    template = json.loads(TEMPLATE_PATH.read_text(encoding="utf-8"))
    assert "no1_badge" in template["debug_outputs"]
