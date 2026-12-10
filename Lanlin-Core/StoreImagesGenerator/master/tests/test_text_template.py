"""外置 JSON 文字模板加载器测试（plan 11）。

守护四件事：
1. 合法模板正确反序列化为 TextStyle（含 PillStyle 嵌套、元组字段、effects 列表）。
2. 坏 effect（非 dict / 缺 type / 未知 type）被跳过，模板其余部分照常加载，不崩。
3. 坏模板（非法 JSON / 缺 id / 顶层非对象）被整体跳过，不崩、不污染其余模板。
4. effects 里的颜色语义值在加载期原样保留，渲染期由 Palette 正确解析。
"""

from __future__ import annotations

import json

from core.text_style import PillStyle, TextStyle
from core.text_template import (
    _clean_effects,
    deserialize_style,
    load_templates,
    _load_one,
)


# ---------- 合法模板反序列化 ----------

def test_deserialize_minimal():
    # 只写偏离默认的字段，其余由 TextStyle 默认兜底。
    style = deserialize_style({"id": "x", "label": "X", "main_size_frac": 0.2}, "x")
    assert isinstance(style, TextStyle)
    assert style.main_size_frac == 0.2
    # 未写的字段保持默认。
    assert style.sub_size_frac == TextStyle().sub_size_frac
    assert style.effects == ()


def test_deserialize_nested_pill():
    style = deserialize_style(
        {"id": "x", "pill": {"enabled": False, "fill_rgba": [255, 255, 255, 235]}},
        "x",
    )
    assert isinstance(style.pill, PillStyle)
    assert style.pill.enabled is False
    # JSON 数组转成元组。
    assert style.pill.fill_rgba == (255, 255, 255, 235)
    assert isinstance(style.pill.fill_rgba, tuple)


def test_deserialize_main_pill_with_gradient():
    style = deserialize_style(
        {
            "id": "x",
            "main_pill": {
                "fill_gradient": [[150, 102, 240], [92, 50, 178]],
                "bevel_highlight_rgba": [230, 214, 255, 220],
            },
        },
        "x",
    )
    assert isinstance(style.main_pill, PillStyle)
    # 嵌套数组递归转元组。
    assert style.main_pill.fill_gradient == ((150, 102, 240), (92, 50, 178))
    assert style.main_pill.bevel_highlight_rgba == (230, 214, 255, 220)


def test_deserialize_tuple_fields():
    style = deserialize_style(
        {
            "id": "x",
            "font_candidates": ["/a.ttf", "/b.ttf"],
            "main_fill_gradient": [[255, 255, 255], [255, 78, 168]],
            "main_glow_rgba": [255, 78, 168, 200],
            "shadow_offsets": [[-1, -1], [1, 1]],
        },
        "x",
    )
    assert style.font_candidates == ("/a.ttf", "/b.ttf")
    assert style.main_fill_gradient == ((255, 255, 255), (255, 78, 168))
    assert style.main_glow_rgba == (255, 78, 168, 200)
    assert style.shadow_offsets == ((-1, -1), (1, 1))


def test_deserialize_unknown_top_field_skipped():
    # 未知顶层字段跳过，已知字段照常生效，不抛异常。
    style = deserialize_style(
        {"id": "x", "main_size_frac": 0.13, "totally_unknown": 42}, "x"
    )
    assert style.main_size_frac == 0.13
    assert not hasattr(style, "totally_unknown")


def test_deserialize_id_label_not_passed_to_style():
    # id / label 是注册表元信息，不应作为 TextStyle 字段。
    style = deserialize_style({"id": "x", "label": "中文名"}, "x")
    assert isinstance(style, TextStyle)


# ---------- effects 校验 ----------

def test_clean_effects_keeps_valid():
    raw = [
        {"type": "fill", "kind": "gradient", "colors": [[255, 255, 255], "accent"]},
        {"type": "stroke", "width_frac": 0.03, "color": [255, 255, 255, 255]},
    ]
    cleaned = _clean_effects(raw, "x")
    assert len(cleaned) == 2
    assert cleaned[0]["type"] == "fill"
    # 颜色语义值原样保留（不在加载期解析）。
    assert cleaned[0]["colors"] == [[255, 255, 255], "accent"]
    assert cleaned[1]["type"] == "stroke"


def test_clean_effects_drops_non_dict():
    cleaned = _clean_effects([{"type": "fill"}, "not_a_dict", 42], "x")
    assert len(cleaned) == 1
    assert cleaned[0]["type"] == "fill"


def test_clean_effects_drops_missing_type():
    cleaned = _clean_effects([{"kind": "solid"}, {"type": ""}, {"type": "glow"}], "x")
    assert len(cleaned) == 1
    assert cleaned[0]["type"] == "glow"


