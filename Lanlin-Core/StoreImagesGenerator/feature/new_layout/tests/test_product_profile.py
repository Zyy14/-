"""产品画像派生 + 模特链路场景优先级单测。

不调真 AI：用 stub client / monkeypatch 验证 schema、缓存、失败回落，以及
_resolve_theme_desc 的新优先级（theme 覆盖 > profile.corner_motif > 关键词链），
还有两个模特场景字段（in_screen_scene / corner_motif）的派生与旧 lifestyle_scene
回落兼容、key_motifs 数量放开。
"""
from __future__ import annotations

import json

import pytest

from core import product_profile
from core.product_profile import (
    derive_profile,
    profile_to_ai_theme,
    corner_motif_of,
    in_screen_scene_of,
    _normalize_motifs,
    _resolve_description,
)


# ---------- stub client ----------

class _StubResp:
    def __init__(self, text: str):
        self.text = text


class _StubModels:
    def __init__(self, payload: dict, fail: bool = False):
        self._payload = payload
        self._fail = fail
        self.calls = 0

    def generate_content(self, **kw):
        self.calls += 1
        if self._fail:
            raise RuntimeError("backend down")
        return _StubResp(json.dumps(self._payload))


class _StubClient:
    def __init__(self, payload: dict, fail: bool = False):
        self.models = _StubModels(payload, fail=fail)


_PAYLOAD = {
    "positioning": "一款可爱照片贴纸工作室，给照片爱好者装饰相册。",
    "key_motifs": [
        {"subject": "a glossy sticker sheet", "label": "贴纸"},
        {"subject": "a cute decorated photo", "label": "照片"},
    ],
    "in_screen_scene": "A cozy desk with printed photos, washi tape and sticker sheets, candid on-location feel.",
    "corner_motif": "She holds a playful printed sticker toward the left.",
    "mood_tone": "playful cheerful pastel",
}


@pytest.fixture(autouse=True)
def _clear_cache():
    product_profile._PROFILE_CACHE.clear()
    yield
    product_profile._PROFILE_CACHE.clear()


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "Felmy", "type": "App", "description": "贴纸工作室 App"}
    base.update(kw)
    return base


# ---------- derive_profile ----------

def test_derive_profile_returns_structured_schema():
    client = _StubClient(_PAYLOAD)
    prof = derive_profile(_product(), client)
    assert prof is not None
    assert prof["positioning"].startswith("一款")
    assert prof["in_screen_scene"].startswith("A cozy desk")
    assert prof["corner_motif"].endswith("toward the left.")
    assert prof["mood_tone"] == "playful cheerful pastel"
    assert [m["label"] for m in prof["key_motifs"]] == ["贴纸", "照片"]


def test_derive_profile_in_screen_falls_back_to_legacy_lifestyle_scene():
    # 旧 LLM 只回 lifestyle_scene（无两个新字段）→ 两个新字段都回落到它。
    payload = {
        "positioning": "x", "mood_tone": "y",
        "key_motifs": [{"subject": "a star", "label": "星"}],
        "lifestyle_scene": "LEGACY scene fragment toward the left",
    }
    client = _StubClient(payload)
    prof = derive_profile(_product(description="旧schema"), client)
    assert prof["in_screen_scene"] == "LEGACY scene fragment toward the left"
    assert prof["corner_motif"] == "LEGACY scene fragment toward the left"


def test_derive_profile_allows_more_than_two_motifs():
    payload = dict(_PAYLOAD, key_motifs=[
        {"subject": f"a glossy thing {i}", "label": f"物{i}"} for i in range(5)
    ])
    client = _StubClient(payload)
    prof = derive_profile(_product(description="多主体"), client)
    assert len(prof["key_motifs"]) == 5


def test_derive_profile_caches_by_description():
    client = _StubClient(_PAYLOAD)
    derive_profile(_product(description="同一段描述"), client)
    derive_profile(_product(description="同一段描述", name="改了名字"), client)
    # 描述未变 → 仅一次 LLM 调用（name 不进缓存键）。
    assert client.models.calls == 1


def test_derive_profile_recomputes_when_description_changes():
    client = _StubClient(_PAYLOAD)
    derive_profile(_product(description="描述A"), client)
    derive_profile(_product(description="描述B"), client)
    assert client.models.calls == 2


def test_derive_profile_failure_returns_none():
    client = _StubClient(_PAYLOAD, fail=True)
    assert derive_profile(_product(), client) is None


def test_derive_profile_normalizes_empty_motifs_to_fallback():
    payload = dict(_PAYLOAD, key_motifs=[])
    client = _StubClient(payload)
    prof = derive_profile(_product(), client)
    assert prof["key_motifs"] == [product_profile._FALLBACK_MOTIF]


# ---------- _resolve_description（软迁移优先级） ----------

def test_resolve_description_prefers_description():
    assert _resolve_description({"description": "新", "theme": "旧", "intro": "更旧"}) == "新"


def test_resolve_description_falls_back_to_theme_then_intro():
    # 旧项目把整段 App 描述塞 theme → 软迁移当 description 读。
    assert _resolve_description({"theme": "旧描述", "intro": "更旧"}) == "旧描述"
    assert _resolve_description({"intro": "仅 intro"}) == "仅 intro"


def test_resolve_description_empty_when_only_name():
    # 名字不算描述：只剩名字 → 空串（拒绝仅凭名字派生）。
    assert _resolve_description({"name": "MyApp--变体", "id": "x"}) == ""


def test_derive_profile_returns_none_when_description_empty():
    # 描述为空 → 不调 LLM，直接 None。
    client = _StubClient(_PAYLOAD)
    assert derive_profile({"name": "Felmy", "id": "x", "type": "App"}, client) is None
    assert client.models.calls == 0


