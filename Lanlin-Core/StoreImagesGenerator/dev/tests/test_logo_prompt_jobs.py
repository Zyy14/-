"""Background job orchestration for the Prompt Studio bridge."""

from __future__ import annotations

import time
from typing import Any, Mapping

import pytest

from core.logo_prompt_bridge_client import LogoPromptBridgeError
from core.logo_prompt_jobs import LogoPromptJobStore


_TERMINAL_STATUSES = {"completed", "partial", "failed", "cancelled"}


def wait_until_terminal(store: LogoPromptJobStore, job_id: str):
    deadline = time.monotonic() + 2.0
    while time.monotonic() < deadline:
        record = store.get_job(job_id)
        if record.status in _TERMINAL_STATUSES:
            return record
        time.sleep(0.005)
    pytest.fail(f"job {job_id} did not reach a terminal status")


class FakeAnalysisClient:
    def run(
        self,
        action: str,
        payload: Mapping[str, Any],
        operation_id: str,
        on_event,
        should_cancel,
    ) -> dict[str, Any]:
        assert action == "analyze_logo"
        assert operation_id.startswith("logo_prompt_")
        on_event({"type": "analysis_started"})
        dimensions = []
        for index in range(8):
            dimension = {"dimension_id": f"dimension-{index}"}
            dimensions.append(dimension)
            on_event({"type": "dimension_analyzed", "dimension": dimension, "total": 8})
        on_event({"type": "analysis_completed"})
        return {"dimensions": dimensions}


@pytest.fixture()
def fake_client() -> FakeAnalysisClient:
    return FakeAnalysisClient()


class FakePartialClient:
    def __init__(self) -> None:
        self.actions: list[tuple[str, dict[str, Any]]] = []

    def run(
        self,
        action: str,
        payload: Mapping[str, Any],
        operation_id: str,
        on_event,
        should_cancel,
    ) -> dict[str, Any]:
        assert action == "compare"
        self.actions.append((action, dict(payload)))
        if payload == comparison_payload():
            on_event({"schema_version": "1.0", "type": "comparison_started", "comparison_id": "comparison-1"})
            on_event({"schema_version": "1.0", "type": "side_compiled", "side": "left", "compile_result": {"prompt": "left"}})
            on_event({"schema_version": "1.0", "type": "image_generated", "side": "left", "index": 0, "asset_id": "asset-left-1"})
            on_event({"schema_version": "1.0", "type": "image_generated", "side": "left", "index": 1, "asset_id": "asset-left-2"})
            on_event({"schema_version": "1.0", "type": "side_compiled", "side": "right", "compile_result": {"prompt": "right"}})
            on_event({"schema_version": "1.0", "type": "side_failed", "side": "right", "error": {"code": "provider_error"}})
            on_event({"schema_version": "1.0", "type": "comparison_completed"})
            return {"comparison_id": "comparison-1"}

        assert payload == {"comparison_id": "comparison-1", "retry_side": "right"}
        on_event({"schema_version": "1.0", "type": "comparison_started", "comparison_id": "comparison-1"})
        on_event({"schema_version": "1.0", "type": "side_compiled", "side": "right", "compile_result": {"prompt": "right"}})
        on_event({"schema_version": "1.0", "type": "image_generated", "side": "right", "index": 0, "asset_id": "asset-right-1"})
        on_event({"schema_version": "1.0", "type": "image_generated", "side": "right", "index": 1, "asset_id": "asset-right-2"})
        on_event({"schema_version": "1.0", "type": "comparison_completed"})
        return {"comparison_id": "comparison-1"}


@pytest.fixture()
def fake_partial_client() -> FakePartialClient:
    return FakePartialClient()


def comparison_payload() -> dict[str, Any]:
    return {
        "left": {"theme": "word"},
        "right": {"theme": "fruit"},
        "count_per_side": 2,
        "common": {"seed": 71},
    }


def test_analysis_job_exposes_dimension_progress_and_partial_result(fake_client):
    store = LogoPromptJobStore(fake_client)

    job = store.start_analysis({"theme": "word", "asset_id": "asset-1"})

    record = wait_until_terminal(store, job.job_id)
    assert record.status == "completed"
    assert record.progress == {"completed": 8, "total": 8, "stage": "analysis_completed"}
    assert len(record.partial_result["dimensions"]) == 8


def test_comparison_job_keeps_success_side_and_retries_only_failure(fake_partial_client):
    store = LogoPromptJobStore(fake_partial_client)

    first = wait_until_terminal(store, store.start_comparison(comparison_payload()).job_id)

    assert first.status == "partial"
    left_assets = first.partial_result["left"]["output_asset_ids"]
    assert first.progress == {"completed": 2, "total": 4, "stage": "comparison_completed"}
    retried = wait_until_terminal(store, store.retry_failed(first.job_id, "right").job_id)
    assert retried.partial_result["left"]["output_asset_ids"] == left_assets
    assert retried.partial_result["right"]["output_asset_ids"] == ["asset-right-1", "asset-right-2"]
    assert retried.progress == {"completed": 2, "total": 2, "stage": "comparison_completed"}
    assert fake_partial_client.actions[-1] == (
        "compare", {"comparison_id": "comparison-1", "retry_side": "right"}
    )


