"""scripts/feishu_import._process_row 「模板生成」选模板单测。

覆盖：B 列 use_template=True 且截图数够用（>= 可用模板中最小 need）时，
若 C 列 template_name 命中某模板（id 或 label）且该模板 need<=n_shots，优先用它；
template_name 为空 / 未命中 / 命中但截图不够，回落到从 collage_adapter.list_templates()
的可用模板里随机挑一个符合截图数的，写进 create_project 的
generation_engine/collage_template_id；截图不足、未标记、或无可用模板均回落
标准生成（generation_engine=None）。

全程不打真实飞书网络、不读真实模板文件：monkeypatch _fetch_screenshots /
slogan.generate / collage_adapter.list_templates / project_store.create_project /
mark_imported。
"""
from __future__ import annotations

import requests

from scripts import feishu_import


def _row(use_template: bool, template_name: str = "") -> dict:
    return {
        "record_id": "rec1", "name_hint": "TplApp", "zip_token": "zt",
        "doc_token": "dt", "package_name": "com.x", "docx_url": "",
        "use_template": use_template, "template_name": template_name,
    }


def _stub_common(monkeypatch, *, n_shots: int, titles: list[str]):
    monkeypatch.setattr(feishu_import, "_fetch_screenshots",
                        lambda token: [b"i"] * n_shots)
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: titles)
    captured = {}

    def _create(*args, **kwargs):
        captured["args"] = args
        captured["kwargs"] = kwargs
        return {"id": "pid-tpl"}

    monkeypatch.setattr(feishu_import.project_store, "create_project", _create)
    monkeypatch.setattr(feishu_import, "mark_imported", lambda feishu: None)
    return captured


def test_process_row_use_template_enough_screenshots_uses_collage_engine(monkeypatch):
    captured = _stub_common(monkeypatch, n_shots=4, titles=["A", "B", "C", "D"])
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplA", "need": 4}, {"id": "tmplB", "need": 4}],
    )
    monkeypatch.setattr(feishu_import.random, "choice", lambda seq: seq[0])

    result = feishu_import._process_row(_row(True), dry_run=False)

    assert result["status"] == "new"
    assert result["generation_engine"] == "collage"
    assert result["collage_template_id"] == "tmplA"
    assert captured["kwargs"]["generation_engine"] == "collage"
    assert captured["kwargs"]["collage_template_id"] == "tmplA"


def test_process_row_use_template_not_enough_screenshots_falls_back(monkeypatch):
    captured = _stub_common(monkeypatch, n_shots=3, titles=["A", "B", "C"])
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplA", "need": 4}],
    )

    result = feishu_import._process_row(_row(True), dry_run=False)

    assert result["status"] == "new"
    assert result["generation_engine"] is None
    assert result["collage_template_id"] is None
    assert captured["kwargs"]["generation_engine"] is None
    assert captured["kwargs"]["collage_template_id"] is None


def test_process_row_use_template_false_skips_template_lookup(monkeypatch):
    captured = _stub_common(monkeypatch, n_shots=4, titles=["A", "B", "C", "D"])

    def _boom():
        raise AssertionError("use_template=False 时不该查模板列表")

    monkeypatch.setattr(feishu_import.collage_adapter, "list_templates", _boom)

    result = feishu_import._process_row(_row(False), dry_run=False)

    assert result["generation_engine"] is None
    assert captured["kwargs"]["generation_engine"] is None


# ── _pick_collage_template：C 列指定名称的匹配 / 回退逻辑 ────────────────────

def test_pick_collage_template_matches_by_id(monkeypatch):
    """template_name 命中某模板 id 且 need<=n_shots：直接采用，不随机。"""
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplA", "need": 4}, {"id": "tmplB", "need": 4}],
    )
    monkeypatch.setattr(feishu_import.random, "choice",
                        lambda seq: (_ for _ in ()).throw(AssertionError("命中 id 不该走随机")))

    assert feishu_import._pick_collage_template(4, "tmplB") == "tmplB"


def test_pick_collage_template_matches_by_label(monkeypatch):
    """id 未命中，退而按 label（去首尾空白）精确匹配。"""
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "pink-journal", "label": "粉色日志五格", "need": 4}],
    )

    assert feishu_import._pick_collage_template(4, "  粉色日志五格  ") == "pink-journal"


