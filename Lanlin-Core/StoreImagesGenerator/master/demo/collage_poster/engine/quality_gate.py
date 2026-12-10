"""模板 step 的可选视觉质量门：评分、重试、选最佳候选。"""
from __future__ import annotations

from pathlib import Path
from dataclasses import replace
from typing import Any, Callable

from PIL import Image


# 没声明评分维度时不要带 dimensions。OpenAI strict json_schema 要求 required
# 覆盖 properties 里的每一个键；裸 OBJECT 也没有可枚举字段，请求会在发出前 400。
# 声明了维度时，evaluate() 再补上字段闭合的 dimensions，并把它写进 required。
_RESPONSE_SCHEMA = {
    "type": "OBJECT",
    "properties": {
        "score": {"type": "INTEGER"},
        "passed": {"type": "BOOLEAN"},
        "hard_fail": {"type": "BOOLEAN"},
        "summary": {"type": "STRING"},
        "issues": {"type": "ARRAY", "items": {"type": "STRING"}},
        "retry_hint": {"type": "STRING"},
    },
    "required": ["score", "passed", "hard_fail", "summary", "issues", "retry_hint"],
}


def _images(value: Any) -> list[Image.Image]:
    values = value if isinstance(value, list) else [value]
    return [item for item in values if isinstance(item, Image.Image)]


def _load_reference(ref: Any, ctx: Any) -> tuple[str, list[Image.Image]]:
    """解析 product/input/asset 三种参考来源，返回提示标签与图片。"""
    if isinstance(ref, str):
        return ref, _images(ctx.get(ref))
    if not isinstance(ref, dict):
        raise ValueError("quality_gate.references 的每项须为 step id 或对象")
    source = str(ref.get("source", "product"))
    label = str(ref.get("label") or ref.get("id") or ref.get("path") or source)
    if source in {"product", "input"}:
        ident = ref.get("id")
        if not isinstance(ident, str) or not ident:
            raise ValueError(f"quality_gate reference source={source} 缺少 id")
        images = _images(ctx.get(ident))
    elif source == "asset":
        path = ref.get("path")
        if not isinstance(path, str) or not path:
            raise ValueError("quality_gate asset reference 缺少 path")
        resolved = ctx.resolve_asset(path)
        if isinstance(resolved, Image.Image):
            images = [resolved]
        else:
            with Image.open(Path(str(resolved))) as im:
                images = [im.convert("RGBA").copy()]
    else:
        raise ValueError(f"未知 quality_gate reference source={source!r}")
    if not images:
        raise ValueError(f"quality_gate 参考 {label!r} 未解析出图像")
    return label, images


def _config(raw: Any) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ValueError("quality_gate 必须为对象")
    threshold = raw.get("threshold", 70)
    if not isinstance(threshold, (int, float)) or not 0 <= threshold <= 100:
        raise ValueError("quality_gate.threshold 必须为 0..100 数字")
    max_attempts = raw.get("max_attempts", 3)
    if not isinstance(max_attempts, int) or not 1 <= max_attempts <= 5:
        raise ValueError("quality_gate.max_attempts 必须为 1..5 的整数")
    strategy = raw.get("strategy", "stop_on_threshold")
    if strategy not in {"stop_on_threshold", "best_of_all"}:
        raise ValueError("quality_gate.strategy 只能是 stop_on_threshold 或 best_of_all")
    dimensions = raw.get("dimensions") or []
    if not isinstance(dimensions, list):
        raise ValueError("quality_gate.dimensions 必须为列表")
    for dim in dimensions:
        if not isinstance(dim, dict) or not isinstance(dim.get("id"), str) or not dim["id"]:
            raise ValueError("quality_gate.dimensions 每项须有非空 id")
        min_score = dim.get("min_score", 0)
        weight = dim.get("weight", 1)
        if not isinstance(min_score, (int, float)) or not 0 <= min_score <= 100:
            raise ValueError("quality_gate.dimensions[].min_score 必须为 0..100 数字")
        if not isinstance(weight, (int, float)) or weight <= 0:
            raise ValueError("quality_gate.dimensions[].weight 必须为正数")
    return {**raw, "threshold": float(threshold), "max_attempts": max_attempts,
            "strategy": strategy}