def test_cancel_keeps_completed_outputs_when_bridge_returns_partial_evidence():
    class CancelledClient:
        def run(self, action, payload, operation_id, on_event, should_cancel):
            on_event({"schema_version": "1.0", "type": "comparison_started", "comparison_id": "comparison-2"})
            on_event({"schema_version": "1.0", "type": "side_compiled", "side": "left", "compile_result": {"prompt": "left"}})
            on_event({"schema_version": "1.0", "type": "image_generated", "side": "left", "index": 0, "asset_id": "asset-left"})
            while not should_cancel():
                time.sleep(0.002)
            raise LogoPromptBridgeError("cancelled", "cancelled", True)

    store = LogoPromptJobStore(CancelledClient())
    job = store.start_comparison(comparison_payload())
    cancelled = store.cancel(job.job_id)
    record = wait_until_terminal(store, cancelled.job_id)

    assert record.status == "cancelled"
    assert record.partial_result["left"]["output_asset_ids"] == ["asset-left"]


def test_analysis_retry_resends_the_exact_original_payload():
    class RetryingAnalysisClient:
        def __init__(self) -> None:
            self.payloads: list[dict[str, Any]] = []

        def run(self, action, payload, operation_id, on_event, should_cancel):
            assert action == "analyze_logo"
            self.payloads.append(dict(payload))
            if len(self.payloads) == 1:
                raise LogoPromptBridgeError("analysis_failed", "analysis failed", True)
            assert payload == {"theme": "word", "asset_id": "asset-1"}
            return {"dimensions": []}

    client = RetryingAnalysisClient()
    store = LogoPromptJobStore(client)
    first = wait_until_terminal(store, store.start_analysis({"theme": "word", "asset_id": "asset-1"}).job_id)

    assert first.status == "failed"
    retried = wait_until_terminal(store, store.retry_failed(first.job_id, "analysis").job_id)
    assert retried.status == "completed"
    assert client.payloads == [
        {"theme": "word", "asset_id": "asset-1"},
        {"theme": "word", "asset_id": "asset-1"},
    ]


def test_comparison_progress_counts_all_images_for_two_successful_sides():
    class CompleteClient:
        def run(self, action, payload, operation_id, on_event, should_cancel):
            assert payload == comparison_payload()
            on_event({"schema_version": "1.0", "type": "comparison_started", "comparison_id": "comparison-3"})
            for side in ("left", "right"):
                on_event({"schema_version": "1.0", "type": "side_compiled", "side": side, "compile_result": {"prompt": side}})
                on_event({"schema_version": "1.0", "type": "image_generated", "side": side, "index": 0, "asset_id": f"asset-{side}-1"})
                on_event({"schema_version": "1.0", "type": "image_generated", "side": side, "index": 1, "asset_id": f"asset-{side}-2"})
            on_event({"schema_version": "1.0", "type": "comparison_completed"})
            return {"comparison_id": "comparison-3"}

    store = LogoPromptJobStore(CompleteClient())
    record = wait_until_terminal(store, store.start_comparison(comparison_payload()).job_id)

    assert record.status == "completed"
    assert record.progress == {"completed": 4, "total": 4, "stage": "comparison_completed"}


def test_comparison_keeps_duplicate_asset_ids_in_distinct_output_slots():
    class DuplicateAssetClient:
        def run(self, action, payload, operation_id, on_event, should_cancel):
            on_event({"schema_version": "1.0", "type": "comparison_started", "comparison_id": "comparison-4"})
            for side in ("left", "right"):
                on_event({"schema_version": "1.0", "type": "side_compiled", "side": side, "compile_result": {"prompt": side}})
                on_event({"schema_version": "1.0", "type": "image_generated", "side": side, "index": 0, "asset_id": "asset-shared"})
                on_event({"schema_version": "1.0", "type": "image_generated", "side": side, "index": 1, "asset_id": "asset-shared"})
            on_event({"schema_version": "1.0", "type": "comparison_completed"})
            return {"comparison_id": "comparison-4"}

    store = LogoPromptJobStore(DuplicateAssetClient())
    record = wait_until_terminal(store, store.start_comparison(comparison_payload()).job_id)

    assert record.progress == {"completed": 4, "total": 4, "stage": "comparison_completed"}
    assert record.partial_result["left"]["output_asset_ids"] == ["asset-shared", "asset-shared"]
    assert record.partial_result["right"]["output_asset_ids"] == ["asset-shared", "asset-shared"]


def test_cancel_marks_a_side_completed_from_its_output_slots():
    class CancelledAfterCompletedSideClient:
        def run(self, action, payload, operation_id, on_event, should_cancel):
            on_event({"schema_version": "1.0", "type": "comparison_started", "comparison_id": "comparison-5"})
            on_event({"schema_version": "1.0", "type": "side_compiled", "side": "left", "compile_result": {"prompt": "left"}})
            on_event({"schema_version": "1.0", "type": "image_generated", "side": "left", "index": 0, "asset_id": "asset-left"})
            on_event({"schema_version": "1.0", "type": "image_generated", "side": "left", "index": 1, "asset_id": "asset-left"})
            while not should_cancel():
                time.sleep(0.002)
            raise LogoPromptBridgeError("cancelled", "cancelled", True)

    store = LogoPromptJobStore(CancelledAfterCompletedSideClient())
    job = store.start_comparison(comparison_payload())
    record = wait_until_terminal(store, store.cancel(job.job_id).job_id)

    assert record.status == "cancelled"
    assert record.progress == {"completed": 2, "total": 4, "stage": "cancelled"}
    assert record.partial_result["left"]["status"] == "completed"
    assert record.partial_result["left"]["output_asset_ids"] == ["asset-left", "asset-left"]


def test_retry_rejects_a_completed_comparison_side(fake_partial_client):
    store = LogoPromptJobStore(fake_partial_client)
    first = wait_until_terminal(store, store.start_comparison(comparison_payload()).job_id)

    with pytest.raises(ValueError, match="not failed"):
        store.retry_failed(first.job_id, "left")
