from __future__ import annotations

import json
import threading
import time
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


def test_run_variant_without_seed_does_not_reuse_variant_number_for_model_allocation(
    tmp_path, monkeypatch,
):
    """未显式传 seed 时，模特分配种子不能退化成套号 variant——否则任意产品/任意批次的
    「第 1 套」都会用同一个 random.Random(1) 抽出完全相同的模特（回归 bug：模板生成
    时模特总是抽到同一个）。生成的种子还要落进 manifest.options，供整套重跑复现。"""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    product = _product(tmp_path)
    seen_seeds: list[int] = []

    def fake_allocate(snapshot, source_pages, seed):
        seen_seeds.append(seed)
        return {}

    def fake_run(effective, shared, **kwargs):
        image = Image.new("RGB", (5, 6), "red")
        return SimpleNamespace(
            outputs=[image], seed=kwargs["seed"], quality_reports={}, timings=[],
            products={"shot": image},
        )

    monkeypatch.setattr(collage_adapter, "allocate_template_model_paths", fake_allocate)
    monkeypatch.setattr(collage_adapter, "engine_run", fake_run)

    manifest_a = collage_adapter.run_template_variant(
        product, _template(), (1,), "batch-a", 1, {},
    )
    manifest_b = collage_adapter.run_template_variant(
        product, _template(), (1,), "batch-b", 1, {},
    )

    assert seen_seeds[0] != 1 and seen_seeds[1] != 1
    assert seen_seeds[0] != seen_seeds[1]
    assert manifest_a.seed == seen_seeds[0]
    assert manifest_a.options["seed"] == seen_seeds[0]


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
    assert sorted(calls) == [(1, "error"), (2, "error"), (3, "error")]


