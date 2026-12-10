"""dream-vision-board 的外部 slogan 接线回归测试。"""
from __future__ import annotations

import json
from pathlib import Path


_TEMPLATE = Path("demo/collage_poster/templates/dream-vision-board.json")


def test_top_titles_use_project_slogan_indices():
    template = json.loads(_TEMPLATE.read_text(encoding="utf-8"))
    steps = {step["id"]: step for step in template["steps"]}
    expected = {"title0_prompt": 0, "title2_prompt": 2, "title4_prompt": 3}
    for step_id, index in expected.items():
        params = steps[step_id]["params"]
        assert "text" not in params
        assert params["slogan_index"] == index
