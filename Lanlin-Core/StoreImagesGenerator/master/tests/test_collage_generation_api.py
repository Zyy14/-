from __future__ import annotations

import json
from dataclasses import replace

import pytest
from PIL import Image

import app as app_module
from core.generation_contracts import TemplateRunManifest
from core.generation_dispatcher import dispatch_generation


@pytest.fixture
def client(monkeypatch):
    app_module.app.config.update(TESTING=True)
    with app_module.JOBS_LOCK:
        app_module.JOBS.clear()
    monkeypatch.setattr(app_module, "_persist_jobs", lambda *args, **kwargs: None)
    monkeypatch.setattr(app_module.threading.Thread, "start", lambda self: None)
    return app_module.app.test_client()


def _product(pid="p1", pages=4):
    return {
        "id": pid, "name": pid, "description": "desc",
        "pages": [{"index": i, "title": f"t{i}", "screenshot": f"/tmp/{pid}-{i}.png"} for i in range(1, pages + 1)],
    }


def _template(need=1):
    return {
        "id": "pixelart-cards", "label": "Template",
        "toolflow_enabled": True,
        "preview_images": [{
            "path": "references/pixelart-cards/hero.png", "label": "Overall",
        }],
        "steps": [
            {"id": f"shot{i}", "type": "load_asset", "params": {"from": "screenshots", "index": i}}
            for i in range(need)
        ], "outputs": ["shot0"],
    }


def test_omitted_engine_keeps_standard_registration(client, monkeypatch):
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid, 1))

    response = client.post("/api/generate", json={"product_id": "p1", "variants": 1, "pages": [1]})

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["job_id"]]
    assert job["kind"] == "single"
    assert job.get("engine", "standard") == "standard"


def test_unknown_collage_template_returns_400_without_job(client, monkeypatch):
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid))
    monkeypatch.setattr(app_module.collage_adapter, "load_template_by_id", lambda template_id: (_ for _ in ()).throw(ValueError("未知模板")))

    response = client.post("/api/generate", json={"engine": "collage", "product_id": "p1", "collage": {"template_id": "missing", "source_pages": [1]}})

    assert response.status_code == 400
    assert app_module.JOBS == {}


@pytest.mark.parametrize("route,payload_key,project_value", [
    ("/api/generate", "product_id", "p1"),
    ("/api/batch_generate", "project_ids", ["p1"]),
])
def test_unopened_collage_template_returns_400_without_job(
    client, monkeypatch, route, payload_key, project_value,
):
    template = _template()
    template["toolflow_enabled"] = False
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid))
    monkeypatch.setattr(
        app_module.collage_adapter, "load_template_by_id", lambda template_id: template,
    )
    payload = {
        "engine": "collage",
        payload_key: project_value,
        "collage": {"template_id": "tpl", "source_pages": [1]},
    }

    response = client.post(route, json=payload)

    assert response.status_code == 400
    assert response.get_json()["error"] == "模板未开放用于工具流生产"
    assert app_module.JOBS == {}


def test_collage_template_preview_endpoint_serves_only_resolved_image(
    client, tmp_path, monkeypatch,
):
    preview = tmp_path / "preview.png"
    preview.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x00\x01"
        b"\x00\x00\x00\x01\x08\x02\x00\x00\x00\x90wS\xde"
    )
    monkeypatch.setattr(
        app_module.collage_adapter,
        "resolve_preview_file",
        lambda template_id, index, require_toolflow: preview,
    )

    response = client.get("/api/collage/templates/tpl/previews/0")

    assert response.status_code == 200
    assert response.mimetype == "image/png"


def test_collage_single_registers_variant_job_fields(client, monkeypatch):
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid))
    monkeypatch.setattr(app_module.collage_adapter, "load_template_by_id", lambda template_id: _template(2))

    response = client.post("/api/generate", json={"engine": "collage", "product_id": "p1", "variants": 2, "collage": {"template_id": "tpl", "source_pages": [3, 1], "options": {"parallel": True}}})

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["job_id"]]
    assert job["engine"] == "collage"
    assert job["template_id"] == "tpl"
    assert job["source_pages"] == [3, 1]
    assert job["total"] == 2
    assert [item["key"] for item in job["items"]] == ["v1", "v2"]