def test_run_batch_keeps_two_variants_in_flight_and_preserves_order(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    in_flight = 0
    peak = 0
    lock = threading.Lock()
    release = threading.Event()
    third_entered = threading.Event()

    def fake_variant(product, template, source_pages, batch_stamp, variant, options, on_step=None):
        nonlocal in_flight, peak
        with lock:
            in_flight += 1
            peak = max(peak, in_flight)
            if variant == 3:
                third_entered.set()
        if variant in (1, 2):
            assert release.wait(timeout=2)
        with lock:
            in_flight -= 1
        if variant == 2:
            raise RuntimeError("provider down")
        return collage_adapter._error_manifest(
            product, template, source_pages, batch_stamp, variant, options, None,
        )

    monkeypatch.setattr(collage_adapter, "run_template_variant", fake_variant)
    holder = {}

    def execute():
        holder["manifests"] = collage_adapter.run_template_batch(
            _product(tmp_path), _template(), (1,), "20260814-120000", 3, {},
        )

    thread = threading.Thread(target=execute)
    thread.start()
    for _ in range(200):
        with lock:
            if peak >= 2:
                break
        time.sleep(0.01)
    time.sleep(0.05)
    with lock:
        assert peak == 2
        assert not third_entered.is_set()
    release.set()
    thread.join(timeout=3)
    assert not thread.is_alive()
    manifests = holder["manifests"]
    assert [manifest.variant for manifest in manifests] == [1, 2, 3]
    assert manifests[1].warnings[0]["message"] == "provider down"
    assert third_entered.is_set()


def test_run_variant_defaults_to_parallel_and_clamps_workers(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    image = Image.new("RGB", (5, 6), "red")
    monkeypatch.setitem(collage_adapter.HANDLERS, "load_asset", lambda ctx, inputs, params: image)
    observed = {}

    def fake_run(template, shared, **kwargs):
        observed["parallel"] = kwargs["parallel"]
        observed["max_workers"] = kwargs["max_workers"]
        produced = kwargs["handlers"]["load_asset"](object(), [], {})
        return SimpleNamespace(
            outputs=[produced], seed=kwargs["seed"], products={"shot": produced},
            quality_reports={}, timings=[],
        )

    monkeypatch.setattr(collage_adapter, "engine_run", fake_run)
    product = _product(tmp_path)
    template = _template()
    collage_adapter.run_template_variant(product, template, (1,), "20260814-120010", 1, {})
    assert observed == {"parallel": True, "max_workers": 10}
    collage_adapter.run_template_variant(
        product, template, (1,), "20260814-120011", 1, {"parallel": False, "max_workers": 99},
    )
    assert observed == {"parallel": False, "max_workers": 10}


def test_unknown_template_id_is_rejected():
    with pytest.raises(ValueError, match="未知模板"):
        collage_adapter.load_template_by_id("missing-template")


def test_pick_random_template_only_considers_eligible_templates(monkeypatch):
    monkeypatch.setattr(
        collage_adapter, "list_templates",
        lambda: [{"id": "small", "need": 1}, {"id": "mid", "need": 4}, {"id": "big", "need": 10}],
    )
    captured = {}

    def _choice(seq):
        captured["seq"] = list(seq)
        return seq[0]

    monkeypatch.setattr(collage_adapter.random, "choice", _choice)

    result = collage_adapter.pick_random_template(4)

    assert captured["seq"] == ["small", "mid"]
    assert result == "small"


def test_pick_random_template_returns_none_when_nothing_fits(monkeypatch):
    monkeypatch.setattr(
        collage_adapter, "list_templates", lambda: [{"id": "big", "need": 10}],
    )

    assert collage_adapter.pick_random_template(4) is None


def test_pick_random_template_includes_designer_templates_when_shots_are_fewer(monkeypatch):
    """设计台模板截图不够时仍可被随机选中；手写模板继续要求 need<=截图数。"""
    monkeypatch.setattr(
        collage_adapter, "list_templates",
        lambda: [
            {"id": "hand", "need": 4},
            {"id": "desk", "need": 10, "engine": "designer_ai"},
        ],
    )
    captured = {}

    def _choice(seq):
        captured["seq"] = list(seq)
        return seq[0]

    monkeypatch.setattr(collage_adapter.random, "choice", _choice)

    assert collage_adapter.pick_random_template(2) == "desk"
    assert captured["seq"] == ["desk"]


def test_cycle_source_pages_repeats_available_indexes():
    assert collage_adapter.cycle_source_pages((1, 2), 4) == (1, 2, 1, 2)
    assert collage_adapter.cycle_source_pages((1, 3), 4) == (1, 3, 1, 3)
    assert collage_adapter.cycle_source_pages((3, 1), 3) == (3, 1, 3)


def test_cycle_source_pages_rejects_empty_pool():
    with pytest.raises(ValueError, match="项目没有可用截图"):
        collage_adapter.cycle_source_pages((), 2)


def test_resolve_designer_source_pages_cycles_requested_order_and_drops_gaps():
    product = {
        "pages": [
            {"index": 1, "screenshot": "/a.png"},
            {"index": 2, "screenshot": None},
            {"index": 3, "screenshot": "/c.png"},
        ],
    }

    assert collage_adapter.resolve_designer_source_pages(product, (3, 1, 2), 4) == (3, 1, 3, 1)


def test_resolve_designer_source_pages_random_uses_index_order():
    product = {
        "pages": [
            {"index": 3, "screenshot": "/c.png"},
            {"index": 1, "screenshot": "/a.png"},
            {"index": 2, "screenshot": ""},
        ],
    }

    assert collage_adapter.resolve_designer_source_pages(product, None, 4) == (1, 3, 1, 3)


def test_resolve_designer_source_pages_falls_back_when_selection_has_no_shots():
    product = {"pages": [{"index": 1, "screenshot": "/a.png"}]}

    assert collage_adapter.resolve_designer_source_pages(product, (4,), 4) == (1, 1, 1, 1)


# ── engine="designer_ai"：主工具接入模板设计台发布的模板 ──────────────────────


def _designer_template(n=2) -> dict:
    return {
        "id": "designer-tpl",
        "label": "Designer",
        "engine": "designer_ai",
        "toolflow_enabled": True,
        "tiles": n,
        "pages": [
            {
                "index": i,
                "prompt": f"p{i}",
                "bg_prompt": f"bg{i}",
                "ref_image": f"references/designer-tpl/evidence/page_{i}.png",
            }
            for i in range(n)
        ],
    }


def test_validated_template_accepts_designer_ai_pages_and_skips_step_dag_validation():
    """designer_ai 模板没有 steps，不该被 validate_template（step-DAG 校验）拒绝。"""
    snapshot = collage_adapter._validated_template(_designer_template(2))

    assert snapshot["engine"] == "designer_ai"
    assert len(snapshot["pages"]) == 2


@pytest.mark.parametrize("bad_pages", [
    None,
    [],
    [{"prompt": "x", "ref_image": "a"}],
    [{"index": 0, "ref_image": "a"}],
    [{"index": 0, "prompt": "", "ref_image": "a"}],
    [{"index": 0, "prompt": "x", "ref_image": ""}],
    [{"index": 0, "prompt": "x", "ref_image": "a"}, {"index": 0, "prompt": "y", "ref_image": "b"}],
])
def test_validated_template_rejects_malformed_designer_ai_pages(bad_pages):
    template = _designer_template(1)
    template["pages"] = bad_pages

    with pytest.raises(ValueError):
        collage_adapter._validated_template(template)


def test_validated_template_accepts_full_image_without_page_prompt():
    """整图页的页面 Prompt 可空，整图 Prompt 或背景 Prompt 有一个即可。"""
    template = _designer_template(1)
    page = template["pages"][0]
    page["prompt"] = ""
    page["ai_prompt"] = "Keep the phone. Change the theme."
    page["bg_prompt"] = ""
    collage_adapter._validated_template(template)

    page["ai_prompt"] = "   "
    page["bg_prompt"] = {"prompt": "soft gradient", "size": "1290x2796"}
    collage_adapter._validated_template(template)


def test_validated_template_rejects_full_image_without_ai_or_background_prompt():
    """整图页只写页面 Prompt、两个方向都空时，模板不能进生产。"""
    template = _designer_template(1)
    page = template["pages"][0]
    page["prompt"] = "page skeleton is not a direction"
    page["ai_prompt"] = " "
    page["bg_prompt"] = ""

    with pytest.raises(ValueError, match="整图 Prompt 或背景 Prompt"):
        collage_adapter._validated_template(template)


def test_validated_template_layout_page_still_requires_page_prompt():
    """布局贴图页仍要求页面 Prompt，背景 Prompt 不能代替。"""
    template = _designer_template(1)
    page = template["pages"][0]
    page["render_mode"] = "fan"
    page["prompt"] = "  "
    page["bg_prompt"] = "background"
    page["ai_prompt"] = "Keep the phone."

    with pytest.raises(ValueError, match=r"pages\[0\]\.prompt"):
        collage_adapter._validated_template(template)


def test_template_need_counts_designer_ai_pages():
    assert collage_adapter.template_need(_designer_template(3)) == 3


def test_template_need_skips_designer_pages_without_screenshot():
    """第一张上架图不展示截图时，素材位只计其余页。"""
    template = _designer_template(5)
    template["pages"][0]["has_screenshot"] = False
    template["pages"][2]["render_mode"] = "layout_decorate"
    template["pages"][2]["has_screenshot"] = False

    assert collage_adapter.template_need(template) == 4


def test_run_template_variant_dispatches_designer_ai_templates_to_designer_runtime(
    tmp_path, monkeypatch,
):
    """engine="designer_ai" 的模板不走 step-DAG engine_run，改分派到
    core.designer.runtime.run_designer_template，产出的 manifest 与 step-DAG 分支
    完全同构（manifest.engine 是清单契约固定值 "collage"，不等于模板自身的 engine）。
    """
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    product = _product(tmp_path)
    template = _designer_template(1)

    captured = {}

    def fake_run(product_arg, template_arg, source_pages, options):
        captured["product"] = product_arg
        captured["template_id"] = template_arg["id"]
        captured["source_pages"] = source_pages
        return [Image.new("RGB", (5, 6), "red")]

    from core.designer import runtime as designer_runtime
    monkeypatch.setattr(designer_runtime, "run_designer_template", fake_run)

    manifest = collage_adapter.run_template_variant(
        product, template, (1,), "20260921-000000", 1, {"seed": 5},
    )

    assert manifest.status == "done"
    assert manifest.engine == "collage"
    assert manifest.template_id == "designer-tpl"
    assert len(manifest.artifacts) == 1
    assert captured["source_pages"] == (1,)
    assert captured["template_id"] == "designer-tpl"
    artifact = config.OUTPUT_DIR / manifest.artifacts[0].rel_path
    with Image.open(artifact) as image:
        assert image.getpixel((0, 0)) == (255, 0, 0)


def test_retry_designer_page_overwrites_only_the_selected_png(tmp_path, monkeypatch):
    """单张重试用归档模板重跑指定页，只覆盖这一张。"""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    product = _product(tmp_path)
    template = _designer_template(2)
    from core.designer import runtime as designer_runtime

    def fake_run(_product, template_arg, _source_pages, _options, page_position=None):
        count = 1 if page_position else len(template_arg["pages"])
        return [Image.new("RGB", (6, 6), (255, 0, 0)) for _ in range(count)]

    monkeypatch.setattr(designer_runtime, "run_designer_template", fake_run)
    manifest = collage_adapter.run_template_variant(
        product, template, (1, 2), "batch", 1, {"seed": 3},
    )
    kept = (config.OUTPUT_DIR / manifest.artifacts[0].rel_path).read_bytes()
    seen = {}

    def fake_retry(_product, template_arg, source_pages, options, *, page_position=None):
        seen["page_position"] = page_position
        seen["template_id"] = template_arg["id"]
        seen["engine"] = template_arg["engine"]
        seen["source_pages"] = source_pages
        seen["seed"] = options.get("seed")
        return [Image.new("RGB", (6, 6), (0, 0, 255))]

    monkeypatch.setattr(designer_runtime, "run_designer_template", fake_retry)

    rel = collage_adapter.retry_designer_page(product, "batch", 1, 2)

    assert rel == [manifest.artifacts[1].rel_path]
    rel = rel[0]
    assert seen == {
        "page_position": 2,
        "template_id": "designer-tpl",
        "engine": "designer_ai",
        "source_pages": (1, 2),
        "seed": 3,
    }
    assert (config.OUTPUT_DIR / manifest.artifacts[0].rel_path).read_bytes() == kept
    with Image.open(config.OUTPUT_DIR / rel) as image:
        assert image.getpixel((0, 0)) == (0, 0, 255)


def test_retry_designer_page_keeps_the_file_when_generation_fails(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    product = _product(tmp_path)
    template = _designer_template(1)
    from core.designer import runtime as designer_runtime

    monkeypatch.setattr(
        designer_runtime, "run_designer_template",
        lambda *_a, **_k: [Image.new("RGB", (4, 4), (1, 2, 3))],
    )
    manifest = collage_adapter.run_template_variant(
        product, template, (1,), "batch", 1, {},
    )
    original = (config.OUTPUT_DIR / manifest.artifacts[0].rel_path).read_bytes()

    def boom(*_a, **_k):
        raise RuntimeError("model down")

    monkeypatch.setattr(designer_runtime, "run_designer_template", boom)

    with pytest.raises(RuntimeError, match="model down"):
        collage_adapter.retry_designer_page(product, "batch", 1, 1)

    assert (config.OUTPUT_DIR / manifest.artifacts[0].rel_path).read_bytes() == original


def test_retry_designer_page_rejects_step_dag_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    product = _product(tmp_path)
    template = _designer_template(1)
    from core.designer import runtime as designer_runtime

    monkeypatch.setattr(
        designer_runtime, "run_designer_template",
        lambda *_a, **_k: [Image.new("RGB", (4, 4), (1, 2, 3))],
    )
    collage_adapter.run_template_variant(product, template, (1,), "batch", 1, {})
    snapshot_path = config.OUTPUT_DIR / "focus-app" / "collage" / "batch" / "v1" / "template.json"
    payload = json.loads(snapshot_path.read_text(encoding="utf-8"))
    payload["engine"] = "collage"
    snapshot_path.write_text(json.dumps(payload), encoding="utf-8")

    with pytest.raises(ValueError, match="设计台"):
        collage_adapter.retry_designer_page(product, "batch", 1, 1)


def test_run_template_variant_designer_ai_rejects_mismatched_source_pages(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    product = _product(tmp_path)
    template = _designer_template(2)

    with pytest.raises(ValueError, match="pages 数量"):
        collage_adapter.run_template_variant(
            product, template, (1,), "20260921-000001", 1, {},
        )


def _point_catalog(monkeypatch, demo_root: Path) -> None:
    monkeypatch.setattr(collage_adapter, "DEMO_ROOT", demo_root)
    monkeypatch.setattr(collage_adapter, "TEMPLATES_ROOT", demo_root / "templates")


def test_list_template_availability_keeps_closed_templates_and_explains_blocked_ones(
    tmp_path, monkeypatch,
):
    demo_root = tmp_path / "demo"
    preview = demo_root / "references" / "ready" / "overall.png"
    preview.parent.mkdir(parents=True)
    Image.new("RGB", (3, 4), "red").save(preview)
    _write_catalog_template(demo_root, "hidden")
    _write_catalog_template(demo_root, "closed", toolflow_enabled=False)
    _write_catalog_template(
        demo_root,
        "broken",
        toolflow_enabled=True,
        preview_images=[{"path": "references/broken/missing.png", "label": "Missing"}],
    )
    _write_catalog_template(
        demo_root,
        "ready",
        label="Ready",
        toolflow_enabled=True,
        preview_images=[{"path": "references/ready/overall.png", "label": "Overall"}],
    )
    _write_catalog_template(
        demo_root,
        "from-designer",
        label="From designer",
        engine="designer_ai",
        toolflow_enabled=False,
    )
    (demo_root / "templates" / "corrupt.json").write_text("{", encoding="utf-8")
    _point_catalog(monkeypatch, demo_root)

    rows = collage_adapter.list_template_availability()

    assert [item["id"] for item in rows] == [
        "broken", "closed", "corrupt", "from-designer", "hidden", "ready",
    ]
    by_id = {item["id"]: item for item in rows}
    assert by_id["hidden"] == {
        "id": "hidden",
        "label": "Hidden",
        "source": "handwritten",
        "enabled": False,
        "admitted": False,
        "toggleable": True,
        "blocked_reason": "",
    }
    assert by_id["closed"]["enabled"] is False
    assert by_id["closed"]["admitted"] is False
    assert by_id["closed"]["toggleable"] is True
    assert by_id["ready"] == {
        "id": "ready",
        "label": "Ready",
        "source": "handwritten",
        "enabled": True,
        "admitted": True,
        "toggleable": True,
        "blocked_reason": "",
    }
    assert by_id["broken"]["enabled"] is True
    assert by_id["broken"]["admitted"] is False
    assert by_id["broken"]["toggleable"] is True
    assert by_id["broken"]["blocked_reason"]
    assert by_id["from-designer"]["source"] == "designer"
    assert by_id["from-designer"]["label"] == "From designer"
    assert by_id["corrupt"]["toggleable"] is False
    assert by_id["corrupt"]["enabled"] is False
    assert by_id["corrupt"]["admitted"] is False
    assert by_id["corrupt"]["blocked_reason"]


def _ready_template_text() -> str:
    return """{
  "id": "ready",
  "label": "Keep me",
  "toolflow_enabled": true,
  "tiles": 1,
  "note": "leave this sentence alone",
  "steps": [{"id": "shot", "type": "load_asset", "params": {"from": "screenshots", "index": 0}}],
  "outputs": ["shot"]
}
"""


def test_set_toolflow_enabled_changes_only_the_flag_and_random_pick(
    tmp_path, monkeypatch,
):
    demo_root = tmp_path / "demo"
    preview = demo_root / "references" / "ready" / "overall.png"
    preview.parent.mkdir(parents=True)
    Image.new("RGB", (3, 4), "red").save(preview)
    original = _ready_template_text().replace(
        '"tiles": 1,',
        '"tiles": 1,\n  "preview_images": [{"path": "references/ready/overall.png", "label": "Overall"}],',
    )
    path = demo_root / "templates" / "ready.json"
    path.parent.mkdir(parents=True)
    path.write_text(original, encoding="utf-8")
    _point_catalog(monkeypatch, demo_root)

    assert collage_adapter.pick_random_template(1) == "ready"

    result = collage_adapter.set_toolflow_enabled("ready", False)

    assert result == {"id": "ready", "enabled": False}
    updated = path.read_text(encoding="utf-8")
    assert updated.replace('"toolflow_enabled": false', '"toolflow_enabled": true') == original
    assert collage_adapter.list_templates() == []
    assert collage_adapter.pick_random_template(1) is None

    collage_adapter.set_toolflow_enabled("ready", True)

    assert path.read_text(encoding="utf-8") == original
    assert [item["id"] for item in collage_adapter.list_templates()] == ["ready"]
    assert collage_adapter.pick_random_template(1) == "ready"


def test_set_toolflow_enabled_rejects_bad_input_without_writing(tmp_path, monkeypatch):
    demo_root = tmp_path / "demo"
    path = demo_root / "templates" / "ready.json"
    path.parent.mkdir(parents=True)
    original = _ready_template_text()
    path.write_text(original, encoding="utf-8")
    mismatch = demo_root / "templates" / "mismatch.json"
    mismatch.write_text(original.replace('"id": "ready"', '"id": "other"'), encoding="utf-8")
    _point_catalog(monkeypatch, demo_root)

    with pytest.raises(ValueError, match="未知模板"):
        collage_adapter.set_toolflow_enabled("../ready", False)
    with pytest.raises(ValueError, match="布尔"):
        collage_adapter.set_toolflow_enabled("ready", "false")
    with pytest.raises(ValueError, match="未知模板"):
        collage_adapter.set_toolflow_enabled("missing", False)
    with pytest.raises(ValueError, match="模板无效"):
        collage_adapter.set_toolflow_enabled("mismatch", False)

    assert path.read_text(encoding="utf-8") == original
    assert '"toolflow_enabled": true' in mismatch.read_text(encoding="utf-8")


def test_set_toolflow_enabled_inserts_missing_flag_and_admits_template(
    tmp_path, monkeypatch,
):
    demo_root = tmp_path / "demo"
    preview = demo_root / "references" / "ready" / "overall.png"
    preview.parent.mkdir(parents=True)
    Image.new("RGB", (3, 4), "red").save(preview)
    original = """{
  "id": "ready",
  "label": "Keep me",
  "tiles": 1,
  "preview_images": [{"path": "references/ready/overall.png", "label": "Overall"}],
  "steps": [{"id": "shot", "type": "load_asset", "params": {"from": "screenshots", "index": 0}}],
  "outputs": ["shot"]
}
"""
    path = demo_root / "templates" / "ready.json"
    path.parent.mkdir(parents=True)
    path.write_text(original, encoding="utf-8")
    _point_catalog(monkeypatch, demo_root)

    assert collage_adapter.list_templates() == []

    collage_adapter.set_toolflow_enabled("ready", True)

    updated = path.read_text(encoding="utf-8")
    assert updated.count("toolflow_enabled") == 1
    assert '"label": "Keep me"' in updated
    assert json.loads(updated)["toolflow_enabled"] is True
    assert [item["id"] for item in collage_adapter.list_templates()] == ["ready"]


def test_template_1_cover_and_last_page_follow_the_current_product():
    """模板 1 的第 1、5 页不能把上一个产品的主题写进出图 Prompt。"""
    template = collage_adapter.load_template_by_id("Template 1")
    pages = {page["index"]: page for page in template["pages"]}
    cover = pages[0]["ai_prompt"]
    last = pages[4]["ai_prompt"]

    for prompt in (cover, last):
        lowered = prompt.lower()
        assert "baking" not in lowered
        assert "fragrance" not in lowered
        assert "current product document" in lowered
        assert "previous products" in lowered

    assert "no phone" in cover.lower()
    assert "do not add a person" in last.lower()