def test_pick_collage_template_name_not_found_falls_back_to_random(monkeypatch):
    """template_name 未命中任何模板 id/label：回落随机（不报错、不放弃模板生成）。"""
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplA", "need": 4}],
    )
    monkeypatch.setattr(feishu_import.random, "choice", lambda seq: seq[0])

    assert feishu_import._pick_collage_template(4, "不存在的模板") == "tmplA"


def test_pick_collage_template_name_matched_but_not_enough_shots_falls_back(monkeypatch):
    """template_name 命中但该模板 need>n_shots：视为无效，回落随机挑截图够用的。"""
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplBig", "need": 10}, {"id": "tmplSmall", "need": 3}],
    )
    monkeypatch.setattr(feishu_import.random, "choice", lambda seq: seq[0])

    assert feishu_import._pick_collage_template(3, "tmplBig") == "tmplSmall"


def test_pick_collage_template_blank_name_uses_random(monkeypatch):
    """template_name 为空串：直接走既有随机逻辑（改造前行为不变）。"""
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplA", "need": 4}],
    )
    monkeypatch.setattr(feishu_import.random, "choice", lambda seq: seq[0])

    assert feishu_import._pick_collage_template(4, "") == "tmplA"


def test_process_row_use_template_name_specified_uses_it(monkeypatch):
    """C 列指定了 template_name 且命中、截图够用：_process_row 直接采用该模板，
    不落到随机（random.choice 被调用即失败）。"""
    captured = _stub_common(monkeypatch, n_shots=4, titles=["A", "B", "C", "D"])
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplA", "need": 4}, {"id": "tmplB", "need": 4}],
    )
    monkeypatch.setattr(feishu_import.random, "choice",
                        lambda seq: (_ for _ in ()).throw(AssertionError("指定命中不该走随机")))

    result = feishu_import._process_row(_row(True, template_name="tmplB"), dry_run=False)

    assert result["status"] == "new"
    assert result["collage_template_id"] == "tmplB"
    assert captured["kwargs"]["collage_template_id"] == "tmplB"


def test_process_row_use_template_no_eligible_template_falls_back(monkeypatch):
    captured = _stub_common(monkeypatch, n_shots=5, titles=["A", "B", "C", "D", "E"])
    monkeypatch.setattr(
        feishu_import.collage_adapter, "list_templates",
        lambda: [{"id": "tmplBig", "need": 10}],
    )

    result = feishu_import._process_row(_row(True), dry_run=False)

    assert result["generation_engine"] is None
    assert result["collage_template_id"] is None
    assert captured["kwargs"]["generation_engine"] is None


# ── _trigger_collage_generate：单个模板生成项目的触发调用 ────────────────────

class _FakeResponse:
    def __init__(self, payload: dict):
        self._payload = payload

    def json(self):
        return self._payload


def test_trigger_collage_generate_posts_engine_and_template(monkeypatch):
    """POST /api/batch_generate 带 engine=collage + 该项目随机抽中的 template_id，
    source_pages 固定前 4 张；成功返回 batch_job_id。"""
    captured = {}

    def _fake_post(url, json=None, timeout=None):
        captured["url"] = url
        captured["json"] = json
        return _FakeResponse({"batch_job_id": "collage-job-1"})

    monkeypatch.setattr(feishu_import.requests, "post", _fake_post)

    job_id = feishu_import._trigger_collage_generate("pid-1", "tmplA")

    assert job_id == "collage-job-1"
    assert captured["url"] == f"{feishu_import.SERVICE_BASE_URL}/api/batch_generate"
    assert captured["json"]["project_ids"] == ["pid-1"]
    assert captured["json"]["engine"] == "collage"
    assert captured["json"]["collage"]["template_id"] == "tmplA"
    assert captured["json"]["collage"]["source_pages"] == [1, 2, 3, 4]


def test_feishu_import_triggers_one_variant_by_default(monkeypatch):
    """飞书导入触发生成时，标准生成与模板生成都只请求 1 套。"""
    captured = []

    def _fake_post(url, json=None, timeout=None):
        captured.append(json)
        return _FakeResponse({"batch_job_id": "job-1"})

    monkeypatch.setattr(feishu_import.requests, "post", _fake_post)

    assert feishu_import._trigger_batch_generate(["pid-a"]) == "job-1"
    assert feishu_import._trigger_collage_generate("pid-b", "tmplA") == "job-1"
    assert [body["variants"] for body in captured] == [1, 1]


