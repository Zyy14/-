from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

import config
from core import collage_adapter


def _dir_entries(path: Path):
    return sorted(item.name for item in path.iterdir()) if path.exists() else None


def _product(tmp_path: Path) -> dict:
    shots = []
    pages = []
    for index, color in enumerate(("red", "green", "blue", "yellow"), start=1):
        path = tmp_path / f"shot-{index}.png"
        Image.new("RGB", (20, 30), color).save(path)
        shots.append(str(path))
        pages.append({"index": index, "title": f"Title {index}", "screenshot": str(path)})
    return {
        "id": "focus-app",
        "name": "Focus",
        "description": "A focus timer",
        "pages": pages,
        "screenshots": shots,
    }


def _template(outputs=None) -> dict:
    return {
        "id": "test-template",
        "label": "Test template",
        "tiles": 1,
        "steps": [{"id": "shot", "type": "load_asset", "params": {"from": "screenshots", "index": 0}}],
        "outputs": outputs or ["shot"],
    }


def _write_catalog_template(root: Path, template_id: str, **metadata) -> dict:
    template = _template()
    template.update({"id": template_id, "label": metadata.pop("label", template_id.title())})
    template.update(metadata)
    path = root / "templates" / f"{template_id}.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(template), encoding="utf-8")
    return template


def test_list_templates_defaults_hidden_and_returns_only_admitted_preview_templates(
    tmp_path, monkeypatch,
):
    demo_root = tmp_path / "demo"
    preview = demo_root / "references" / "ready" / "overall.png"
    preview.parent.mkdir(parents=True)
    Image.new("RGB", (3, 4), "red").save(preview)
    _write_catalog_template(demo_root, "hidden")
    _write_catalog_template(
        demo_root,
        "ready",
        label="Ready",
        toolflow_enabled=True,
        preview_images=[{"path": "references/ready/overall.png", "label": "Overall"}],
    )
    monkeypatch.setattr(collage_adapter, "DEMO_ROOT", demo_root)
    monkeypatch.setattr(collage_adapter, "TEMPLATES_ROOT", demo_root / "templates")

    assert collage_adapter.list_templates() == [{
        "id": "ready",
        "label": "Ready",
        "need": 1,
        "tiles": 1,
        "output_hint": "dynamic",
        "supports_batch": True,
        "preview_images": [{
            "label": "Overall",
            "url": "/api/collage/templates/ready/previews/0",
        }],
    }]


@pytest.mark.parametrize("enabled", [False, 1, "true", None])
def test_require_toolflow_template_accepts_only_literal_true(enabled):
    template = _template()
    if enabled is not None:
        template["toolflow_enabled"] = enabled

    with pytest.raises(ValueError, match="未开放用于工具流生产"):
        collage_adapter.require_toolflow_template(template)


