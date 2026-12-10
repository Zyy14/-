"""有限并发的模板 step 调度器。

模板已经是按依赖顺序排列的 DAG。这里仅并行执行依赖已满足的 step，产物仍由调度
线程写回 Context，保证黑板和输出顺序与线性 runner 一致。
"""
from __future__ import annotations

from concurrent.futures import ThreadPoolExecutor, wait, FIRST_COMPLETED
from contextvars import copy_context
from time import perf_counter
from typing import Any, Callable

from .context import Context
from .quality_gate import run_with_quality_gate
from .schema import _as_input_ids

_POLICY_PRIORITY = {"critical_ai": 0, "parallel_ai": 1, "local": 2, "review": 3}
_STEP_POLICY = {
    "analyze_theme": "critical_ai", "ai_image": "critical_ai",
    "gen_layer": "parallel_ai", "gen_cards": "parallel_ai", "gen_badge": "parallel_ai",
    "gen_theme_photos": "parallel_ai",
    "replace_screen_photo": "parallel_ai", "analyze_screenshot_features": "parallel_ai",
    "overlay_foreground": "parallel_ai", "place_phone": "local", "overlay_layer": "local",
}
_STEP_RESOURCE = {
    "analyze_theme": "analysis",
    "analyze_screenshot_features": "analysis",
    "ai_image": "generation",
    "gen_theme_photos": "generation",
    "replace_screen_photo": "generation",
    "overlay_foreground": "generation",
    "gen_cards": "generation",
    "gen_layer": "generation",
    "gen_badge": "generation",
}


def _policy(step: dict) -> str:
    raw = (step.get("params") or {}).get("parallel_policy")
    if isinstance(raw, str) and raw in _POLICY_PRIORITY:
        return raw
    if step.get("type") == "place_phone" and (step.get("params") or {}).get("mode") == "ai":
        return "parallel_ai"
    return _STEP_POLICY.get(step.get("type"), "local")


def _resource(step: dict) -> str | None:
    """返回 step 执行期间占用的主要外部资源；自定义 handler 可显式声明。"""
    params = step.get("params") or {}
    raw = params.get("parallel_resource")
    if isinstance(raw, str):
        return raw or None
    if step.get("type") == "place_phone" and params.get("mode") == "ai":
        return "generation"
    return _STEP_RESOURCE.get(step.get("type"))


def _resource_limits(ai: Any) -> dict[str, int]:
    getter = getattr(ai, "scheduler_resource_limits", None)
    raw = getter() if callable(getter) else {}
    if not isinstance(raw, dict):
        return {}
    return {
        name: int(limit)
        for name, limit in raw.items()
        if isinstance(name, str) and isinstance(limit, int) and limit > 0
    }


def _quality_refs(step: dict) -> set[str]:
    gate = (step.get("params") or {}).get("quality_gate")
    refs = gate.get("references", []) if isinstance(gate, dict) else []
    out: set[str] = set()
    for ref in refs:
        if isinstance(ref, str):
            out.add(ref)
        elif isinstance(ref, dict) and ref.get("source", "product") in {"product", "input"}:
            ident = ref.get("id")
            if isinstance(ident, str) and ident:
                out.add(ident)
    return out


