"""分级尺度约束段（grade_hint）注入三套模特 prompt 的单测。

覆盖 plan 102 验收点：
  - grade_hint 非空时，片段作为整段约束出现在「主体描述之后、NEGATIVE PROMPTS 之前」。
  - grade_hint="" / 缺省（grade=None 零回归路径）时，三套 prompt 逐字与不传时一致（零漂移）。
"""
from __future__ import annotations

from core.model_prompt import (
    build_corner_model_prompt,
    build_breakout_model_prompt,
    build_breakout_scene_model_prompt,
)
from core.prompt_builder import (
    _build_corner_model_prompt,
    _build_breakout_model_prompt,
    _build_breakout_scene_model_prompt,
)

_HINT = "fully dressed, no skin exposure, sunny gentle smile only, strongly theme-relevant"

_BUILDERS = [
    build_corner_model_prompt,
    build_breakout_model_prompt,
    build_breakout_scene_model_prompt,
]
_WRAPPERS = [
    _build_corner_model_prompt,
    _build_breakout_model_prompt,
    _build_breakout_scene_model_prompt,
]


def _product(**kw) -> dict:
    base = {"id": "abc123hex", "name": "MyApp", "type": "App", "intro": ""}
    base.update(kw)
    return base


def _page(index: int = 1) -> dict:
    return {"index": index, "page": f"图{index}", "title": ""}


# ---------------------------------------------------------------------------
# 零漂移：grade_hint="" / 缺省 时与现状逐字一致
# ---------------------------------------------------------------------------

def test_empty_grade_hint_zero_drift_all_builders():
    p, pg = _product(), _page(1)
    for build in _BUILDERS:
        assert build(p, pg, grade_hint="") == build(p, pg)


def test_empty_grade_hint_zero_drift_all_wrappers():
    p, pg = _product(), _page(1)
    for wrap in _WRAPPERS:
        assert wrap(p, pg, grade_hint="") == wrap(p, pg)


def test_whitespace_grade_hint_treated_as_empty():
    """只有空白的 hint 视同空，零漂移（不注入约束段）。"""
    p, pg = _product(), _page(1)
    for build in _BUILDERS:
        assert build(p, pg, grade_hint="   \n  ") == build(p, pg)


# ---------------------------------------------------------------------------
# 非空注入：片段出现在主体描述之后、NEGATIVE PROMPTS 之前
# ---------------------------------------------------------------------------

def test_grade_hint_present_when_nonempty_all_builders():
    p, pg = _product(), _page(1)
    for build in _BUILDERS:
        prompt = build(p, pg, grade_hint=_HINT)
        assert _HINT in prompt


def test_grade_hint_before_negative_all_builders():
    p, pg = _product(), _page(1)
    for build in _BUILDERS:
        prompt = build(p, pg, grade_hint=_HINT)
        hint_at = prompt.find(_HINT)
        neg_at = prompt.find("NEGATIVE PROMPTS")
        assert hint_at != -1 and neg_at != -1
        # 约束段在 negative 之前
        assert hint_at < neg_at


def test_grade_hint_after_subject_block_all_builders():
    """约束段落在主体/风格描述（SUBJECT STYLE & WARDROBE）之后。"""
    p, pg = _product(), _page(1)
    for build in _BUILDERS:
        prompt = build(p, pg, grade_hint=_HINT)
        subj_at = prompt.find("SUBJECT STYLE & WARDROBE")
        hint_at = prompt.find(_HINT)
        assert subj_at != -1 and hint_at != -1
        assert subj_at < hint_at


def test_grade_hint_wrappers_forward_nonempty():
    """薄封装非空 hint 透传，与底层 build_* 一致。"""
    p, pg = _product(), _page(1)
    assert _build_corner_model_prompt(p, pg, grade_hint=_HINT) == build_corner_model_prompt(
        p, pg, background="white", grade_hint=_HINT
    )
    assert _build_breakout_model_prompt(p, pg, grade_hint=_HINT) == build_breakout_model_prompt(
        p, pg, background="transparent", grade_hint=_HINT
    )
    assert _build_breakout_scene_model_prompt(
        p, pg, grade_hint=_HINT
    ) == build_breakout_scene_model_prompt(p, pg, background="scene", grade_hint=_HINT)
