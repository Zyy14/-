from __future__ import annotations

import json
from dataclasses import replace

import pytest
from PIL import Image

import app as app_module
import config
from core import collage_adapter
from core.collage_result_store import read_template_snapshot, write_manifest_atomic
from core.generation_contracts import TemplateArtifact, TemplateRunManifest
from demo.collage_poster import ai_client


@pytest.fixture
def client(tmp_path, monkeypatch):
    output = tmp_path / "outputs"
    output.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", output)
    monkeypatch.setattr(app_module, "_JOBS_STORE", output / "jobs" / "jobs.json")
    monkeypatch.setattr(app_module, "_persist_jobs", lambda *args, **kwargs: None)
    monkeypatch.setattr(app_module.threading.Thread, "start", lambda self: None)
    monkeypatch.setattr(app_module, "_resolve_product", lambda pid: {
        "id": pid, "name": pid, "description": "desc",
        "pages": [{"index": 1, "title": "one", "screenshot": "/tmp/one.png"}],
    })
    with app_module.JOBS_LOCK:
        app_module.JOBS.clear()
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client(), output


def _template(label="Archived"):
    return {
        "id": "tpl", "label": label,
        "steps": [{
            "id": "shot", "type": "load_asset",
            "params": {"from": "screenshots", "index": 0},
        }],
        "outputs": ["shot"],
    }


def _manifest(batch, variant, *, status="error", retryable=True, code="ai_generation_error"):
    return TemplateRunManifest(
        product_id="p1", batch_stamp=batch, variant=variant, engine="collage",
        source_pages=(1,), artifacts=(), template_id="tpl", template_sha256="a" * 64,
        seed=17, options={"parallel": True}, template_metadata={"label": "Archived"},
        warnings=({
            "stage": "image_to_image", "code": code, "retryable": retryable,
            "message": "provider failed", "traceback": "must not leak",
        },),
        status=status, capabilities={"set_rerun": True, "artifact_retry": False},
    )


def _archive(output, manifest, template=None):
    variant_dir = output / "p1" / "collage" / manifest.batch_stamp / f"v{manifest.variant}"
    variant_dir.mkdir(parents=True)
    (variant_dir / "template.json").write_text(
        json.dumps(template or _template()), encoding="utf-8",
    )
    write_manifest_atomic(variant_dir / "meta.json", manifest)


def _source_job(results):
    return {
        "id": "source", "kind": "single", "engine": "collage", "status": "error",
        "created_at": 1.0, "finished_at": 2.0, "error": "failed", "total": len(results),
        "done": len(results), "current": None, "items": [], "results": results,
        "project_id": "p1", "project_ids": ["p1"], "targets": [],
    }


def test_retry_failed_collage_retries_only_retryable_failed_variants(client):
    http, output = client
    retryable = _manifest("old", 2)
    moderation = _manifest("old", 3, retryable=False, code="moderation_blocked")
    done_result = {**_manifest("old", 1).to_dict(), "status": "done", "warnings": []}
    _archive(output, retryable)
    _archive(output, moderation)
    with app_module.JOBS_LOCK:
        app_module.JOBS["source"] = _source_job([
            done_result, retryable.to_dict(), moderation.to_dict(),
        ])

    response = http.post("/api/task/source/retry_failed")

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["job_id"]]
    assert job["engine"] == "collage"
    assert job["kind"] == "retry"
    assert [run["variant"] for run in job["_collage_runs"]] == [2]
    assert job["_collage_runs"][0]["origin_batch"] == "old"


def test_retry_failed_collage_rejects_non_retryable_moderation(client):
    http, output = client
    moderation = _manifest("old", 1, retryable=False, code="moderation_blocked")
    _archive(output, moderation)
    with app_module.JOBS_LOCK:
        app_module.JOBS["source"] = _source_job([moderation.to_dict()])

    response = http.post("/api/task/source/retry_failed")

    assert response.status_code == 400
    assert len(app_module.JOBS) == 1


def test_retry_failed_collage_uses_terminal_failure_retryability(client):
    http, output = client
    manifest = _manifest("old", 1)
    manifest = replace(manifest, warnings=(
        {
            "stage": "image_to_image", "code": "ai_generation_error",
            "retryable": True, "message": "gateway timeout",
        },
        {
            "stage": "moderation", "code": "moderation_blocked",
            "retryable": False, "message": "blocked by moderation",
        },
    ))
    _archive(output, manifest)
    with app_module.JOBS_LOCK:
        app_module.JOBS["source"] = _source_job([manifest.to_dict()])

    response = http.post("/api/task/source/retry_failed")

    assert response.status_code == 400
    assert len(app_module.JOBS) == 1


