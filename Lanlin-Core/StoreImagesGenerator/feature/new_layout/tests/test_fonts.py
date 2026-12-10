"""字体注册表 core.fonts 测试。

守护三件事：
1. 注册表扫描：assets/fonts/ 下字体被收录为 font_id → 绝对路径（用临时目录隔离）。
2. 降级链：font_id 命中 / 缺失逐级回退，且绝不抛异常。
3. list_fonts 结构：[{id, label}, ...]。
"""

from __future__ import annotations

import importlib
import json

import core.fonts as fonts


def _reload_with_dir(monkeypatch, tmp_dir):
    """把模块的字体目录指向 tmp_dir 并重扫注册表，返回新鲜模块状态。"""
    monkeypatch.setattr(fonts, "_FONTS_DIR", tmp_dir)
    monkeypatch.setattr(fonts, "_REGISTRY", fonts._scan_registry())
    return fonts


def _make_font_file(d, name):
    p = d / name
    p.write_bytes(b"\x00\x01\x00\x00fake-font")  # 内容无所谓，只看扩展名收录
    return p


# ---------------------------------------------------------------- 注册表扫描

def test_scan_collects_ttf_otf_ttc(monkeypatch, tmp_path):
    _make_font_file(tmp_path, "Smiley.ttf")
    _make_font_file(tmp_path, "Serious.otf")
    _make_font_file(tmp_path, "Combo.ttc")
    _make_font_file(tmp_path, "notes.txt")  # 非字体后缀应被忽略
    m = _reload_with_dir(monkeypatch, tmp_path)

    reg = m._scan_registry()
    assert set(reg) == {"Smiley", "Serious", "Combo"}
    assert reg["Smiley"].endswith("Smiley.ttf")
    # 绝对路径
    assert reg["Smiley"] == str((tmp_path / "Smiley.ttf").resolve())


def test_scan_suffix_case_insensitive(monkeypatch, tmp_path):
    _make_font_file(tmp_path, "Upper.TTF")
    m = _reload_with_dir(monkeypatch, tmp_path)
    assert "Upper" in m._scan_registry()


def test_scan_missing_dir_returns_empty(monkeypatch, tmp_path):
    missing = tmp_path / "nope"
    m = _reload_with_dir(monkeypatch, missing)
    assert m._scan_registry() == {}


# ---------------------------------------------------------------- 降级链

def test_font_id_hit_goes_first(monkeypatch, tmp_path):
    p = _make_font_file(tmp_path, "Smiley.ttf")
    m = _reload_with_dir(monkeypatch, tmp_path)

    out = m.get_font_candidates("Smiley", ("/some/fallback.ttf",))
    assert out[0] == str(p.resolve())
    assert "/some/fallback.ttf" in out
    # 系统兜底也在链尾
    assert any("Arial Rounded" in c for c in out)


def test_font_id_miss_falls_back_no_raise(monkeypatch, tmp_path):
    m = _reload_with_dir(monkeypatch, tmp_path)  # 空注册表
    out = m.get_font_candidates("DoesNotExist", ("/some/fallback.ttf",))
    # 不抛异常；缺失的 font_id 不出现，fallback + 系统兜底仍在
    assert "/some/fallback.ttf" == out[0]
    assert any("Arial Rounded" in c for c in out)


def test_none_font_id_equiv_fallback(monkeypatch, tmp_path):
    m = _reload_with_dir(monkeypatch, tmp_path)
    # fallback 直接取系统兜底链本身：font_id=None 时二者叠加去重后应与之完全一致，
    # 与兜底链具体有几项、覆盖哪些平台无关。
    fallback = m._SYSTEM_FALLBACK
    out = m.get_font_candidates(None, fallback)
    assert out == fallback


def test_no_fallback_no_font_id_still_returns_system(monkeypatch, tmp_path):
    m = _reload_with_dir(monkeypatch, tmp_path)
    out = m.get_font_candidates(None, None)
    assert out == m._SYSTEM_FALLBACK


def test_dedup_preserves_order(monkeypatch, tmp_path):
    m = _reload_with_dir(monkeypatch, tmp_path)
    dup = ("/a.ttf", "/a.ttf", "/b.ttf")
    out = m.get_font_candidates(None, dup)
    # 重复路径只保留一次，且保序
    assert out[:2] == ("/a.ttf", "/b.ttf")
    assert out.count("/a.ttf") == 1


# ---------------------------------------------------------------- list_fonts

def _inject_library(monkeypatch, tmp_path, data):
    """把字体描述库文件指向临时 JSON 并清掉 lru_cache（与 test_font_styles 同款）。"""
    p = tmp_path / "font_styles.json"
    p.write_text(json.dumps(data), encoding="utf-8")
    monkeypatch.setattr(fonts, "_FONT_STYLES_PATH", p)
    fonts.load_font_library.cache_clear()
    return fonts


def test_list_fonts_structure(monkeypatch, tmp_path):
    # 数据源是 font_styles.json 登记，label 取 label_cn，顺序按登记顺序
    data = {
        "default": "",
        "fonts": [
            {"id": "Beta", "label_cn": "贝塔体"},
            {"id": "Alpha", "label_cn": "阿尔法体"},
            {"id": "NoLabel"},  # 缺 label_cn → 回落 id
        ],
    }
    m = _inject_library(monkeypatch, tmp_path, data)

    items = m.list_fonts()
    assert items == [
        {"id": "Beta", "label": "贝塔体"},
        {"id": "Alpha", "label": "阿尔法体"},
        {"id": "NoLabel", "label": "NoLabel"},
    ]


def test_list_fonts_empty(monkeypatch, tmp_path):
    # 库缺失 → 空列表，下拉只剩「随机 / AI」两项
    monkeypatch.setattr(fonts, "_FONT_STYLES_PATH", tmp_path / "nope.json")
    fonts.load_font_library.cache_clear()
    assert fonts.list_fonts() == []


# ---------------------------------------------------------------- 模块可重载导入

def test_module_importable():
    importlib.reload(fonts)
    assert callable(fonts.get_font_candidates)
    assert callable(fonts.list_fonts)
