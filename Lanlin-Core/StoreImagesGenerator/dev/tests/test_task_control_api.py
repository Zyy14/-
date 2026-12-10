"""任务控制端点（暂停 / 取消 / 删除）单元测试（plan 131）。

用 Flask test client + monkeypatch 把 `_generate_product_images` 替成秒回桩，
桩在第一个项目里调 pause/cancel 端点设停止信号，验证在「项目边界」生效：
当前项目跑完、后续项目不再生成、任务转 paused/canceled。
"""

from __future__ import annotations

import json
import threading
import time

import pytest

import app as app_module


def _stub_success(product, page, **kwargs):
    """打桩 generate_single：不调 AI，返回成功结果（个别用例需要真跑内核时用）。"""
    return {
        "ok": True,
        "path": f"/fake/{product['id']}_{page['index']}_{kwargs.get('variant')}.png",
        "filename": "fake.png",
        "page_index": page["index"],
        "variant": kwargs.get("variant"),
        "batch_stamp": kwargs.get("batch_stamp"),
    }


def _make_product(pid="p1", n_pages=2):
    """构造含 n_pages 页的项目字典（每页带默认 overrides，批量路径回落读取）。"""
    return {
        "id": pid,
        "name": pid,
        "type": "App",
        "pages": [
            {
                "index": i, "page": f"图{i}", "title": f"t{i}",
                "file": f"src_{i}.png",
                "overrides": dict(app_module.BATCH_DEFAULT_PAGE_OVERRIDE),
            }
            for i in range(1, n_pages + 1)
        ],
    }


@pytest.fixture(autouse=True)
def _isolate_jobs(tmp_path, monkeypatch):
    """每个用例前清空内存 JOBS + 节流状态，落盘指到 tmp，互不污染。"""
    app_module.JOBS.clear()
    app_module._jobs_dirty = False
    app_module._jobs_last_persist = 0.0
    monkeypatch.setattr(app_module, "_JOBS_STORE", tmp_path / "jobs" / "jobs.json")
    yield
    app_module.JOBS.clear()


def _find_batch_id():
    for jid, j in app_module.JOBS.items():
        if j.get("kind") == "batch":
            return jid
    return None


