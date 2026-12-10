"""通用执行器：在黑板上按序跑模板 step，对具体业务零感知。

engine 只认 step 的 type/inputs/params 与 HANDLERS 注册表——绝不 import 任何具体
handler。HANDLERS 是模块级可注入表（由后续 plan 填充），单测可通过 run(..., handlers=...)
塞入假表，无需触碰全局。

handler 约定：`handler(ctx, inputs, params) -> product`
- ctx：Context 黑板（可读 shared / ai / resolve_asset / seed / options，可读已有 products）
- inputs：本 step 解析后的输入真值——单 id 给单值，id 列表给值列表
- params：step 的 params dict（缺省为 {}）
返回值即该 step 的产物，engine 存回 products[step["id"]]。
"""
from __future__ import annotations

import random
from time import perf_counter
from dataclasses import dataclass, field
from typing import Any, Callable

from .context import Context
from .project_input import ProjectInput
from .quality_gate import run_with_quality_gate
from .schema import _as_input_ids

# 模块级可注入 handler 表：type -> handler。本 plan 故意留空，由后续 plan 注册。
HANDLERS: dict[str, Callable[..., Any]] = {}

# run-level seed 派生范围（32 位无符号），足够区分不同跑次。
_SEED_MAX = 2**31 - 1


@dataclass
class RunResult:
    """一次跑图的内存结果：outputs 有序 + 实际使用的 seed + 全量产物。"""

    outputs: list[Any]
    seed: int
    products: dict[str, Any] = field(default_factory=dict)
    quality_reports: dict[str, dict[str, Any]] = field(default_factory=dict)
    timings: list[dict[str, Any]] = field(default_factory=list)


def resolve_inputs(step: dict, ctx: Context) -> Any:
    """把 step.inputs 解析成黑板真值：单 id → 单值，id 列表 → 值列表，缺省 → []。

    形态跟随原始 inputs：写成字符串就返回单值，写成列表就返回列表——handler 拿到的
    形状与模板一致，缺 id 由 ctx.get 报错点名。
    """
    raw = step.get("inputs")
    ids = _as_input_ids(raw, step["id"])
    if raw is None:
        return []
    if isinstance(raw, str):
        return ctx.get(ids[0])
    return [ctx.get(i) for i in ids]


def collect_outputs(template: dict, ctx: Context) -> list[Any]:
    """按 template["outputs"] 顺序从黑板收集产物真值。"""
    return [ctx.get(ref) for ref in template["outputs"]]


def run(
    template: dict,
    shared: ProjectInput,
    *,
    ai: Any,
    resolve_asset: Callable[[str], Any],
    seed: int | None = None,
    options: dict[str, Any] | None = None,
    handlers: dict[str, Callable[..., Any]] | None = None,
    parallel: bool = False,
    max_workers: int = 3,
) -> RunResult:
    """构造黑板、按序跑完模板、有序收集 outputs，返回 RunResult。

    - seed 缺省时派生一个 run-level seed（随机），显式传入则原样使用（同 seed 同结果）
    - options 缺省空 dict；透传进 Context 供 handler 自取运行期开关（engine 不解释）
    - handlers 缺省用模块级 HANDLERS；单测可注入假表
    """
    table = HANDLERS if handlers is None else handlers
    run_seed = random.randrange(_SEED_MAX) if seed is None else seed
    from demo.collage_poster.set_fair_pool import enter_set, leave_set

    ticket = enter_set()
    try:
        ctx = Context(
            shared=shared, ai=ai, resolve_asset=resolve_asset,
            seed=run_seed, options=dict(options or {}),
        )

        if parallel:
            from .parallel_runner import run_parallel

            run_parallel(template, ctx, table, max_workers=max_workers)
        else:
            _run_sequential(template, ctx, table)

        return RunResult(
            outputs=collect_outputs(template, ctx),
            seed=run_seed,
            products=ctx.products,
            quality_reports=ctx.quality_reports,
            timings=ctx.timings,
        )
    finally:
        leave_set(ticket)


def _run_sequential(template: dict, ctx: Context, table: dict[str, Callable[..., Any]]) -> None:
    for step in template["steps"]:
        step_id = step["id"]
        step_type = step["type"]
        handler = table.get(step_type)
        if handler is None:
            raise ValueError(f"step {step_id!r} 的 type={step_type!r} 未在 HANDLERS 注册")
        started = perf_counter()
        try:
            product, quality_report = run_with_quality_gate(
                handler, ctx, resolve_inputs(step, ctx), step.get("params", {}))
        except Exception as exc:
            ctx.timings.append({"step_id": step_id, "type": step_type,
                                "elapsed_seconds": round(perf_counter() - started, 6),
                                "status": "error", "error_type": type(exc).__name__})
            raise
        ctx.put(step_id, product)
        ctx.timings.append({"step_id": step_id, "type": step_type,
                            "elapsed_seconds": round(perf_counter() - started, 6),
                            "status": "ok"})
        if quality_report is not None:
            ctx.quality_reports[step_id] = quality_report
