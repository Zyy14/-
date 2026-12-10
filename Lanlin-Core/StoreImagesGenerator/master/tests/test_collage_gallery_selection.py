from __future__ import annotations

import io
import json
import zipfile

from PIL import Image

import app as app_module
import config
from core.collage_result_store import write_manifest_atomic
from core.generation_contracts import TemplateArtifact, TemplateRunManifest
from core.project_store import load_selection, save_selection


def _seed(root, pid="p1", batch="20260815_120000", variant=1, warnings=()):
    variant_dir = root / pid / "collage" / batch / f"v{variant}"
    variant_dir.mkdir(parents=True)
    artifacts = []
    for position, color in enumerate(("red", "green", "blue"), start=1):
        path = variant_dir / f"{position:02d}.png"
        Image.new("RGB", (8, 8), color).save(path)
        artifacts.append(TemplateArtifact(position, path.relative_to(root).as_posix(), "done"))
    manifest = TemplateRunManifest(
        product_id=pid, batch_stamp=batch, variant=variant, engine="collage", source_pages=(3, 1),
        artifacts=tuple(artifacts), template_id="tpl", template_sha256="a" * 64, seed=7,
        options={}, template_metadata={"label": "Template"}, warnings=warnings, status="done",
        capabilities={"set_rerun": True, "artifact_retry": False},
    )
    write_manifest_atomic(variant_dir / "meta.json", manifest)
    standard = root / pid / f"{pid}_p1_v1_20260815_110000.png"
    standard.parent.mkdir(parents=True, exist_ok=True)
    Image.new("RGB", (8, 8), "white").save(standard)
    return manifest


def _client(tmp_path, monkeypatch):
    root = tmp_path / "outputs"
    root.mkdir()
    monkeypatch.setattr(config, "OUTPUT_DIR", root)
    app_module.app.config.update(TESTING=True)
    return app_module.app.test_client(), root


def test_gallery_merges_standard_and_dynamic_collage_items(tmp_path, monkeypatch):
    _, root = _client(tmp_path, monkeypatch)
    _seed(root)

    items = app_module._list_outputs("p1")

    collage = [item for item in items if item["engine"] == "collage"]
    assert len(collage) == 3
    assert [item["position"] for item in collage] == [1, 2, 3]
    assert collage[0]["template_label"] == "Template"
    assert collage[0]["capabilities"]["artifact_retry"] is False
    assert len([item for item in items if item["engine"] == "standard"]) == 1


def test_gallery_marks_archived_designer_pages_retryable(tmp_path, monkeypatch):
    """已生成的设计台结果不改 manifest，列表时按归档模板打开单张重试。"""
    _, root = _client(tmp_path, monkeypatch)
    _seed(root)
    variant = root / "p1" / "collage" / "20260815_120000" / "v1"
    (variant / "template.json").write_text(json.dumps({
        "id": "tpl", "engine": "designer_ai", "pages": [],
    }), encoding="utf-8")

    collage = [item for item in app_module._list_outputs("p1") if item["engine"] == "collage"]

    assert [item["position"] for item in collage] == [1, 2, 3]
    assert all(item["capabilities"]["artifact_retry"] is True for item in collage)
    assert all(item["capabilities"]["set_rerun"] is True for item in collage)


