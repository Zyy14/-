"""core.feishu_import.ledger 结构化去重台账：稳定键 / 读写 / 兼容旧格式 / 按项目反删。"""
from __future__ import annotations

import json

import pytest

from core.feishu_import import ledger


@pytest.fixture
def tmp_ledger(tmp_path, monkeypatch):
    """把台账文件指向临时路径（含未创建的父目录），隔离落盘。"""
    path = tmp_path / "_state" / "imported_records.json"
    monkeypatch.setattr(ledger, "IMPORTED_LEDGER", path)
    return path


def _write_raw(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")


# ── dedup_key 回退链 ──────────────────────────────────────────────────────────
def test_dedup_key_prefers_doc_token():
    rec = {"doc_token": "TOK", "package_name": "com.x", "name": "Foo", "record_id": "t:1"}
    assert ledger.dedup_key(rec) == "TOK"


def test_dedup_key_falls_back_to_package():
    assert ledger.dedup_key({"package_name": "com.x", "name": "Foo"}) == "com.x"


def test_dedup_key_falls_back_to_name_lowercased():
    assert ledger.dedup_key({"name": "Foo"}) == "foo"


def test_dedup_key_falls_back_to_record_id():
    assert ledger.dedup_key({"record_id": "t:9"}) == "t:9"


def test_dedup_key_empty():
    assert ledger.dedup_key({}) == ""
    assert ledger.dedup_key("nope") == ""


# ── 读写 / 兼容旧格式 ─────────────────────────────────────────────────────────
def test_load_missing_returns_empty(tmp_ledger):
    assert ledger.load_records() == []
    assert ledger.imported_keys() == set()


def test_load_legacy_string_array(tmp_ledger):
    """旧格式纯字符串数组 → 归一成 record_id-only 记录，键回落 record_id。"""
    _write_raw(tmp_ledger, ["tok:2", "tok:3"])
    recs = ledger.load_records()
    assert [r["record_id"] for r in recs] == ["tok:2", "tok:3"]
    assert all(r["doc_token"] == "" for r in recs)
    assert ledger.imported_keys() == {"tok:2", "tok:3"}


def test_mark_and_dedupe_by_key(tmp_ledger):
    ledger.mark_imported({"record_id": "t:1", "doc_token": "TOK", "name": "Foo"})
    # 同 doc_token 不同行 → 同键，不重复登记
    ledger.mark_imported({"record_id": "t:5", "doc_token": "TOK", "name": "Foo"})
    ledger.mark_imported({"record_id": "t:2", "doc_token": "TOK2", "name": "Bar"})
    assert ledger.imported_keys() == {"TOK", "TOK2"}
    assert len(ledger.load_records()) == 2


def test_mark_empty_key_noop(tmp_ledger):
    ledger.mark_imported({})
    assert not tmp_ledger.exists()


# ── 按项目反删（C 逻辑）───────────────────────────────────────────────────────
def test_remove_by_doc_token(tmp_ledger):
    ledger.mark_imported({"record_id": "t:1", "doc_token": "TOK", "name": "Foo"})
    ledger.mark_imported({"record_id": "t:2", "doc_token": "TOK2", "name": "Bar"})
    assert ledger.remove_for_project({"doc_token": "TOK"}) == 1
    assert ledger.imported_keys() == {"TOK2"}


def test_remove_no_match_leaves_ledger(tmp_ledger):
    ledger.mark_imported({"record_id": "t:1", "doc_token": "TOK"})
    assert ledger.remove_for_project({"doc_token": "NOPE"}) == 0
    assert ledger.imported_keys() == {"TOK"}


def test_remove_empty_feishu_noop(tmp_ledger):
    ledger.mark_imported({"record_id": "t:1", "doc_token": "TOK"})
    assert ledger.remove_for_project({}) == 0
    assert ledger.remove_for_project("x") == 0


def test_remove_dupe_name_narrowed_by_record_id(tmp_ledger):
    """两个同英文名产品（无 token/包名）→ 同键 'foo'；带 record_id 时只删对上的那条。"""
    _write_raw(tmp_ledger, [
        {"record_id": "t:3", "doc_token": "", "package_name": "", "name": "Foo"},
        {"record_id": "t:7", "doc_token": "", "package_name": "", "name": "Foo"},
    ])
    removed = ledger.remove_for_project({"name": "Foo", "record_id": "t:7"})
    assert removed == 1
    left = ledger.load_records()
    assert [r["record_id"] for r in left] == ["t:3"]


def test_remove_dupe_name_without_record_id_removes_all(tmp_ledger):
    """同键多条、且未提供 record_id 收窄 → 全删（回退 A 行为）。"""
    _write_raw(tmp_ledger, [
        {"record_id": "t:3", "doc_token": "", "package_name": "", "name": "Foo"},
        {"record_id": "t:7", "doc_token": "", "package_name": "", "name": "Foo"},
    ])
    assert ledger.remove_for_project({"name": "Foo"}) == 2
    assert ledger.load_records() == []


def test_load_corrupt_returns_empty(tmp_ledger):
    tmp_ledger.parent.mkdir(parents=True, exist_ok=True)
    tmp_ledger.write_text("not json", encoding="utf-8")
    assert ledger.load_records() == []


# ── 并发写安全（模块锁保证 mark_imported 不丢记录）──────────────────────────────
def test_concurrent_mark_imported_no_loss(tmp_ledger):
    """多线程并发 mark_imported 各自不同键，最终台账不丢任何一条。

    无锁时「读全量→查重→append→写回」会相互覆盖，并发 N 条常只剩少数几条；
    _LEDGER_LOCK 把读-改-写串行化后，N 条应全部落盘。
    """
    import threading

    n = 30
    entries = [{"doc_token": f"TOK{i}", "record_id": f"t:{i}"} for i in range(n)]
    barrier = threading.Barrier(n)

    def _work(entry):
        barrier.wait()  # 尽量让 N 线程同时冲进读-改-写
        ledger.mark_imported(entry)

    threads = [threading.Thread(target=_work, args=(e,)) for e in entries]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    keys = ledger.imported_keys()
    assert keys == {f"TOK{i}" for i in range(n)}
