"""批量参数调度器（core/scheduler.py）纯决策函数测试。

覆盖 plan 117 验收点：
- resolve_layout_pool：set_only 剔除（单布局候选无它、仍在某 tuple 里）、整套排除
  （grade 排除某成员 → 含它的 tuple 整个消失）、grade=None 不排除、空池回退。
- 失效 id 忽略：config 引用不存在的 layout_id → 该条被忽略且不崩。
- resolve_dimension：决策链 grade 偏好 > 布局偏好、只有布局偏好取布局、皆无返回 None。
- 缺失配置文件退化空配置。

思路：直接喂 config 字典给 _build_registry 验证校验逻辑；resolve_* 通过 monkeypatch
_REGISTRY 注入构建好的注册表验证决策。不真调生图 / IO。
"""

from __future__ import annotations

from pathlib import Path

import pytest

from core import scheduler
from core.layouts import list_layouts


# 取几个真实存在的布局 id 作断言锚（避免硬编码怕改名）。
_LAYOUT_IDS = [d["id"] for d in list_layouts()]
L0, L1, L2, L3 = _LAYOUT_IDS[0], _LAYOUT_IDS[1], _LAYOUT_IDS[2], _LAYOUT_IDS[3]


def _install(monkeypatch, config: dict):
    """用 config 构建注册表并注入 scheduler._REGISTRY，返回构建结果。"""
    reg = scheduler._build_registry(config)
    monkeypatch.setattr(scheduler, "_REGISTRY", reg)
    return reg


# ---------- resolve_layout_pool ----------

def test_set_only_removed_from_singles_but_kept_in_set(monkeypatch):
    """set_only 布局不作为单布局候选，但作为套成员仍出现在 tuple 里。"""
    _install(monkeypatch, {
        "layout_sets": [{"id": "s", "members": [L0, L1]}],
        "layout_flags": {L0: {"set_only": True}},
    })
    pool = scheduler.resolve_layout_pool(None)
    assert L0 not in pool  # 单布局候选里没有它
    assert (L0, L1) in pool  # 但它作为套成员保留
    assert L1 in pool  # L1 未标 set_only，单布局仍在


def test_grade_exclude_removes_single_and_whole_set(monkeypatch):
    """grade 排除某布局：命中的单布局被剔除，含它的整个套也整套消失。"""
    _install(monkeypatch, {
        "layout_sets": [{"id": "s", "members": [L1, L2]}],
        "grade_prefs": {"8": {"exclude_layouts": [L1]}},
    })
    pool = scheduler.resolve_layout_pool("8")
    assert L1 not in pool  # 单布局被剔
    assert (L1, L2) not in pool  # 含被禁成员的整套消失
    assert L2 in pool  # L2 本身没被排除，单布局仍在


def test_grade_none_no_exclude(monkeypatch):
    """grade_id=None → 不做 grade 排除，即便配置里有排除项。"""
    _install(monkeypatch, {
        "grade_prefs": {"8": {"exclude_layouts": [L1]}},
    })
    pool = scheduler.resolve_layout_pool(None)
    assert L1 in pool


def test_empty_pool_falls_back_to_full(monkeypatch, caplog):
    """把所有单布局都排除且无套 → 候选池排空 → WARNING + 回退不排除的全池。"""
    _install(monkeypatch, {
        "grade_prefs": {"8": {"exclude_layouts": list(_LAYOUT_IDS)}},
    })
    with caplog.at_level("WARNING"):
        pool = scheduler.resolve_layout_pool("8")
    assert set(pool) == set(_LAYOUT_IDS)  # 回退到全部单布局
    assert any("回退" in r.message or "排空" in r.message for r in caplog.records)


# ---------- 失效 id 忽略 ----------

def test_invalid_layout_id_ignored_not_crash(monkeypatch):
    """config 引用不存在的 layout_id → 相关条被忽略，不崩，其余仍生效。"""
    reg = scheduler._build_registry({
        "layout_sets": [
            {"id": "bad", "members": [L0, "no_such_layout"]},  # 含失效成员 → 整套丢弃
            {"id": "good", "members": [L1, L2]},
        ],
        "layout_flags": {"no_such_layout": {"set_only": True}},  # 失效 → 忽略
        "grade_prefs": {
            "no_such_grade": {"exclude_layouts": [L0]},  # 失效 grade → 忽略
            "8": {"exclude_layouts": ["no_such_layout"]},  # 失效布局 → 该项剔除，整条空则不留
        },
        "layout_prefs": {"no_such_layout": {"font": ["x"]}},  # 失效布局 → 忽略
    })
    assert reg["layout_sets"] == [(L1, L2)]  # 只保留 good
    assert reg["set_only"] == set()
    assert "no_such_grade" not in reg["grade_prefs"]
    assert reg["grade_prefs"].get("8", {}).get("exclude_layouts") in (None, set())
    assert "no_such_layout" not in reg["layout_prefs"]


