"""贴纸风格库 / prompt 拼装单测（纯单测，不调任何 API）。

覆盖 plan 16 的验收点：
(a) load_style_library() 含 2 个 id 且有 default；
(b) valid_style_ids() 与库文件一致；
(c) resolve_sticker_style 优先级 override>ai_theme>default 且非法 id 全回落 default；
(d) build_sticker_prompt(subj, style_id) 对每种风格都把片段填入、subject 出现、
    绿底抠图段保留，且非 glossy_3d 的风格结果里不含 "3D-rendered" 字样。
"""
from __future__ import annotations

import json
from pathlib import Path

from core.sticker_gen import (
    build_sticker_prompt,
    load_style_library,
    resolve_sticker_style,
    style_default,
    valid_style_ids,
)

_STYLES_PATH = Path(__file__).resolve().parents[1] / "core" / "sticker_styles.json"

_EXPECTED_IDS = {
    "glossy_3d",
    "sticker_outline",
}


# ---- (a) 风格库加载 ----

def test_load_style_library_has_seven_ids():
    lib = load_style_library()
    assert set(lib.keys()) == _EXPECTED_IDS
    assert len(lib) == 2


def test_load_style_library_entries_well_formed():
    lib = load_style_library()
    for sid, entry in lib.items():
        assert entry.get("label_cn"), f"{sid} 缺 label_cn"
        assert entry.get("prompt_fragment"), f"{sid} 缺 prompt_fragment"


def test_style_default_is_glossy_3d():
    assert style_default() == "glossy_3d"
    assert style_default() in load_style_library()


# ---- (b) valid_style_ids 与库文件一致 ----

def test_valid_style_ids_matches_file():
    raw = json.loads(_STYLES_PATH.read_text(encoding="utf-8"))
    file_ids = {s["id"] for s in raw["styles"]}
    assert set(valid_style_ids()) == file_ids
    assert file_ids == _EXPECTED_IDS


def test_file_default_matches_style_default():
    raw = json.loads(_STYLES_PATH.read_text(encoding="utf-8"))
    assert raw["default"] == style_default()


# ---- (c) resolve_sticker_style 优先级与回落 ----

def test_resolve_priority_override_wins():
    assert (
        resolve_sticker_style(
            ai_theme={"sticker_style": "glossy_3d"}, override="sticker_outline"
        )
        == "sticker_outline"
    )


def test_resolve_falls_to_ai_theme_when_no_override():
    assert (
        resolve_sticker_style(ai_theme={"sticker_style": "sticker_outline"})
        == "sticker_outline"
    )


def test_resolve_falls_to_default_when_nothing():
    assert resolve_sticker_style() == style_default()


def test_resolve_illegal_override_falls_to_default():
    assert resolve_sticker_style(override="bogus") == style_default()


def test_resolve_illegal_ai_theme_falls_to_default():
    assert (
        resolve_sticker_style(ai_theme={"sticker_style": "nope"}) == style_default()
    )


def test_resolve_illegal_override_then_valid_ai_theme():
    # override 非法 → 不采用 override；ai_theme 合法 → 用 ai_theme。
    assert (
        resolve_sticker_style(
            ai_theme={"sticker_style": "sticker_outline"}, override="bogus"
        )
        == "sticker_outline"
    )


# ---- (d) build_sticker_prompt 填片段 / 留主体 / 留抠图段 ----

def test_build_prompt_each_style_injects_fragment():
    lib = load_style_library()
    for sid, entry in lib.items():
        prompt = build_sticker_prompt("a lizard", sid)
        assert entry["prompt_fragment"] in prompt, f"{sid} 片段未填入"
        assert "lizard" in prompt
        # 绿底 chroma-key 抠图段保留。
        assert "CHROMA-KEY GREEN" in prompt
        assert "razor-sharp edges" in prompt


def test_build_prompt_non_glossy_has_no_3d_rendered():
    for sid in valid_style_ids():
        if sid == "glossy_3d":
            continue
        prompt = build_sticker_prompt("a lizard", sid)
        assert "3D-rendered" not in prompt, f"{sid} 不应含 3D-rendered"


def test_build_prompt_glossy_has_3d_rendered():
    prompt = build_sticker_prompt("a lizard", "glossy_3d")
    assert "3D-rendered" in prompt


def test_build_prompt_illegal_style_falls_to_default():
    # 非法 style_id 应回落 default（glossy_3d），片段被填入。
    prompt = build_sticker_prompt("a lizard", "bogus")
    glossy_frag = load_style_library()["glossy_3d"]["prompt_fragment"]
    assert glossy_frag in prompt


def test_build_prompt_no_style_id_uses_default():
    prompt = build_sticker_prompt("a lizard")
    glossy_frag = load_style_library()["glossy_3d"]["prompt_fragment"]
    assert glossy_frag in prompt


def test_build_prompt_subject_preset_id_expands():
    # 预设 type id（star）应展开成 subjects 字典里的描述。
    prompt = build_sticker_prompt("star", "sticker_outline")
    assert "sparkle star" in prompt