def test_collage_batch_rejects_incompatible_projects_before_job(client, monkeypatch):
    products = {"p1": _product("p1", 4), "p2": _product("p2", 1)}
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: products.get(pid))
    monkeypatch.setattr(app_module.collage_adapter, "load_template_by_id", lambda template_id: _template(2))

    response = client.post("/api/batch_generate", json={"engine": "collage", "project_ids": ["p1", "p2"], "collage": {"template_id": "tpl", "source_pages": [1, 2]}})

    assert response.status_code == 400
    assert response.get_json()["incompatible"] == ["p2"]
    assert app_module.JOBS == {}


def test_collage_random_picks_template_and_default_source_pages(client, monkeypatch):
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid, 4))
    monkeypatch.setattr(app_module.collage_adapter, "pick_random_template", lambda n_shots: "picked-tpl")
    monkeypatch.setattr(app_module.collage_adapter, "load_template_by_id", lambda template_id: _template(4))

    response = client.post("/api/batch_generate", json={"engine": "collage", "project_ids": ["p1"], "collage": {"random": True}})

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["batch_job_id"]]
    assert job["template_id"] == "picked-tpl"
    assert job["source_pages"] == [1, 2, 3, 4]


def test_collage_random_rejects_multiple_project_ids(client, monkeypatch):
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid, 4))

    response = client.post("/api/batch_generate", json={"engine": "collage", "project_ids": ["p1", "p2"], "collage": {"random": True}})

    assert response.status_code == 400
    assert app_module.JOBS == {}


def _designer_template(need=4):
    return {
        "id": "pixelart-cards",
        "label": "Designer",
        "engine": "designer_ai",
        "toolflow_enabled": True,
        "tiles": 1,
        "preview_images": [{
            "path": "references/pixelart-cards/hero.png", "label": "Overall",
        }],
        "pages": [
            {
                "index": i,
                "has_screenshot": True,
                "ref_image": "references/tpl/page.png",
                "ai_prompt": "keep the phone",
            }
            for i in range(need)
        ],
    }


def test_designer_template_cycles_source_pages_when_shots_are_fewer(client, monkeypatch):
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid, 2))
    monkeypatch.setattr(
        app_module.collage_adapter, "load_template_by_id", lambda template_id: _designer_template(4),
    )

    response = client.post("/api/generate", json={
        "engine": "collage",
        "product_id": "p1",
        "collage": {"template_id": "tpl", "source_pages": [1, 2]},
    })

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["job_id"]]
    assert job["source_pages"] == [1, 2, 1, 2]


def test_designer_batch_cycles_each_project_from_its_own_shots(client, monkeypatch):
    products = {"p1": _product("p1", 2), "p2": _product("p2", 1)}
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: products.get(pid))
    monkeypatch.setattr(
        app_module.collage_adapter, "load_template_by_id", lambda template_id: _designer_template(4),
    )
    seen = {}

    def run_batch(product, template, source_pages, batch_stamp, variants, options):
        seen[product["id"]] = source_pages
        return []

    monkeypatch.setattr(app_module.collage_adapter, "run_template_batch", run_batch)

    response = client.post("/api/batch_generate", json={
        "engine": "collage",
        "project_ids": ["p1", "p2"],
        "collage": {"template_id": "tpl", "source_pages": [1, 2]},
    })

    assert response.status_code == 200
    app_module.run_collage_job(response.get_json()["batch_job_id"])
    assert seen["p1"] == (1, 2, 1, 2)
    assert seen["p2"] == (1, 1, 1, 1)


def test_designer_random_cycles_existing_screenshot_indexes(client, monkeypatch):
    product = _product("p1", 3)
    product["pages"][1]["screenshot"] = None
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: product)
    monkeypatch.setattr(app_module.collage_adapter, "pick_random_template", lambda n_shots: "picked-tpl")
    monkeypatch.setattr(
        app_module.collage_adapter, "load_template_by_id", lambda template_id: _designer_template(4),
    )

    response = client.post("/api/batch_generate", json={
        "engine": "collage",
        "project_ids": ["p1"],
        "collage": {"random": True},
    })

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["batch_job_id"]]
    assert job["source_pages"] == [1, 3, 1, 3]


