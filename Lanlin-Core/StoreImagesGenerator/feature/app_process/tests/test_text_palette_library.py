"""core/text_palette_library.py 的纯函数单测（无网络、无外部依赖）。"""

from __future__ import annotations

import dataclasses
import json

import pytest

from core import text_palette_library as lib
from core.text_palette import TextPalette
from core.text_style import TextStyle


@pytest.fixture(autouse=True)
def _clear_cache():
    """每个用例前后清 lru_cache，避免 monkeypatch 路径互相污染。"""
    lib.load_palette_library.cache_clear()
    yield
    lib.load_palette_library.cache_clear()


# ---- [1] 库加载 + index→TextPalette 映射（含 shadow）--------------------------

def test_load_real_library_has_palettes():
    palettes, di = lib.load_palette_library()
    assert len(palettes) >= 9
    assert 0 <= di < len(palettes)
    # 每套都是合法 TextPalette。overrides 里除 banner_fill_rgba（effects 专用、无
    # TextStyle 对应字段，builtin 注入时被 valid_names 过滤网丢弃）外，其余键都是
    # TextStyle 合法字段。
    valid = {f.name for f in dataclasses.fields(TextStyle)}
    effects_only = {"banner_fill_rgba"}
    for p in palettes:
        assert isinstance(p, TextPalette)
        ov = p.to_style_overrides()
        assert set(ov) - effects_only <= valid
        # shadow 已接通：库里每套都显式给了投影色。
        assert "shadow_rgb" in ov
        # 横幅底色已派生：库里每套都带 palette.banner_fill 可用的 RGBA。
        assert "banner_fill_rgba" in ov
        assert len(ov["banner_fill_rgba"]) == 4
        # replace 能直接吃（剔除 effects 专用键后）。
        dataclasses.replace(
            TextStyle(), **{k: v for k, v in ov.items() if k in valid}
        )


def test_get_palette_maps_index():
    p0 = lib.get_palette(0)
    assert isinstance(p0.main_fill, tuple) and len(p0.main_fill) == 2
    assert isinstance(p0.shadow_rgb, tuple) and len(p0.shadow_rgb) == 3


def test_get_palette_out_of_range_wraps():
    n = lib.palette_count()
    assert lib.get_palette(n) == lib.get_palette(0)
    assert lib.get_palette(n * 3 + 1) == lib.get_palette(1)
    # 负数 / 非法也不抛。
    assert lib.get_palette(-1) is not None
    assert lib.get_palette("bad") is not None  # type: ignore[arg-type]


def test_palette_from_entry_solid_fill():
    entry = {
        "id": "x", "label": "y",
        "main": {"fill": [[10, 20, 30]], "stroke": [0, 0, 0, 255], "shadow": [9, 9, 9]},
        "sub": {"fill": [5, 5, 5], "stroke": None},
    }
    p = lib._palette_from_entry(entry)
    assert p is not None
    # 单色填充上下同值。
    assert p.main_fill == ((10, 20, 30), (10, 20, 30))
    assert p.sub_stroke_rgba is None
    assert not hasattr(p, "sub_stroke_frac")
    assert p.shadow_rgb == (9, 9, 9)
    # 未写 main.banner → 从本套派生横幅底色（RGBA，vs 白字可读）。
    assert p.banner_fill_rgba is not None and len(p.banner_fill_rgba) == 4


def test_palette_from_entry_explicit_banner_overrides_derived():
    # main.banner 显式给（RGB）→ 补 alpha=255，优先于派生。
    entry = {
        "id": "x", "label": "y",
        "main": {"fill": [[10, 20, 30]], "stroke": [0, 0, 0, 255],
                 "shadow": [9, 9, 9], "banner": [12, 34, 56]},
        "sub": {"fill": [5, 5, 5]},
    }
    p = lib._palette_from_entry(entry)
    assert p is not None
    assert p.banner_fill_rgba == (12, 34, 56, 255)
    # RGBA 显式给则原样保留 alpha。
    entry["main"]["banner"] = [12, 34, 56, 200]
    p2 = lib._palette_from_entry(entry)
    assert p2.banner_fill_rgba == (12, 34, 56, 200)


def test_palette_from_entry_illegal_returns_none():
    assert lib._palette_from_entry({"main": {}}) is None
    assert lib._palette_from_entry({"main": {"fill": []}}) is None
    assert lib._palette_from_entry({"main": {"fill": [["a", "b", "c"]]}}) is None


# ---- [2] JSON 缺失 / 损坏 / 空 → 回落内置默认 --------------------------------

def test_missing_file_falls_back(monkeypatch, tmp_path):
    monkeypatch.setattr(lib, "_PALETTES_PATH", tmp_path / "nope.json")
    lib.load_palette_library.cache_clear()
    palettes, di = lib.load_palette_library()
    assert palettes == (lib._FALLBACK_PALETTE,)
    assert di == 0
    # 回落态下 get_palette 仍可用、越界回绕。
    assert lib.get_palette(5) == lib._FALLBACK_PALETTE


def test_broken_json_falls_back(monkeypatch, tmp_path):
    bad = tmp_path / "bad.json"
    bad.write_text("{ not json", encoding="utf-8")
    monkeypatch.setattr(lib, "_PALETTES_PATH", bad)
    lib.load_palette_library.cache_clear()
    palettes, di = lib.load_palette_library()
    assert palettes == (lib._FALLBACK_PALETTE,)


def test_empty_palettes_falls_back(monkeypatch, tmp_path):
    empty = tmp_path / "empty.json"
    empty.write_text(json.dumps({"default": 0, "palettes": []}), encoding="utf-8")
    monkeypatch.setattr(lib, "_PALETTES_PATH", empty)
    lib.load_palette_library.cache_clear()
    palettes, _ = lib.load_palette_library()
    assert palettes == (lib._FALLBACK_PALETTE,)


def test_all_entries_illegal_falls_back(monkeypatch, tmp_path):
    f = tmp_path / "j.json"
    f.write_text(json.dumps({"palettes": [{"main": {}}, "not a dict"]}), encoding="utf-8")
    monkeypatch.setattr(lib, "_PALETTES_PATH", f)
    lib.load_palette_library.cache_clear()
    palettes, _ = lib.load_palette_library()
    assert palettes == (lib._FALLBACK_PALETTE,)


def test_default_index_clamped(monkeypatch, tmp_path):
    f = tmp_path / "j.json"
    f.write_text(json.dumps({
        "default": 99,
        "palettes": [
            {"main": {"fill": [[1, 1, 1]], "shadow": [2, 2, 2]}, "sub": {"fill": [3, 3, 3]}},
            {"main": {"fill": [[4, 4, 4]], "shadow": [5, 5, 5]}, "sub": {"fill": [6, 6, 6]}},
        ],
    }), encoding="utf-8")
    monkeypatch.setattr(lib, "_PALETTES_PATH", f)
    lib.load_palette_library.cache_clear()
    _, di = lib.load_palette_library()
    assert di == 99 % 2
