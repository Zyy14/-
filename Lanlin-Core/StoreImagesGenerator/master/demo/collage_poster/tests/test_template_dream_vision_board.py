"""dream-vision-board 的外部 slogan 接线回归测试。"""
from __future__ import annotations

import json
from pathlib import Path


_TEMPLATE = Path("demo/collage_poster/templates/dream-vision-board.json")


def test_hero_phone_and_thin_layers_use_smaller_generation():
    """首格手机走 Flash 2K。顶部标题按参考图横版走 1K，再贴回单格顶部。胶囊和撕纸仍按单格竖版走 1K。"""
    template = json.loads(_TEMPLATE.read_text(encoding="utf-8"))
    steps = {step["id"]: step for step in template["steps"]}
    hero = steps["wide_hero"]["params"]
    assert hero["model"] == "gemini-3.1-flash-image"
    assert hero["generation_size"] == "2048x2048"
    assert hero["target_size"] == [2081, 2081]
    for step_id in ("title0_layer", "title2_layer", "title4_layer"):
        params = steps[step_id]["params"]
        assert params["size"] == "1290x516"
        assert params["out_size"] == [1290, 2796]
        assert params["contain_anchor"] == "top"
    for step_id in ("tile1_capsule", "tile0_torn_title", "tile3_torn_title"):
        assert steps[step_id]["params"]["size"] == "709x1536"
    assert steps["bg"]["params"]["size"] == "1456x3152"
    assert steps["route_layer"]["params"]["size"] == "1456x3152"


def test_top_titles_use_project_slogan_indices():
    template = json.loads(_TEMPLATE.read_text(encoding="utf-8"))
    steps = {step["id"]: step for step in template["steps"]}
    expected = {"title0_prompt": 0, "title2_prompt": 2, "title4_prompt": 3}
    for step_id, index in expected.items():
        params = steps[step_id]["params"]
        assert "text" not in params
        assert params["slogan_index"] == index