def test_clean_effects_drops_unknown_type():
    cleaned = _clean_effects(
        [{"type": "fill"}, {"type": "no_such_effect"}, {"type": "decor"}], "x"
    )
    types = [e["type"] for e in cleaned]
    assert types == ["fill", "decor"]


def test_clean_effects_non_list_returns_empty():
    assert _clean_effects({"type": "fill"}, "x") == ()
    assert _clean_effects("nope", "x") == ()


def test_deserialize_with_bad_effect_does_not_crash():
    # 模板含坏 effect：坏的丢掉，好的与其余字段照常加载。
    style = deserialize_style(
        {
            "id": "x",
            "main_size_frac": 0.13,
            "effects": [
                {"type": "fill", "kind": "solid"},
                {"type": "WAT"},
                "garbage",
            ],
        },
        "x",
    )
    assert style.main_size_frac == 0.13
    assert len(style.effects) == 1
    assert style.effects[0]["type"] == "fill"


# ---------- 坏模板整体跳过 ----------

def test_load_one_bad_json_returns_none(tmp_path):
    p = tmp_path / "bad.json"
    p.write_text("{ not valid json", encoding="utf-8")
    assert _load_one(p) is None


def test_load_one_missing_id_returns_none(tmp_path):
    p = tmp_path / "noid.json"
    p.write_text(json.dumps({"label": "无 id", "main_size_frac": 0.2}), encoding="utf-8")
    assert _load_one(p) is None


def test_load_one_top_not_object_returns_none(tmp_path):
    p = tmp_path / "arr.json"
    p.write_text(json.dumps([1, 2, 3]), encoding="utf-8")
    assert _load_one(p) is None


def test_load_one_valid(tmp_path):
    p = tmp_path / "ok.json"
    p.write_text(
        json.dumps({"id": "mine", "label": "我的", "main_size_frac": 0.13}),
        encoding="utf-8",
    )
    loaded = _load_one(p)
    assert loaded is not None
    tid, label, style = loaded
    assert tid == "mine"
    assert label == "我的"
    assert style.main_size_frac == 0.13


def test_load_one_label_falls_back_to_id(tmp_path):
    p = tmp_path / "nolabel.json"
    p.write_text(json.dumps({"id": "abc"}), encoding="utf-8")
    tid, label, _ = _load_one(p)
    assert tid == "abc"
    assert label == "abc"  # 缺 label 回落 id


# ---------- 真实模板目录加载 ----------

def test_load_templates_real_dir_has_known_presets():
    # 仓库内 templates/text_styles/*.json 应能加载出已迁移的预设。
    # 注：neon_pill / plain_white / gradient_pill 等已在各自模板中 enabled=false 停用，
    # 不再进注册表；这里只断言当前仍启用的预设。
    templates = load_templates()
    assert {"big_first", "soft_glow", "dark_sub", "italic_neon",
            "block_caps"} <= set(templates.keys())
    # 每项是 (label, TextStyle)，且 JSON 字段被正确反序列化进 TextStyle。
    label, style = templates["big_first"]
    assert isinstance(label, str) and isinstance(style, TextStyle)
    assert style.main_size_frac == 0.16  # 03-big_first.json 的显著字段


# ---------- 颜色语义值渲染期解析 ----------

def test_effect_color_semantic_resolved_at_render_time():
    # 加载期颜色保持语义值；交给 Palette 在渲染期解析为 RGB。
    from core.text_effects import Palette

    cleaned = _clean_effects(
        [{"type": "fill", "kind": "solid", "color": "accent"},
         {"type": "stroke", "color": "readable_on_white"}],
        "x",
    )
    assert cleaned[0]["color"] == "accent"  # 加载期未解析
    assert cleaned[1]["color"] == "readable_on_white"

    pal = Palette(accent_rgb=(255, 238, 88))
    # 渲染期解析。
    assert pal.resolve(cleaned[0]["color"]) == (255, 238, 88)
    # readable_on_white 把亮黄压暗（亮度下降）。
    out = pal.resolve(cleaned[1]["color"])
    assert out != (255, 238, 88)
    assert sum(out) < 255 + 238 + 88


def test_effect_literal_rgb_resolved():
    from core.text_effects import Palette

    pal = Palette(accent_rgb=(10, 20, 30))
    cleaned = _clean_effects([{"type": "fill", "color": [200, 100, 50]}], "x")
    # 字面 RGB（JSON 数组）渲染期解析为前三分量元组。
    assert pal.resolve(cleaned[0]["color"]) == (200, 100, 50)