def _wait_status(client, batch_id, statuses, timeout=5.0):
    """轮询 /api/batch_job/<id> 直到 status 命中集合，返回最终 JSON。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/batch_job/{batch_id}")
        assert resp.status_code == 200, resp.get_json()
        job = resp.get_json()
        if job.get("status") in statuses:
            return job
        time.sleep(0.02)
    raise AssertionError(f"batch job {batch_id} 未在 {timeout}s 内进入 {statuses}")


def _run_stop_case(monkeypatch, action):
    """公共骨架：两个项目，桩在第一个项目里调 <action> 端点设停止信号，
    返回第二个项目跑完后的最终任务 JSON。"""
    metas = {"pa": _make_product("pa", 2), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    calls = {"n": 0}

    def _stub_gen(product, *a, **kw):
        # 第一个项目：跑到这里就调停止端点，模拟用户在生成途中点暂停/取消。
        calls["n"] += 1
        if calls["n"] == 1:
            bid = _find_batch_id()
            r = client.post(f"/api/task/{bid}/{action}")
            assert r.status_code == 200, r.get_json()
        return []

    monkeypatch.setattr(app_module, "_generate_product_images", _stub_gen)

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    final = _wait_status(client, batch_id, ("paused", "canceled", "done", "error"))
    # 只有第一个项目被真正生成（第二个在项目边界被拦下）。
    assert calls["n"] == 1
    return final


def test_pause_stops_at_project_boundary(monkeypatch):
    """多项目任务，第一个项目跑完后暂停 → 后续项目不再生成、status 转 paused、
    未跑项目子项非 done。"""
    final = _run_stop_case(monkeypatch, "pause")
    assert final["status"] == "paused"
    items = {it["key"]: it for it in final["items"]}
    assert items["pa"]["status"] == "done"
    assert items["pb"]["status"] != "done"


def test_cancel_sets_canceled(monkeypatch):
    """同上但走 cancel → status 转 canceled。"""
    final = _run_stop_case(monkeypatch, "cancel")
    assert final["status"] == "canceled"
    items = {it["key"]: it for it in final["items"]}
    assert items["pb"]["status"] != "done"


def test_pause_on_finished_returns_400(monkeypatch):
    """对已 done 的任务 pause → 400。"""
    client = app_module.app.test_client()
    app_module.JOBS["j1"] = {
        "id": "j1", "kind": "batch", "status": "done", "finished_at": 1.0,
    }
    r = client.post("/api/task/j1/pause")
    assert r.status_code == 400
    assert r.get_json().get("error")


def test_delete_finished_removes_from_jobs(monkeypatch, tmp_path):
    """done 任务 delete → 200 且 JOBS 无该 id、落盘文件同步无它；outputs 图片不受影响。"""
    client = app_module.app.test_client()
    # 铺一张假 outputs 图，验证 delete 只删记录、不动图。
    img = tmp_path / "some_output.png"
    img.write_bytes(b"fake-png")

    app_module.JOBS["j1"] = {
        "id": "j1", "kind": "batch", "status": "done", "finished_at": 1.0,
    }
    app_module._persist_jobs(force=True)

    r = client.post("/api/task/j1/delete")
    assert r.status_code == 200, r.get_json()
    assert r.get_json().get("ok") is True
    assert "j1" not in app_module.JOBS

    # 落盘文件同步无 j1。
    with open(app_module._JOBS_STORE, "r", encoding="utf-8") as f:
        on_disk = json.load(f)
    assert "j1" not in on_disk
    # outputs 图片仍在。
    assert img.exists()


def test_delete_running_returns_400(monkeypatch):
    """running 任务 delete → 400（提示先暂停或取消）。"""
    client = app_module.app.test_client()
    app_module.JOBS["j1"] = {
        "id": "j1", "kind": "batch", "status": "running", "total": 4, "done": 1,
    }
    r = client.post("/api/task/j1/delete")
    assert r.status_code == 400
    assert r.get_json().get("error")
    assert "j1" in app_module.JOBS  # 未被删


def test_pause_non_batch_returns_400(monkeypatch):
    """single 任务 pause → 400（无项目边界可停）。"""
    client = app_module.app.test_client()
    app_module.JOBS["j1"] = {
        "id": "j1", "kind": "single", "status": "running", "total": 4, "done": 1,
    }
    r = client.post("/api/task/j1/pause")
    assert r.status_code == 400
    assert r.get_json().get("error")


# ---------- plan 132：续跑 / 跳过项目 ----------

def _make_batch_job(jid, project_ids, *, status, done_pids=(), variants=1):
    """构造一条已存在的 batch 任务字典（续跑/跳过用例的固定入参）。

    done_pids 里的项目子项置 done（续跑时应被跳过不重做）；其余子项 queued。
    带齐续跑必需的私有生成参数（_variants/_model/...）。
    """
    import threading as _th
    items = []
    for pid in project_ids:
        if pid in done_pids:
            items.append({
                "key": pid, "name": pid, "status": "done",
                "total": 2 * variants, "done": 2 * variants,
                "ok_count": 2 * variants, "fail_count": 0,
            })
        else:
            items.append({
                "key": pid, "name": pid, "status": "queued",
                "total": 2 * variants, "done": 0, "ok_count": 0, "fail_count": 0,
            })
    job = {
        "id": jid, "kind": "batch", "mode": "batch", "status": status,
        "created_at": 1.0, "finished_at": 2.0 if status != "running" else None,
        "project_ids": list(project_ids),
        "total": len(project_ids) * 2 * variants,
        "done": sum(2 * variants for pid in project_ids if pid in done_pids),
        "current": None, "items": items, "targets": [], "error": None,
        "_variants": variants, "_model": "gpt-image-1", "_color_family": None,
        "_stop_event": _th.Event(), "_stop_reason": None,
    }
    return job


def _wait_status_center(client, jid, statuses, timeout=5.0):
    """轮询 /api/batch_job/<id>（任务中心 schema）直到 status 命中集合。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/batch_job/{jid}")
        assert resp.status_code == 200, resp.get_json()
        job = resp.get_json()
        if job.get("status") in statuses:
            return job
        time.sleep(0.02)
    raise AssertionError(f"job {jid} 未在 {timeout}s 内进入 {statuses}")


def test_resume_skips_done_projects(monkeypatch):
    """3 项目任务，pa 已 done → resume 后只对 pb/pc 调 _generate_product_images，
    pa 不重生成，最终 status→done。"""
    metas = {p: _make_product(p, 2) for p in ("pa", "pb", "pc")}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    gen_pids = []

    def _stub_gen(product, *a, **kw):
        gen_pids.append(product["id"])
        return []

    monkeypatch.setattr(app_module, "_generate_product_images", _stub_gen)

    client = app_module.app.test_client()
    app_module.JOBS["jr"] = _make_batch_job(
        "jr", ["pa", "pb", "pc"], status="paused", done_pids=("pa",))

    r = client.post("/api/task/jr/resume")
    assert r.status_code == 200, r.get_json()

    final = _wait_status_center(client, "jr", ("done", "error", "paused"))
    assert final["status"] == "done"
    assert "pa" not in gen_pids
    assert set(gen_pids) == {"pb", "pc"}
    items = {it["key"]: it for it in final["items"]}
    assert items["pa"]["status"] == "done"
    assert items["pb"]["status"] == "done"
    assert items["pc"]["status"] == "done"


