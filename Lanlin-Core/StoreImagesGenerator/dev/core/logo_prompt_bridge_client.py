"""JSON-file client for the sibling Prompt Studio bridge.

The client deliberately knows only the bridge protocol. It never imports the sibling
repository or reads its Studio data directory.
"""

from __future__ import annotations

import json
import os
import shutil
import signal
import subprocess
import time
import uuid
from collections.abc import Callable, Mapping
from pathlib import Path
from typing import Any

from core import logo_prompt_runtime


EventSink = Callable[[dict[str, Any]], None]
_READ_ACTIONS = frozenset({
    "catalog",
    "get_theme",
    "list_revisions",
    "get_revision",
    "diff_revisions",
    "get_draft",
    "compile_prompt",
    "resolve_asset",
    "analyze_logo",
    "suggest_prompt_fragment",
})
_WRITE_ACTIONS = frozenset({
    "create_draft",
    "update_module",
    "discard_draft",
    "validate_draft",
    "publish_draft",
    "restore_to_draft",
    "ingest_asset",
    "compare",
    "record_comparison_evaluation",
})
_MEDIA_EXTENSIONS = {
    "image/png": "png",
    "image/jpeg": "jpg",
    "image/webp": "webp",
    "image/gif": "gif",
}


class LogoPromptBridgeError(RuntimeError):
    def __init__(
        self,
        code: str,
        message: str,
        retryable: bool,
        details: Mapping[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retryable = retryable
        self.details = dict(details or {})


def _bridge_environment() -> dict[str, str]:
    """Match Logo job isolation so the sibling workflow loads its own provider config."""
    env = os.environ.copy()
    for key in list(env):
        if key.startswith(("IMAGE_", "GCP_", "GOOGLE_APPLICATION_CREDENTIALS")):
            env.pop(key, None)
    return env


def _read_events(events_path: Path, offset: int) -> tuple[list[dict[str, Any]], int]:
    """Read complete JSONL records only, retaining a partially written final line."""
    if not events_path.exists():
        return [], offset
    try:
        with events_path.open("rb") as stream:
            stream.seek(offset)
            chunk = stream.read()
    except OSError:
        return [], offset

    complete = chunk.rsplit(b"\n", 1)
    if len(complete) == 1:
        return [], offset
    body, _partial = complete
    next_offset = offset + len(body) + 1
    events: list[dict[str, Any]] = []
    for line in body.split(b"\n"):
        if not line.strip():
            continue
        try:
            event = json.loads(line)
        except (UnicodeDecodeError, json.JSONDecodeError):
            continue
        if isinstance(event, dict):
            events.append(event)
    return events, next_offset


def _read_envelope(result_path: Path) -> dict[str, Any]:
    try:
        parsed = json.loads(result_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as error:
        raise LogoPromptBridgeError(
            "bridge_protocol_error", "Prompt Studio bridge produced no valid result.", True
        ) from error
    if not isinstance(parsed, dict) or not isinstance(parsed.get("ok"), bool):
        raise LogoPromptBridgeError(
            "bridge_protocol_error", "Prompt Studio bridge returned an invalid result envelope.", True
        )
    return parsed


def _raise_envelope_error(envelope: Mapping[str, Any]) -> None:
    error = envelope.get("error")
    if not isinstance(error, Mapping):
        raise LogoPromptBridgeError(
            "bridge_protocol_error", "Prompt Studio bridge returned an invalid error envelope.", True
        )
    code = error.get("code")
    message = error.get("message")
    retryable = error.get("retryable")
    details = error.get("details", {})
    if not isinstance(code, str) or not isinstance(message, str) or not isinstance(retryable, bool):
        raise LogoPromptBridgeError(
            "bridge_protocol_error", "Prompt Studio bridge returned an invalid error envelope.", True
        )
    if not isinstance(details, Mapping):
        details = {}
    raise LogoPromptBridgeError(code, message, retryable, details)


class LogoPromptBridgeClient:
    """Execute short and long Prompt Studio bridge actions through controlled files."""

    def call(
        self, action: str, payload: Mapping[str, Any], timeout: float | None = None
    ) -> dict[str, Any]:
        operation_id = f"call_{uuid.uuid4().hex}"
        return self._execute(
            action,
            payload,
            operation_id,
            on_event=lambda _event: None,
            should_cancel=lambda: False,
            timeout=timeout,
        )

    def run(
        self,
        action: str,
        payload: Mapping[str, Any],
        operation_id: str,
        on_event: EventSink,
        should_cancel: Callable[[], bool],
    ) -> dict[str, Any]:
        return self._execute(action, payload, operation_id, on_event, should_cancel, None)

    def ingest_asset(self, source_path: Path, media_type: str) -> dict[str, Any]:
        extension = _MEDIA_EXTENSIONS.get(media_type)
        if extension is None:
            raise LogoPromptBridgeError(
                "invalid_media_type", "Unsupported Prompt Studio upload media type.", False
            )
        source = Path(source_path)
        if not source.is_file():
            raise LogoPromptBridgeError("upload_missing", "Upload file does not exist.", False)

        # Reject disabled or misconfigured deployments before creating a temporary upload copy.
        logo_prompt_runtime.validate_runtime(write_required=True)
        operation_id = f"ingest_{uuid.uuid4().hex}"
        destination = logo_prompt_runtime.job_dir(operation_id) / f"input.{extension}"
        try:
            shutil.copyfile(source, destination)
            return self._execute(
                "ingest_asset",
                {"upload_name": destination.name},
                operation_id,
                on_event=lambda _event: None,
                should_cancel=lambda: False,
                timeout=None,
            )
        finally:
            destination.unlink(missing_ok=True)

    def _execute(
        self,
        action: str,
        payload: Mapping[str, Any],
        operation_id: str,
        on_event: EventSink,
        should_cancel: Callable[[], bool],
        timeout: float | None,
    ) -> dict[str, Any]:
        if not isinstance(action, str) or not action:
            raise LogoPromptBridgeError("invalid_request", "Prompt Studio action is required.", False)
        if not isinstance(payload, Mapping):
            raise LogoPromptBridgeError("invalid_request", "Prompt Studio payload must be an object.", False)
        logo_prompt_runtime.validate_runtime(write_required=action in _WRITE_ACTIONS)
        directory = logo_prompt_runtime.job_dir(operation_id)
        request_path = directory / "request.json"
        events_path = directory / "events.jsonl"
        result_path = directory / "result.json"
        request_path.write_text(
            json.dumps({"schema_version": "1.0", "action": action, "payload": dict(payload)}),
            encoding="utf-8",
        )
        events_path.unlink(missing_ok=True)
        result_path.unlink(missing_ok=True)
        offset = 0
        started = time.monotonic()
        cancelled = False
        timed_out = False

        try:
            process = subprocess.Popen(
                logo_prompt_runtime.build_bridge_command(request_path, events_path, result_path),
                cwd=logo_prompt_runtime.workflow_root(),
                env=_bridge_environment(),
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                shell=False,
            )
        except OSError as error:
            raise LogoPromptBridgeError(
                "bridge_start_failed", "Prompt Studio bridge could not be started.", True
            ) from error

        try:
            limit = logo_prompt_runtime.bridge_timeout_seconds() if timeout is None else timeout
            while process.poll() is None:
                offset = self._emit_new_events(events_path, offset, on_event)
                try:
                    cancellation_requested = should_cancel()
                except Exception as error:
                    raise LogoPromptBridgeError(
                        "cancel_check_failed", "Prompt Studio cancellation check failed.", False
                    ) from error
                if cancellation_requested:
                    cancelled = True
                    self._cancel_process(process)
                    break
                if time.monotonic() - started >= limit:
                    timed_out = True
                    self._cancel_process(process)
                    break
                time.sleep(0.02)

            try:
                process.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                self._cancel_process(process, force=True)
            offset = self._emit_new_events(events_path, offset, on_event)

            if timed_out:
                raise LogoPromptBridgeError("bridge_timeout", "Prompt Studio bridge timed out.", True)
            if cancelled and not result_path.exists():
                raise LogoPromptBridgeError("cancelled", "Prompt Studio operation was cancelled.", True)

            envelope = _read_envelope(result_path)
            if envelope["ok"] is False:
                _raise_envelope_error(envelope)
            if process.returncode != 0:
                raise LogoPromptBridgeError(
                    "bridge_process_failed",
                    "Prompt Studio bridge exited unexpectedly.",
                    True,
                    {"returncode": process.returncode},
                )
            data = envelope.get("data")
            if not isinstance(data, dict):
                raise LogoPromptBridgeError(
                    "bridge_protocol_error", "Prompt Studio bridge returned invalid success data.", True
                )
            return data
        except LogoPromptBridgeError:
            raise
        except Exception as error:
            raise LogoPromptBridgeError(
                "bridge_client_error", "Prompt Studio bridge client failed locally.", True
            ) from error
        finally:
            if process.poll() is None:
                self._cancel_process(process)
            else:
                process.wait()

    @staticmethod
    def _emit_new_events(events_path: Path, offset: int, on_event: EventSink) -> int:
        events, next_offset = _read_events(events_path, offset)
        for event in events:
            try:
                on_event(event)
            except Exception as error:
                raise LogoPromptBridgeError(
                    "event_callback_failed", "Prompt Studio event callback failed.", False
                ) from error
        return next_offset

    @staticmethod
    def _cancel_process(process: subprocess.Popen, force: bool = False) -> None:
        if process.poll() is not None:
            process.wait()
            return
        if force:
            process.kill()
            process.wait()
            return
        try:
            process.send_signal(signal.SIGINT)
            process.wait(timeout=5.0)
        except (OSError, subprocess.TimeoutExpired):
            if process.poll() is None:
                process.kill()
            process.wait()
