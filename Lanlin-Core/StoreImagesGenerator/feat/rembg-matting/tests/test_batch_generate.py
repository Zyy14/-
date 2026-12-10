"""_generate_product_images 回归测试。

守卫抽取重构：行为与原 _run_job 内核一致——variant 外层、page 内层，
每格调用一次 generate_single，on_result 回调同次数。
"""

from __future__ import annotations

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


def _make_product(pid="p1", n_pages=4):
    """构造一个含 n_pages 页的项目字典。"""
    return {
        "id": pid,
        "name": pid,
        "type": "App",
        "pages": [
            {"index": i, "page": f"图{i}", "title": f"t{i}", "file": f"src_{i}.png"}
            for i in range(1, n_pages + 1)
        ],
    }


def test_generate_product_images_calls_once_per_variant_page(monkeypatch):
    """variants×pages 网格：每格调用一次 generate_single，on_result 回调同次数。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)

    product = _make_product(n_pages=4)
    seen = []
    results = app_module._generate_product_images(
        product,
        variants=2,
        page_indexes=[1, 2, 3, 4],
        batch_stamp="20260612_000000000000",
        model=None,
        color_family=None,
        layout_id="centered_top",
        background_source="ai",
        page_overrides=None,
        on_result=lambda res: seen.append(res),
    )

    assert len(results) == 2 * 4
    assert len(seen) == 2 * 4
    assert all(r["ok"] for r in results)
    # 顺序契约：variant 外层、page 内层。画廊依赖此顺序做「新1 新2 新3 新4」对应，
    # 批量路径即将复用本函数，故在此锁定，防止静默回归。
    assert [(r["variant"], r["page_index"]) for r in results] == [
        (0, 1), (0, 2), (0, 3), (0, 4),
        (1, 1), (1, 2), (1, 3), (1, 4),
    ]


def test_generate_product_images_respects_page_indexes(monkeypatch):
    """page_indexes 过滤：只生成被选中的页。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)

    product = _make_product(n_pages=4)
    results = app_module._generate_product_images(
        product,
        variants=1,
        page_indexes=[1, 3],
        batch_stamp="20260612_000000000000",
        model=None,
        color_family=None,
        layout_id="centered_top",
        background_source="ai",
    )

    assert len(results) == 2
    assert sorted(r["page_index"] for r in results) == [1, 3]


# ---------- Task 6: 批量托管串行生成 /api/batch_generate + /api/batch_job ----------

import time

from core.layouts import list_layouts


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