def test_resume_interrupted(monkeypatch):
    """130 恢复出的 interrupted 任务（带私有参数）→ resume 成功续跑至 done。"""
    metas = {p: _make_product(p, 2) for p in ("pa", "pb")}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))
    monkeypatch.setattr(app_module, "_generate_product_images",
                        lambda product, *a, **kw: [])

    client = app_module.app.test_client()
    app_module.JOBS["ji"] = _make_batch_job(
        "ji", ["pa", "pb"], status="interrupted")

    r = client.post("/api/task/ji/resume")
    assert r.status_code == 200, r.get_json()
    final = _wait_status_center(client, "ji", ("done", "error", "paused"))
    assert final["status"] == "done"


def test_resume_wrong_status_400(monkeypatch):
    """running 任务 resume → 400。"""
    client = app_module.app.test_client()
    app_module.JOBS["jw"] = _make_batch_job(
        "jw", ["pa"], status="running")
    r = client.post("/api/task/jw/resume")
    assert r.status_code == 400
    assert r.get_json().get("error")


def test_skip_item_before_run(monkeypatch):
    """未跑项目 skip_item → 循环到它时 status→skipped、generate 未对它调用、
    job.total 扣减到 done 可满进度。"""
    metas = {"pa": _make_product("pa", 2), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    gen_pids = []
    calls = {"n": 0}

    def _stub_gen(product, *a, **kw):
        gen_pids.append(product["id"])
        calls["n"] += 1
        # 跑第一个项目（pa）时，把还没跑的 pb 加入跳过。
        if calls["n"] == 1:
            r = client.post("/api/task/js/skip_item", json={"pid": "pb"})
            assert r.status_code == 200, r.get_json()
            # pb 未在跑 → 立即生效。
            assert r.get_json().get("status") == "skipped"
        # on_result 回调累加进度（模拟 2 页各成功一张）。
        on_result = kw.get("on_result")
        if on_result:
            for idx in (1, 2):
                on_result({"ok": True, "page_index": idx, "variant": 1})
        return []

    monkeypatch.setattr(app_module, "_generate_product_images", _stub_gen)

    app_module.JOBS["js"] = _make_batch_job("js", ["pa", "pb"], status="paused")
    r = client.post("/api/task/js/resume")
    assert r.status_code == 200, r.get_json()

    final = _wait_status_center(client, "js", ("done", "error", "paused"))
    assert final["status"] == "done"
    assert gen_pids == ["pa"]              # pb 从未被生成
    items = {it["key"]: it for it in final["items"]}
    assert items["pa"]["status"] == "done"
    assert items["pb"]["status"] == "skipped"
    # total 已扣掉 pb 的 2 张，done 追平 total（进度条能到满）。
    assert final["done"] == final["total"]


def test_skip_done_item_400(monkeypatch):
    """已 done 项目 skip_item → 400。"""
    client = app_module.app.test_client()
    app_module.JOBS["jd"] = _make_batch_job(
        "jd", ["pa", "pb"], status="paused", done_pids=("pa",))
    r = client.post("/api/task/jd/skip_item", json={"pid": "pa"})
    assert r.status_code == 400
    assert r.get_json().get("error")


def test_skip_pids_persist_roundtrip(monkeypatch, tmp_path):
    """_skip_pids(set) 落盘为 list、restore 回 set。"""
    app_module.JOBS["jp"] = _make_batch_job("jp", ["pa", "pb"], status="paused")
    app_module.JOBS["jp"]["_skip_pids"] = {"pb"}
    app_module._persist_jobs(force=True)

    # 落盘里应是 list。
    with open(app_module._JOBS_STORE, "r", encoding="utf-8") as f:
        on_disk = json.load(f)
    assert isinstance(on_disk["jp"]["_skip_pids"], list)
    assert set(on_disk["jp"]["_skip_pids"]) == {"pb"}

    # restore 回内存应是 set。
    app_module.JOBS.clear()
    app_module._restore_jobs()
    assert isinstance(app_module.JOBS["jp"]["_skip_pids"], set)
    assert app_module.JOBS["jp"]["_skip_pids"] == {"pb"}


# ---------- 行级暂停 / 继续（pause_item / resume_item） ----------

def test_pause_item_queued_then_scheduler_skips(monkeypatch):
    """运行中任务里把还没跑的 pb 行暂停 → 调度只跑 pa，跑完无 queued 但有 paused
    → 任务转 paused 终态；pb 行保持 paused、从未被生成。"""
    metas = {"pa": _make_product("pa", 2), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    gen_pids = []
    calls = {"n": 0}

    def _stub_gen(product, *a, **kw):
        gen_pids.append(product["id"])
        calls["n"] += 1
        # 跑第一个项目（pa）时，把还没跑的 pb 行暂停。
        if calls["n"] == 1:
            bid = _find_batch_id()
            r = client.post(f"/api/task/{bid}/pause_item", json={"pid": "pb"})
            assert r.status_code == 200, r.get_json()
            assert r.get_json().get("status") == "paused"  # pb 未在跑 → 立即生效
        return []

    monkeypatch.setattr(app_module, "_generate_product_images", _stub_gen)

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    final = _wait_status(client, batch_id, ("paused", "done", "error"))
    assert final["status"] == "paused"   # 剩 paused 行 → 任务转 paused 终态
    assert gen_pids == ["pa"]            # pb 从未被生成
    items = {it["key"]: it for it in final["items"]}
    assert items["pa"]["status"] == "done"
    assert items["pb"]["status"] == "paused"


def test_resume_item_restarts_only_that_project(monkeypatch):
    """paused 终态任务（pa done、pb paused）里 resume_item(pb) → 重起线程只跑 pb，
    pa 不重做，最终 done。"""
    metas = {"pa": _make_product("pa", 2), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    gen_pids = []
    monkeypatch.setattr(app_module, "_generate_product_images",
                        lambda product, *a, **kw: gen_pids.append(product["id"]) or [])

    client = app_module.app.test_client()
    job = _make_batch_job("jri", ["pa", "pb"], status="paused", done_pids=("pa",))
    # pb 行标为 paused（行级暂停留下的），线程已退出。
    for it in job["items"]:
        if it["key"] == "pb":
            it["status"] = "paused"
    app_module.JOBS["jri"] = job

    r = client.post("/api/task/jri/resume_item", json={"pid": "pb"})
    assert r.status_code == 200, r.get_json()
    assert r.get_json().get("status") == "queued"

    final = _wait_status_center(client, "jri", ("done", "error", "paused"))
    assert final["status"] == "done"
    assert gen_pids == ["pb"]            # 只重起 pb，pa 不重做
    items = {it["key"]: it for it in final["items"]}
    assert items["pa"]["status"] == "done"
    assert items["pb"]["status"] == "done"


def test_resume_item_live_thread_only_requeues(monkeypatch):
    """任务线程还活着时 resume_item 只把行置回 queued、不重起线程（无 need_thread）。
    用 running 状态 + 无活线程做纯状态断言（不真跑，避免竞态）。"""
    client = app_module.app.test_client()
    job = _make_batch_job("jrl", ["pa", "pb"], status="running")
    for it in job["items"]:
        if it["key"] == "pb":
            it["status"] = "paused"
    app_module.JOBS["jrl"] = job

    r = client.post("/api/task/jrl/resume_item", json={"pid": "pb"})
    assert r.status_code == 200, r.get_json()
    # 线程活着（running）→ 只改行状态回 queued，任务状态不动。
    assert app_module.JOBS["jrl"]["items"][1]["status"] == "queued"
    assert app_module.JOBS["jrl"]["status"] == "running"


def test_resume_item_non_paused_400(monkeypatch):
    """对非 paused 行 resume_item → 400。"""
    client = app_module.app.test_client()
    app_module.JOBS["jn"] = _make_batch_job(
        "jn", ["pa", "pb"], status="paused", done_pids=("pa",))
    r = client.post("/api/task/jn/resume_item", json={"pid": "pa"})  # pa 是 done
    assert r.status_code == 400
    assert r.get_json().get("error")


def test_pause_item_done_400(monkeypatch):
    """已 done 行 pause_item → 400。"""
    client = app_module.app.test_client()
    app_module.JOBS["jpd"] = _make_batch_job(
        "jpd", ["pa", "pb"], status="running", done_pids=("pa",))
    r = client.post("/api/task/jpd/pause_item", json={"pid": "pa"})
    assert r.status_code == 400
    assert r.get_json().get("error")


def test_pause_item_running_project_pending(monkeypatch):
    """正在跑的项目 pause_item → 200 pending（项目边界，不硬杀，跑完后置 done）。"""
    client = app_module.app.test_client()
    job = _make_batch_job("jpr", ["pa", "pb"], status="running")
    job["current"] = {"id": "pa", "name": "pa", "total": 2, "done": 0}
    # pa 行标 running 以贴近真实运行态。
    job["items"][0]["status"] = "running"
    app_module.JOBS["jpr"] = job

    r = client.post("/api/task/jpr/pause_item", json={"pid": "pa"})
    assert r.status_code == 200, r.get_json()
    assert r.get_json().get("status") == "pending"
    # 正在跑的行不被立即改成 paused（等它跑完）。
    assert app_module.JOBS["jpr"]["items"][0]["status"] == "running"
