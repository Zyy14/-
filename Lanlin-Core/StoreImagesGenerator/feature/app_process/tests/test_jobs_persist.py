"""JOBS 落盘持久化 + 启动恢复 单元测试（plan 130）。

脱离 Flask，直接测 app.py 里的 _persist_jobs* / _restore_jobs 函数；
用 tmp_path monkeypatch app._JOBS_STORE，隔离真实 outputs/jobs/jobs.json。
"""

from __future__ import annotations

import json

import app as app_module


def _reset_jobs():
    """清空内存 JOBS + 节流状态，保证各用例互不污染。"""
    app_module.JOBS.clear()
    app_module._jobs_dirty = False
    app_module._jobs_last_persist = 0.0


def _use_tmp_store(tmp_path, monkeypatch):
    """把落盘路径指到 tmp，返回该路径。"""
    store = tmp_path / "jobs" / "jobs.json"
    monkeypatch.setattr(app_module, "_JOBS_STORE", store)
    return store


def test_persist_and_restore_roundtrip(tmp_path, monkeypatch):
    """done 任务原样回来；running 任务被改判 interrupted 并补 finished_at。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()

    app_module.JOBS["a"] = {
        "id": "a", "kind": "batch", "status": "done",
        "finished_at": 111.0, "total": 4, "done": 4,
    }
    app_module.JOBS["b"] = {
        "id": "b", "kind": "batch", "status": "running",
        "total": 4, "done": 1, "current": {"name": "x", "done": 1, "total": 4},
    }
    app_module._persist_jobs_now()

    # 清空内存，模拟进程重启。
    app_module.JOBS.clear()
    app_module._restore_jobs()

    assert app_module.JOBS["a"]["status"] == "done"
    assert app_module.JOBS["a"]["finished_at"] == 111.0
    b = app_module.JOBS["b"]
    assert b["status"] == "interrupted"
    assert b["current"] is None
    assert b.get("finished_at")  # 补了完成时间


def test_persist_keeps_private_params(tmp_path, monkeypatch):
    """_ 私有生成参数（续跑要用）落盘后能被 restore 读回。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()

    app_module.JOBS["a"] = {
        "id": "a", "kind": "batch", "status": "done", "finished_at": 1.0,
        "_variants": 3, "_model": "m1", "_color_family": "navy",
        "_text_style": "22", "_font_id": "f1", "_frame_style": "auto",
        "_grade": 8,
    }
    app_module._persist_jobs_now()
    app_module.JOBS.clear()
    app_module._restore_jobs()

    a = app_module.JOBS["a"]
    assert a["_variants"] == 3
    assert a["_model"] == "m1"
    assert a["_color_family"] == "navy"
    assert a["_text_style"] == "22"
    assert a["_grade"] == 8


def test_persist_keeps_private_params_but_drops_stop_event(tmp_path, monkeypatch):
    """预留：_stop_event 这类运行时对象不落盘（避免不可序列化）。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()

    app_module.JOBS["a"] = {
        "id": "a", "kind": "batch", "status": "done", "finished_at": 1.0,
        "_variants": 2, "_stop_event": object(),
    }
    app_module._persist_jobs_now()

    raw = json.loads(app_module._JOBS_STORE.read_text(encoding="utf-8"))
    assert raw["a"]["_variants"] == 2
    assert "_stop_event" not in raw["a"]


def test_persist_throttle(tmp_path, monkeypatch):
    """连续多次 _persist_jobs(force=False) 在时间窗内只真正写盘一次。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()

    calls = {"n": 0}
    real_now = app_module._persist_jobs_now

    def _counting_now():
        calls["n"] += 1
        real_now()

    monkeypatch.setattr(app_module, "_persist_jobs_now", _counting_now)
    # 冻结时间：同一时刻连续调用，只有首次真正写盘。
    monkeypatch.setattr(app_module.time, "monotonic", lambda: 1000.0)

    app_module.JOBS["a"] = {"id": "a", "status": "running"}
    app_module._jobs_last_persist = 0.0  # 首次距上次很久 → 写
    app_module._persist_jobs()   # 写（第 1 次）
    app_module._persist_jobs()   # 时间窗内 → 不写
    app_module._persist_jobs()   # 时间窗内 → 不写
    assert calls["n"] == 1
    assert app_module._jobs_dirty is True  # 后续调用置脏但未落盘

    # force 无视时间窗，一定写。
    app_module._persist_jobs(force=True)
    assert calls["n"] == 2
    assert app_module._jobs_dirty is False


