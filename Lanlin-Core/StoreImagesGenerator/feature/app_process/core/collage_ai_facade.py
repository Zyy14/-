"""Reliability policy facade for the collage engine's injected AI client."""

from __future__ import annotations

import random
from typing import Any, Callable

from core.model_blacklist import blacklisted_refs, record_moderation_hit
from core.model_usage import exhausted_refs
from core.prompt_builder import pick_model_refs
from demo.collage_poster import ai_client


def _event(stage: str, code: str, retryable: bool, message: str) -> dict[str, Any]:
    return {"stage": stage, "code": code, "retryable": retryable, "message": str(message)[:500]}


class CollageAIFacade:
    """Delegate AI calls while classifying final provider failures."""

    def __init__(self, base_client: Any, event_sink: Callable[[dict], None] | None = None):
        self._base = base_client
        self._event_sink = event_sink

    def __getattr__(self, name: str) -> Any:
        target = getattr(self._base, name)
        if not callable(target):
            return target

        def delegated(*args, **kwargs):
            try:
                return target(*args, **kwargs)
            except ai_client.ModerationBlocked as exc:
                provider = ai_client._resolve_backend(kwargs.get("backend"))
                if provider.__name__.endswith("openai_image"):
                    ref = _model_reference(args)
                    if ref:
                        record_moderation_hit(ref)
                self._emit(_event(name, "moderation_blocked", False, str(exc)))
                raise
            except ai_client.AIGenerationError as exc:
                self._emit(_event(name, "ai_generation_error", True, str(exc)))
                raise

        return delegated

    def _emit(self, payload: dict) -> None:
        if self._event_sink is not None:
            self._event_sink(payload)


def _model_reference(args: tuple[Any, ...]) -> str | None:
    if not args:
        return None
    candidates = args[0] if isinstance(args[0], (list, tuple)) else (args[0],)
    for candidate in candidates:
        if isinstance(candidate, str) and candidate.strip():
            return candidate
        info = getattr(candidate, "info", None)
        picked = info.get("picked_path") if isinstance(info, dict) else None
        if isinstance(picked, str) and picked.strip():
            return picked
    return None


def allocate_template_model_paths(
    template: dict, page_indexes: tuple[int, ...] | list[int], seed: int,
) -> dict[str, str]:
    """Allocate fixed references from actual ``pick_person`` steps."""
    del page_indexes
    assignments: dict[str, str] = {}
    pending: dict[tuple[str, str], list[dict]] = {}
    unavailable = blacklisted_refs() | exhausted_refs()
    used = set(unavailable)

    for step in template.get("steps") or []:
        if not isinstance(step, dict) or step.get("type") != "pick_person":
            continue
        step_id = step.get("id")
        params = step.get("params") or {}
        if not isinstance(step_id, str) or not step_id:
            raise ValueError("pick_person step 缺少 id")
        fixed = params.get("picked_path")
        if isinstance(fixed, str) and fixed.strip():
            assignments[step_id] = fixed
            used.add(fixed)
            continue
        gender = str(params.get("gender") or "female").lower()
        group = str(params.get("distinct_group") or step_id)
        pending.setdefault((gender, group), []).append(step)

    rng = random.Random(seed)
    for (gender, _group), steps in pending.items():
        refs = pick_model_refs(gender, len(steps), rng=rng, exclude=used)
        if len(refs) < len(steps):
            raise ValueError(f"pick_person 模特池不足: gender={gender}")
        if len(steps) > 1 and len(set(refs)) != len(refs):
            raise ValueError(f"pick_person distinct_group={_group!r} 无法保证人物不重复")
        for step, ref in zip(steps, refs):
            assignments[step["id"]] = ref
            used.add(ref)
    return assignments
