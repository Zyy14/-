"""Pure engine dispatch helper; application state remains callback-owned."""

from __future__ import annotations

from collections.abc import Callable, Mapping

from core.generation_contracts import GenerationRequest


def dispatch_generation(
    request: GenerationRequest,
    standard_runner: Callable,
    collage_runner: Callable,
    callbacks: Mapping[str, Callable],
) -> str:
    """Register and launch a request without importing application-owned jobs."""
    register = callbacks.get("register")
    dispatch = callbacks.get("dispatch")
    if not callable(register) or not callable(dispatch):
        raise ValueError("callbacks 必须提供 register 和 dispatch")
    job_id = register(request)
    runner = collage_runner if request.engine == "collage" else standard_runner
    dispatch(job_id, runner, request)
    return job_id
