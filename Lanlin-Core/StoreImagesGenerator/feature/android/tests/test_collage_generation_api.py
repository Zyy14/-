from __future__ import annotations

from dataclasses import replace

import pytest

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
