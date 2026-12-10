"""derive_profile 的贴纸统一风格（sticker_style）派生 + 投影单测（不调真 AI）。

覆盖 plan 17 step 6 的验收点：
(a) LLM 返回合法 sticker_style 原样保留；
(b) 返回库外 id 回落库 default；
(c) 返回缺该字段回落库 default；
(d) profile_to_ai_theme 输出含 sticker_style 键，且取 profile 值 / 缺失回落 default。
"""
from __future__ import annotations

import json

import pytest

from core import product_profile
from core.product_profile import derive_profile, profile_to_ai_theme
from core.sticker_gen import style_default, valid_style_ids


# ---------- stub client（仿 test_product_profile.py） ----------

class _StubResp:
    def __init__(self, text: str):
        self.text = text


class _StubModels:
    def __init__(self, payload: dict):
        self._payload = payload

    def generate_content(self, **kw):
        return _StubResp(json.dumps(self._payload))


class _StubClient:
    def __init__(self, payload: dict):
        self.models = _StubModels(payload)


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
    }
    base.update(kw)
    return base


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "Felmy", "type": "App", "description": "贴纸工作室 App"}
    base.update(kw)
    return base


@pytest.fixture(autouse=True)
def _clear_cache():
    product_profile._PROFILE_CACHE.clear()
    yield
    product_profile._PROFILE_CACHE.clear()


# ---------- (a) 合法 sticker_style 原样保留 ----------

def test_legal_sticker_style_kept():
    legal = next(s for s in valid_style_ids() if s != style_default())
    client = _StubClient(_payload(sticker_style=legal))
    prof = derive_profile(_product(), client)
    assert prof is not None
    assert prof["sticker_style"] == legal


# ---------- (b) 库外 id 回落 default ----------

def test_illegal_sticker_style_falls_to_default():
    client = _StubClient(_payload(sticker_style="totally_bogus_style"))
    prof = derive_profile(_product(), client)
    assert prof is not None
    assert prof["sticker_style"] == style_default()


# ---------- (c) 缺字段回落 default ----------

def test_missing_sticker_style_falls_to_default():
    client = _StubClient(_payload())  # 不含 sticker_style 键
    prof = derive_profile(_product(), client)
    assert prof is not None
    assert prof["sticker_style"] == style_default()


# ---------- (d) profile_to_ai_theme 含 sticker_style ----------

def test_ai_theme_includes_sticker_style():
    legal = next(s for s in valid_style_ids() if s != style_default())
    theme = profile_to_ai_theme({"key_motifs": [{"subject": "a ring", "label": "戒指"}],
                                 "sticker_style": legal})
    assert theme is not None
    assert theme["sticker_style"] == legal


def test_ai_theme_sticker_style_falls_to_default_when_missing():
    theme = profile_to_ai_theme({"key_motifs": [{"subject": "a ring", "label": "戒指"}]})
    assert theme is not None
    assert theme["sticker_style"] == style_default()


def test_ai_theme_none_profile_returns_none():
    assert profile_to_ai_theme(None) is None