# ---------- 布局序列（layout_sequences） ----------

def test_sequence_enters_pool_as_list(monkeypatch):
    """布局序列进池以 list 表达（区别于套的 tuple），成员按原顺序保留、不去重。"""
    _install(monkeypatch, {
        "layout_sequences": [{"id": "seq", "members": [L0, L1, L0]}],
    })
    pool = scheduler.resolve_layout_pool(None)
    assert [L0, L1, L0] in pool  # 序列以 list 出现，顺序原样（含重复成员）
    assert (L0, L1, L0) not in pool  # 不是 tuple（那是套的表达）


def test_sequence_invalid_member_drops_whole_sequence(monkeypatch):
    """序列含失效成员 → 整条序列丢弃，不崩。"""
    reg = scheduler._build_registry({
        "layout_sequences": [
            {"id": "bad", "members": [L0, "no_such_layout"]},
            {"id": "good", "members": [L1, L2]},
        ],
    })
    assert reg["layout_sequences"] == [(L1, L2)]  # 只保留 good


def test_grade_exclude_removes_whole_sequence(monkeypatch):
    """grade 排除某布局：含它的整条序列消失（与套同规则），序列亦受 grade 约束。"""
    _install(monkeypatch, {
        "layout_sequences": [
            {"id": "s1", "members": [L1, L2]},   # 含被禁 L1 → 整条消失
            {"id": "s2", "members": [L2, L3]},   # 不含被禁 → 保留
        ],
        "grade_prefs": {"8": {"exclude_layouts": [L1]}},
    })
    pool = scheduler.resolve_layout_pool("8")
    assert [L1, L2] not in pool
    assert [L2, L3] in pool


def test_set_only_not_applied_to_sequence_members(monkeypatch):
    """set_only 只约束单布局候选，不影响序列成员：被标 set_only 的布局仍可在序列里出现。"""
    _install(monkeypatch, {
        "layout_sequences": [{"id": "s", "members": [L0, L1]}],
        "layout_flags": {L0: {"set_only": True}},
    })
    pool = scheduler.resolve_layout_pool(None)
    assert L0 not in pool           # 单布局候选里没有它
    assert [L0, L1] in pool         # 但作为序列成员仍在


# ---------- resolve_dimension 决策链 ----------

def _first_dim_ids():
    """取 text_style 维度里两个真实 id 作断言锚。"""
    from core import text_style
    ids = [d["id"] for d in text_style.list_text_styles()]
    return ids[0], ids[1]


def test_dimension_grade_overrides_layout(monkeypatch):
    """grade 偏好 > 布局偏好：两者都定义 text_style → 取 grade 的。"""
    a, b = _first_dim_ids()
    _install(monkeypatch, {
        "grade_prefs": {"8": {"text_style": [a]}},
        "layout_prefs": {L0: {"text_style": [b]}},
    })
    assert scheduler.resolve_dimension("text_style", L0, "8") == [a]


def test_dimension_layout_only(monkeypatch):
    """只有布局偏好 → 取布局。"""
    a, _ = _first_dim_ids()
    _install(monkeypatch, {
        "layout_prefs": {L0: {"text_style": [a]}},
    })
    assert scheduler.resolve_dimension("text_style", L0, "8") == [a]


def test_dimension_none_when_no_pref(monkeypatch):
    """两者皆无偏好 → 返回 None（交回兜底随机）。"""
    _install(monkeypatch, {})
    assert scheduler.resolve_dimension("text_style", L0, "8") is None


def test_dimension_invalid_value_dropped(monkeypatch):
    """维度子集里的失效 id 在 build 期剔除；剔空则该维度不留（回落 None）。"""
    reg = scheduler._build_registry({
        "layout_prefs": {L0: {"text_style": ["no_such_style"]}},
    })
    monkeypatch.setattr(scheduler, "_REGISTRY", reg)
    assert scheduler.resolve_dimension("text_style", L0, None) is None


# ---------- 缺失配置文件退化 ----------

def test_missing_config_degrades_to_empty(monkeypatch, caplog):
    """配置文件缺失 → WARNING + 退化空配置 {}。"""
    monkeypatch.setattr(scheduler, "_CONFIG_PATH", Path("/no/such/scheduler_config.json"))
    with caplog.at_level("WARNING"):
        cfg = scheduler._load_config()
    assert cfg == {}
    assert any("缺失" in r.message for r in caplog.records)


def test_empty_config_pool_is_all_singles(monkeypatch):
    """空配置 → 候选池就是全部单布局、无套（等价现状纯随机的布局基）。"""
    _install(monkeypatch, {})
    pool = scheduler.resolve_layout_pool("8")
    assert set(pool) == set(_LAYOUT_IDS)
    assert all(not isinstance(x, tuple) for x in pool)
