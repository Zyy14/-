"""模特参考图「采用计数」单测（仓库资源治理新增路径可移植性用例）。

覆盖：
- record_adoption 累加、去重、满 3 次进 exhausted_refs；两次不进。
- 一套内同一 ref 重复传入只 +1（去重）。
- 文件缺失 / 损坏 / 非法结构安全降级为空集。
- 空/None/__alert_state__ 键被忽略，不当成模特路径。
- 告警防抖状态 load/set 读写正确。
- 用 tmp 路径隔离，不污染真实 assets/model_usage.json。
- 落在 ASSETS_DIR 下的 ref 落盘时存相对路径 key，可跨机器移植。
"""
from __future__ import annotations

import json

import pytest

import config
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


def test_ref_under_assets_dir_stored_as_relative_key(mu_path, tmp_path, monkeypatch):
    """落在 ASSETS_DIR 下的 ref 落盘存相对路径 key，不是绝对路径（可移植性）。"""
    assets_dir = tmp_path / "assets"
    (assets_dir / "female_models").mkdir(parents=True)
    monkeypatch.setattr(config, "ASSETS_DIR", assets_dir)
    ref = str(assets_dir / "female_models" / "abc.jpg")

    mu.record_adoption([ref])

    data = json.loads(mu_path.read_text(encoding="utf-8"))
    assert "female_models/abc.jpg" in data
    assert ref not in data


def test_exhausted_refs_reconstructs_absolute_for_current_machine(
    mu_path, tmp_path, monkeypatch,
):
    """exhausted_refs 对调用方仍返回*当前*机器可用的绝对路径。"""
    assets_dir = tmp_path / "assets"
    (assets_dir / "female_models").mkdir(parents=True)
    monkeypatch.setattr(config, "ASSETS_DIR", assets_dir)
    ref = str(assets_dir / "female_models" / "abc.jpg")

    for _ in range(3):
        mu.record_adoption([ref])

    assert ref in mu.exhausted_refs()


def test_drop_ref_finds_relative_key_via_absolute_input(mu_path, tmp_path, monkeypatch):
    """drop_ref 传入绝对路径也能命中已存的相对 key 并删掉。"""
    assets_dir = tmp_path / "assets"
    (assets_dir / "female_models").mkdir(parents=True)
    monkeypatch.setattr(config, "ASSETS_DIR", assets_dir)
    ref = str(assets_dir / "female_models" / "abc.jpg")
    for _ in range(3):
        mu.record_adoption([ref])

    mu.drop_ref(ref)

    assert ref not in mu.exhausted_refs()
    assert json.loads(mu_path.read_text(encoding="utf-8")) == {}
