"""批量生成的人像策略级别（grade）接入测试。

覆盖 plan 89 的验收点：
- (a) 8 级项目：各页 generate_single 收到的 page_plan.person 恒 "corner"（等价现状）。
- (b) grade_id 优先级：job `_grade` > 项目 meta["grade"] > 默认 "8"。
- (c) /api/grades 端点返回四级、顺序 5/6/7/8。

复用 test_batch_generate 的打桩 / 轮询范式，不真调 VLM / Vertex AI。
"""

from __future__ import annotations

import time

import app as app_module


def _stub_success(product, page, **kwargs):
    """打桩 generate_single：不调 Vertex AI，返回成功结果。"""
    return {
        "ok": True,
        "path": f"/fake/{product['id']}_{page['index']}_{kwargs.get('variant')}.png",
        "filename": "fake.png",
        "page_index": page["index"],
        "variant": kwargs.get("variant"),
        "batch_stamp": kwargs.get("batch_stamp"),
    }


def _make_product(pid="p1", n_pages=4, grade=None):
    """构造含 n_pages 页的项目 meta；grade 非 None 时写入 meta["grade"]。"""
    meta = {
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
    if grade is not None:
        meta["grade"] = grade
    return meta


def _wait_done(client, batch_id, timeout=5.0):
    """轮询 /api/batch_job/<id> 直到 status in (done, error)，返回最终 JSON。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        resp = client.get(f"/api/batch_job/{batch_id}")
        assert resp.status_code == 200, resp.get_json()
        job = resp.get_json()
        if job.get("status") in ("done", "error"):
            return job
        time.sleep(0.02)
    raise AssertionError(f"batch job {batch_id} 未在 {timeout}s 内结束")


# ---------- (a) 8 级：每页 corner（max_personages=-1 无上限）----------


def test_batch_grade_8_corner_every_page(monkeypatch):
    """8 级项目（max_personages=-1）：每页 page_plan.person == "corner"，
    无配额上限；男女性别另由 _gender_for_index 决定（图4男模特）。"""
    seen: dict[int, object] = {}

    def _capture(product, page, **kwargs):
        seen[page["index"]] = kwargs.get("page_plan")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {"pa": _make_product("pa", 4, grade="8")}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])

    assert seen, "未捕获到任何生成调用"
    # 4 页全外放，无一页因配额被降为 none。
    assert all(v is not None and v.person == "corner" for v in seen.values()), seen
    assert len(seen) == 4, seen


# ---------- (b) 优先级链：job._grade > meta["grade"] > 默认 "8" ----------


def _capture_plan_grade(monkeypatch):
    """monkeypatch plan_pages 捕获传入的 grade.id；返回一个空计划 dict。

    plan_pages 在 _run_batch_job 内 `from core.grade_planner import plan_pages`
    局部导入，故打桩点在源模块 core.grade_planner。
    """
    import core.grade_planner as gp_mod

    captured: list[str] = []

    def _fake_plan_pages(grade, pages, client):
        captured.append(grade.id)
        return {}

    monkeypatch.setattr(gp_mod, "plan_pages", _fake_plan_pages)
    return captured


def _run_batch_capture_grade(monkeypatch, meta_grade, req_grade):
    """跑一次批量，返回 plan_pages 收到的 grade.id 列表。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)
    captured = _capture_plan_grade(monkeypatch)

    metas = {"pa": _make_product("pa", 2, grade=meta_grade)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    payload = {"project_ids": ["pa"], "variants": 1}
    if req_grade is not None:
        payload["grade"] = req_grade
    resp = client.post("/api/batch_generate", json=payload)
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, resp.get_json()["batch_job_id"])
    return captured


def test_batch_grade_job_overrides_meta(monkeypatch):
    """job `_grade="6"` 覆盖项目 meta["grade"]="8" → planner 用 6 级。"""
    captured = _run_batch_capture_grade(monkeypatch, meta_grade="8", req_grade="6")
    assert captured == ["6"], captured


def test_batch_grade_falls_back_to_meta(monkeypatch):
    """job `_grade` 为 None、meta["grade"]="7" → planner 用 7 级。"""
    captured = _run_batch_capture_grade(monkeypatch, meta_grade="7", req_grade=None)
    assert captured == ["7"], captured


def test_batch_grade_defaults_to_8(monkeypatch):
    """job `_grade` 与 meta["grade"] 皆无 → planner 回落 8 级。"""
    captured = _run_batch_capture_grade(monkeypatch, meta_grade=None, req_grade=None)
    assert captured == ["8"], captured


def test_batch_grade_invalid_falls_back_to_8(monkeypatch):
    """job `_grade` 为库外值 → get_grade 回落 8 级。"""
    captured = _run_batch_capture_grade(monkeypatch, meta_grade=None, req_grade="99")
    assert captured == ["8"], captured


# ---------- (c) /api/grades 端点 ----------


def test_api_grades_endpoint():
    """/api/grades 返回 {"grades": [...]}，顺序为 5/6/7/8。"""
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.get("/api/grades")
    assert resp.status_code == 200, resp.get_json()
    data = resp.get_json()
    assert "grades" in data
    assert [g["id"] for g in data["grades"]] == ["5", "6", "7", "8"], data
    assert all("label" in g for g in data["grades"]), data
