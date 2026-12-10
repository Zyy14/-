from __future__ import annotations

import copy
from pathlib import Path
from types import SimpleNamespace

import pytest
from PIL import Image

import config
from core import collage_adapter
from core.collage_ai_facade import CollageAIFacade, allocate_template_model_paths
from demo.collage_poster import ai_client
from demo.collage_poster.engine.context import Context
from demo.collage_poster.engine.project_input import Canvas, ProjectInput
from demo.collage_poster.handlers._events import emit_fallback


class _Base:
    def __init__(self, exc=None):
        self.exc = exc
        self.calls = 0

    def image_to_image(self, reference, prompt, **kwargs):
        self.calls += 1
        if self.exc:
            raise self.exc
        return "ok"


def test_openai_moderation_is_non_retryable_and_records_model(monkeypatch):
    events = []
    recorded = []
    monkeypatch.setattr("core.collage_ai_facade.record_moderation_hit", recorded.append)
    base = _Base(ai_client.ModerationBlocked("blocked"))
    facade = CollageAIFacade(base, events.append)

    with pytest.raises(ai_client.ModerationBlocked):
        facade.image_to_image("/models/person.png", "prompt", backend="chatgpt_image")

    assert base.calls == 1
    assert recorded == ["/models/person.png"]
    assert events == [{"stage": "image_to_image", "code": "moderation_blocked", "retryable": True, "message": "blocked"}]


def test_gemini_safety_does_not_blacklist_model(monkeypatch):
    recorded = []
    monkeypatch.setattr("core.collage_ai_facade.record_moderation_hit", recorded.append)
    facade = CollageAIFacade(_Base(ai_client.ModerationBlocked("safety")), lambda event: None)

    with pytest.raises(ai_client.ModerationBlocked):
        facade.image_to_image("/models/person.png", "prompt", backend="gemini")

    assert recorded == []


def test_openai_moderation_records_picked_path_from_image_metadata(monkeypatch):
    recorded = []
    monkeypatch.setattr("core.collage_ai_facade.record_moderation_hit", recorded.append)
    reference = Image.new("RGBA", (2, 2))
    reference.info["picked_path"] = "/models/picked.png"
    facade = CollageAIFacade(_Base(ai_client.ModerationBlocked("blocked")), lambda event: None)

    with pytest.raises(ai_client.ModerationBlocked):
        facade.image_to_image(reference, "prompt", backend="chatgpt_image")

    assert recorded == ["/models/picked.png"]


def test_default_openai_backend_records_metadata_from_reference_list(monkeypatch):
    recorded = []
    monkeypatch.setattr("core.collage_ai_facade.record_moderation_hit", recorded.append)
    reference = Image.new("RGBA", (2, 2))
    reference.info["picked_path"] = "/models/list-picked.png"
    facade = CollageAIFacade(_Base(ai_client.ModerationBlocked("blocked")), lambda event: None)

    with pytest.raises(ai_client.ModerationBlocked):
        facade.image_to_image([reference], "prompt", backend=None)

    assert recorded == ["/models/list-picked.png"]


def test_transient_failure_is_reported_retryable_without_facade_retry():
    events = []
    base = _Base(ai_client.AIGenerationError("gateway timeout"))
    facade = CollageAIFacade(base, events.append)

    with pytest.raises(ai_client.AIGenerationError):
        facade.image_to_image("ref", "prompt", backend="chatgpt_image")

    assert base.calls == 1
    assert events[0]["code"] == "ai_generation_error"
    assert events[0]["retryable"] is True


def test_template_model_allocation_uses_steps_and_excludes_unavailable(monkeypatch):
    calls = []

    def fake_pick(gender, count, *, rng, exclude):
        calls.append((gender, count, set(exclude)))
        pool = {"female": ["f1", "f2"], "male": ["m1"]}[gender]
        return [value for value in pool if value not in exclude][:count]

    monkeypatch.setattr("core.collage_ai_facade.pick_model_refs", fake_pick)
    monkeypatch.setattr("core.collage_ai_facade.blacklisted_refs", lambda: {"f1"})
    monkeypatch.setattr("core.collage_ai_facade.exhausted_refs", lambda: {"dead"})
    template = {"steps": [
        {"id": "hero", "type": "pick_person", "params": {"gender": "female", "distinct_group": "g"}},
        {"id": "support", "type": "pick_person", "params": {"gender": "male"}},
    ]}

    allocated = allocate_template_model_paths(template, (1, 2, 3), 17)

    assert allocated == {"hero": "f2", "support": "m1"}
    assert all({"f1", "dead"}.issubset(excluded) for _, _, excluded in calls)


def test_blacklisted_picked_path_is_redrawn(monkeypatch):
    """已固化的人选若已进黑名单，不能原样复用，要重新抽。"""
    monkeypatch.setattr(
        "core.collage_ai_facade.pick_model_refs",
        lambda gender, count, rng=None, exclude=None: ["fresh.png"],
    )
    monkeypatch.setattr("core.collage_ai_facade.blacklisted_refs", lambda: {"/fixed/person.png"})
    monkeypatch.setattr("core.collage_ai_facade.exhausted_refs", lambda: set())
    template = {"steps": [{
        "id": "hero", "type": "pick_person",
        "params": {"gender": "female", "picked_path": "/fixed/person.png"},
    }]}

    assert allocate_template_model_paths(template, (1,), 2) == {"hero": "fresh.png"}


