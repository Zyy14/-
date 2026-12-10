"""server 落盘中间态的单测：只测纯函数 `_save_debug` / `_save_ai_layers`，不起 HTTP。

盯的是「看得见」这件事的最后一环：handler 把 AI 中间态挂在产物 `.info` 上（那些层不进
黑板——它们是单个 handler 内部一次 AI 调用的产物，不是 step 产物），server 得把它们
按 `dbg_<id>.raw.png` / `dbg_<id>.fg.png` 存下来，且透明层要按 RGBA 存（否则看不出
抠绿抠掉了什么）。

运行：.venv/bin/python -m pytest demo/collage_poster/tests/test_server_debug_layers.py
"""
from __future__ import annotations

import json

from PIL import Image

from demo.collage_poster import server


def _half_transparent(size=(20, 30)) -> Image.Image:
    """左半不透明红、右半全透明 —— 复刻抠绿后前景层的形态。"""
    im = Image.new("RGBA", size, (200, 30, 40, 255))
    im.paste((0, 0, 0, 0), (size[0] // 2, 0, size[0], size[1]))
    return im


def test_save_debug_keeps_alpha_for_rgba(tmp_path):
    """RGBA 产物按 RGBA 存：透明区在盘上仍是透明，肉眼能看清抠出了什么。"""
    server._save_debug(tmp_path, "dbg_x", _half_transparent())
    with Image.open(tmp_path / "dbg_x.png") as saved:
        assert saved.mode == "RGBA"
        assert saved.getpixel((15, 15))[3] == 0


def test_save_debug_converts_non_rgba(tmp_path):
    """非 RGBA（如 P / RGB）转 RGB 存，不炸。"""
    server._save_debug(tmp_path, "dbg_p", Image.new("P", (8, 8), 3))
    with Image.open(tmp_path / "dbg_p.png") as saved:
        assert saved.mode == "RGB"


def test_save_ai_layers_writes_raw_fg_and_mask(tmp_path):
    """产物 .info 带三层 → 落 raw、透明前景和可单检的 alpha mask。"""
    out = Image.new("RGBA", (20, 30), (12, 34, 56, 255))
    out.info["greenscreen_raw"] = Image.new("RGBA", (20, 30), (0, 255, 0, 255))
    out.info["foreground_layer"] = _half_transparent()
    out.info["foreground_mask"] = out.info["foreground_layer"].getchannel("A")

    server._save_ai_layers(tmp_path, "hero_fg", out)

    with Image.open(tmp_path / "dbg_hero_fg.raw.png") as raw:
        assert raw.convert("RGBA").getpixel((0, 0)) == (0, 255, 0, 255)
    with Image.open(tmp_path / "dbg_hero_fg.fg.png") as fg:
        assert fg.mode == "RGBA"
        assert fg.getpixel((15, 15))[3] == 0  # 透明区保住
    with Image.open(tmp_path / "dbg_hero_fg.mask.png") as mask:
        assert mask.convert("L").getpixel((15, 15)) == 0
        assert mask.convert("L").getpixel((5, 15)) == 255


def test_save_ai_layers_noop_without_info(tmp_path):
    """没挂中间态（keep_debug_layers 未开）→ 什么都不写，不报错。"""
    server._save_ai_layers(tmp_path, "hero_fg", Image.new("RGBA", (4, 4)))
    assert list(tmp_path.iterdir()) == []


def test_save_ai_layers_partial_info(tmp_path):
    """只挂到一层（上游不回 raw）→ 存在的那层照存，缺的跳过。"""
    out = Image.new("RGBA", (8, 8))
    out.info["foreground_layer"] = _half_transparent((8, 8))
    server._save_ai_layers(tmp_path, "sc1_fg", out)
    assert [p.name for p in tmp_path.iterdir()] == ["dbg_sc1_fg.fg.png"]


def test_save_ai_layers_writes_screen_photo_debug(tmp_path):
    out = Image.new("RGBA", (8, 8))
    out.info["screen_photo_generated"] = Image.new("RGB", (12, 10), (220, 30, 40))
    out.info["screen_photo_debug"] = {
        "status": "replaced", "bbox": [1, 2, 5, 6], "scene": "a sunny park",
    }
    server._save_ai_layers(tmp_path, "screen0", out)
    with Image.open(tmp_path / "dbg_screen0.screen-photo.png") as photo:
        assert photo.size == (12, 10)
    saved = (tmp_path / "dbg_screen0.screen-photo.json").read_text(encoding="utf-8")
    assert '"status": "replaced"' in saved
    assert '"scene": "a sunny park"' in saved


def test_save_focus_metadata_writes_the_actual_candidate(tmp_path):
    out = Image.new("RGBA", (8, 8))
    out.info["focus_candidate"] = {"id": "result", "bbox_norm": [.1, .2, .3, .4]}
    out.info["focus_style"] = "result_showcase"
    out.info["focus_fit"] = "contain"
    server._save_focus_metadata(tmp_path, "focus", out)
    saved = (tmp_path / "dbg_focus.focus.json").read_text(encoding="utf-8")
    assert '"id": "result"' in saved and '"style": "result_showcase"' in saved


def test_save_ai_layers_ignores_non_image_info(tmp_path):
    """.info 里本来就常有杂项（PNG 元数据等）：只认那两个键，且非图值不该炸。

    注：真实产物的 .info 里可能有 dpi/transparency 之类，故这里显式喂杂项。
    """
    out = Image.new("RGBA", (8, 8))
    out.info["dpi"] = (72, 72)
    out.info["transparency"] = 0
    server._save_ai_layers(tmp_path, "hero_fg", out)
    assert list(tmp_path.iterdir()) == []


def test_persist_theme_writes_resolved_theme(tmp_path):
    theme = {"primary_color": "#112233", "vibe_words": ["clean"]}
    server._persist_theme(tmp_path, {"theme": theme})
    assert (tmp_path / "theme.json").read_text(encoding="utf-8").find("#112233") >= 0


def test_persist_quality_reports_writes_all_attempts(tmp_path):
    reports = {"hero_layer": {"selected_attempt": 2, "attempts": [{"score": 76}, {"score": 88}]}}
    server._persist_quality_reports(tmp_path, reports)
    saved = (tmp_path / "quality_reports.json").read_text(encoding="utf-8")
    assert '"selected_attempt": 2' in saved
    assert '"score": 88' in saved


def test_persist_timings_writes_summary_and_slowest_steps(tmp_path):
    timings = [
        {"step_id": "fast", "type": "local", "elapsed_seconds": 0.1, "status": "ok"},
        {"step_id": "slow", "type": "ai", "elapsed_seconds": 2.5, "status": "ok"},
    ]
    server._persist_timings(tmp_path, timings)
    payload = json.loads((tmp_path / "timings.json").read_text(encoding="utf-8"))
    assert payload["step_elapsed_total"] == 2.6
    assert payload["slowest_steps"][0]["step_id"] == "slow"
    assert payload["steps"] == timings