def test_collage_rerun_uses_archived_template_snapshot(client, monkeypatch):
    http, output = client
    manifest = _manifest("old", 2)
    archived = _template("Archived")
    _archive(output, manifest, archived)
    monkeypatch.setattr(
        app_module.collage_adapter, "load_template_by_id",
        lambda template_id: pytest.fail("catalog template must not be loaded"),
    )

    response = http.post("/api/collage/rerun", json={
        "product_id": "p1", "batch": "old", "variant": 2, "use_snapshot": True,
    })

    assert response.status_code == 200
    job = app_module.JOBS[response.get_json()["job_id"]]
    assert job["_collage_runs"][0]["template"] == archived
    assert job["_collage_runs"][0]["source_pages"] == [1]
    assert job["_collage_runs"][0]["options"] == {"parallel": True}


def test_collage_retry_runner_uses_new_batch_and_structured_public_error(client, monkeypatch):
    _, output = client
    original = _manifest("old", 2)
    _archive(output, original)
    with app_module.JOBS_LOCK:
        app_module.JOBS["source"] = _source_job([original.to_dict()])
    job_id = app_module._start_collage_retry_runs([app_module._collage_run_from_manifest(original)])
    generated = replace(original, batch_stamp="new-batch")
    seen = []

    def fake_run(product, template, source_pages, batch_stamp, variant, options):
        seen.append((batch_stamp, variant))
        return replace(generated, batch_stamp=batch_stamp)

    monkeypatch.setattr(app_module.collage_adapter, "run_template_variant", fake_run)
    app_module.run_collage_retry_job(job_id)

    job = app_module.JOBS[job_id]
    assert seen[0][0] != "old"
    assert job["targets"][0]["batch_stamp"] == seen[0][0]
    detail = job["items"][0]["error_detail"]
    assert set(detail) == {"stage", "code", "retryable", "message"}
    assert "traceback" not in json.dumps(app_module._job_public_view(job)).lower()


def _designer_archive(output, batch="old", variant=1):
    variant_dir = output / "p1" / "collage" / batch / f"v{variant}"
    variant_dir.mkdir(parents=True)
    colors = ("red", "green")
    artifacts = []
    for position, color in enumerate(colors, start=1):
        path = variant_dir / f"{position:02d}.png"
        Image.new("RGB", (8, 8), color).save(path)
        artifacts.append(TemplateArtifact(
            position, path.relative_to(output).as_posix(), "done",
        ))
    manifest = TemplateRunManifest(
        product_id="p1", batch_stamp=batch, variant=variant, engine="collage",
        source_pages=(1, 2), artifacts=tuple(artifacts), template_id="designer-tpl",
        template_sha256="b" * 64, seed=4, options={"seed": 4},
        template_metadata={"label": "Designer"}, warnings=(), status="done",
        capabilities={"set_rerun": True, "artifact_retry": False},
    )
    (variant_dir / "template.json").write_text(json.dumps({
        "id": "designer-tpl", "label": "Designer", "engine": "designer_ai",
        "pages": [{"index": 0, "prompt": "a", "ref_image": "a.png"}],
    }), encoding="utf-8")
    write_manifest_atomic(variant_dir / "meta.json", manifest)
    return manifest


def test_designer_page_retry_rejects_step_dag_template(client):
    http, output = client
    manifest = TemplateRunManifest(
        product_id="p1", batch_stamp="old", variant=1, engine="collage",
        source_pages=(1,), artifacts=(
            TemplateArtifact(1, "p1/collage/old/v1/01.png", "done"),
        ),
        template_id="tpl", template_sha256="a" * 64, seed=17, options={},
        template_metadata={"label": "Archived"}, warnings=(), status="done",
        capabilities={"set_rerun": True, "artifact_retry": False},
    )
    _archive(output, manifest)

    response = http.post("/api/collage/retry_page", json={
        "product_id": "p1", "batch": "old", "variant": 1, "position": 1,
    })

    assert response.status_code == 400
    assert "设计台" in response.get_json()["error"]
    assert app_module.JOBS == {}


