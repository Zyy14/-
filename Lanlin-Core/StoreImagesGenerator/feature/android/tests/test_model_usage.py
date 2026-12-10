"""模特参考图「采用计数」单测。

覆盖：
- record_adoption 累加、去重、满 3 次进 exhausted_refs；两次不进。
- 一套内同一 ref 重复传入只 +1（去重）。
- 文件缺失 / 损坏 / 非法结构安全降级为空集。
- 空/None/__alert_state__ 键被忽略，不当成模特路径。
- 告警防抖状态 load/set 读写正确。
- 用 tmp 路径隔离，不污染真实 assets/model_usage.json。
"""
from __future__ import annotations

import json

import pytest

import core.model_usage as mu


@pytest.fixture
def mu_path(tmp_path, monkeypatch):
    """把采用计数文件重定向到 tmp，隔离真实 assets。"""
    p = tmp_path / "model_usage.json"
    monkeypatch.setattr(mu, "_path", lambda: p)
    return p


def test_three_adoptions_exhausts(mu_path):
    ref = "/m/female_01.png"
    mu.record_adoption([ref])
    mu.record_adoption([ref])
    assert ref not in mu.exhausted_refs()  # 两次未到阈值
    mu.record_adoption([ref])
    assert ref in mu.exhausted_refs()  # 三次耗尽


def test_two_adoptions_not_exhausted(mu_path):
    ref = "/m/female_02.png"
    mu.record_adoption([ref])
    mu.record_adoption([ref])
    assert mu.exhausted_refs() == set()


def test_dedup_within_one_set(mu_path):
    """一套内同一 ref 多页传入只算一次采用（record_adoption 内部去重）。"""
    ref = "/m/female_03.png"
    mu.record_adoption([ref, ref, ref])
    data = json.loads(mu_path.read_text(encoding="utf-8"))
    assert data[ref]["count"] == 1
    assert "last" in data[ref]


def test_empty_and_reserved_keys_ignored(mu_path):
    mu.record_adoption([])
    mu.record_adoption(None)
    mu.record_adoption(["", mu._ALERT_KEY])
    assert not mu_path.exists() or json.loads(mu_path.read_text()) == {}


def test_missing_file_degrades_to_empty(mu_path):
    assert not mu_path.exists()
    assert mu.exhausted_refs() == set()
    assert mu.load_alert_state() == {}


def test_corrupt_file_degrades_to_empty(mu_path):
    mu_path.write_text("{ not valid json ", encoding="utf-8")
    assert mu.exhausted_refs() == set()
    assert mu.load_alert_state() == {}


def test_alert_state_roundtrip(mu_path):
    mu.set_alert_state("female", below=True)
    assert mu.load_alert_state() == {"female": "below"}
    mu.set_alert_state("female", below=False)
    assert mu.load_alert_state() == {"female": "ok"}


def test_alert_state_isolated_from_counts(mu_path):
    """__alert_state__ 键不被 exhausted_refs 当成模特路径。"""
    ref = "/m/male_01.png"
    for _ in range(3):
        mu.record_adoption([ref])
    mu.set_alert_state("male", below=True)
    assert mu.exhausted_refs() == {ref}  # 不含 __alert_state__