def test_designer_template_without_screenshots_names_the_project(client, monkeypatch):
    product = _product("p1", 2)
    for page in product["pages"]:
        page["screenshot"] = None
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: product)
    monkeypatch.setattr(
        app_module.collage_adapter, "load_template_by_id", lambda template_id: _designer_template(4),
    )

    response = client.post("/api/generate", json={
        "engine": "collage",
        "product_id": "p1",
        "collage": {"template_id": "tpl", "source_pages": [1, 2]},
    })

    assert response.status_code == 400
    assert response.get_json()["error"] == "项目没有可用截图：p1"
    assert app_module.JOBS == {}


def test_collage_random_insufficient_screenshots_returns_400(client, monkeypatch):
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: _product(pid, 1))
    monkeypatch.setattr(app_module.collage_adapter, "pick_random_template", lambda n_shots: None)

    response = client.post("/api/batch_generate", json={"engine": "collage", "project_ids": ["p1"], "collage": {"random": True}})

    assert response.status_code == 400
    assert app_module.JOBS == {}


def test_run_collage_job_isolates_failed_variant(monkeypatch):
    product = _product("p1", 1)
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: product)
    monkeypatch.setattr(app_module.collage_adapter, "load_template_by_id", lambda template_id: _template())
    base = TemplateRunManifest(
        product_id="p1", batch_stamp="batch", variant=1, engine="collage", source_pages=(1,),
        artifacts=(), template_id="tpl", template_sha256="a" * 64, seed=1, options={}, status="error",
    )
    manifests = [base, replace(base, variant=2, warnings=({"message": "failed"},))]
    monkeypatch.setattr(app_module.collage_adapter, "run_template_batch", lambda *args, **kwargs: manifests)
    request = app_module.GenerationRequest("collage", "p1", 2, (1,), {"template_id": "tpl", "options": {}})
    job_id = app_module.register_collage_job(request, ("p1",), "single")

    app_module.run_collage_job(job_id)

    job = app_module.JOBS[job_id]
    assert job["done"] == 2
    assert [result["status"] for result in job["results"]] == ["error", "error"]
    assert job["status"] == "error"


def test_collage_batch_creates_project_items(client, monkeypatch):
    products = {"p1": _product("p1", 2), "p2": _product("p2", 2)}
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: products.get(pid))
    monkeypatch.setattr(app_module.collage_adapter, "load_template_by_id", lambda template_id: _template(2))

    response = client.post("/api/batch_generate", json={"engine": "collage", "project_ids": ["p1", "p2"], "variants": 2, "collage": {"template_id": "tpl", "source_pages": [1, 2]}})

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["batch_job_id"]]
    assert job["engine"] == "collage"
    assert job["total"] == 4
    assert [item["key"] for item in job["items"]] == ["p1", "p2"]


def test_dispatch_generation_uses_engine_runner():
    request = app_module.GenerationRequest("collage", "p1", 1, (1,), {})
    seen = []

    job_id = dispatch_generation(
        request, lambda: "standard", lambda: "collage",
        {"register": lambda value: "job-1", "dispatch": lambda jid, runner, value: seen.append((jid, runner(), value.engine))},
    )

    assert job_id == "job-1"
    assert seen == [("job-1", "collage", "collage")]


def test_collage_batch_honors_pause_before_running(monkeypatch):
    monkeypatch.setattr(app_module, "_persist_jobs", lambda *args, **kwargs: None)
    request = app_module.GenerationRequest("collage", "p1", 1, (1,), {"template_id": "tpl", "options": {}})
    job_id = app_module.register_collage_job(request, ("p1", "p2"), "batch")
    with app_module.JOBS_LOCK:
        app_module.JOBS[job_id]["_stop_reason"] = "pause"
        app_module.JOBS[job_id]["_stop_event"].set()

    app_module.run_collage_job(job_id)

    assert app_module.JOBS[job_id]["status"] == "paused"


