from __future__ import annotations

import threading
import time

from PIL import Image

from demo.collage_poster.engine import Canvas, ProjectInput, run


def _shared():
    return ProjectInput("Demo", "desc", "slogan", ("a.png",), Canvas(20, 30))


def test_parallel_quality_gate_attempt_options_are_isolated():
    seen = []
    lock = threading.Lock()

    def source(ctx, inputs, params):
        return Image.new("RGB", (2, 2), "blue")

    def candidate(ctx, inputs, params):
        attempt = ctx.options.get("quality_gate_attempt")
        with lock:
            seen.append((params["id"], attempt))
        time.sleep(0.01)
        return Image.new("RGB", (2, 2), "red")

    class AI:
        def analyze_images(self, images, prompt, schema):
            return {"score": 80, "passed": True, "hard_fail": False,
                    "summary": "ok", "issues": [], "retry_hint": ""}

    gate = {"strategy": "best_of_all", "max_attempts": 2, "references": ["source"]}
    template = {"steps": [
        {"id": "source", "type": "source"},
        {"id": "a", "type": "candidate", "params": {"id": "a", "quality_gate": gate}},
        {"id": "b", "type": "candidate", "params": {"id": "b", "quality_gate": gate}},
    ], "outputs": ["a", "b"]}
    run(template, _shared(), ai=AI(), resolve_asset=lambda p: p,
        handlers={"source": source, "candidate": candidate}, parallel=True, max_workers=2)
    assert sorted(seen) == [("a", 1), ("a", 2), ("b", 1), ("b", 2)]


def test_parallel_records_step_timings():
    def work(ctx, inputs, params):
        time.sleep(0.01)
        return params["value"]

    result = run({"steps": [
        {"id": "a", "type": "work", "params": {"value": "a"}},
        {"id": "b", "type": "work", "inputs": "a", "params": {"value": "b"}},
    ], "outputs": ["b"]}, _shared(), ai=object(), resolve_asset=lambda p: p,
        handlers={"work": work}, parallel=True)
    assert [item["step_id"] for item in result.timings] == ["a", "b"]
    assert all(item["elapsed_seconds"] >= 0 for item in result.timings)
