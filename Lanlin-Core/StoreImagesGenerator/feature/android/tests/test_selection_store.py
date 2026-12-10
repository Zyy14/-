from __future__ import annotations

from datetime import date

import pytest

import config
from core.project_store import (
    load_selection,
    save_selection,
    set_review,
    clear_selection,
    list_selections,
    _selection_store_path,
)


@pytest.fixture
def tmp_outputs(tmp_path, monkeypatch):
    """把 OUTPUT_DIR 指向临时目录，隔离选套落盘。"""
    root = tmp_path / "outputs"
    root.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", root)
    return root


def test_save_load_roundtrip(tmp_outputs):
    """save→load 往返：字段一致、done=True、confirmed_at 存在。"""
    saved = save_selection("app1", "20260706_101530123456", 2, submit_date="2026-07-06")
    assert saved["batch"] == "20260706_101530123456"
    assert saved["variant"] == 2
    assert saved["submit_date"] == "2026-07-06"
    assert saved["done"] is True
    assert saved["confirmed_at"]

    loaded = load_selection("app1")
    assert loaded == saved
    assert _selection_store_path("app1").exists()


def test_save_default_submit_date_is_today(tmp_outputs):
    """缺省 submit_date 时写入当天日期。"""
    saved = save_selection("app2", "b1", 1)
    assert saved["submit_date"] == date.today().isoformat()
    assert load_selection("app2")["submit_date"] == date.today().isoformat()


def test_load_missing_returns_none(tmp_outputs):
    """文件不存在返回 None，不抛异常。"""
    assert load_selection("nope") is None


def test_load_corrupt_returns_none(tmp_outputs):
    """损坏 JSON 返回 None，不抛异常。"""
    path = _selection_store_path("bad")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("{ not json", encoding="utf-8")
    assert load_selection("bad") is None


def test_clear_selection(tmp_outputs):
    """clear 后 load 返回 None；文件不存在也返回 True。"""
    save_selection("app3", "b1", 1)
    assert load_selection("app3") is not None
    assert clear_selection("app3") is True
    assert load_selection("app3") is None
    # 再清一次（文件已不存在）仍成功
    assert clear_selection("app3") is True


def test_list_selections_only_done_with_product_id(tmp_outputs):
    """list_selections 只收 done:true 的条目，且每条带 product_id，按 submit_date 倒序。"""
    save_selection("appA", "b1", 1, submit_date="2026-07-04")
    save_selection("appB", "b2", 2, submit_date="2026-07-06")
    save_selection("appC", "b3", 3, submit_date="2026-07-05")

    # 手动写一条 done=False 的记录，不应被收
    import json
    path = _selection_store_path("appOff")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps({"batch": "b", "variant": 0, "submit_date": "2026-07-07", "done": False}),
        encoding="utf-8",
    )
    # 一个没有 selection.json 的目录也不应报错
    (tmp_outputs / "appNone").mkdir()

    sels = list_selections()
    pids = [s["product_id"] for s in sels]
    assert pids == ["appB", "appC", "appA"]  # submit_date 倒序
    assert all(s.get("done") for s in sels)
    assert "appOff" not in pids
    assert "appNone" not in pids


# ---- review 贯通（plan 110）----

_REVIEW = {
    "status": "approved",
    "raw": "已过审",
    "synced_at": "2026-07-13T10:00:00",
    "source": "feishu",
}


def test_save_selection_preserves_review_on_reselect(tmp_outputs):
    """重选（换 batch/variant）后 review 应保留。"""
    save_selection("appR", "b1", 1)
    assert set_review("appR", dict(_REVIEW)) is not None
    # 重新确认另一套
    saved = save_selection("appR", "b2", 3)
    assert saved["batch"] == "b2"
    assert saved["variant"] == 3
    assert saved["review"] == _REVIEW
    assert load_selection("appR")["review"] == _REVIEW


def test_save_selection_no_review_when_none_existing(tmp_outputs):
    """无旧 review 时新记录不含 review 键。"""
    saved = save_selection("appNoR", "b1", 1)
    assert "review" not in saved


def test_set_review_no_selection_returns_none(tmp_outputs):
    """无 selection.json 时 set_review 返回 None、不建空文件。"""
    assert set_review("ghost", dict(_REVIEW)) is None
    assert not _selection_store_path("ghost").exists()


def test_set_review_writes_and_readback(tmp_outputs):
    """有 selection 时 set_review 写入并可回读。"""
    save_selection("appSR", "b1", 1)
    rec = set_review("appSR", dict(_REVIEW))
    assert rec is not None
    assert rec["review"] == _REVIEW
    assert rec["batch"] == "b1"
    assert load_selection("appSR")["review"] == _REVIEW


def test_clear_selection_preserves_review(tmp_outputs):
    """撤销时有 review 则保留 review、文件仍在，选定字段被清。"""
    save_selection("appCR", "b1", 1)
    set_review("appCR", dict(_REVIEW))
    assert clear_selection("appCR") is True
    assert _selection_store_path("appCR").exists()
    rec = load_selection("appCR")
    assert rec["review"] == _REVIEW
    assert "batch" not in rec
    assert not rec.get("done")


def test_clear_selection_no_review_deletes_file(tmp_outputs):
    """撤销时无 review 则整份删除文件。"""
    save_selection("appCN", "b1", 1)
    assert clear_selection("appCN") is True
    assert not _selection_store_path("appCN").exists()
    assert load_selection("appCN") is None


def test_load_selection_passes_review_through(tmp_outputs):
    """load_selection 原样带出 review。"""
    save_selection("appLR", "b1", 1)
    set_review("appLR", dict(_REVIEW))
    loaded = load_selection("appLR")
    assert loaded["review"] == _REVIEW