def test_designer_page_retry_replaces_one_file_in_the_same_batch(client, monkeypatch):
    http, output = client
    manifest = _designer_archive(output)
    kept = (output / manifest.artifacts[0].rel_path).read_bytes()
    calls = []

    def fake_retry(product, batch_stamp, variant, position):
        calls.append((product["id"], batch_stamp, variant, position))
        path = output / manifest.artifacts[1].rel_path
        Image.new("RGB", (8, 8), "blue").save(path)
        return manifest.artifacts[1].rel_path

    monkeypatch.setattr(collage_adapter, "retry_designer_page", fake_retry)

    response = http.post("/api/collage/retry_page", json={
        "product_id": "p1", "batch": "old", "variant": 1, "position": 2,
    })

    assert response.status_code == 200
    job_id = response.get_json()["job_id"]
    app_module.run_designer_page_retry_job(job_id)

    job = app_module.JOBS[job_id]
    assert calls == [("p1", "old", 1, 2)]
    assert job["status"] == "done"
    assert job["retry_scope"] == "page"
    assert job["targets"][0]["batch_stamp"] == "old"
    assert job["targets"][0]["page_index"] == 2
    assert (output / manifest.artifacts[0].rel_path).read_bytes() == kept
    with Image.open(output / manifest.artifacts[1].rel_path) as image:
        assert image.getpixel((0, 0)) == (0, 0, 255)


def test_standard_artifact_retry_rejects_collage_path(client):
    http, _ = client

    response = http.post("/api/retry", json={
        "product_id": "p1", "rel_path": "p1/collage/old/v2/01.png",
        "page_index": 1, "variant": 2, "model": "gemini",
    })

    assert response.status_code == 400
    assert "整套" in response.get_json()["error"]


def test_failed_variant_archives_fixed_model_snapshot_and_provider_event(tmp_path, monkeypatch):
    output = tmp_path / "outputs"
    monkeypatch.setattr(config, "OUTPUT_DIR", output)
    screenshot = tmp_path / "shot.png"
    Image.new("RGB", (4, 4), "white").save(screenshot)
    product = {
        "id": "p1", "name": "p1", "description": "desc",
        "pages": [{"index": 1, "title": "one", "screenshot": str(screenshot)}],
    }
    template = _template()
    template["steps"].append({
        "id": "hero", "type": "pick_person", "params": {"gender": "female"},
    })
    monkeypatch.setattr(
        collage_adapter, "allocate_template_model_paths",
        lambda *args, **kwargs: {"hero": "/models/fixed.png"},
    )

    def fail_engine(template_snapshot, shared, **kwargs):
        kwargs["options"]["event_sink"]({
            "stage": "image_to_image", "code": "ai_generation_error",
            "retryable": True, "message": "gateway timeout", "step_id": "hero",
        })
        raise ai_client.AIGenerationError("gateway timeout")

    monkeypatch.setattr(collage_adapter, "engine_run", fail_engine)

    manifest = collage_adapter.run_template_batch(
        product, template, (1,), "failed", 1, {"seed": 9},
    )[0]

    snapshot = read_template_snapshot("p1", "failed", 1)
    hero = next(step for step in snapshot["steps"] if step["id"] == "hero")
    assert hero["params"]["picked_path"] == "/models/fixed.png"
    assert manifest.warnings[-1] == {
        "stage": "image_to_image", "code": "ai_generation_error",
        "retryable": True, "message": "gateway timeout", "step_id": "hero",
    }


def test_collage_retry_job_reaches_error_when_failure_archive_also_fails(client, monkeypatch):
    _, output = client
    original = _manifest("old", 1)
    _archive(output, original)
    job_id = app_module._start_collage_retry_runs([
        app_module._collage_run_from_manifest(original),
    ])
    monkeypatch.setattr(
        app_module.collage_adapter, "run_template_variant",
        lambda *args, **kwargs: (_ for _ in ()).throw(RuntimeError("provider failed")),
    )
    monkeypatch.setattr(
        app_module.collage_adapter, "archive_failed_variant",
        lambda *args, **kwargs: (_ for _ in ()).throw(OSError("disk full")),
    )

    app_module.run_collage_retry_job(job_id)

    job = app_module.JOBS[job_id]
    assert job["status"] == "error"
    assert job["done"] == 1
    assert job["items"][0]["error_detail"]["code"] == "archive_failed"