def _prompt(cfg: dict[str, Any], reference_labels: list[str]) -> str:
    dimensions = cfg.get("dimensions") or []
    rubric = cfg.get("rubric") or []
    hard_fail = cfg.get("hard_fail_rules") or []
    reference_lines = ["- 图 1：候选图（唯一评分对象）"]
    reference_lines.extend(
        f"- 图 {index}：{label}" for index, label in enumerate(reference_labels, start=2))
    dimension_lines = []
    for dim in dimensions:
        refs = dim.get("references") or []
        requirements = dim.get("requirements") or []
        failure_conditions = dim.get("failure_conditions") or []
        dimension_lines.append(
            f"- {dim['id']}（权重 {dim.get('weight', 1)}，最低 {dim.get('min_score', 0)} 分；"
            f"对照 {refs or '全部相关参考图'}）：检查 {'；'.join(map(str, requirements)) or '无'}。"
            f"若出现 {'；'.join(map(str, failure_conditions)) or '无额外失败条件'}，该维度必须低于最低分。"
        )
    return "\n".join([
        "你是严格的图像中间产物质量评审员。只按可见证据判断，不因整体审美或主题背景掩盖几何错误。",
        "输入图顺序：",
        *reference_lines,
        f"本 step 的专属验收目标：{cfg.get('instruction') or '无额外目标。'}",
        f"总分范围 0-100；总分达到 {cfg['threshold']:g}、每个维度达到最低分且无硬失败才可 passed=true。",
        "评分维度（dimensions 必须对每个 id 返回 0-100 数字）：",
        *(dimension_lines or ["- 未声明维度，给出总分即可。"]),
        f"补充要求：{'；'.join(map(str, rubric)) or '无'}。",
        f"硬失败规则：{'；'.join(map(str, hard_fail)) or '无'}。",
        "输出前逐项检查：候选是否违反硬失败；每个维度都给分；issues 写可定位的可执行问题；"
        "retry_hint 只写下一次生成应修正的短提示。",
    ])


