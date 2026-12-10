"""collage_poster 通用执行引擎（三层抽象 templates→handlers→engine 的地基）。

engine 对具体业务零感知：只认 step 的 type/inputs/params 与 HANDLERS 注册表，
在 Context 黑板上按序跑。handler 与模板迁移由后续 plan 接入。
"""
from __future__ import annotations

from .context import Context
from .project_input import Canvas, ProjectInput
from .runner import HANDLERS, RunResult, run
from .quality_gate import evaluate, run_with_quality_gate
from .schema import load_template, validate_template

__all__ = [
    "Context",
    "Canvas",
    "ProjectInput",
    "HANDLERS",
    "RunResult",
    "run",
    "evaluate",
    "run_with_quality_gate",
    "load_template",
    "validate_template",
]
