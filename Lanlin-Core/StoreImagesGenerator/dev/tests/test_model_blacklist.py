"""模特参考图黑名单单测（plan 78；仓库资源治理新增路径可移植性用例）。

覆盖：
- record 三次后 blacklisted_refs 含该路径；两次时不含。
- 文件缺失 / 损坏 / 非法结构时安全降级为空集。
- 空 ref_path 忽略。
- 用 tmp 路径隔离，不污染真实 assets/model_blacklist.json。
- 落在 ASSETS_DIR 下的 ref 落盘时存相对路径 key，可跨机器移植。
"""
from __future__ import annotations

import json
from pathlib import Path

import pytest

import config
import core.model_blacklist as bl


@pytest.fixture
def bl_path(tmp_path, monkeypatch):
    """把黑名单文件重定向到 tmp，隔离真实 assets。"""
    p = tmp_path / "model_blacklist.json"
    monkeypatch.setattr(bl, "_path", lambda: p)
    return p


def test_record_three_hits_blacklists(bl_path):
    ref = "/m/female_01.png"
    bl.record_moderation_hit(ref)
    bl.record_moderation_hit(ref)
    assert ref not in bl.blacklisted_refs()  # 两次未到阈值
    bl.record_moderation_hit(ref)
    assert ref in bl.blacklisted_refs()  # 三次拉黑


def test_record_two_hits_not_blacklisted(bl_path):
    ref = "/m/female_02.png"
    bl.record_moderation_hit(ref)
    bl.record_moderation_hit(ref)
    assert bl.blacklisted_refs() == set()


def test_record_writes_structure(bl_path):
    ref = "/m/female_03.png"
    bl.record_moderation_hit(ref)
    data = json.loads(bl_path.read_text(encoding="utf-8"))
    assert data[ref]["count"] == 1
    assert data[ref]["reason"] == "moderation_blocked"
    assert "last" in data[ref]


def test_missing_file_degrades_to_empty(bl_path):
    assert not bl_path.exists()
    assert bl.blacklisted_refs() == set()


def test_corrupt_file_degrades_to_empty(bl_path):
    bl_path.write_text("{ not valid json ", encoding="utf-8")
    assert bl.blacklisted_refs() == set()


def test_non_dict_file_degrades_to_empty(bl_path):
    bl_path.write_text("[1, 2, 3]", encoding="utf-8")
    assert bl.blacklisted_refs() == set()


def test_record_on_corrupt_file_recovers(bl_path):
    """损坏文件上仍能 record（降级为空后重建），不抛。"""
    bl_path.write_text("garbage", encoding="utf-8")
    ref = "/m/female_04.png"
    for _ in range(3):
        bl.record_moderation_hit(ref)
    assert ref in bl.blacklisted_refs()


def test_empty_ref_path_ignored(bl_path):
    bl.record_moderation_hit("")
    assert bl.blacklisted_refs() == set()
    assert not bl_path.exists()


def test_multiple_refs_independent(bl_path):
    a, b = "/m/a.png", "/m/b.png"
    for _ in range(3):
        bl.record_moderation_hit(a)
    bl.record_moderation_hit(b)
    assert a in bl.blacklisted_refs()
    assert b not in bl.blacklisted_refs()


def test_ref_under_assets_dir_stored_as_relative_key(bl_path, tmp_path, monkeypatch):
    """落在 ASSETS_DIR 下的 ref 落盘存相对路径 key，不是绝对路径（可移植性）。"""
    assets_dir = tmp_path / "assets"
    (assets_dir / "female_models").mkdir(parents=True)
    monkeypatch.setattr(config, "ASSETS_DIR", assets_dir)
    ref = str(assets_dir / "female_models" / "abc.jpg")

    bl.record_moderation_hit(ref)

    data = json.loads(bl_path.read_text(encoding="utf-8"))
    assert "female_models/abc.jpg" in data
    assert ref not in data


def test_blacklisted_refs_reconstructs_absolute_for_current_machine(
    bl_path, tmp_path, monkeypatch,
):
    """blacklisted_refs 对调用方仍返回*当前*机器可用的绝对路径。"""
    assets_dir = tmp_path / "assets"
    (assets_dir / "female_models").mkdir(parents=True)
    monkeypatch.setattr(config, "ASSETS_DIR", assets_dir)
    ref = str(assets_dir / "female_models" / "abc.jpg")

    for _ in range(3):
        bl.record_moderation_hit(ref)

    assert ref in bl.blacklisted_refs()


def test_drop_ref_finds_relative_key_via_absolute_input(bl_path, tmp_path, monkeypatch):
    """drop_ref 传入绝对路径也能命中已存的相对 key 并删掉。"""
    assets_dir = tmp_path / "assets"
    (assets_dir / "female_models").mkdir(parents=True)
    monkeypatch.setattr(config, "ASSETS_DIR", assets_dir)
    ref = str(assets_dir / "female_models" / "abc.jpg")
    for _ in range(3):
        bl.record_moderation_hit(ref)

    bl.drop_ref(ref)

    assert ref not in bl.blacklisted_refs()
    assert json.loads(bl_path.read_text(encoding="utf-8")) == {}