def test_run_redraws_model_instead_of_replaying_snapshot(tmp_path, monkeypatch):
    """每次跑模板都丢掉上次固化的模特，并用新的种子重新抽。"""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    shot = tmp_path / "shot.png"
    Image.new("RGB", (10, 20), "white").save(shot)
    old = tmp_path / "old.png"
    Image.new("RGB", (10, 20), "black").save(old)
    product = {
        "id": "app", "name": "App", "description": "desc",
        "pages": [{"index": 1, "title": "Title", "screenshot": str(shot)}],
    }
    template = {
        "id": "reliable", "label": "Reliable", "steps": [
            {"id": "shot", "type": "load_asset", "params": {"from": "screenshots", "index": 0}},
            {"id": "hero", "type": "pick_person",
             "params": {"gender": "female", "picked_path": str(old)}},
        ], "outputs": ["shot"],
    }
    seen = {}

    def alloc(snapshot, pages, seed):
        hero = next(step for step in snapshot["steps"] if step["id"] == "hero")
        seen["picked"] = (hero.get("params") or {}).get("picked_path")
        seen["seed"] = seed
        return {"hero": str(tmp_path / "new.png")}

    monkeypatch.setattr(collage_adapter, "allocate_template_model_paths", alloc)

    def fake_run(effective, shared, **kwargs):
        image = Image.new("RGB", (5, 6), "red")
        return SimpleNamespace(outputs=[image], seed=7, quality_reports={}, timings=[], products={"shot": image})

    monkeypatch.setattr(collage_adapter, "engine_run", fake_run)
    collage_adapter.run_template_variant(product, template, (1,), "batch", 1, {"seed": 7})

    assert seen["picked"] is None
    assert seen["seed"] != 7


def test_existing_picked_paths_replay_without_allocating(monkeypatch):
    monkeypatch.setattr("core.collage_ai_facade.pick_model_refs", lambda *a, **k: pytest.fail("must not allocate"))
    template = {"steps": [{"id": "hero", "type": "pick_person", "params": {"picked_path": "/fixed/person.png"}}]}

    assert allocate_template_model_paths(template, (1,), 2) == {"hero": "/fixed/person.png"}


def test_distinct_group_rejects_duplicate_allocations(monkeypatch):
    monkeypatch.setattr("core.collage_ai_facade.pick_model_refs", lambda *args, **kwargs: ["same", "same"])
    monkeypatch.setattr("core.collage_ai_facade.blacklisted_refs", lambda: set())
    monkeypatch.setattr("core.collage_ai_facade.exhausted_refs", lambda: set())
    template = {"steps": [
        {"id": "one", "type": "pick_person", "params": {"gender": "female", "distinct_group": "cast"}},
        {"id": "two", "type": "pick_person", "params": {"gender": "female", "distinct_group": "cast"}},
    ]}

    with pytest.raises(ValueError, match="distinct_group"):
        allocate_template_model_paths(template, (), 4)


def test_emit_fallback_is_optional_and_json_safe():
    events = []
    shared = ProjectInput("App", "desc", "slogan", ("shot.png",), Canvas(10, 20))
    ctx = Context(shared=shared, ai=None, resolve_asset=lambda path: path, seed=1, options={"event_sink": events.append})

    emit_fallback(ctx, "title", "artword_failed", "pil", detail=Path("bad"))

    assert events == [{"stage": "title", "code": "artword_failed", "retryable": False, "message": "bad", "fallback": "pil"}]
    emit_fallback(SimpleNamespace(options={}), "ignored", "ignored", "ignored")


def test_adapter_injects_fixed_paths_and_collects_fallback_warning(tmp_path, monkeypatch):
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    shot = tmp_path / "shot.png"
    Image.new("RGB", (10, 20), "white").save(shot)
    model = tmp_path / "model.png"
    Image.new("RGB", (10, 20), "black").save(model)
    product = {"id": "app", "name": "App", "description": "desc", "pages": [{"index": 1, "title": "Title", "screenshot": str(shot)}]}
    template = {
        "id": "reliable", "label": "Reliable", "steps": [
            {"id": "shot", "type": "load_asset", "params": {"from": "screenshots", "index": 0}},
            {"id": "hero", "type": "pick_person", "params": {"gender": "female"}},
        ], "outputs": ["shot"],
    }
    observed = {}
    monkeypatch.setattr(collage_adapter, "allocate_template_model_paths", lambda *args: {"hero": str(model)})

    def fake_run(effective, shared, **kwargs):
        observed["template"] = copy.deepcopy(effective)
        kwargs["options"]["event_sink"]({"stage": "title", "code": "artword_failed", "retryable": False, "message": "fallback", "fallback": "pil"})
        image = Image.new("RGB", (5, 6), "red")
        return SimpleNamespace(outputs=[image], seed=7, quality_reports={}, timings=[], products={"shot": image})

    monkeypatch.setattr(collage_adapter, "engine_run", fake_run)
    manifest = collage_adapter.run_template_variant(product, template, (1,), "batch", 1, {"seed": 7})

    hero = next(step for step in observed["template"]["steps"] if step["id"] == "hero")
    assert hero["params"]["picked_path"] == str(model)
    assert manifest.warnings[0]["fallback"] == "pil"
    assert "event_sink" not in manifest.options
