"""plan 86：级别注册表 core/grade.py 的纯数据单测。"""

import dataclasses

import pytest

from core.grade import DEFAULT_GRADE_ID, Grade, get_grade, list_grades


@pytest.mark.parametrize("bad", [None, "", "9", "abc"])
def test_get_grade_fallback_to_default(bad):
    g = get_grade(bad)
    assert g.id == DEFAULT_GRADE_ID == "8"


def test_get_grade_5_no_personages():
    g = get_grade("5")
    assert g.id == "5"
    assert g.max_personages == 0
    assert not g.allow_corner
    assert not g.allow_replace
    assert not g.prefer_replace


def test_get_grade_6_replace_inline():
    g = get_grade("6")
    assert g.id == "6"
    assert not g.allow_corner
    assert g.allow_replace
    assert g.prefer_replace
    assert g.max_personages == 2
    assert g.corner_scale_mul == 0.85
    assert g.corner_overflow_frac == 0.0


def test_get_grade_7_both():
    g = get_grade("7")
    assert g.id == "7"
    assert g.allow_corner
    assert g.allow_replace
    assert g.prefer_replace
    assert g.max_personages == 3
    assert g.corner_overflow_frac is None
    assert g.replace_style == "breakout"


def test_get_grade_8_current_behavior():
    g = get_grade("8")
    assert g.id == "8"
    assert g.max_personages == -1  # 每页外放、无上限
    assert g.allow_corner
    assert not g.allow_replace
    assert g.corner_scale_mul == 1.0
    assert g.corner_overflow_frac is None
    assert g.replace_style == "in_frame"


def test_grade_new_fields_defaults():
    """新增 4 个突破式内嵌字段：JSON 未声明时应回落默认值。"""
    g = get_grade("6")
    assert g.replace_style == "in_frame"
    assert g.breakout_overshoot == 0.30
    assert g.breakout_h_align == "center"
    assert g.breakout_scale_mul == 1.0


def test_grade_corner_fallback_when_no_big_photo():
    """整套兜底外放开关：仅 6 级开启，其余关闭；缺键默认 False。"""
    assert get_grade("6").corner_fallback_when_no_big_photo is True
    assert get_grade("5").corner_fallback_when_no_big_photo is False
    assert get_grade("7").corner_fallback_when_no_big_photo is False
    assert get_grade("8").corner_fallback_when_no_big_photo is False


def test_grade_replace_style_per_level():
    assert get_grade("5").replace_style == "in_frame"
    assert get_grade("6").replace_style == "in_frame"
    assert get_grade("7").replace_style == "breakout"
    assert get_grade("8").replace_style == "in_frame"


def test_grade_model_prompt_hint():
    assert get_grade("5").model_prompt_hint == ""
    assert get_grade("6").model_prompt_hint
    assert get_grade("7").model_prompt_hint
    assert get_grade("8").model_prompt_hint


def test_build_registry_missing_new_keys_fallback(tmp_path, monkeypatch):
    """缺新键的旧配置能被 _build_registry 正常加载并用默认值兜底。"""
    import json as _json

    from core import grade as grade_mod

    legacy = {
        "grades": [
            {
                "id": "8",
                "label": "旧配置",
                "allow_corner": True,
                "allow_replace": False,
                "max_personages": -1,
                "prefer_replace": False,
                "corner_scale_mul": 1.0,
                "corner_overflow_frac": None,
                "model_prompt_hint": "",
                "extras": {},
            }
        ]
    }
    cfg = tmp_path / "grade_config.json"
    cfg.write_text(_json.dumps(legacy), encoding="utf-8")
    monkeypatch.setattr(grade_mod, "_CONFIG_PATH", cfg)
    registry = grade_mod._build_registry()
    g = registry["8"]
    assert g.replace_style == "in_frame"
    assert g.breakout_overshoot == 0.30
    assert g.breakout_h_align == "center"
    assert g.breakout_scale_mul == 1.0
    assert g.corner_fallback_when_no_big_photo is False


def test_list_grades_order_and_shape():
    listed = list_grades()
    assert [g["id"] for g in listed] == ["5", "6", "7", "8"]
    for item in listed:
        assert set(item.keys()) >= {"id", "label"}
        assert item["label"]


def test_grade_is_frozen():
    g = get_grade("8")
    with pytest.raises(dataclasses.FrozenInstanceError):
        g.label = "改不了"  # type: ignore[misc]
