"""engine step 级 quality_gate：不打真实模型，只测重试、选优与参考图解析。"""
from __future__ import annotations

from PIL import Image

from demo.collage_poster.engine import Canvas, ProjectInput, run


def _shared():
    return ProjectInput("Demo", "desc", "slogan", ("screenshots/a.png",), Canvas(20, 30))


class _AI:
    def __init__(self, scores):
        self.scores = iter(scores)
        self.calls = []

    def analyze_images(self, images, prompt, schema):
        self.calls.append((images, prompt, schema))
        score = next(self.scores)
        return {"score": score, "passed": score >= 70, "hard_fail": False,
                "summary": "ok", "issues": [], "retry_hint": ""}


def test_gate_retries_until_threshold_and_strips_param_from_handler():
    seen_params, made = [], []

    def handler(ctx, inputs, params):
        seen_params.append(params)
        im = Image.new("RGB", (4, 4), (len(made), 0, 0))
        made.append(im)
        return im

    tpl = {"steps": [{"id": "phone", "type": "ai", "params": {
        "mode": "ai", "quality_gate": {"threshold": 70, "max_attempts": 3}}}],
        "outputs": ["phone"]}
    result = run(tpl, _shared(), ai=_AI([35, 81, 99]), resolve_asset=lambda p: p,
                 handlers={"ai": handler}, seed=1)
    assert len(made) == 2
    assert seen_params == [{"mode": "ai"}, {"mode": "ai"}]
    assert result.products["phone"] is made[1]
    assert result.quality_reports["phone"]["selected_score"] == 81
    assert result.products["phone"].info["quality_gate"]["selected_attempt"] == 2


def test_gate_prefers_dedicated_review_method():
    class ReviewAI(_AI):
        def __init__(self):
            super().__init__([99])
            self.review_calls = 0

        def review_images(self, images, prompt, schema):
            self.review_calls += 1
            return {"score": 99, "passed": True, "hard_fail": False,
                    "summary": "ok", "issues": [], "retry_hint": ""}

    ai = ReviewAI()
    result = run({"steps": [{"id": "x", "type": "image", "params": {
        "quality_gate": {"max_attempts": 1}}}], "outputs": ["x"]},
        _shared(), ai=ai, resolve_asset=lambda p: p,
        handlers={"image": lambda ctx, inputs, params: Image.new("RGB", (2, 2))})
    assert result.outputs[0].info["quality_gate"]["passed"] is True
    assert ai.review_calls == 1
    assert not ai.calls


def test_gate_best_of_all_selects_highest_score_and_resolves_references(tmp_path):
    asset = tmp_path / "style.png"
    Image.new("RGB", (3, 3), "blue").save(asset)
    made = []

    def source(ctx, inputs, params):
        return Image.new("RGB", (3, 3), "green")

    def generate(ctx, inputs, params):
        im = Image.new("RGB", (3, 3), (len(made), 0, 0))
        made.append(im)
        return im

    tpl = {"steps": [
        {"id": "mockup", "type": "source"},
        {"id": "phone", "type": "ai", "inputs": "mockup", "params": {"quality_gate": {
            "strategy": "best_of_all", "max_attempts": 3,
            "references": ["mockup", {"source": "asset", "path": "style.png"}],
        }}},
    ], "outputs": ["phone"]}
    ai = _AI([40, 92, 70])
    result = run(tpl, _shared(), ai=ai, resolve_asset=lambda p: str(tmp_path / p),
                 handlers={"source": source, "ai": generate}, seed=1)
    assert len(made) == 3
    assert result.products["phone"] is made[1]
    assert len(ai.calls[0][0]) == 3
    assert result.quality_reports["phone"]["selected_attempt"] == 2


def test_gate_best_of_all_supports_five_attempts():
    made = []

    def generate(ctx, inputs, params):
        image = Image.new("RGB", (3, 3), (len(made), 0, 0))
        made.append(image)
        return image

    tpl = {"steps": [{"id": "image", "type": "ai", "params": {"quality_gate": {
        "strategy": "best_of_all", "max_attempts": 5,
    }}}], "outputs": ["image"]}
    result = run(tpl, _shared(), ai=_AI([40, 72, 68, 91, 80]), resolve_asset=lambda p: p,
                 handlers={"ai": generate}, seed=1)

    assert len(made) == 5
    assert result.products["image"] is made[3]
    assert result.quality_reports["image"]["selected_attempt"] == 4