def test_restore_missing_file(tmp_path, monkeypatch):
    """文件不存在 → 不抛、JOBS 保持空。"""
    _use_tmp_store(tmp_path, monkeypatch)  # tmp 下 jobs.json 尚不存在
    _reset_jobs()

    app_module._restore_jobs()  # 不应抛
    assert app_module.JOBS == {}


def test_restore_bad_json(tmp_path, monkeypatch):
    """解析失败 → 不抛、视作空历史。"""
    store = _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text("{ not json", encoding="utf-8")

    app_module._restore_jobs()
    assert app_module.JOBS == {}


def test_restore_respects_max_jobs(tmp_path, monkeypatch):
    """灌回超过 _MAX_JOBS 条 → 裁剪到上限。"""
    store = _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()
    monkeypatch.setattr(app_module, "_MAX_JOBS", 5)

    data = {}
    for i in range(12):
        data[f"j{i}"] = {
            "id": f"j{i}", "kind": "batch", "status": "done",
            "finished_at": float(i),
        }
    store.parent.mkdir(parents=True, exist_ok=True)
    store.write_text(json.dumps(data), encoding="utf-8")

    app_module._restore_jobs()
    assert len(app_module.JOBS) == 5
    # 保留的是 finished_at 最大的 5 个（最新），最旧的被淘汰。
    kept = sorted(int(k[1:]) for k in app_module.JOBS)
    assert kept == [7, 8, 9, 10, 11]


# ---------------------------------------------------------------------------
# Logo 任务特定：序列化跳过不可 JSON 化的运行时对象、部分失败状态正确持久化
# ---------------------------------------------------------------------------

def test_persist_logo_job_drops_non_serializable(tmp_path, monkeypatch):
    """logo 任务的 _cancel_event (threading.Event) 不可 JSON 化 → _jsonable 跳过它。"""
    import threading
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()

    app_module.JOBS["logo1"] = {
        "id": "logo1", "kind": "logo", "status": "running",
        "total": 2, "done": 0,
        "_logo_items": [{"project_id": "p1", "variant": 1}],
        "_cancel_event": threading.Event(),  # 不可序列化
    }
    app_module._persist_jobs_now()

    raw = json.loads(app_module._JOBS_STORE.read_text(encoding="utf-8"))
    assert raw["logo1"]["_logo_items"] == [{"project_id": "p1", "variant": 1}]
    assert "_cancel_event" not in raw["logo1"]


def test_persist_logo_partial_failure_state(tmp_path, monkeypatch):
    """logo 任务部分失败（一项成功、一项失败）→ 状态与 items 正确落盘 + 恢复。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()

    app_module.JOBS["logo2"] = {
        "id": "logo2", "kind": "logo", "status": "done", "finished_at": 100.0,
        "total": 2, "done": 2,
        "items": [
            {"key": "ok__v1", "status": "completed", "done": 1, "ok_count": 1, "fail_count": 0},
            {"key": "bad__v1", "status": "failed", "done": 1, "ok_count": 0, "fail_count": 1,
             "error": "Logo 生成失败"},
        ],
        "archived": [
            {"project_id": "ok", "variant": 1, "job_id": "logo2",
             "files": {"logo": "/path/to/logo.png"}},
        ],
    }
    app_module._persist_jobs_now()
    app_module.JOBS.clear()
    app_module._restore_jobs()

    j = app_module.JOBS["logo2"]
    assert j["status"] == "done"
    assert j["total"] == 2 and j["done"] == 2
    ok_item = next(it for it in j["items"] if it["key"] == "ok__v1")
    assert ok_item["status"] == "completed"
    bad_item = next(it for it in j["items"] if it["key"] == "bad__v1")
    assert bad_item["status"] == "failed"
    assert bad_item["error"] == "Logo 生成失败"
    assert len(j["archived"]) == 1
    assert j["archived"][0]["project_id"] == "ok"


def test_restore_logo_running_becomes_interrupted(tmp_path, monkeypatch):
    """重启时 logo running 任务改判 interrupted，补 finished_at、清 current。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()

    app_module.JOBS["logo3"] = {
        "id": "logo3", "kind": "logo", "status": "running",
        "total": 1, "done": 0,
        "current": {"name": "p1__v1", "done": 0, "total": 1},
        "_logo_items": [{"project_id": "p1", "variant": 1}],
    }
    app_module._persist_jobs_now()
    app_module.JOBS.clear()
    app_module._restore_jobs()

    j = app_module.JOBS["logo3"]
    assert j["status"] == "interrupted"
    assert j["current"] is None
    assert j.get("finished_at") is not None


