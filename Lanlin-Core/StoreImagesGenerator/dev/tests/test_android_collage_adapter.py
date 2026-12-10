import json
from pathlib import Path
from types import SimpleNamespace

from PIL import Image

import config
from core import collage_adapter


def _android_template() -> dict:
    steps = [
        {"id": f"shot{i}", "type": "load_asset", "params": {"from": "screenshots", "index": i}}
        for i in range(5)
    ]
    steps.extend(
        {"id": f"g{i}", "type": "resolve_layout", "inputs": f"shot{i}", "params": {"tile": i}}
        for i in range(5)
    )
    return {
        "id": "android-test",
        "label": "Android test",
        "platform": "android",
        "canvas": {"w": 1242, "h": 2208},
        "tiles": 5,
        "page_roles": ["gallery", "profile", "call", "chat", "chat_list", "showcase"],
        "required_roles": ["call"],
        "layout_profiles": {
            "gallery": "tilted_overflow",
            "profile": "clean_showcase",
            "call": "large_call",
            "chat": "chat_focus",
            "chat_list": "chat_focus",
            "showcase": "clean_showcase",
        },
        "people_policy": {"female": "off", "male": "off"},
        "steps": steps,
        "outputs": ["shot0"],
    }


def _five_page_product(tmp_path: Path) -> dict:
    pages = []
    for index, role in enumerate(("gallery", "profile", "call", "chat", "chat_list"), start=1):
        path = tmp_path / f"shot-{index}.png"
        Image.new("RGB", (40, 80), (index * 30, 20, 10)).save(path)
        pages.append({"index": index, "title": f"Title {index}", "screenshot": str(path), "role": role, "confidence": 0.9})
    return {"id": "android-app", "name": "Android App", "description": "Social app", "pages": pages}


def test_android_project_input_uses_template_canvas_without_changing_global_config(tmp_path):
    product = _five_page_product(tmp_path)
    shared = collage_adapter.build_project_input(product, _android_template(), (1, 2, 3, 4, 5))
    assert (shared.canvas.w, shared.canvas.h, shared.canvas.tiles) == (1242, 2208, 5)
    assert (config.CANVAS_WIDTH, config.CANVAS_HEIGHT) != (1242, 2208)


def test_android_variant_archives_page_plan_and_template_snapshot(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    observed = {}

    def fake_run(template, shared, **kwargs):
        observed["template"] = template
        return SimpleNamespace(
            outputs=[Image.new("RGB", (1242, 2208), "white")],
            seed=kwargs["seed"], products={}, quality_reports={}, timings=[],
        )

    monkeypatch.setattr(collage_adapter, "engine_run", fake_run)
    manifest = collage_adapter.run_template_variant(
        _five_page_product(tmp_path), _android_template(), (1, 2, 3, 4, 5),
        "20260827-120000", 1, {"seed": 9},
    )
    assert manifest.template_metadata["platform"] == "android"
    assert len(manifest.template_metadata["page_plan"]["pages"]) == 5
    archived = config.OUTPUT_DIR / "android-app" / "collage" / "20260827-120000" / "v1" / "template.json"
    payload = json.loads(archived.read_text())
    assert payload["runtime_page_plan"]["pages"][2]["layout_profile"] == "large_call"
    resolve_steps = [step for step in observed["template"]["steps"] if step["type"] == "resolve_layout"]
    assert resolve_steps[2]["params"]["layout"]["phone_height_frac"] == 0.9
    assert resolve_steps[2]["params"]["runtime_page"]["role"] == "call"
    assert observed["template"] is not _android_template()