def evaluate(candidate: Any, cfg_raw: Any, ctx: Any) -> dict[str, Any]:
    """用注入的 ``ctx.ai.analyze_images`` 对候选中间图评分。"""
    cfg = _config(cfg_raw)
    candidate_images = _images(candidate)
    if not candidate_images:
        raise ValueError("quality_gate 只支持图像或图像列表产物")
    refs: list[Image.Image] = []
    labels: list[str] = []
    for ref in cfg.get("references", []):
        label, images = _load_reference(ref, ctx)
        labels.extend([label] * len(images))
        refs.extend(images)
    schema = _RESPONSE_SCHEMA
    if cfg.get("dimensions"):
        dimension_ids = [dim["id"] for dim in cfg["dimensions"]]
        schema = {
            **_RESPONSE_SCHEMA,
            "properties": {
                **_RESPONSE_SCHEMA["properties"],
                "dimensions": {
                    "type": "OBJECT",
                    "properties": {dim_id: {"type": "INTEGER"} for dim_id in dimension_ids},
                    "required": dimension_ids,
                },
            },
            "required": [*_RESPONSE_SCHEMA["required"], "dimensions"],
        }
    review_prompt = _prompt(cfg, labels)
    reviewer = getattr(ctx.ai, "review_images", ctx.ai.analyze_images)
    raw = reviewer(candidate_images + refs, review_prompt, schema)
    model_score = raw.get("score")
    if not isinstance(model_score, (int, float)):
        raise ValueError("quality_gate 评分器未返回数字 score")
    model_score = max(0.0, min(100.0, float(model_score)))
    raw_dimensions = raw.get("dimensions") if isinstance(raw.get("dimensions"), dict) else {}
    dimensions: dict[str, float] = {}
    dimension_passed = True
    dimension_cfg = cfg.get("dimensions") or []
    missing_dimensions: list[str] = []
    for dim in dimension_cfg:
        value = raw_dimensions.get(dim["id"])
        if not isinstance(value, (int, float)):
            dimension_passed = False
            missing_dimensions.append(dim["id"])
            continue
        value = max(0.0, min(100.0, float(value)))
        dimensions[dim["id"]] = value
        dimension_passed = dimension_passed and value >= float(dim.get("min_score", 0))
    valid = not missing_dimensions
    if dimensions and valid:
        total_weight = sum(float(dim.get("weight", 1)) for dim in dimension_cfg)
        score = sum(dimensions[dim["id"]] * float(dim.get("weight", 1)) for dim in dimension_cfg) / total_weight
    else:
        # 声明了维度却未返回完整维度分时，模型总分不可作为可用质量分，强制重试。
        score = model_score if not dimension_cfg else 0.0
    hard_fail = bool(raw.get("hard_fail", False))
    passed = bool(raw.get("passed", False)) and score >= cfg["threshold"] and dimension_passed and not hard_fail
    raw_issues = raw.get("issues")
    issues = raw_issues if isinstance(raw_issues, list) else []
    if missing_dimensions:
        issues = [*issues, f"评分返回缺少维度：{', '.join(missing_dimensions)}"]
    return {
        "score": score, "model_score": model_score, "valid": valid,
        "passed": passed, "hard_fail": hard_fail,
        "prompt": review_prompt,
        "summary": str(raw.get("summary", "")),
        "issues": [str(x) for x in issues if isinstance(x, (str, int, float))],
        "retry_hint": str(raw.get("retry_hint", "")),
        "dimensions": dimensions,
    }


def run_with_quality_gate(
    handler: Callable[..., Any], ctx: Any, inputs: Any, params: dict,
) -> tuple[Any, dict[str, Any] | None]:
    """运行 step；无门槛时原样一次调用，有门槛时最多五次并选最佳候选。"""
    gate_raw = params.get("quality_gate")
    if gate_raw is None:
        return handler(ctx, inputs, params), None
    cfg = _config(gate_raw)
    handler_params = {key: value for key, value in params.items() if key != "quality_gate"}
    attempts: list[dict[str, Any]] = []
    best_valid: tuple[Any, dict[str, Any]] | None = None
    best_invalid: tuple[Any, dict[str, Any]] | None = None
    for attempt_no in range(1, cfg["max_attempts"] + 1):
        # 每个 attempt 使用独立 options，避免并行 quality gate 互相覆盖 attempt 编号。
        attempt_ctx = replace(ctx, options={**ctx.options, "quality_gate_attempt": attempt_no})
        candidate = handler(attempt_ctx, inputs, handler_params)
        report = evaluate(candidate, cfg, attempt_ctx)
        report["attempt"] = attempt_no
        attempts.append(report)
        if report["valid"]:
            if best_valid is None or report["score"] > best_valid[1]["score"]:
                best_valid = (candidate, report)
        elif best_invalid is None or report["model_score"] > best_invalid[1]["model_score"]:
            # 评分结构失效时不得据此放行；但所有候选都失效时，仍用模型总分挑一个可交付的 fallback。
            best_invalid = (candidate, report)
        if cfg["strategy"] == "stop_on_threshold" and report["passed"]:
            break
    selected_pair = best_valid or best_invalid
    assert selected_pair is not None  # cfg 已保证 max_attempts >= 1
    selected, selected_report = selected_pair
    selection_basis = "quality_score" if selected_report["valid"] else "model_score_fallback_invalid_dimensions"
    final = {"selected_attempt": selected_report["attempt"],
             "selected_score": selected_report["score"], "passed": selected_report["passed"],
             "selection_basis": selection_basis, "strategy": cfg["strategy"], "attempts": attempts}
    if isinstance(selected, Image.Image):
        selected.info["quality_gate"] = final
    return selected, final
