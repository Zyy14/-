"""ref 路径可移植性工具单测（plan：仓库资源治理）。

覆盖：
- 落在 ASSETS_DIR 下的绝对路径 → 归一成相对路径存储 key。
- ASSETS_DIR 之外的路径（含测试常用的虚构路径）原样直通，不报错。
- 存储 key 已是相对路径时幂等（迁移脚本可重复跑）。
- 相对路径 key 还原绝对路径时按*当前* ASSETS_DIR 重建，同一 key 在不同机器
  （不同 ASSETS_DIR）下还原出各自机器的绝对路径——这正是可移植性的核心。
"""
from __future__ import annotations

import config
from core import asset_ref


def test_to_storage_key_converts_absolute_under_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path)
    p = tmp_path / "female_models" / "abc.jpg"
    assert asset_ref.to_storage_key(str(p)) == "female_models/abc.jpg"


def test_to_storage_key_leaves_path_outside_assets_untouched(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path)
    assert asset_ref.to_storage_key("/other/place/x.jpg") == "/other/place/x.jpg"


def test_to_storage_key_is_idempotent_on_relative_key(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path)
    rel = "female_models/abc.jpg"
    assert asset_ref.to_storage_key(rel) == rel


def test_to_storage_key_empty_passthrough():
    assert asset_ref.to_storage_key("") == ""
    assert asset_ref.to_storage_key(None) is None


def test_to_display_ref_reconstructs_absolute_under_current_assets(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path)
    got = asset_ref.to_display_ref("female_models/abc.jpg")
    assert got == str(tmp_path / "female_models" / "abc.jpg")


def test_to_display_ref_leaves_absolute_untouched(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "ASSETS_DIR", tmp_path)
    assert asset_ref.to_display_ref("/other/place/x.jpg") == "/other/place/x.jpg"


def test_storage_key_portable_across_different_assets_dirs(tmp_path, monkeypatch):
    """核心场景：同一张图在不同 ASSETS_DIR（模拟不同机器/不同 checkout 路径）下
    算出的 storage key 一致，且各自还原出各自机器的绝对路径。"""
    machine_a = tmp_path / "machineA" / "assets"
    machine_b = tmp_path / "machineB_dev" / "assets"

    monkeypatch.setattr(config, "ASSETS_DIR", machine_a)
    key_a = asset_ref.to_storage_key(str(machine_a / "female_models" / "abc.jpg"))

    monkeypatch.setattr(config, "ASSETS_DIR", machine_b)
    key_b = asset_ref.to_storage_key(str(machine_b / "female_models" / "abc.jpg"))

    assert key_a == key_b == "female_models/abc.jpg"

    # 同一个 key，在机器 B 下还原出的是机器 B 的绝对路径，不是机器 A 的。
    assert asset_ref.to_display_ref(key_a) == str(machine_b / "female_models" / "abc.jpg")
