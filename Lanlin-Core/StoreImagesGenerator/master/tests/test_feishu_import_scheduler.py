"""core.feishu_import_scheduler 单测：报告格式化 / 报告落地 / 安全运行 + start 委托冒烟。

调度骨架（parse/seconds/loop/去重启动）已搬到 core/scheduler_base，由
tests/test_scheduler_base.py 覆盖，这里不再重复测。
全程不打真实飞书 / 不真跑导入：monkeypatch feishu_import.run、feishu_notify.send。
"""
import threading
from pathlib import Path

import pytest

from core import feishu_import_scheduler as sched
from core import feishu_notify
from scripts import feishu_import


@pytest.fixture(autouse=True)
def _reset_state(monkeypatch):
    """清掉 FEISHU_IMPORT_TIME / WERKZEUG_RUN_MAIN，默认桩掉 feishu_notify.send。

    避免任何用例误打真实飞书网络；需要观察发送内容的用例可自行再 monkeypatch 覆盖。
    """
    monkeypatch.delenv("FEISHU_IMPORT_TIME", raising=False)
    monkeypatch.delenv("WERKZEUG_RUN_MAIN", raising=False)
    monkeypatch.setattr(feishu_notify, "send", lambda text: True)
    yield


# ── _format_report ───────────────────────────────────────────────────────────

def test_format_report_with_failures():
    stats = {
        "new": 2, "skipped": 1, "failed": 1,
        "new_pids": ["p1", "p2"], "batch_job_id": "job-123",
        "failures": ["record=abc:3 名「X」：FeishuError: 无截图"],
    }
    text = sched._format_report(stats)
    assert "新建 2" in text and "跳过 1" in text and "失败 1" in text
    assert "job-123" in text
    assert "失败明细：" in text
    assert "无截图" in text


def test_format_report_no_failures_no_batch():
    stats = {
        "new": 0, "skipped": 5, "failed": 0,
        "new_pids": [], "batch_job_id": None, "failures": [],
    }
    text = sched._format_report(stats)
    assert "新建 0" in text and "跳过 5" in text
    assert "失败明细" not in text
    # 无 new、无 batch → 不出现「已触发」也不出现「未触发」提示
    assert "batch_job_id" not in text


def test_format_report_new_but_no_batch_shows_hint():
    stats = {
        "new": 1, "skipped": 0, "failed": 0,
        "new_pids": ["p1"], "batch_job_id": None, "failures": [],
    }
    text = sched._format_report(stats)
    assert "批量生成未触发" in text


def test_format_report_with_collage_pids():
    """collage_pids 非空时报告里逐条列出 pid + 模板 + batch_job_id。"""
    stats = {
        "new": 1, "skipped": 0, "failed": 0,
        "new_pids": ["p1"], "batch_job_id": None, "failures": [],
        "collage_pids": [
            {"pid": "p1", "template_id": "tmplA", "batch_job_id": "collage-job-1"},
        ],
    }
    text = sched._format_report(stats)
    assert "模板生成" in text
    assert "p1" in text and "tmplA" in text and "collage-job-1" in text


def test_format_report_no_collage_pids_no_mention():
    stats = {
        "new": 0, "skipped": 0, "failed": 0,
        "new_pids": [], "batch_job_id": None, "failures": [],
        "collage_pids": [],
    }
    text = sched._format_report(stats)
    assert "模板生成" not in text


# ── _report ──────────────────────────────────────────────────────────────────

def test_report_writes_log_and_pushes(monkeypatch, tmp_path):
    pushed = {}

    def fake_send(text):
        pushed["text"] = text
        return True

    log_file = tmp_path / "feishu_import.log"
    monkeypatch.setattr(sched, "_REPORT_LOG", log_file)
    monkeypatch.setattr(feishu_notify, "send", fake_send)

    stats = {"new": 1, "skipped": 0, "failed": 0,
             "new_pids": ["p1"], "batch_job_id": "job-9", "failures": []}
    sched._report(stats)

    assert log_file.exists()
    content = log_file.read_text(encoding="utf-8")
    assert "新建 1" in content and "job-9" in content
    assert "新建 1" in pushed["text"]


