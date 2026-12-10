"""模特黑名单/采用计数路径迁移脚本单测（仓库资源治理）。

覆盖：
- 合并同名 key：同一张图在不同机器下的绝对路径 → 归并到同一相对 key，count 相加。
- 无法解析的 key（父目录不是 *_models）原样丢弃，不进输出。
- 幂等：已经是相对路径格式的 key 迁移后不变。
- __alert_state__ 等保留键不参与迁移，原样保留。
"""
from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

_SCRIPT_PATH = Path(__file__).resolve().parent.parent / "scripts" / "migrate_model_ref_paths.py"
_spec = importlib.util.spec_from_file_location("migrate_model_ref_paths", _SCRIPT_PATH)
migrate_mod = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = migrate_mod
_spec.loader.exec_module(migrate_mod)


def test_merges_same_basename_from_different_machines(tmp_path):
    raw = {
        "/Users/hql/proj/assets/female_models/abc.jpg": {
            "count": 2, "reason": "moderation_blocked", "last": "2026-07-01T00:00:00",
        },
        "/Users/sdad005/proj/assets/female_models/abc.jpg": {
            "count": 1, "reason": "moderation_blocked", "last": "2026-08-01T00:00:00",
        },
    }
    p = tmp_path / "model_blacklist.json"
    p.write_text(__import__("json").dumps(raw), encoding="utf-8")

    new_data, report = migrate_mod.migrate_file(p)

    assert new_data == {
        "female_models/abc.jpg": {
            "count": 3, "reason": "moderation_blocked", "last": "2026-08-01T00:00:00",
        },
    }
    assert report["merged"] == [("female_models/abc.jpg", [
        "/Users/hql/proj/assets/female_models/abc.jpg",
        "/Users/sdad005/proj/assets/female_models/abc.jpg",
    ])]


def test_unrecognized_stock_path_is_dropped(tmp_path):
    raw = {
        "/tmp/uploads/corner_model_ai_generated.png": {"count": 1, "last": "x"},
    }
    p = tmp_path / "model_usage.json"
    p.write_text(__import__("json").dumps(raw), encoding="utf-8")

    new_data, report = migrate_mod.migrate_file(p)

    assert new_data == {}
    assert report["dropped"] == ["/tmp/uploads/corner_model_ai_generated.png"]


def test_already_relative_key_is_idempotent(tmp_path):
    raw = {"female_models/abc.jpg": {"count": 1, "last": "x"}}
    p = tmp_path / "model_usage.json"
    p.write_text(__import__("json").dumps(raw), encoding="utf-8")

    new_data, _report = migrate_mod.migrate_file(p)

    assert new_data == raw


def test_reserved_key_passthrough(tmp_path):
    raw = {
        "__alert_state__": {"female": "below"},
        "/x/male_models/z.jpg": {"count": 1, "last": "x"},
    }
    p = tmp_path / "model_usage.json"
    p.write_text(__import__("json").dumps(raw), encoding="utf-8")

    new_data, _report = migrate_mod.migrate_file(p, reserved_keys={"__alert_state__"})

    assert new_data["__alert_state__"] == {"female": "below"}
    assert new_data["male_models/z.jpg"] == {"count": 1, "last": "x"}


def test_missing_file_reports_skipped(tmp_path):
    new_data, report = migrate_mod.migrate_file(tmp_path / "nope.json")
    assert new_data == {}
    assert "skipped" in report