def test_gallery_response_allowlists_collage_warning_fields(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    _seed(root, warnings=({
        "stage": "render", "code": "asset_fallback", "retryable": False,
        "message": "used fallback", "step_id": "hero", "fallback": "pil",
        "traceback": "private stack", "provider_payload": {"secret": "nope"},
    },))

    response = client.get("/api/gallery?product_id=p1")

    assert response.status_code == 200
    collage = [item for item in response.get_json()["items"] if item["engine"] == "collage"]
    assert collage[0]["warnings"] == [{
        "stage": "render", "code": "asset_fallback", "retryable": False,
        "message": "used fallback", "step_id": "hero", "fallback": "pil",
    }]


def test_selection_defaults_old_records_to_standard_and_saves_engine(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    _seed(root)
    selection_path = root / "p1" / "selection.json"
    selection_path.write_text(json.dumps({
        "batch": "20260815_110000", "variant": 1, "done": True,
    }), encoding="utf-8")
    old = load_selection("p1")
    assert old["engine"] == "standard"
    assert [item["page_index"] for item in app_module._selection_output_items("p1", old)] == [1]
    uploader = client.get("/api/uploader/search?q=p1")
    assert uploader.status_code == 200
    assert uploader.get_json()["results"][0]["paths"] == [
        "p1/p1_p1_v1_20260815_110000.png",
    ]

    selected = save_selection("p1", "20260815_120000", 1, engine="collage")

    assert selected["engine"] == "collage"
    assert [item["position"] for item in app_module._selection_output_items("p1", selected)] == [1, 2, 3]
    assert load_selection("p1")["engine"] == "collage"


def test_collage_selection_api_and_zip_preserve_position_order(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    _seed(root)
    response = client.post("/api/selection/confirm", json={"product_id": "p1", "batch": "20260815_120000", "variant": 1, "engine": "collage"})
    assert response.status_code == 200
    assert response.get_json()["selection"]["engine"] == "collage"

    zipped = client.get("/api/download_zip?product_id=p1&batch_stamp=20260815_120000&variant=1&engine=collage")
    assert zipped.status_code == 200
    with zipfile.ZipFile(io.BytesIO(zipped.data)) as archive:
        assert archive.namelist() == ["en1.png", "en2.png", "en3.png"]


def test_collage_delete_removes_whole_variant(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    manifest = _seed(root)

    response = client.post("/api/delete", json={"rel_path": manifest.artifacts[1].rel_path})

    assert response.status_code == 200
    assert not (root / "p1" / "collage" / "20260815_120000" / "v1").exists()


def test_collage_clear_is_engine_scoped_and_removes_whole_variant(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    _seed(root)
    app_module._save_failures("p1", [{
        "batch": "20260815_120000", "variant": 1, "page_index": 2,
    }])

    response = client.post("/api/clear", json={
        "product_id": "p1", "batch_stamp": "20260815_120000",
        "variant": 1, "engine": "collage",
    })

    assert response.status_code == 200
    assert response.get_json()["removed"] == 3
    assert not (root / "p1" / "collage" / "20260815_120000" / "v1").exists()
    assert (root / "p1" / "p1_p1_v1_20260815_110000.png").exists()
    assert app_module._load_failures("p1") == [{
        "batch": "20260815_120000", "variant": 1, "page_index": 2,
    }]


def test_gallery_routes_reject_unknown_engine(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    _seed(root)

    assert client.post("/api/selection/confirm", json={
        "product_id": "p1", "batch": "20260815_120000", "variant": 1,
        "engine": "other",
    }).status_code == 400
    assert client.get(
        "/api/download_zip?product_id=p1&engine=other"
    ).status_code == 400
    assert client.post("/api/clear", json={
        "product_id": "p1", "engine": "other",
    }).status_code == 400


def test_nested_output_serve_requires_manifest_membership(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    manifest = _seed(root)
    allowed = client.get(f"/outputs/{manifest.artifacts[0].rel_path}")
    assert allowed.status_code == 200
    rogue = root / "p1" / "collage" / "20260815_120000" / "v1" / "rogue.png"
    Image.new("RGB", (2, 2)).save(rogue)
    assert client.get("/outputs/p1/collage/20260815_120000/v1/rogue.png").status_code == 403
    assert client.get("/outputs/p1/collage/20260815_120000/v1/template.json").status_code == 403


def test_collage_delete_rejects_nested_non_manifest_png(tmp_path, monkeypatch):
    client, root = _client(tmp_path, monkeypatch)
    _seed(root)
    rogue = root / "p1" / "collage" / "20260815_120000" / "v1" / "extra" / "rogue.png"
    rogue.parent.mkdir()
    Image.new("RGB", (2, 2)).save(rogue)

    response = client.post("/api/delete", json={
        "rel_path": "p1/collage/20260815_120000/v1/extra/rogue.png",
    })

    assert response.status_code == 403
    assert rogue.exists()
