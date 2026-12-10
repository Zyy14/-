from __future__ import annotations

import threading
import time
from PIL import Image

from demo.collage_poster.engine import Canvas, ProjectInput, run


def _shared():
    return ProjectInput("Demo", "desc", "slogan", ("a.png",), Canvas(20, 30))


def test_parallel_runs_independent_branches_and_preserves_outputs():
    active = 0
    peak = 0
    lock = threading.Lock()

    def handler(ctx, inputs, params):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.03)
        with lock:
            active -= 1
        return params["value"]

    template = {
        "steps": [
            {"id": "a", "type": "work", "params": {"value": "a"}},
            {"id": "b", "type": "work", "params": {"value": "b"}},
            {"id": "ab", "type": "join", "inputs": ["a", "b"]},
        ],
        "outputs": ["ab"],
    }

    def join(ctx, inputs, params):
        return "".join(inputs)

    result = run(template, _shared(), ai=object(), resolve_asset=lambda p: p,
                 handlers={"work": handler, "join": join}, seed=1,
                 parallel=True, max_workers=2)
    assert result.outputs == ["ab"]
    assert peak == 2


def test_parallel_waits_for_dependencies():
    events = []

    def source(ctx, inputs, params):
        events.append("source")
        time.sleep(0.02)
        return "x"

    def child(ctx, inputs, params):
        events.append("child")
        assert inputs == "x"
        return "ok"

    result = run({"steps": [
        {"id": "source", "type": "source"},
        {"id": "child", "type": "child", "inputs": "source"},
    ], "outputs": ["child"]}, _shared(), ai=object(), resolve_asset=lambda p: p,
                 handlers={"source": source, "child": child}, parallel=True)
    assert result.outputs == ["ok"]
    assert events == ["source", "child"]


def test_parallel_failure_does_not_hide_original_exception():
    def bad(ctx, inputs, params):
        raise RuntimeError("boom")

    template = {"steps": [{"id": "bad", "type": "bad"}], "outputs": ["bad"]}
    try:
        run(template, _shared(), ai=object(), resolve_asset=lambda p: p,
            handlers={"bad": bad}, parallel=True)
    except RuntimeError as exc:
        assert str(exc) == "boom"
    else:
        raise AssertionError("parallel run should propagate handler failure")


def test_parallel_records_failed_step_timing():
    captured = None

    def bad(ctx, inputs, params):
        nonlocal captured
        captured = ctx
        raise RuntimeError("boom")

    template = {"steps": [{"id": "bad", "type": "bad"}], "outputs": ["bad"]}
    try:
        run(template, _shared(), ai=object(), resolve_asset=lambda p: p,
            handlers={"bad": bad}, parallel=True)
    except RuntimeError:
        pass
    assert captured.timings[0]["status"] == "error"
    assert captured.timings[0]["error_type"] == "RuntimeError"


def test_parallel_fake_ai_fixture_reduces_wall_clock_time():
    active = 0
    peak = 0
    lock = threading.Lock()

    def fake_ai(ctx, inputs, params):
        nonlocal active, peak
        with lock:
            active += 1
            peak = max(peak, active)
        time.sleep(0.03)
        with lock:
            active -= 1
        return params["value"]

    template = {"steps": [
        *({"id": f"s{i}", "type": "fake_ai", "params": {"value": i}} for i in range(4)),
    ], "outputs": ["s0", "s1", "s2", "s3"]}
    start = time.perf_counter()
    result = run(template, _shared(), ai=object(), resolve_asset=lambda p: p,
                 handlers={"fake_ai": fake_ai}, parallel=True, max_workers=3)
    elapsed = time.perf_counter() - start
    assert result.outputs == [0, 1, 2, 3]
    assert peak == 3
    assert elapsed < 0.09
    assert len(result.timings) == 4


def test_parallel_policy_prioritizes_critical_ai_steps():
    order = []

    def work(ctx, inputs, params):
        order.append(params["name"])
        return params["name"]

    template = {"steps": [
        {"id": "review", "type": "work", "params": {"name": "review", "parallel_policy": "review"}},
        {"id": "critical", "type": "work", "params": {"name": "critical", "parallel_policy": "critical_ai"}},
    ], "outputs": ["review", "critical"]}
    run(template, _shared(), ai=object(), resolve_asset=lambda p: p,
        handlers={"work": work}, parallel=True, max_workers=1)
    assert order == ["critical", "review"]