def test_batch_generate_progress_accumulates(monkeypatch):
    """两个项目各 4 页 ×1 方案 = 8 张图，进度累加到 done。"""
    monkeypatch.setattr(app_module.generator, "generate_single", _stub_success)

    metas = {"pa": _make_product("pa", 4), "pb": _make_product("pb", 4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    job = _wait_done(client, batch_id)
    assert job["status"] == "done"
    assert job["total_images"] == 8
    assert job["done_images"] == 8
    assert job["done_projects"] == 2
    # 内部参数（_ 前缀）不应泄漏到对外 JSON
    assert "_variants" not in job
    assert "_model" not in job
    assert "_color_family" not in job
    # finished_at 为数值 epoch（与 _run_job 一致，画廊排序依赖数值）
    assert isinstance(job["finished_at"], (int, float))


def test_batch_generate_random_layout_is_valid(monkeypatch):
    """每个项目随机挑一个 layout，传给 generate_single 的 layout_id 必须合法。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append(kwargs.get("layout_id"))
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {"pa": _make_product("pa", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    _wait_done(client, batch_id)
    valid = {l["id"] for l in list_layouts()}
    assert captured, "未捕获到任何 layout_id"
    assert all(lid in valid for lid in captured), captured


def test_batch_generate_one_project_fails_others_continue(monkeypatch):
    """单项目失败不应让整个批次崩溃，其余项目照常完成。"""
    def _maybe_fail(product, page, **kwargs):
        if product["id"] == "pa":
            raise RuntimeError("boom")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _maybe_fail)

    metas = {"pa": _make_product("pa", 2), "pb": _make_product("pb", 2)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": ["pa", "pb"], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    batch_id = resp.get_json()["batch_job_id"]

    job = _wait_done(client, batch_id)
    assert job["status"] == "done"
    assert job["per_project"]["pa"]["status"] == "error"
    assert job["per_project"]["pb"]["ok_count"] == 2


def test_batch_generate_passes_converted_product_to_generator(tmp_path, monkeypatch):
    """回归：批量必须像单项目一样先 _project_to_product 转换，
    让 generate_single 收到绝对的 page["screenshot"] 与解析后的 background_global。
    直接喂 raw meta 会导致截图层为空、上传背景失效却仍报 ok（静默错误）。"""
    import json as _json
    import config as config_mod

    # 把项目存储重定向到 tmp_path，_project_dir / _project_to_product 依赖它
    monkeypatch.setattr(config_mod, "UPLOADS_DIR", tmp_path)

    # 在磁盘上真造一个项目：meta.json + 一张截图 + 一张全局背景
    pid = "convproj"
    proj_dir = tmp_path / pid
    proj_dir.mkdir(parents=True, exist_ok=True)
    (proj_dir / "src_1.png").write_bytes(b"shot")
    (proj_dir / "bg_global.png").write_bytes(b"bg")
    meta = {
        "id": pid,
        "name": "ConvApp",
        "type": "App",
        "pages": [{"index": 1, "page": "图1", "title": "t1", "file": "src_1.png"}],
        "background_global": "bg_global.png",
        "background_source": "upload",
    }
    (proj_dir / "meta.json").write_text(_json.dumps(meta), encoding="utf-8")

    captured = {}

    def _capture(product, page, **kwargs):
        captured["screenshot"] = page.get("screenshot")
        captured["bg_global"] = product.get("background_global")
        captured["background_source"] = kwargs.get("background_source")
        captured["intro"] = product.get("intro")
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": [pid], "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    job = _wait_done(client, batch_id=resp.get_json()["batch_job_id"])
    assert job["status"] == "done"

    # 截图被解析成磁盘上真实存在的绝对路径（不是 None、不是裸文件名）
    assert captured["screenshot"] == str(proj_dir / "src_1.png")
    # 全局背景被重写成绝对路径，且批量据此走 upload 背景
    assert captured["bg_global"] == str(proj_dir / "bg_global.png")
    assert captured["background_source"] == "upload"
    # intro 非空（单项目路径有，raw meta 没有）
    assert captured["intro"]


# ---------- 批量初始化随机：文字样式 / 背景描述 / 模特默认关闭 ----------

from core.text_style import list_text_styles
from core.bg_prompt import list_bg_prompts


def test_batch_generate_randomizes_text_style_and_bg_prompt(monkeypatch):
    """无显式文字样式时逐项目随机挑合法 text_style_id；走 AI 背景时随机挑合法
    bg_prompt_id；模特默认关闭（每页 corner_model=off）。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append({
            "text_style_id": kwargs.get("text_style_id"),
            "bg_prompt_id": kwargs.get("bg_prompt_id"),
            "background_source": kwargs.get("background_source"),
            "overrides": kwargs.get("overrides"),
        })
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    # 多项目放大随机覆盖面；项目无上传背景 → 走 AI 背景。
    metas = {f"p{i}": _make_product(f"p{i}", 4) for i in range(6)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": list(metas), "variants": 1,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    assert captured, "未捕获到任何生成调用"
    valid_styles = {t["id"] for t in list_text_styles()}
    valid_bg = {b["id"] for b in list_bg_prompts()}
    for c in captured:
        # 文字样式随机但必须合法
        assert c["text_style_id"] in valid_styles, c
        # 无上传背景 → AI 背景，且随机挑了一个合法的背景描述
        assert c["background_source"] == "ai"
        assert c["bg_prompt_id"] in valid_bg, c
        # 模特默认关闭：每页都下发 corner_model=off
        assert c["overrides"] == {"corner_model": "off"}, c


def test_batch_generate_explicit_text_style_overrides_random(monkeypatch):
    """请求显式带 text_style 时全批沿用该样式，不随机。"""
    captured = []

    def _capture(product, page, **kwargs):
        captured.append(kwargs.get("text_style_id"))
        return _stub_success(product, page, **kwargs)

    monkeypatch.setattr(app_module.generator, "generate_single", _capture)

    metas = {f"p{i}": _make_product(f"p{i}", 2) for i in range(4)}
    monkeypatch.setattr(app_module, "_load_project", lambda pid: metas.get(pid))

    forced = list_text_styles()[-1]["id"]  # 取一个非默认的样式作显式值
    app_module.app.config["TESTING"] = True
    client = app_module.app.test_client()

    resp = client.post("/api/batch_generate", json={
        "project_ids": list(metas), "variants": 1, "text_style": forced,
    })
    assert resp.status_code == 200, resp.get_json()
    _wait_done(client, batch_id=resp.get_json()["batch_job_id"])

    assert captured, "未捕获到任何生成调用"
    assert all(s == forced for s in captured), captured
