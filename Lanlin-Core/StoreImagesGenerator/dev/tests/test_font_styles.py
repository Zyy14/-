"""字体描述库 + 解析层 core.fonts 测试（plan 27）。

守护四件事（与 tests/test_sticker_styles.py 同构）：
1. load_font_library：空库 / 临时注入 mock JSON 都能正确解析、绝不抛异常。
2. valid_font_ids：库内 id 列表。
3. font_default：命中库内 default / default 非法回落 None。
4. resolve_font：override 优先、ai_theme 次之、库 default 兜底、非法值忽略、全空 None。
"""

from __future__ import annotations

import json

import core.fonts as fonts


def _inject_library(monkeypatch, tmp_path, data):
    """把字体描述库文件指向临时 JSON 并清掉 lru_cache，返回模块状态。"""
    p = tmp_path / "font_styles.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(fonts, "_FONT_STYLES_PATH", p)
    fonts.load_font_library.cache_clear()
    return fonts


def _inject_missing(monkeypatch, tmp_path):
    """把库文件指向一个不存在的路径并清缓存。"""
    monkeypatch.setattr(fonts, "_FONT_STYLES_PATH", tmp_path / "nope.json")
    fonts.load_font_library.cache_clear()
    return fonts


_MOCK = {
    "default": "Smiley",
    "fonts": [
        {"id": "Smiley", "label_cn": "笑脸圆体", "description": "圆润活泼，适合促销"},
        {"id": "Serious", "label_cn": "严肃宋", "description": "正式克制"},
    ],
}


# ---------------------------------------------------------------- load_font_library

def test_load_library_parses_mock(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    lib = m.load_font_library()
    assert set(lib) == {"Smiley", "Serious"}
    assert lib["Smiley"]["label_cn"] == "笑脸圆体"
    assert lib["Smiley"]["description"] == "圆润活泼，适合促销"


def test_load_library_missing_file_returns_empty(monkeypatch, tmp_path):
    m = _inject_missing(monkeypatch, tmp_path)
    assert m.load_font_library() == {}


def test_load_library_bad_json_returns_empty(monkeypatch, tmp_path):
    p = tmp_path / "font_styles.json"
    p.write_text("{ not valid json", encoding="utf-8")
    monkeypatch.setattr(fonts, "_FONT_STYLES_PATH", p)
    fonts.load_font_library.cache_clear()
    assert fonts.load_font_library() == {}


def test_load_library_empty_fonts_array(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, {"default": "", "fonts": []})
    assert m.load_font_library() == {}


def test_load_library_skips_items_without_id(monkeypatch, tmp_path):
    data = {
        "default": "",
        "fonts": [
            {"label_cn": "无id", "description": "应被跳过"},
            {"id": "Keep", "label_cn": "保留"},
            "not-a-dict",
        ],
    }
    m = _inject_library(monkeypatch, tmp_path, data)
    lib = m.load_font_library()
    assert set(lib) == {"Keep"}
    # 缺 description 时空串兜底
    assert lib["Keep"]["description"] == ""


# ---------------------------------------------------------------- valid_font_ids

def test_valid_font_ids(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    assert set(m.valid_font_ids()) == {"Smiley", "Serious"}


def test_valid_font_ids_empty(monkeypatch, tmp_path):
    m = _inject_missing(monkeypatch, tmp_path)
    assert m.valid_font_ids() == []


# ---------------------------------------------------------------- font_default

def test_font_default_hit(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    assert m.font_default() == "Smiley"


def test_font_default_invalid_falls_to_none(monkeypatch, tmp_path):
    data = {"default": "Ghost", "fonts": [{"id": "Smiley", "label_cn": "笑脸"}]}
    m = _inject_library(monkeypatch, tmp_path, data)
    assert m.font_default() is None


def test_font_default_empty_string_is_none(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, {"default": "", "fonts": []})
    assert m.font_default() is None


# ---------------------------------------------------------------- resolve_font

def test_resolve_override_wins(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    out = m.resolve_font(ai_theme={"font_id": "Serious"}, override="Smiley")
    assert out == "Smiley"


def test_resolve_ai_theme_when_no_override(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    out = m.resolve_font(ai_theme={"font_id": "Serious"})
    assert out == "Serious"


def test_resolve_falls_to_default(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    assert m.resolve_font() == "Smiley"


def test_resolve_invalid_override_ignored(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    # 非法 override 被忽略 → 回落 ai_theme
    out = m.resolve_font(ai_theme={"font_id": "Serious"}, override="Ghost")
    assert out == "Serious"


def test_resolve_invalid_ai_theme_ignored(monkeypatch, tmp_path):
    m = _inject_library(monkeypatch, tmp_path, _MOCK)
    # 非法 ai_theme 值被忽略 → 回落库 default
    out = m.resolve_font(ai_theme={"font_id": "Ghost"})
    assert out == "Smiley"


def test_resolve_all_empty_returns_none(monkeypatch, tmp_path):
    # 空库 + 无 override / ai_theme → None
    m = _inject_missing(monkeypatch, tmp_path)
    assert m.resolve_font() is None


def test_resolve_never_raises(monkeypatch, tmp_path):
    m = _inject_missing(monkeypatch, tmp_path)
    # 各种刁钻入参都不抛
    assert m.resolve_font(ai_theme=None, override=None) is None
    assert m.resolve_font(ai_theme={}, override="") is None
    assert m.resolve_font(ai_theme={"font_id": None}) is None