def test_resource_limit_keeps_worker_free_for_new_critical_step():
    events = []
    source_done = threading.Event()
    critical_done = threading.Event()

    class AI:
        @staticmethod
        def scheduler_resource_limits():
            return {"generation": 1, "analysis": 1}

    def generation(ctx, inputs, params):
        events.append(f"start:{params['name']}")
        if params["name"] == "gen1":
            source_done.wait(timeout=1)
            critical_done.wait(timeout=1)
        events.append(f"end:{params['name']}")
        return params["name"]

    def source(ctx, inputs, params):
        events.append("source")
        source_done.set()
        return "source"

    def critical(ctx, inputs, params):
        events.append("critical")
        critical_done.set()
        return "critical"

    template = {"steps": [
        {"id": "gen1", "type": "work", "params": {
            "name": "gen1", "parallel_policy": "parallel_ai",
            "parallel_resource": "generation"}},
        {"id": "gen2", "type": "work", "params": {
            "name": "gen2", "parallel_policy": "parallel_ai",
            "parallel_resource": "generation"}},
        {"id": "source", "type": "source"},
        {"id": "critical", "type": "critical", "inputs": "source", "params": {
            "parallel_policy": "critical_ai", "parallel_resource": "analysis"}},
    ], "outputs": ["gen1", "gen2", "critical"]}

    run(template, _shared(), ai=AI(), resolve_asset=lambda p: p,
        handlers={"work": generation, "source": source, "critical": critical},
        parallel=True, max_workers=2)

    assert events.index("critical") < events.index("start:gen2")


def test_quality_gate_does_not_demote_critical_ai_step():
    from demo.collage_poster.engine.parallel_runner import _policy

    step = {"type": "ai_image", "params": {"quality_gate": {"max_attempts": 1}}}
    assert _policy(step) == "critical_ai"


def test_builtin_ai_handlers_have_scheduler_resources():
    from demo.collage_poster.engine.parallel_runner import _policy, _resource

    assert _resource({"type": "analyze_theme"}) == "analysis"
    assert _resource({"type": "gen_layer"}) == "generation"
    ai_phone = {"type": "place_phone", "params": {"mode": "ai"}}
    assert _resource(ai_phone) == "generation"
    assert _policy(ai_phone) == "parallel_ai"
    composite_phone = {"type": "place_phone", "params": {"mode": "composite"}}
    assert _resource(composite_phone) is None
    assert _policy(composite_phone) == "local"


def test_parallel_quality_gate_reference_is_dependency():
    seen = []

    def source(ctx, inputs, params):
        return Image.new("RGB", (2, 2), "blue")

    def candidate(ctx, inputs, params):
        seen.append("candidate")
        return Image.new("RGB", (2, 2), "red")

    class AI:
        def analyze_images(self, images, prompt, schema):
            seen.append(("score", images))
            return {"score": 100, "passed": True, "hard_fail": False,
                    "summary": "ok", "issues": [], "retry_hint": ""}

    template = {"steps": [
        {"id": "source", "type": "source"},
        {"id": "candidate", "type": "candidate", "params": {
            "quality_gate": {"max_attempts": 1, "references": ["source"]},
        }},
    ], "outputs": ["candidate"]}
    run(template, _shared(), ai=AI(), resolve_asset=lambda p: p,
        handlers={"source": source, "candidate": candidate}, parallel=True)
    assert seen[0] == "candidate"
    assert seen[1][0] == "score"


def test_parallel_rereads_resource_limits_before_each_submit():
    """上限在运行中变大后，原来被卡住的步骤要能一起提交。"""

    class AI:
        def __init__(self):
            self.limit = 1

        def scheduler_resource_limits(self):
            return {"generation": self.limit}

    ai = AI()
    started = []
    lock = threading.Lock()
    release = threading.Event()

    def work(ctx, inputs, params):
        if params["name"] == "a":
            ai.limit = 2
            return "a"
        with lock:
            started.append(params["name"])
        assert release.wait(timeout=2)
        return params["name"]

    template = {"steps": [
        {"id": "a", "type": "work", "params": {"name": "a", "parallel_resource": "generation"}},
        {"id": "b", "type": "work", "params": {"name": "b", "parallel_resource": "generation"}},
        {"id": "c", "type": "work", "params": {"name": "c", "parallel_resource": "generation"}},
    ], "outputs": ["c"]}

    def execute():
        run(template, _shared(), ai=ai, resolve_asset=lambda p: p,
            handlers={"work": work}, parallel=True, max_workers=3)

    thread = threading.Thread(target=execute)
    thread.start()
    deadline = time.monotonic() + 2
    while time.monotonic() < deadline and len(started) < 2:
        time.sleep(0.01)
    assert sorted(started) == ["b", "c"]
    release.set()
    thread.join(timeout=2)
    assert not thread.is_alive()


def test_failed_run_releases_the_set_window():
    from demo.collage_poster.set_fair_pool import pool_snapshot

    def bad(ctx, inputs, params):
        raise RuntimeError("boom")

    template = {"steps": [{"id": "bad", "type": "bad"}], "outputs": ["bad"]}
    try:
        run(template, _shared(), ai=object(), resolve_asset=lambda p: p,
            handlers={"bad": bad})
    except RuntimeError:
        pass
    else:
        raise AssertionError("失败的步骤应该抛出原异常")
    assert pool_snapshot()["active"] == []
