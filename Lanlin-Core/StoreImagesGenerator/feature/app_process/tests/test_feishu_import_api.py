"""飞书手动导入接口测试（POST /api/feishu_import + GET /api/feishu_import/status）。

用 Flask test client + monkeypatch feishu_import.run / feishu_import_scheduler._report
覆盖：
- 触发后状态从 running → 完成，回显 run() 汇总 result
- 单飞：running 期间再次触发返回 409
- run() 抛异常时状态落 error，不影响进程

全程无真实飞书网络请求。
"""
from __future__ import annotations

import threading
import time

import app as appmod
from scripts import feishu_import
from core import feishu_import_scheduler


def _reset_state():
    """把进程内单飞状态清回初始，避免用例间串扰。"""
    with appmod._FEISHU_IMPORT_LOCK:
        appmod._FEISHU_IMPORT_STATE.update(
            running=False, started_at=None, finished_at=None, result=None, error=None
        )


def _wait_not_running(client, timeout=5.0):
    """轮询状态接口直到 running=False，返回最终 status body。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        st = client.get("/api/feishu_import/status").get_json()
        if not st["running"]:
            return st
        time.sleep(0.02)
    raise AssertionError("导入迟迟未结束（可能线程卡住）")


def test_feishu_import_success(monkeypatch):
    """触发成功：完成后 result 回显 run() 汇总，报告被调用一次。"""
    _reset_state()
    fake_stats = {"new": 2, "skipped": 1, "failed": 0, "new_pids": ["a", "b"],
                  "batch_job_id": "job123"}

    def _fake_run(**kw):
        # 模拟 run() 通过 on_progress 回调推进度，验证 Web 层把它落进 state.progress。
        cb = kw.get("on_progress")
        if cb:
            cb({"phase": "processing", "total": 2, "done": 1, "new": 1,
                "failed": 0, "slogan_skipped": 0, "last": "✅ 「A」"})
        return fake_stats

    monkeypatch.setattr(feishu_import, "run", _fake_run)
    called = {"report": 0}
    monkeypatch.setattr(feishu_import_scheduler, "_report",
                        lambda stats: called.__setitem__("report", called["report"] + 1))

    c = appmod.app.test_client()
    r = c.post("/api/feishu_import")
    assert r.status_code == 200
    assert r.get_json()["running"] is True

    st = _wait_not_running(c)
    assert st["running"] is False
    assert st["error"] is None
    assert st["result"] == fake_stats
    assert st["finished_at"] is not None
    assert called["report"] == 1
    # 进度快照被落进 state：最后一次回调的 processing 明细可读。
    assert st["progress"] is not None
    assert st["progress"]["phase"] == "processing"
    assert st["progress"]["done"] == 1
    assert st["progress"]["total"] == 2


def test_feishu_import_single_flight(monkeypatch):
    """单飞：run 阻塞期间再次触发返回 409。"""
    _reset_state()
    gate = threading.Event()
    monkeypatch.setattr(feishu_import, "run", lambda **kw: (gate.wait(2), {"new": 0})[1])
    monkeypatch.setattr(feishu_import_scheduler, "_report", lambda stats: None)

    c = appmod.app.test_client()
    r1 = c.post("/api/feishu_import")
    assert r1.status_code == 200

    # 第一条还卡在 run() 里，第二次触发应被拒
    r2 = c.post("/api/feishu_import")
    assert r2.status_code == 409
    assert "正在进行" in r2.get_json()["error"]

    gate.set()  # 放行第一条，收尾
    _wait_not_running(c)


def test_feishu_import_run_error(monkeypatch):
    """run() 抛异常：状态落 error，running 归位，不 500。"""
    _reset_state()

    def _boom(**kw):
        raise RuntimeError("飞书鉴权失败")

    monkeypatch.setattr(feishu_import, "run", _boom)
    monkeypatch.setattr(feishu_import_scheduler, "_report", lambda stats: None)

    c = appmod.app.test_client()
    r = c.post("/api/feishu_import")
    assert r.status_code == 200

    st = _wait_not_running(c)
    assert st["running"] is False
    assert st["result"] is None
    assert "飞书鉴权失败" in st["error"]