def test_report_push_returns_false_does_not_raise(monkeypatch, tmp_path):
    """feishu_notify.send 返回 False（如未配 webhook）时 _report 仍不抛、日志照写。"""
    monkeypatch.setattr(feishu_notify, "send", lambda text: False)
    log_file = tmp_path / "feishu_import.log"
    monkeypatch.setattr(sched, "_REPORT_LOG", log_file)
    stats = {"new": 0, "skipped": 0, "failed": 0,
             "new_pids": [], "batch_job_id": None, "failures": []}
    sched._report(stats)  # 不抛即通过
    assert log_file.exists()


# ── _safe_run ────────────────────────────────────────────────────────────────

def test_safe_run_ok_reports(monkeypatch):
    reported = {}
    sent = []

    def fake_run(*, dry_run, limit):
        # limit 值不在此断言（测试期可能被临时写死为 1），只校验非预演。
        assert dry_run is False
        return {"new": 1, "skipped": 0, "failed": 0,
                "new_pids": ["p1"], "batch_job_id": "j1", "failures": []}

    monkeypatch.setattr(feishu_import, "run", fake_run)
    monkeypatch.setattr(sched, "_report", lambda stats: reported.update(stats))
    monkeypatch.setattr(feishu_notify, "send", lambda text: sent.append(text))
    sched._safe_run()
    assert reported.get("new") == 1
    # 开始播报（完成播报在 _report 内，这里已被桩替换）
    assert len(sent) == 1 and "开始" in sent[0]


def test_safe_run_swallows_exception(monkeypatch):
    def boom(*, dry_run, limit):
        raise RuntimeError("飞书炸了")

    monkeypatch.setattr(feishu_import, "run", boom)
    # 异常被吞、不外传，循环可继续
    sched._safe_run()


def test_safe_run_report_failure_swallowed(monkeypatch):
    """run 成功但 _report 抛异常也不外传。"""
    monkeypatch.setattr(
        feishu_import, "run",
        lambda *, dry_run, limit: {"new": 0, "skipped": 0, "failed": 0,
                                   "new_pids": [], "batch_job_id": None, "failures": []},
    )

    def boom(stats):
        raise RuntimeError("报告炸了")

    monkeypatch.setattr(sched, "_report", boom)
    sched._safe_run()  # 不抛即通过


# ── start_scheduler（委托 scheduler_base 后的冒烟）───────────────────────────────

def test_start_scheduler_off_returns_false_no_thread(monkeypatch):
    monkeypatch.setenv("FEISHU_IMPORT_TIME", "off")
    before = threading.active_count()
    assert sched.start_scheduler() is False
    assert threading.active_count() == before


def test_start_scheduler_starts_once_then_dedup(monkeypatch):
    monkeypatch.setenv("FEISHU_IMPORT_TIME", "23:50")
    name = "feishu-import-scheduler"
    assert sched.start_scheduler() is True
    assert any(t.name == name and t.is_alive() for t in threading.enumerate())
    # 线程名去重：重复调用不再多起一个（幂等返回 False）
    assert sched.start_scheduler() is False
    assert sum(1 for t in threading.enumerate() if t.name == name) == 1


def test_app_main_does_not_start_feishu_import_scheduler():
    """Flask 启动守卫不再拉起飞书定时导入；导入只走 Web 手动触发 / CLI。"""
    src = Path(__file__).resolve().parent.parent.joinpath("app.py").read_text(
        encoding="utf-8"
    )
    main = src.rsplit('if __name__ == "__main__":', 1)[-1]
    assert "start_feishu_import_scheduler" not in main
    assert "feishu_import_scheduler" not in main
