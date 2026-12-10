"""Thread-safe background orchestration for Prompt Studio bridge operations."""

from __future__ import annotations

from concurrent.futures import Executor, Future, ThreadPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, field
from threading import RLock
from typing import Any, Literal, Mapping
from uuid import uuid4

from core.logo_prompt_bridge_client import LogoPromptBridgeClient, LogoPromptBridgeError


JobKind = Literal["analysis", "comparison"]
RetryStep = Literal["analysis", "left", "right"]

_ANALYSIS_STAGES = frozenset({
    "analysis_started", "dimension_analyzed", "analysis_completed",
})
_COMPARISON_STAGES = frozenset({
    "comparison_started", "side_started", "side_compiled", "image_generated",
    "side_failed", "comparison_completed",
})


@dataclass(frozen=True)
class JobRecord:
    """A caller-safe snapshot of one asynchronous Prompt Studio operation."""

    job_id: str
    operation_id: str
    kind: JobKind
    status: str
    progress: dict[str, Any]
    partial_result: dict[str, Any]
    error: dict[str, Any] | None = None


@dataclass
class _JobState:
    job_id: str
    operation_id: str
    kind: JobKind
    action: str
    original_payload: dict[str, Any]
    run_payload: dict[str, Any]
    status: str = "queued"
    progress: dict[str, Any] = field(
        default_factory=lambda: {"completed": 0, "total": 0, "stage": "queued"}
    )
    partial_result: dict[str, Any] = field(default_factory=dict)
    error: dict[str, Any] | None = None
    cancel_requested: bool = False
    future: Future[Any] | None = None
    comparison_count_per_side: int = 0
    comparison_expected_images: int = 0
    generated_slots: set[tuple[str, int]] = field(default_factory=set)
    slot_asset_ids: dict[tuple[str, int], str] = field(default_factory=dict)


def _copy_mapping(payload: Mapping[str, Any]) -> dict[str, Any]:
    """Detach stored request/evidence state from caller-owned mutable input."""
    return deepcopy(dict(payload))


def _merge_evidence(existing: Mapping[str, Any], incoming: Mapping[str, Any]) -> dict[str, Any]:
    """Merge an incremental retry result without dropping completed peer evidence."""
    merged = _copy_mapping(existing)
    for key, value in incoming.items():
        current = merged.get(key)
        if isinstance(current, Mapping) and isinstance(value, Mapping):
            next_value = _merge_evidence(current, value)
            if value.get("status") == "completed":
                next_value.pop("error", None)
            merged[key] = next_value
        else:
            merged[key] = deepcopy(value)
    return merged


