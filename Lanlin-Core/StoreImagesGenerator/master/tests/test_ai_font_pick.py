"""derive_profile 的 AI 字体抉择（font_id）派生 + 投影 + 解析单测（不调真 AI）。

覆盖 plan 29 step 4 的验收点：
(a) LLM 返回合法 font_id（在 valid_font_ids 内）→ 写入 profile['font_id']；
(b) 返回库外 id / 缺字段 / 空串 → 不写入 font_id、不抛异常；
(c) profile_to_ai_theme 把 font_id 投影进 ai_theme（缺失则不带该键）；
(d) resolve_font 优先级 override > ai_theme['font_id'] > 库 default（链路验证）。

与 tests/test_profile_sticker_style.py 同构：不调真 AI，193 迁移后改为
monkeypatch product_profile.analyze_with_fallback；用 monkeypatch 把字体描述库
指向临时 JSON 并清 lru_cache，使「库非空」可控（仓库 assets/fonts/ 当前为空，
真实库为 {}）。
"""
from __future__ import annotations

import json

import pytest

import core.fonts as fonts
from core import product_profile
from core.product_profile import derive_profile, profile_to_ai_theme


def _payload(**kw) -> dict:
    base = {
        "positioning": "一款可爱照片贴纸工作室。",
        "key_motifs": [
            {"subject": "a sticker sheet", "label": "贴纸"},
            {"subject": "a decorated photo", "label": "照片"},
        ],
        "in_screen_scene": "A cozy desk with printed photos and washi tape.",
        "corner_motif": "She holds a playful printed sticker toward the left.",
        "mood_tone": "playful cheerful pastel",
        "sticker_style": "glossy_3d",
    }
    base.update(kw)
    return base


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "Felmy", "type": "App", "description": "贴纸工作室 App"}
    base.update(kw)
    return base


_MOCK_FONT_LIB = {
    "default": "Smiley",
    "fonts": [
        {"id": "Smiley", "label_cn": "笑脸圆体", "description": "圆润活泼，适合促销"},
        {"id": "Serious", "label_cn": "严肃宋", "description": "正式克制"},
    ],
}


@pytest.fixture(autouse=True)
def _clear_cache():
    product_profile._PROFILE_CACHE.clear()
    yield
    product_profile._PROFILE_CACHE.clear()


@pytest.fixture
def font_lib(monkeypatch, tmp_path):
    """把字体描述库指向 _MOCK_FONT_LIB 的临时 JSON，清 lru_cache；用完恢复。"""
    p = tmp_path / "font_styles.json"
    p.write_text(json.dumps(_MOCK_FONT_LIB), encoding="utf-8")
    monkeypatch.setattr(fonts, "_FONT_STYLES_PATH", p)
    fonts.load_font_library.cache_clear()
    yield fonts
    fonts.load_font_library.cache_clear()


# ---------- (a) 合法 font_id 写入 profile ----------

def test_legal_font_id_written(font_lib, monkeypatch):
    monkeypatch.setattr(
        product_profile, "analyze_with_fallback",
        lambda *a, **k: _payload(font_id="Serious"),
    )
    prof = derive_profile(_product())
    assert prof is not None
    assert prof["font_id"] == "Serious"


# ---------- (b) 非法 / 缺失 / 空 → 不写入 font_id ----------

def test_illegal_font_id_not_written(font_lib, monkeypatch):
    monkeypatch.setattr(
        product_profile, "analyze_with_fallback",
        lambda *a, **k: _payload(font_id="totally_bogus_font"),
    )
    prof = derive_profile(_product())
    assert prof is not None
    assert "font_id" not in prof


def test_missing_font_id_not_written(font_lib, monkeypatch):
    monkeypatch.setattr(
        product_profile, "analyze_with_fallback",
        lambda *a, **k: _payload(),  # 不含 font_id 键
    )
    prof = derive_profile(_product())
    assert prof is not None
    assert "font_id" not in prof


def test_empty_font_id_not_written(font_lib, monkeypatch):
    monkeypatch.setattr(
        product_profile, "analyze_with_fallback",
        lambda *a, **k: _payload(font_id=""),
    )
    prof = derive_profile(_product())
    assert prof is not None
    assert "font_id" not in prof


def test_empty_font_library_never_writes(monkeypatch, tmp_path):
    """空字体库（仓库现状）：即便 LLM 误返回 font_id，也因不在 valid_font_ids 内被丢弃。"""
    monkeypatch.setattr(fonts, "_FONT_STYLES_PATH", tmp_path / "nope.json")
    fonts.load_font_library.cache_clear()
    monkeypatch.setattr(
        product_profile, "analyze_with_fallback",
        lambda *a, **k: _payload(font_id="Serious"),
    )
    prof = derive_profile(_product())
    assert prof is not None
    assert "font_id" not in prof
    fonts.load_font_library.cache_clear()


# ---------- (c) profile_to_ai_theme 投影 font_id ----------

def test_ai_theme_includes_font_id():
    theme = profile_to_ai_theme({
        "key_motifs": [{"subject": "a ring", "label": "戒指"}],
        "sticker_style": "glossy_3d",
        "font_id": "Serious",
    })
    assert theme is not None
    assert theme["font_id"] == "Serious"


def test_ai_theme_omits_font_id_when_missing():
    theme = profile_to_ai_theme({
        "key_motifs": [{"subject": "a ring", "label": "戒指"}],
        "sticker_style": "glossy_3d",
    })
    assert theme is not None
    assert "font_id" not in theme


def test_ai_theme_none_profile_returns_none():
    assert profile_to_ai_theme(None) is None


# ---------- (d) resolve_font 优先级：override > ai_theme > 库 default ----------

def test_resolve_priority_override_beats_ai_theme(font_lib):
    out = font_lib.resolve_font(ai_theme={"font_id": "Serious"}, override="Smiley")
    assert out == "Smiley"


def test_resolve_ai_theme_beats_default(font_lib):
    # ai_theme 命中 → 用 ai_theme，不回落库 default（default 是 Smiley）。
    out = font_lib.resolve_font(ai_theme={"font_id": "Serious"})
    assert out == "Serious"


def test_resolve_falls_to_default_when_ai_theme_empty(font_lib):
    out = font_lib.resolve_font(ai_theme={}, override=None)
    assert out == "Smiley"


def test_resolve_end_to_end_from_profile(font_lib, monkeypatch):
    """端到端：derive → profile_to_ai_theme → resolve_font 取到 AI 选的字体。"""
    monkeypatch.setattr(
        product_profile, "analyze_with_fallback",
        lambda *a, **k: _payload(font_id="Serious"),
    )
    prof = derive_profile(_product())
    theme = profile_to_ai_theme(prof)
    out = font_lib.resolve_font(ai_theme=theme, override=None)
    assert out == "Serious"
