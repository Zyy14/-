"""scripts/feishu_import 空标题跳过 + 飞书播报单测。

覆盖两块逻辑：
- _empty_titles 纯函数：空串 / 空白 / None 判空，返回 1 基页序号。
- run(): slogan 有任一空标题时整行跳过（不建项目、不记台账），跑完统一调
  feishu_notify.send 播报被跳过的行一次；全部达标正常建项目、不播报；dry-run 不发。

全程不打真实飞书 / 不读飞书表 / 不落盘：monkeypatch 数据源、建项目、台账、通知。
"""
import pytest

from scripts import feishu_import
from core import feishu_notify


# ── _empty_titles 纯函数 ──────────────────────────────────────────────────────

def test_empty_titles_detects_blank_and_none():
    titles = ["Elevate Daily Focus", "", "   ", None, "Refine Your Flow"]
    # 第 2、3、4 页空（1 基）
    assert feishu_import._empty_titles(titles) == [2, 3, 4]


def test_empty_titles_all_present():
    assert feishu_import._empty_titles(["A B C", "D E F"]) == []


def test_empty_titles_empty_input():
    assert feishu_import._empty_titles([]) == []
    assert feishu_import._empty_titles(None) == []


# ── run() 空标题跳过 + 播报 ───────────────────────────────────────────────────

@pytest.fixture
def _stub_pipeline(monkeypatch):
    """桩掉 run 的外部依赖，只留 slogan.generate 由各用例决定标题。

    返回 dict：sent=飞书播报文本列表，created=create_project 调用次数，
    marked=mark_imported 调用次数。用于断言「跳过时不建项目、不记台账」。
    """
    # 单行数据源：一条待处理行
    row = {"record_id": "rec1", "name_hint": "TestApp", "zip_token": "zt",
           "doc_token": "dt", "package_name": "com.x", "docx_url": ""}
    monkeypatch.setattr(feishu_import, "list_rows_from_sheet", lambda: [row])
    monkeypatch.setattr(feishu_import, "imported_keys", lambda: set())
    monkeypatch.setattr(feishu_import, "_fetch_screenshots",
                        lambda token: [b"img1", b"img2", b"img3"])

    tracker = {"sent": [], "created": 0, "marked": 0}

    def _create(*a, **k):
        tracker["created"] += 1
        return {"id": "pid-1"}

    monkeypatch.setattr(feishu_import.project_store, "create_project", _create)
    monkeypatch.setattr(feishu_import, "mark_imported",
                        lambda feishu: tracker.__setitem__("marked", tracker["marked"] + 1))
    monkeypatch.setattr(feishu_import, "_trigger_batch_generate", lambda pids: None)
    monkeypatch.setattr(feishu_notify, "send",
                        lambda text: tracker["sent"].append(text) or True)
    return tracker


def test_run_skips_and_notifies_on_empty_title(monkeypatch, _stub_pipeline):
    # slogan 第 2 页空 → 整行跳过：不建项目、不记台账，跑完播报一次。
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: ["A B C", "", "D E F"])
    summary = feishu_import.run()
    assert _stub_pipeline["created"] == 0
    assert _stub_pipeline["marked"] == 0
    assert len(_stub_pipeline["sent"]) == 1
    assert "跳过" in _stub_pipeline["sent"][0]
    assert "第2页" in _stub_pipeline["sent"][0]
    assert summary["slogan_skipped"] == 1
    assert summary["new"] == 0
    assert summary["new_pids"] == []
    assert summary["slogan_skips"]


def test_run_builds_and_no_notify_when_all_titles_present(monkeypatch, _stub_pipeline):
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: ["A B C", "D E F", "G H I"])
    summary = feishu_import.run()
    assert _stub_pipeline["created"] == 1
    assert _stub_pipeline["marked"] == 1
    assert _stub_pipeline["sent"] == []
    assert summary["new"] == 1
    assert summary["slogan_skipped"] == 0
    assert summary["slogan_skips"] == []


def test_run_emits_progress_phases(monkeypatch, _stub_pipeline):
    """on_progress 按 reading → processing(逐行) → done 顺序回调，计数随行推进。"""
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: ["A B C", "D E F", "G H I"])
    events = []
    feishu_import.run(on_progress=lambda p: events.append(p))

    phases = [e["phase"] for e in events]
    assert phases[0] == "reading"
    assert "processing" in phases
    assert phases[-1] == "done"

    # 处理阶段：至少一条 done=total=1（单行数据源），且带最近简报 last。
    proc = [e for e in events if e["phase"] == "processing" and e.get("total")]
    assert proc, "缺少带 total 的 processing 进度"
    last_proc = proc[-1]
    assert last_proc["total"] == 1
    assert last_proc["done"] == 1
    assert last_proc["new"] == 1
    assert "last" in last_proc

    done_ev = events[-1]
    assert done_ev["done"] == done_ev["total"] == 1


def test_run_progress_callback_error_does_not_break(monkeypatch, _stub_pipeline):
    """进度回调抛异常被吞，导入照常完成（回调是旁路）。"""
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: ["A B C", "D E F", "G H I"])

    def _boom(p):
        raise RuntimeError("回调炸了")

    summary = feishu_import.run(on_progress=_boom)
    assert summary["new"] == 1  # 回调失败不影响导入结果


def test_run_dry_run_never_notifies(monkeypatch, _stub_pipeline):
    # dry-run 不调 slogan、不发通知
    called = {"gen": False}

    def _boom(*a, **k):
        called["gen"] = True
        return []

    monkeypatch.setattr(feishu_import.slogan, "generate", _boom)
    feishu_import.run(dry_run=True)
    assert called["gen"] is False
    assert _stub_pipeline["sent"] == []


# ── _process_row 行级跳过语义 ─────────────────────────────────────────────────

def test_process_row_skips_and_does_not_persist(monkeypatch):
    """slogan 有空标题 → 返回 slogan_skipped，且不调 create_project / mark_imported。"""
    row = {"record_id": "rec9", "name_hint": "SkipApp", "zip_token": "zt",
           "doc_token": "dt", "package_name": "com.y", "docx_url": ""}
    monkeypatch.setattr(feishu_import, "_fetch_screenshots",
                        lambda token: [b"i1", b"i2"])
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: ["Only One", ""])

    created = {"n": 0}
    marked = {"n": 0}
    monkeypatch.setattr(feishu_import.project_store, "create_project",
                        lambda *a, **k: created.__setitem__("n", created["n"] + 1))
    monkeypatch.setattr(feishu_import, "mark_imported",
                        lambda feishu: marked.__setitem__("n", marked["n"] + 1))

    result = feishu_import._process_row(row, dry_run=False)
    assert result["status"] == "slogan_skipped"
    assert result["empty_title_pages"] == [2]
    assert created["n"] == 0
    assert marked["n"] == 0


def test_process_row_builds_when_titles_all_present(monkeypatch):
    """所有标题非空 → 正常建项目、记台账，返回 new。"""
    row = {"record_id": "rec8", "name_hint": "OkApp", "zip_token": "zt",
           "doc_token": "dt", "package_name": "com.z", "docx_url": ""}
    monkeypatch.setattr(feishu_import, "_fetch_screenshots",
                        lambda token: [b"i1", b"i2"])
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: ["A B C", "D E F"])
    monkeypatch.setattr(feishu_import.project_store, "create_project",
                        lambda *a, **k: {"id": "pid-ok"})
    monkeypatch.setattr(feishu_import, "mark_imported", lambda feishu: None)

    result = feishu_import._process_row(row, dry_run=False)
    assert result["status"] == "new"
    assert result["pid"] == "pid-ok"