class LogoPromptJobStore:
    """Own in-memory operation state while the bridge persists operation artifacts."""

    def __init__(
        self, client: LogoPromptBridgeClient, executor: Executor | None = None
    ) -> None:
        self._client = client
        self._executor = executor or ThreadPoolExecutor(
            max_workers=4, thread_name_prefix="logo-prompt"
        )
        self._lock = RLock()
        self._jobs: dict[str, _JobState] = {}

    def start_analysis(self, payload: Mapping[str, Any]) -> JobRecord:
        return self._start("analysis", "analyze_logo", payload)

    def start_comparison(self, payload: Mapping[str, Any]) -> JobRecord:
        return self._start("comparison", "compare", payload)

    def retry_failed(self, job_id: str, step: RetryStep) -> JobRecord:
        if step not in {"analysis", "left", "right"}:
            raise ValueError("retry step must be analysis, left, or right")

        with self._lock:
            source = self._require_job(job_id)
            original_payload = _copy_mapping(source.original_payload)
            evidence = _copy_mapping(source.partial_result)

            if source.kind == "analysis":
                if step != "analysis":
                    raise ValueError("analysis jobs can only retry the analysis step")
                if source.status != "failed":
                    raise ValueError("analysis step is not failed")
                run_payload = _copy_mapping(original_payload)
                return self._start_locked(
                    "analysis", "analyze_logo", original_payload, run_payload, evidence
                )

            if step == "analysis":
                raise ValueError("comparison jobs can only retry a failed side")
            side = evidence.get(step)
            if not isinstance(side, Mapping) or side.get("status") != "failed":
                raise ValueError(f"comparison side {step} is not failed")
            comparison_id = evidence.get("comparison_id")
            if not isinstance(comparison_id, str) or not comparison_id:
                raise ValueError("comparison result has no comparison_id")
            run_payload = {"comparison_id": comparison_id, "retry_side": step}
            return self._start_locked(
                "comparison", "compare", original_payload, run_payload, evidence
            )

    def get_job(self, job_id: str) -> JobRecord:
        with self._lock:
            return self._snapshot(self._require_job(job_id))

    def cancel(self, job_id: str) -> JobRecord:
        with self._lock:
            state = self._require_job(job_id)
            if state.status not in {"completed", "partial", "failed", "cancelled"}:
                state.cancel_requested = True
                state.status = "cancelling"
                state.progress = {**state.progress, "stage": "cancelling"}
            return self._snapshot(state)

    def _start(self, kind: JobKind, action: str, payload: Mapping[str, Any]) -> JobRecord:
        if not isinstance(payload, Mapping):
            raise ValueError("Prompt Studio job payload must be an object")
        original_payload = _copy_mapping(payload)
        with self._lock:
            return self._start_locked(kind, action, original_payload, original_payload, {})

    def _start_locked(
        self,
        kind: JobKind,
        action: str,
        original_payload: dict[str, Any],
        run_payload: dict[str, Any],
        evidence: dict[str, Any],
    ) -> JobRecord:
        job_id = f"logo_prompt_{uuid4().hex}"
        operation_id = f"logo_prompt_{uuid4().hex}"
        state = _JobState(
            job_id=job_id,
            operation_id=operation_id,
            kind=kind,
            action=action,
            original_payload=_copy_mapping(original_payload),
            run_payload=_copy_mapping(run_payload),
            partial_result=_copy_mapping(evidence),
        )
        if kind == "comparison":
            count_per_side = original_payload.get("count_per_side", 1)
            if not isinstance(count_per_side, int) or isinstance(count_per_side, bool):
                count_per_side = 1
            active_sides = 1 if "retry_side" in run_payload else 2
            state.comparison_count_per_side = max(count_per_side, 0)
            state.comparison_expected_images = max(count_per_side, 0) * active_sides
            state.progress = {
                "completed": 0,
                "total": state.comparison_expected_images,
                "stage": "queued",
            }
        self._jobs[job_id] = state
        state.future = self._executor.submit(self._run, job_id)
        return self._snapshot(state)

    def _run(self, job_id: str) -> None:
        with self._lock:
            state = self._require_job(job_id)
            if state.status == "queued":
                state.status = "running"
                state.progress = {**state.progress, "stage": "running"}
            action = state.action
            payload = _copy_mapping(state.run_payload)
            operation_id = state.operation_id

        try:
            result = self._client.run(
                action,
                payload,
                operation_id,
                on_event=lambda event: self._on_event(job_id, event),
                should_cancel=lambda: self._is_cancel_requested(job_id),
            )
        except LogoPromptBridgeError as error:
            self._finish_error(job_id, error)
            return
        except Exception:
            self._finish_unexpected_error(job_id)
            return

        with self._lock:
            state = self._require_job(job_id)
            state.partial_result = _merge_evidence(state.partial_result, result)
            if state.cancel_requested:
                state.status = "cancelled"
                state.progress = {**state.progress, "stage": "cancelled"}
            elif state.kind == "comparison":
                state.status = self._comparison_status(state.partial_result)
                state.progress = {
                    "completed": min(len(state.generated_slots), state.comparison_expected_images),
                    "total": state.comparison_expected_images,
                    "stage": "comparison_completed",
                }
            else:
                dimensions = state.partial_result.get("dimensions")
                total = len(dimensions) if isinstance(dimensions, list) else state.progress["total"]
                state.status = "completed"
                state.progress = {
                    "completed": total,
                    "total": total,
                    "stage": "analysis_completed",
                }

    def _on_event(self, job_id: str, event: dict[str, Any]) -> None:
        if not isinstance(event, Mapping):
            return
        event_type = event.get("type")
        if not isinstance(event_type, str):
            return
        with self._lock:
            state = self._require_job(job_id)
            if state.status in {"completed", "partial", "failed", "cancelled"}:
                return
            if state.kind == "analysis" and event_type in _ANALYSIS_STAGES:
                self._apply_analysis_event(state, event_type, event)
            elif state.kind == "comparison" and event_type in _COMPARISON_STAGES:
                self._apply_comparison_event(state, event_type, event)

    @staticmethod
    def _apply_analysis_event(
        state: _JobState, event_type: str, event: Mapping[str, Any]
    ) -> None:
        if event_type == "analysis_started":
            total = event.get("total")
            state.progress = {
                "completed": 0,
                "total": total if isinstance(total, int) and total >= 0 else 8,
                "stage": "analysis_started",
            }
        elif event_type == "dimension_analyzed":
            total = event.get("total")
            current_total = state.progress["total"]
            if isinstance(total, int) and total >= 0:
                current_total = total
            state.progress = {
                "completed": min(state.progress["completed"] + 1, current_total),
                "total": current_total,
                "stage": "dimension_analyzed",
            }
        elif event_type == "analysis_completed":
            state.progress = {**state.progress, "stage": "analysis_completed"}

    @staticmethod
    def _apply_comparison_event(
        state: _JobState, event_type: str, event: Mapping[str, Any]
    ) -> None:
        comparison_id = event.get("comparison_id")
        if isinstance(comparison_id, str) and comparison_id:
            state.partial_result["comparison_id"] = comparison_id

        side = event.get("side")
        if event_type == "side_started" and isinstance(side, str):
            LogoPromptJobStore._side_evidence(state, side)["status"] = "running"
        elif event_type == "side_compiled" and isinstance(side, str):
            evidence = LogoPromptJobStore._side_evidence(state, side)
            evidence["status"] = "running"
            evidence.pop("error", None)
            compile_result = event.get("compile_result")
            if isinstance(compile_result, Mapping):
                evidence["compile_result"] = _copy_mapping(compile_result)
        elif event_type == "image_generated" and isinstance(side, str):
            asset_id = event.get("asset_id")
            index = event.get("index")
            if (
                isinstance(asset_id, str)
                and asset_id
                and isinstance(index, int)
                and not isinstance(index, bool)
                and index >= 0
            ):
                evidence = LogoPromptJobStore._side_evidence(state, side)
                evidence["status"] = "running"
                slot = (side, index)
                if slot not in state.generated_slots:
                    state.generated_slots.add(slot)
                    state.slot_asset_ids[slot] = asset_id
                    evidence["output_asset_ids"] = LogoPromptJobStore._side_output_assets(
                        state, side
                    )
                LogoPromptJobStore._mark_completed_sides(state)
        elif event_type == "side_failed" and isinstance(side, str):
            evidence = LogoPromptJobStore._side_evidence(state, side)
            evidence["status"] = "failed"
            error = event.get("error")
            if isinstance(error, Mapping):
                evidence["error"] = _copy_mapping(error)
        elif event_type == "comparison_completed":
            LogoPromptJobStore._mark_completed_sides(state)

        state.progress = {
            "completed": min(len(state.generated_slots), state.comparison_expected_images),
            "total": state.comparison_expected_images,
            "stage": event_type,
        }

    def _finish_error(self, job_id: str, error: LogoPromptBridgeError) -> None:
        with self._lock:
            state = self._require_job(job_id)
            state.error = {
                "code": error.code,
                "message": error.message,
                "retryable": error.retryable,
                "details": _copy_mapping(error.details),
            }
            if state.cancel_requested or error.code == "cancelled":
                state.status = "cancelled"
                state.progress = {**state.progress, "stage": "cancelled"}
            else:
                state.status = "failed"
                state.progress = {**state.progress, "stage": "failed"}

    def _finish_unexpected_error(self, job_id: str) -> None:
        with self._lock:
            state = self._require_job(job_id)
            state.error = {
                "code": "bridge_client_error",
                "message": "Prompt Studio background operation failed locally.",
                "retryable": True,
                "details": {},
            }
            if state.cancel_requested:
                state.status = "cancelled"
                state.progress = {**state.progress, "stage": "cancelled"}
            else:
                state.status = "failed"
                state.progress = {**state.progress, "stage": "failed"}

    def _is_cancel_requested(self, job_id: str) -> bool:
        with self._lock:
            return self._require_job(job_id).cancel_requested

    @staticmethod
    def _side_evidence(state: _JobState, side: str) -> dict[str, Any]:
        evidence = state.partial_result.get(side)
        if not isinstance(evidence, dict):
            evidence = {}
            state.partial_result[side] = evidence
        return evidence

    @staticmethod
    def _side_output_assets(state: _JobState, side: str) -> list[str]:
        return [
            asset_id
            for (slot_side, _index), asset_id in sorted(state.slot_asset_ids.items())
            if slot_side == side
        ]

    @staticmethod
    def _mark_completed_sides(state: _JobState) -> None:
        for side in ("left", "right"):
            evidence = state.partial_result.get(side)
            if not isinstance(evidence, dict) or evidence.get("status") == "failed":
                continue
            slots = sum(slot_side == side for slot_side, _index in state.generated_slots)
            if slots >= state.comparison_count_per_side:
                evidence["status"] = "completed"

    @staticmethod
    def _comparison_status(result: Mapping[str, Any]) -> str:
        sides = [result.get("left"), result.get("right")]
        statuses = [side.get("status") for side in sides if isinstance(side, Mapping)]
        completed = any(status == "completed" for status in statuses)
        failed = any(status == "failed" for status in statuses)
        if completed and failed:
            return "partial"
        if failed:
            return "failed"
        return "completed"

    def _require_job(self, job_id: str) -> _JobState:
        if not isinstance(job_id, str) or job_id not in self._jobs:
            raise KeyError("Prompt Studio job was not found")
        return self._jobs[job_id]

    @staticmethod
    def _snapshot(state: _JobState) -> JobRecord:
        return JobRecord(
            job_id=state.job_id,
            operation_id=state.operation_id,
            kind=state.kind,
            status=state.status,
            progress=_copy_mapping(state.progress),
            partial_result=_copy_mapping(state.partial_result),
            error=_copy_mapping(state.error) if state.error is not None else None,
        )
