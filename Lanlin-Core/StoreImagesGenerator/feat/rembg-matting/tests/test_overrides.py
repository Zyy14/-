"""element-control 纯解析逻辑的单元测试。

与 tests/test_layouts.py 同风格（pytest 函数式）。重点守卫「一键全量生成零漂移」：
apply_page_override 在 override 缺省时必须原样返回 auto 值。
"""

from __future__ import annotations

from core.overrides import (
    resolve_toggle,
    resolve_tristate,
    resolve_person_mode_override,
    resolve_model_override,
    apply_page_override,
)
from core.prompt_builder import PERSON_MODE_REPLACE, PERSON_MODE_OVERLAY


# ---------- resolve_toggle ----------

def test_resolve_toggle_explicit():
    assert resolve_toggle("on") is True
    assert resolve_toggle("off") is False


def test_resolve_toggle_default_on_missing_or_invalid():
    assert resolve_toggle(None) is True
    assert resolve_toggle("") is True
    assert resolve_toggle("bogus") is True
    # default 可被显式改为 False
    assert resolve_toggle(None, default=False) is False


# ---------- resolve_tristate ----------

def test_resolve_tristate_explicit():
    assert resolve_tristate("on", auto_value=False) is True
    assert resolve_tristate("off", auto_value=True) is False


def test_resolve_tristate_auto_returns_heuristic():
    # auto 与非法值都回 auto_value；两种 auto_value 各测一次
    assert resolve_tristate("auto", auto_value=True) is True
    assert resolve_tristate("auto", auto_value=False) is False
    assert resolve_tristate(None, auto_value=True) is True
    assert resolve_tristate("bogus", auto_value=False) is False


# ---------- resolve_person_mode_override ----------

def test_resolve_person_mode_override_explicit():
    assert resolve_person_mode_override("on", PERSON_MODE_OVERLAY) == PERSON_MODE_REPLACE
    assert resolve_person_mode_override("off", PERSON_MODE_REPLACE) == PERSON_MODE_OVERLAY


def test_resolve_person_mode_override_auto_returns_heuristic():
    assert resolve_person_mode_override("auto", PERSON_MODE_REPLACE) == PERSON_MODE_REPLACE
    assert resolve_person_mode_override("auto", PERSON_MODE_OVERLAY) == PERSON_MODE_OVERLAY
    assert resolve_person_mode_override(None, PERSON_MODE_REPLACE) == PERSON_MODE_REPLACE
    assert resolve_person_mode_override("bogus", PERSON_MODE_OVERLAY) == PERSON_MODE_OVERLAY


# ---------- resolve_model_override ----------

def test_resolve_model_override_page_hit(tmp_path):
    f = tmp_path / "model_1.png"
    f.write_bytes(b"x")
    page = {"model_override": str(f)}
    path, is_upload = resolve_model_override(page, {})
    assert path == str(f)
    assert is_upload is True


def test_resolve_model_override_falls_back_to_global(tmp_path):
    g = tmp_path / "model_global.png"
    g.write_bytes(b"x")
    page = {}
    product = {"model_global": str(g)}
    path, is_upload = resolve_model_override(page, product)
    assert path == str(g)
    assert is_upload is True


def test_resolve_model_override_page_takes_precedence(tmp_path):
    p = tmp_path / "model_1.png"
    g = tmp_path / "model_global.png"
    p.write_bytes(b"x")
    g.write_bytes(b"x")
    page = {"model_override": str(p)}
    product = {"model_global": str(g)}
    path, is_upload = resolve_model_override(page, product)
    assert path == str(p)
    assert is_upload is True


def test_resolve_model_override_none_when_absent():
    assert resolve_model_override({}, {}) == (None, False)


def test_resolve_model_override_none_when_path_missing(tmp_path):
    missing = tmp_path / "nope.png"
    page = {"model_override": str(missing)}
    assert resolve_model_override(page, {}) == (None, False)


# ---------- apply_page_override ----------

def test_apply_page_override_none_is_identity_zero_drift():
    # 回归守卫：无 override 时 == (auto_pm, auto_force, True, True, True, {})
    out = apply_page_override(PERSON_MODE_REPLACE, True, None)
    assert out == (PERSON_MODE_REPLACE, True, True, True, True, {})
    out2 = apply_page_override(PERSON_MODE_OVERLAY, False, None)
    assert out2 == (PERSON_MODE_OVERLAY, False, True, True, True, {})


def test_apply_page_override_empty_dict_is_identity():
    out = apply_page_override(PERSON_MODE_REPLACE, True, {})
    assert out == (PERSON_MODE_REPLACE, True, True, True, True, {})


def test_apply_page_override_partial_only_headline():
    # 只关文案，其余保持 auto/缺省
    out = apply_page_override(PERSON_MODE_OVERLAY, True, {"headline": "off"})
    assert out == (PERSON_MODE_OVERLAY, True, False, True, True, {})


def test_apply_page_override_full():
    out = apply_page_override(
        PERSON_MODE_OVERLAY, False,
        {
            "screen_replace": "on",
            "corner_model": "off",
            "headline": "off",
            "stickers": "off",
        },
    )
    assert out == (PERSON_MODE_REPLACE, False, False, False, True, {})


# ---------- apply_page_override: subtitle 档 ----------

def test_apply_page_override_subtitle_default_on():
    # 缺省 subtitle == True（零漂移）
    _, _, _, _, show_subtitle, _ = apply_page_override(PERSON_MODE_OVERLAY, True, {})
    assert show_subtitle is True


def test_apply_page_override_subtitle_off():
    _, _, _, _, show_subtitle, _ = apply_page_override(
        PERSON_MODE_OVERLAY, True, {"subtitle": "off"})
    assert show_subtitle is False


# ---------- apply_page_override: 模特字段 ----------

def test_apply_page_override_model_absent_is_empty_dict():
    *_, model_ov = apply_page_override(PERSON_MODE_OVERLAY, True, {})
    assert model_ov == {}


def test_apply_page_override_model_side_and_scale():
    *_, model_ov = apply_page_override(
        PERSON_MODE_OVERLAY, True, {"model_side": "left", "model_scale": "1.2"})
    assert model_ov == {"side": "left", "scale": 1.2}


def test_apply_page_override_model_partial_side_only():
    *_, model_ov = apply_page_override(
        PERSON_MODE_OVERLAY, True, {"model_side": "center"})
    assert model_ov == {"side": "center"}


def test_apply_page_override_model_invalid_side_ignored():
    *_, model_ov = apply_page_override(
        PERSON_MODE_OVERLAY, True, {"model_side": "bogus"})
    assert model_ov == {}


def test_apply_page_override_model_invalid_scale_ignored():
    *_, model_ov = apply_page_override(
        PERSON_MODE_OVERLAY, True, {"model_scale": "abc"})
    assert model_ov == {}