# ---------- profile_to_ai_theme（贴纸链路投影） ----------

def test_profile_to_ai_theme_maps_motifs_to_stickers():
    ai = profile_to_ai_theme(_PAYLOAD)
    assert ai["theme_stickers"] == _PAYLOAD["key_motifs"]
    # 背景三段保留空键（已解耦，不再被消费）。
    assert ai["theme_palette"] == ""


def test_profile_to_ai_theme_none_passthrough():
    assert profile_to_ai_theme(None) is None


def test_profile_to_ai_theme_transmits_mood_tone():
    # mood_tone 作为产品级配色方向锚透传进 ai_theme（plan 56）。
    ai = profile_to_ai_theme(_PAYLOAD)
    assert "mood_tone" in ai
    assert ai["mood_tone"] == _PAYLOAD["mood_tone"]


def test_profile_to_ai_theme_mood_tone_empty_when_missing():
    # 缺省 mood_tone 时回落空串（与 font_id「有才带、空则空串」同风格）。
    prof = dict(_PAYLOAD)
    prof.pop("mood_tone", None)
    ai = profile_to_ai_theme(prof)
    assert ai["mood_tone"] == ""


# ---------- _normalize_motifs（与历史 theme_stickers 行为一致） ----------

def test_normalize_motifs_dedupes_and_caps():
    raw = [
        {"subject": "a star", "label": "星"},
        {"subject": "A STAR", "label": "重复"},  # 按 subject 去重（大小写无关）
        {"subject": "a heart", "label": "心"},
    ]
    out = _normalize_motifs(raw)
    assert len(out) == 2
    assert out[0]["label"] == "星"


def test_normalize_motifs_accepts_legacy_string_array():
    out = _normalize_motifs(["star", "heart"])
    assert {m["subject"] for m in out} == {"star", "heart"}


# ---------- 新 schema：两场景字段 + motifs 数量放开 ----------

def test_derive_profile_returns_two_scene_fields():
    # 新 schema：派生结果含 in_screen_scene 与 corner_motif 两个非空字段。
    client = _StubClient(_PAYLOAD)
    prof = derive_profile(_product(), client)
    assert prof["in_screen_scene"]
    assert prof["corner_motif"]
    assert prof["in_screen_scene"] != prof["corner_motif"]


def test_normalize_motifs_caps_at_max():
    raw = [{"subject": f"a glossy thing {i}", "label": str(i)} for i in range(10)]
    out = _normalize_motifs(raw)
    assert len(out) == product_profile._MAX_MOTIFS


def test_scene_accessors_fall_back_to_legacy():
    legacy = {"lifestyle_scene": "OLD_SCENE"}
    assert corner_motif_of(legacy) == "OLD_SCENE"
    assert in_screen_scene_of(legacy) == "OLD_SCENE"
    # 新字段优先于旧字段。
    both = {"lifestyle_scene": "OLD", "corner_motif": "NEW_CORNER", "in_screen_scene": "NEW_SCREEN"}
    assert corner_motif_of(both) == "NEW_CORNER"
    assert in_screen_scene_of(both) == "NEW_SCREEN"
    # None / 空安全。
    assert corner_motif_of(None) == ""
    assert in_screen_scene_of({}) == ""


# ---------- 模特链路 corner_motif 优先级 ----------

from core.prompt_builder import _build_corner_model_prompt  # noqa: E402

_BEAUTY_MARKER = "luxury lipstick near her face"


def test_corner_motif_used_when_theme_empty():
    # theme 空、profile.corner_motif 非空 → 右下角直接用 corner_motif（不过 LLM 扩写）。
    motif = "CORNER_MOTIF holding a themed prop toward the left"
    product = {
        "id": "abc", "name": "App", "type": "App", "intro": "",
        "profile": {"corner_motif": motif, "in_screen_scene": "IN_SCREEN_FULL_SCENE"},
    }
    prompt = _build_corner_model_prompt(product, {"index": 1, "page": "图1", "title": ""})
    assert "CORNER_MOTIF" in prompt
    # 右下角不应取屏内的完整场景字段。
    assert "IN_SCREEN_FULL_SCENE" not in prompt


def test_legacy_lifestyle_scene_used_when_theme_empty():
    # 旧画像只有 lifestyle_scene → 右下角回落到它（向后兼容）。
    scene = "SCENE_FROM_PROFILE doing something themed toward the left"
    product = {
        "id": "abc", "name": "App", "type": "App", "intro": "",
        "profile": {"lifestyle_scene": scene},
    }
    prompt = _build_corner_model_prompt(product, {"index": 1, "page": "图1", "title": ""})
    assert "SCENE_FROM_PROFILE" in prompt


def test_theme_override_takes_priority_over_profile(monkeypatch):
    # theme 非空 → 走 LLM 扩写，完全压过 profile.corner_motif。
    import core.prompt_polish as pp
    monkeypatch.setattr(pp, "expand_scene_from_theme", lambda u: "THEME_EXPANDED")
    product = {
        "id": "abc", "name": "App", "type": "App", "intro": "",
        "theme": "她在霓虹下", "profile": {"corner_motif": "CORNER_MOTIF"},
    }
    prompt = _build_corner_model_prompt(product, {"index": 1, "page": "图1", "title": ""})
    assert "THEME_EXPANDED" in prompt
    assert "CORNER_MOTIF" not in prompt


def test_empty_profile_and_theme_falls_back_to_keywords():
    # theme 与 profile 都空 + 美妆关键词 → 仍命中关键词场景（向后兼容）。
    product = {"id": "abc", "name": "App", "type": "App", "intro": "美妆 口红 lipstick beauty"}
    prompt = _build_corner_model_prompt(product, {"index": 1, "page": "图1", "title": ""})
    assert _BEAUTY_MARKER in prompt