def test_collage_batch_resume_skips_project_that_finished_with_failed_variants(monkeypatch):
    monkeypatch.setattr(app_module, "_persist_jobs", lambda *args, **kwargs: None)
    products = {"p1": _product("p1", 1), "p2": _product("p2", 1)}
    monkeypatch.setattr(app_module, "_resolve_product", products.get)
    monkeypatch.setattr(
        app_module.collage_adapter, "load_template_by_id", lambda template_id: _template(),
    )
    calls = []

    def run_batch(product, template, source_pages, batch_stamp, variants, options):
        calls.append(product["id"])
        return [TemplateRunManifest(
            product_id=product["id"], batch_stamp=batch_stamp, variant=1,
            engine="collage", source_pages=(1,), artifacts=(), template_id="tpl",
            template_sha256="a" * 64, seed=1, options={}, status="error",
        )]

    monkeypatch.setattr(app_module.collage_adapter, "run_template_batch", run_batch)
    request = app_module.GenerationRequest(
        "collage", "p1", 1, (1,), {"template_id": "tpl", "options": {}},
    )
    job_id = app_module.register_collage_job(request, ("p1", "p2"), "batch")
    with app_module.JOBS_LOCK:
        job = app_module.JOBS[job_id]
        first = job["items"][0]
        first.update(status="error", done=1, fail_count=1, error="failed")
        job["done"] = 1
        job["results"] = [{"product_id": "p1", "status": "error"}]

    app_module.run_collage_job(job_id)

    job = app_module.JOBS[job_id]
    assert calls == ["p2"]
    assert job["done"] == 2
    assert len(job["results"]) == 2


def test_template_availability_api_lists_closed_templates_and_toggles_production(
    client, tmp_path, monkeypatch,
):
    demo_root = tmp_path / "demo"
    preview = demo_root / "references" / "Template 1" / "overall.png"
    preview.parent.mkdir(parents=True)
    Image.new("RGB", (8, 8), "red").save(preview)
    templates = demo_root / "templates"
    templates.mkdir()
    ready = {
        "id": "Template 1",
        "label": "Ready",
        "toolflow_enabled": True,
        "tiles": 1,
        "preview_images": [{"path": "references/Template 1/overall.png", "label": "Overall"}],
        "steps": [{"id": "shot", "type": "load_asset", "params": {"from": "screenshots", "index": 0}}],
        "outputs": ["shot"],
    }
    closed = {
        "id": "closed",
        "label": "Closed",
        "toolflow_enabled": False,
        "tiles": 1,
        "steps": [{"id": "shot", "type": "load_asset", "params": {"from": "screenshots", "index": 0}}],
        "outputs": ["shot"],
    }
    ready_path = templates / "Template 1.json"
    ready_path.write_text(json.dumps(ready, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (templates / "closed.json").write_text(json.dumps(closed), encoding="utf-8")
    monkeypatch.setattr(app_module.collage_adapter, "DEMO_ROOT", demo_root)
    monkeypatch.setattr(app_module.collage_adapter, "TEMPLATES_ROOT", templates)

    listed = client.get("/api/collage/template-availability")

    assert listed.status_code == 200
    body = {item["id"]: item for item in listed.get_json()["templates"]}
    assert body["Template 1"]["enabled"] is True
    assert body["Template 1"]["admitted"] is True
    assert body["closed"]["enabled"] is False
    assert body["closed"]["admitted"] is False

    toggled = client.post(
        "/api/collage/template-availability/Template 1",
        json={"enabled": False},
    )

    assert toggled.status_code == 200
    assert toggled.get_json() == {"id": "Template 1", "enabled": False}
    assert app_module.collage_adapter.list_templates() == []
    assert app_module.collage_adapter.pick_random_template(1) is None

    rejected = client.post(
        "/api/collage/template-availability/Template 1",
        json={"enabled": "no"},
    )

    assert rejected.status_code == 400
    assert json.loads(ready_path.read_text(encoding="utf-8"))["toolflow_enabled"] is False


def test_template_availability_page_is_linked_from_home(client):
    page = client.get("/template-availability")

    assert page.status_code == 200
    assert "可被使用" in page.get_data(as_text=True)

    home = client.get("/")

    assert home.status_code == 200
    assert 'href="/template-availability"' in home.get_data(as_text=True)