def test_resolve_preview_file_rejects_unsafe_or_unapproved_assets(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo"
    valid = demo_root / "references" / "ready" / "valid.png"
    valid.parent.mkdir(parents=True)
    Image.new("RGB", (3, 4), "red").save(valid)
    (demo_root / "outputs").mkdir()
    Image.new("RGB", (3, 4), "blue").save(demo_root / "outputs" / "result.png")
    outside = tmp_path / "outside.png"
    Image.new("RGB", (3, 4), "green").save(outside)
    (valid.parent / "escape.png").symlink_to(outside)
    monkeypatch.setattr(collage_adapter, "DEMO_ROOT", demo_root)
    monkeypatch.setattr(collage_adapter, "TEMPLATES_ROOT", demo_root / "templates")

    template = _write_catalog_template(
        demo_root,
        "ready",
        toolflow_enabled=True,
        preview_images=[{"path": "references/ready/valid.png", "label": "Valid"}],
    )
    assert collage_adapter.resolve_preview_file(
        "ready", 0, require_toolflow=True,
    ) == valid.resolve()

    invalid_paths = [
        str(outside),
        "../outside.png",
        "outputs/result.png",
        "references/ready/missing.png",
        "references/ready/escape.png",
    ]
    for relative in invalid_paths:
        template["preview_images"] = [{"path": relative}]
        (demo_root / "templates" / "ready.json").write_text(
            json.dumps(template), encoding="utf-8",
        )
        with pytest.raises(ValueError):
            collage_adapter.resolve_preview_file("ready", 0, require_toolflow=True)


def test_real_templates_report_computed_needs():
    pixelart = collage_adapter.load_template_by_id("pixelart-cards")
    showcase = collage_adapter.load_template_by_id("four-panel-showcase")

    assert collage_adapter.template_need(pixelart) == 1
    assert collage_adapter.template_need(showcase) == 4


def test_real_production_catalog_has_only_approved_templates_and_valid_previews():
    catalog = collage_adapter.list_templates()

    assert {item["id"] for item in catalog} == {
        "android-social-5",
        "arched-window",
        "dating",
        "dream-vision-board",
        "four-panel-showcase",
        "pink-journal",
        "wide-canvas",
        "warm-editorial-style",
    }
    for template in catalog:
        assert template["preview_images"]
        for index in range(len(template["preview_images"])):
            path = collage_adapter.resolve_preview_file(
                template["id"], index, require_toolflow=True,
            )
            with Image.open(path) as image:
                image.verify()


def test_template_need_rejects_malformed_screenshot_indexes():
    template = _template()
    template["steps"][0]["params"]["index"] = -1

    with pytest.raises(ValueError, match="index"):
        collage_adapter.template_need(template)


def test_build_project_input_preserves_selected_page_order(tmp_path):
    product = _product(tmp_path)
    template = _template()
    template["steps"].append(
        {"id": "shot2", "type": "load_asset", "params": {"from": "screenshots", "index": 1}}
    )

    shared = collage_adapter.build_project_input(product, template, (3, 1))

    assert shared.screenshots == (product["pages"][2]["screenshot"], product["pages"][0]["screenshot"])
    assert shared.slogans == ("Title 3", "Title 1")
    assert shared.canvas.w == config.CANVAS_WIDTH
    assert shared.canvas.h == config.CANVAS_HEIGHT


def test_build_project_input_rejects_unknown_or_duplicate_pages(tmp_path):
    product = _product(tmp_path)

    with pytest.raises(ValueError, match="source_pages"):
        collage_adapter.build_project_input(product, _template(), (1, 1))
    with pytest.raises(ValueError, match="source_pages"):
        collage_adapter.build_project_input(product, _template(), (5,))


def test_run_variant_loads_selected_absolute_project_screenshot(tmp_path, monkeypatch):
    """Selected project screenshots are authorized runtime inputs, not template assets."""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    product = _product(tmp_path)

    manifest = collage_adapter.run_template_variant(
        product, _template(), (1,), "20260817-120000", 1, {"seed": 7},
    )

    assert manifest.status == "done"
    assert len(manifest.artifacts) == 1
    artifact = config.OUTPUT_DIR / manifest.artifacts[0].rel_path
    with Image.open(artifact) as image:
        assert image.getpixel((0, 0)) == (255, 0, 0)


def test_resolve_asset_allows_only_explicit_absolute_runtime_inputs(tmp_path):
    approved = tmp_path / "approved.png"
    unapproved = tmp_path / "unapproved.png"
    Image.new("RGB", (1, 1), "red").save(approved)
    Image.new("RGB", (1, 1), "blue").save(unapproved)

    resolved = collage_adapter._resolve_asset(
        str(approved), allowed_absolute=(str(approved),),
    )

    assert resolved == str(approved.resolve())
    with pytest.raises(ValueError, match="未获授权"):
        collage_adapter._resolve_asset(
            str(unapproved), allowed_absolute=(str(approved),),
        )
    with pytest.raises(ValueError, match="越出 demo 根目录"):
        collage_adapter._resolve_asset("../outside.png")


def test_run_variant_expands_list_outputs_and_archives_metadata(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    demo_projects_before = _dir_entries(collage_adapter.DEMO_ROOT / "projects")
    demo_outputs_before = _dir_entries(collage_adapter.DEMO_ROOT / "outputs")
    output = [Image.new("RGB", (5, 6), "red"), Image.new("RGB", (5, 6), "blue")]
    observed = {}

    def fake_run(template, shared, **kwargs):
        observed["template"] = template
        observed["seed"] = kwargs["seed"]
        return SimpleNamespace(outputs=[output], seed=kwargs["seed"], products={"tiles": output}, quality_reports={"tiles": {"score": 9}}, timings=[{"step_id": "tiles", "status": "ok"}])

    monkeypatch.setattr(collage_adapter, "engine_run", fake_run)
    template = _template(["tiles"])
    template["steps"].append({"id": "tiles", "type": "slice_tiles", "inputs": "shot"})
    manifest = collage_adapter.run_template_variant(
        _product(tmp_path), template, (1,), "20260814-120000", 1, {"seed": 41}
    )

    assert manifest.status == "done"
    assert manifest.seed == 41
    assert [item.position for item in manifest.artifacts] == [1, 2]
    assert all((config.OUTPUT_DIR / item.rel_path).is_file() for item in manifest.artifacts)
    variant_dir = config.OUTPUT_DIR / "focus-app" / "collage" / "20260814-120000" / "v1"
    assert json.loads((variant_dir / "template.json").read_text())["id"] == "test-template"
    assert json.loads((variant_dir / "quality_reports.json").read_text())["tiles"]["score"] == 9
    assert json.loads((variant_dir / "timings.json").read_text())[0]["step_id"] == "tiles"
    assert observed["template"] is not template
    assert _dir_entries(collage_adapter.DEMO_ROOT / "projects") == demo_projects_before
    assert _dir_entries(collage_adapter.DEMO_ROOT / "outputs") == demo_outputs_before


def test_run_variant_forwards_seed_and_step_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    image = Image.new("RGB", (5, 6), "red")
    steps = []
    monkeypatch.setitem(collage_adapter.HANDLERS, "load_asset", lambda ctx, inputs, params: image)

    def fake_run(template, shared, **kwargs):
        produced = kwargs["handlers"]["load_asset"](object(), [], {})
        return SimpleNamespace(outputs=[produced], seed=kwargs["seed"], products={"shot": produced}, quality_reports={}, timings=[])

    monkeypatch.setattr(collage_adapter, "engine_run", fake_run)
    manifest = collage_adapter.run_template_variant(
        _product(tmp_path), _template(), (1,), "20260814-120001", 1, {"seed": 73},
        on_step=steps.append,
    )

    assert manifest.seed == 73
    assert steps == ["load_asset"]


def test_run_batch_isolates_failed_variants_and_reports_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    calls = []

    def fake_variant(product, template, source_pages, batch_stamp, variant, options, on_step=None):
        if variant == 2:
            raise RuntimeError("provider down")
        return collage_adapter._error_manifest(product, template, source_pages, batch_stamp, variant, options, None)

    monkeypatch.setattr(collage_adapter, "run_template_variant", fake_variant)
    manifests = collage_adapter.run_template_batch(
        _product(tmp_path), _template(), (1,), "20260814-120000", 3, {},
        on_variant=lambda index, manifest: calls.append((index, manifest.status)),
    )

    assert [manifest.variant for manifest in manifests] == [1, 2, 3]
    assert [manifest.status for manifest in manifests] == ["error", "error", "error"]
    assert manifests[1].warnings[0]["message"] == "provider down"
    assert calls == [(1, "error"), (2, "error"), (3, "error")]


def test_unknown_template_id_is_rejected():
    with pytest.raises(ValueError, match="未知模板"):
        collage_adapter.load_template_by_id("missing-template")