def test_gate_without_dimensions_omits_open_dimensions_from_schema():
    """没声明评分维度时，默认 schema 不能把 dimensions 放进 properties 却不写进 required。

    OpenAI strict json_schema 要求 required 覆盖每一个 property。粉色日志这类
    质量门没写 dimensions，打到备用站时会在请求发出前 400。
    """
    class CaptureAI:
        schema = None

        def analyze_images(self, images, prompt, schema):
            self.schema = schema
            return {"score": 80, "passed": True, "hard_fail": False,
                    "summary": "ok", "issues": [], "retry_hint": ""}

    ai = CaptureAI()
    result = run({"steps": [{"id": "x", "type": "image", "params": {
        "quality_gate": {"max_attempts": 1}}}], "outputs": ["x"]},
        _shared(), ai=ai, resolve_asset=lambda p: p,
        handlers={"image": lambda ctx, inputs, params: Image.new("RGB", (2, 2))})
    schema = ai.schema
    assert "dimensions" not in schema["properties"]
    assert set(schema["required"]) == set(schema["properties"])
    assert result.quality_reports["x"]["passed"] is True


def test_gate_enforces_dimension_minimum_and_uses_weighted_score():
    class DimensionAI:
        schema = None

        def analyze_images(self, images, prompt, schema):
            self.schema = schema
            return {"score": 99, "passed": True, "hard_fail": False, "summary": "x",
                    "issues": [], "retry_hint": "", "dimensions": {
                        "geometry": 95, "screen": 60}}

    def handler(ctx, inputs, params):
        return Image.new("RGB", (4, 4))

    tpl = {"steps": [{"id": "phone", "type": "ai", "params": {"quality_gate": {
        "max_attempts": 1, "threshold": 70,
        "dimensions": [
            {"id": "geometry", "weight": 1, "min_score": 70},
            {"id": "screen", "weight": 3, "min_score": 70},
        ],
    }}}], "outputs": ["phone"]}
    ai = DimensionAI()
    result = run(tpl, _shared(), ai=ai, resolve_asset=lambda p: p,
                 handlers={"ai": handler}, seed=1)
    report = result.quality_reports["phone"]["attempts"][0]
    assert report["score"] == 68.75
    assert report["model_score"] == 99
    assert report["passed"] is False
    assert ai.schema["properties"]["dimensions"]["required"] == ["geometry", "screen"]
    assert set(ai.schema["required"]) == set(ai.schema["properties"])


def test_gate_marks_missing_dimension_scores_invalid_instead_of_using_global_score():
    class MissingDimensionAI:
        def analyze_images(self, images, prompt, schema):
            return {"score": 93, "passed": True, "hard_fail": False, "summary": "x",
                    "issues": [], "retry_hint": ""}

    def handler(ctx, inputs, params):
        return Image.new("RGB", (4, 4))

    tpl = {"steps": [{"id": "phone", "type": "ai", "params": {"quality_gate": {
        "max_attempts": 1, "dimensions": [{"id": "screen", "min_score": 70}],
    }}}], "outputs": ["phone"]}
    result = run(tpl, _shared(), ai=MissingDimensionAI(), resolve_asset=lambda p: p,
                 handlers={"ai": handler}, seed=1)
    report = result.quality_reports["phone"]["attempts"][0]
    assert report["score"] == 0
    assert report["model_score"] == 93
    assert report["valid"] is False
    assert report["passed"] is False
    assert "缺少维度" in report["issues"][0]


def test_gate_uses_model_score_only_as_fallback_when_every_dimension_report_is_invalid():
    class MissingDimensionAI:
        def __init__(self):
            self.scores = iter([91, 93])

        def analyze_images(self, images, prompt, schema):
            return {"score": next(self.scores), "passed": True, "hard_fail": False,
                    "summary": "x", "issues": [], "retry_hint": ""}

    candidates = []

    def handler(ctx, inputs, params):
        image = Image.new("RGB", (4, 4), (len(candidates), 0, 0))
        candidates.append(image)
        return image

    tpl = {"steps": [{"id": "phone", "type": "ai", "params": {"quality_gate": {
        "max_attempts": 2, "dimensions": [{"id": "screen", "min_score": 70}],
    }}}], "outputs": ["phone"]}
    result = run(tpl, _shared(), ai=MissingDimensionAI(), resolve_asset=lambda p: p,
                 handlers={"ai": handler}, seed=1)
    report = result.quality_reports["phone"]
    assert result.products["phone"] is candidates[1]
    assert report["selected_attempt"] == 2
    assert report["selection_basis"] == "model_score_fallback_invalid_dimensions"
    assert report["passed"] is False