def test_task_center_includes_logo_jobs(tmp_path, monkeypatch):
    """Logo 任务必须出现在统一任务中心，不能被 kind 过滤。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()
    try:
        app_module.JOBS["logo-center"] = {
            "id": "logo-center", "kind": "logo", "status": "error",
            "created_at": 10.0, "total": 1, "done": 1,
            "items": [{"key": "p1__v1", "status": "failed", "error": "额度不足"}],
        }
        client = app_module.app.test_client()
        data = client.get("/api/batch_jobs").get_json()
        job = next(j for j in data["jobs"] if j["id"] == "logo-center")
        assert job["kind"] == "logo"
        assert job["items"][0]["error"] == "额度不足"
    finally:
        _reset_jobs()


def test_task_center_logo_failure_exposes_structured_detail(tmp_path, monkeypatch):
    """Logo 失败项应给任务中心完整回溯字段，且历史 result.json 可补回原始错误。"""
    _use_tmp_store(tmp_path, monkeypatch)
    _reset_jobs()
    job_root = tmp_path / "logo_jobs"
    monkeypatch.setattr(app_module.logo_runtime, "job_dir", lambda jid: job_root / jid)
    jid = "logo-detail"
    jdir = job_root / jid
    jdir.mkdir(parents=True)
    result = {
        "items": [{
            "project_id": "p1", "variant": 2, "theme": "cartoon", "mode": "llm",
            "logo_status": "failed", "splash_status": "skipped",
            "error": {
                "code": "logo_generation_failed",
                "message": "LLMGenerationError: LLM prompt 生成失败：重试已耗尽",
                "retryable": True,
            },
        }],
    }
    (jdir / "result.json").write_text(json.dumps(result, ensure_ascii=False), encoding="utf-8")
    (jdir / "events.jsonl").write_text(json.dumps({
        "type": "item_completed", "project_id": "p1", "variant": 2,
        "ts": "2026-08-12T13:52:36Z",
    }) + "\n", encoding="utf-8")
    try:
        app_module.JOBS[jid] = {
            "id": jid, "kind": "logo", "status": "error", "error": "所有方案生成失败",
            "created_at": 10.0, "finished_at": 11.0, "total": 1, "done": 1,
            "items": [{"key": "p1__v2", "name": "P1", "status": "failed",
                       "error": "此前被简化的错误"}],
        }
        job = app_module.app.test_client().get("/api/batch_jobs").get_json()["jobs"][0]
        detail = job["items"][0]["error_detail"]
        assert detail == {
            "stage": "prompt_generation",
            "code": "logo_generation_failed",
            "message": "LLMGenerationError: LLM prompt 生成失败：重试已耗尽",
            "retryable": True,
            "logo_status": "failed",
            "splash_status": "skipped",
            "occurred_at": "2026-08-12T13:52:36Z",
            "theme": "cartoon",
            "mode": "llm",
            "diagnostic_note": "该历史任务只记录到 Prompt 生成重试耗尽；旧版 bridge 未保存每次 LLM 请求的底层异常，因此无法从现有记录确定是鉴权、模型配置、网络还是服务端响应问题。",
            "resolution_hint": "检查文本 LLM/Vertex 的凭据、项目、区域和模型配置后重试。",
        }
        assert job["failure_summary"]["codes"] == ["logo_generation_failed"]
        assert "LLM prompt 生成失败" in job["error"]
    finally:
        _reset_jobs()


def test_logo_error_detail_extracts_provider_diagnostics():
    detail = app_module._logo_error_detail({
        "logo_status": "failed", "splash_status": "skipped",
        "error": {
            "code": "logo_generation_failed", "retryable": True,
            "message": 'RuntimeError: API 返回错误 (HTTP 403): {"error":{"message":"用户额度不足, 剩余额度: ＄-10.999248 (request id: req-123)","type":"new_api_error","code":"insufficient_user_quota"}}',
        },
    })
    assert detail["http_status"] == 403
    assert detail["provider_code"] == "insufficient_user_quota"
    assert detail["provider_error_type"] == "new_api_error"
    assert detail["provider_request_id"] == "req-123"
    assert detail["remaining_quota"] == "-10.999248"
    assert "充值" in detail["resolution_hint"]