def run_parallel(
    template: dict,
    ctx: Context,
    table: dict[str, Callable[..., Any]],
    *,
    max_workers: int = 3,
) -> None:
    """执行模板并把所有产物写入 ``ctx``。

    失败时取消尚未开始的任务并抛出首个异常，沿用线性 runner 的失败语义。
    quality gate 的 attempt context 已隔离，不需要用全局锁把 gate 重新串行化。
    """
    steps = list(template["steps"])
    by_id = {step["id"]: step for step in steps}
    order = {step["id"]: index for index, step in enumerate(steps)}
    deps: dict[str, set[str]] = {}
    downstream: dict[str, set[str]] = {step["id"]: set() for step in steps}
    for step in steps:
        sid = step["id"]
        raw = step.get("inputs")
        deps[sid] = set(_as_input_ids(raw, sid)) | _quality_refs(step)
        unknown = deps[sid] - set(by_id)
        if unknown:
            raise ValueError(f"step {sid!r} 引用了不存在的依赖：{sorted(unknown)}")
        for dep in deps[sid]:
            downstream[dep].add(sid)

    pending = {sid: set(refs) for sid, refs in deps.items()}
    ready = [sid for sid in (step["id"] for step in steps) if not pending[sid]]
    completed: set[str] = set()
    running: dict[Any, str] = {}
    resources_in_use: dict[str, int] = {}
    # 关键路径优先：优先提交下游依赖更多的 step；同分按模板顺序稳定排序。
    criticality: dict[str, int] = {}
    for sid in reversed([step["id"] for step in steps]):
        criticality[sid] = 1 + max((criticality[child] for child in downstream[sid]), default=0)

    def priority(sid: str) -> tuple[int, int, int]:
        return (_POLICY_PRIORITY[_policy(by_id[sid])], -criticality[sid], order[sid])

    def can_submit(sid: str) -> bool:
        limits = _resource_limits(ctx.ai)
        resource = _resource(by_id[sid])
        return resource not in limits or resources_in_use.get(resource, 0) < limits[resource]

    def reserve(sid: str, delta: int) -> None:
        limits = _resource_limits(ctx.ai)
        resource = _resource(by_id[sid])
        if resource in limits:
            resources_in_use[resource] = resources_in_use.get(resource, 0) + delta

    ready.sort(key=priority)

    def execute(sid: str):
        step = by_id[sid]
        handler = table.get(step["type"])
        if handler is None:
            raise ValueError(f"step {sid!r} 的 type={step['type']!r} 未在 HANDLERS 注册")
        raw = step.get("inputs")
        if raw is None:
            inputs = []
        elif isinstance(raw, str):
            inputs = ctx.get(raw)
        else:
            inputs = [ctx.get(ref) for ref in _as_input_ids(raw, sid)]
        params = step.get("params", {})
        started = perf_counter()
        try:
            product, report = run_with_quality_gate(handler, ctx, inputs, params)
            return product, report, round(perf_counter() - started, 6)
        except Exception as exc:
            ctx.timings.append({"step_id": sid, "type": step["type"],
                                "elapsed_seconds": round(perf_counter() - started, 6),
                                "status": "error", "error_type": type(exc).__name__})
            raise

    workers = max(1, int(max_workers))
    with ThreadPoolExecutor(max_workers=workers, thread_name_prefix="collage-step") as pool:
        while ready or running:
            while ready and len(running) < workers:
                ready_index = next((index for index, candidate in enumerate(ready)
                                    if can_submit(candidate)), None)
                if ready_index is None:
                    break
                sid = ready.pop(ready_index)
                # ContextVar（server 的 generation trace）不会自动跨线程传播。
                future = pool.submit(copy_context().run, execute, sid)
                running[future] = sid
                reserve(sid, 1)
            if not running:
                break
            done, _ = wait(tuple(running), return_when=FIRST_COMPLETED)
            for future in done:
                sid = running.pop(future)
                reserve(sid, -1)
                product, report, elapsed = future.result()
                ctx.put(sid, product)
                ctx.timings.append({"step_id": sid, "type": by_id[sid]["type"],
                                    "elapsed_seconds": elapsed, "status": "ok"})
                if report is not None:
                    ctx.quality_reports[sid] = report
                completed.add(sid)
                for child in downstream[sid]:
                    pending[child].discard(sid)
                    if not pending[child] and child not in completed and child not in running.values():
                        ready.append(child)
            ready.sort(key=priority)

    if len(completed) != len(steps):
        missing = [step["id"] for step in steps if step["id"] not in completed]
        raise ValueError(f"模板存在无法调度的 step：{missing}")