def test_trigger_collage_generate_connection_error_returns_none(monkeypatch):
    """连不上本地服务：告警但不抛异常，返回 None（不让导入失败）。"""
    def _boom(url, json=None, timeout=None):
        raise requests.exceptions.ConnectionError("no service")

    monkeypatch.setattr(feishu_import.requests, "post", _boom)

    assert feishu_import._trigger_collage_generate("pid-1", "tmplA") is None


# ── run()：模板生成 pid 与标准生成 pid 分别触发 ──────────────────────────────

def test_run_routes_collage_and_standard_pids_to_separate_triggers(monkeypatch):
    """同一批导入里，模板生成的 pid 单独逐个触发 collage 生成，标准生成的 pid
    仍走原有的一次性批量触发；两条互不影响，new_pids 仍含全部新建 pid。"""
    row_collage = {
        "record_id": "rec1", "name_hint": "TplApp", "zip_token": "zt1",
        "doc_token": "dt1", "package_name": "com.a", "docx_url": "",
        "use_template": True,
    }
    row_standard = {
        "record_id": "rec2", "name_hint": "StdApp", "zip_token": "zt2",
        "doc_token": "dt2", "package_name": "com.b", "docx_url": "",
        "use_template": False,
    }
    monkeypatch.setattr(feishu_import, "list_rows_from_sheet",
                        lambda: [row_collage, row_standard])
    monkeypatch.setattr(feishu_import, "imported_keys", lambda: set())
    monkeypatch.setattr(
        feishu_import, "_fetch_screenshots",
        lambda token: [b"i"] * (4 if token == "zt1" else 2),
    )
    monkeypatch.setattr(feishu_import.slogan, "generate",
                        lambda desc, shots, n: ["A"] * n)
    monkeypatch.setattr(feishu_import.collage_adapter, "list_templates",
                        lambda: [{"id": "tmplA", "need": 4}])

    created_ids = iter(["pid-collage", "pid-standard"])
    monkeypatch.setattr(feishu_import.project_store, "create_project",
                        lambda *a, **k: {"id": next(created_ids)})
    monkeypatch.setattr(feishu_import, "mark_imported", lambda feishu: None)

    standard_calls = []
    collage_calls = []
    monkeypatch.setattr(
        feishu_import, "_trigger_batch_generate",
        lambda pids: standard_calls.append(list(pids)) or "std-job",
    )
    monkeypatch.setattr(
        feishu_import, "_trigger_collage_generate",
        lambda pid, tid: collage_calls.append((pid, tid)) or "collage-job",
    )

    summary = feishu_import.run()

    assert standard_calls == [["pid-standard"]]
    assert collage_calls == [("pid-collage", "tmplA")]
    assert summary["batch_job_id"] == "std-job"
    assert summary["collage_pids"] == [
        {"pid": "pid-collage", "template_id": "tmplA", "batch_job_id": "collage-job"},
    ]
    assert set(summary["new_pids"]) == {"pid-collage", "pid-standard"}


def test_run_dry_run_never_triggers_collage(monkeypatch):
    """dry-run：不建项目、不触发任何一种生成（包括模板生成）。"""
    row_collage = {
        "record_id": "rec1", "name_hint": "TplApp", "zip_token": "zt1",
        "doc_token": "dt1", "package_name": "com.a", "docx_url": "",
        "use_template": True,
    }
    monkeypatch.setattr(feishu_import, "list_rows_from_sheet", lambda: [row_collage])
    monkeypatch.setattr(feishu_import, "imported_keys", lambda: set())
    monkeypatch.setattr(feishu_import, "_fetch_screenshots", lambda token: [b"i"] * 4)

    def _boom(*a, **k):
        raise AssertionError("dry-run 不该触发任何生成")

    monkeypatch.setattr(feishu_import, "_trigger_batch_generate", _boom)
    monkeypatch.setattr(feishu_import, "_trigger_collage_generate", _boom)

    summary = feishu_import.run(dry_run=True)
    assert summary["collage_pids"] == []
