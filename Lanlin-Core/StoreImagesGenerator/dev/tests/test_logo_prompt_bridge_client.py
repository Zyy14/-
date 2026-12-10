"""Protocol-level tests for the StoreImagesGenerator Prompt Studio client."""

from __future__ import annotations

import json
import os
import signal
import sys
import textwrap
import time
from dataclasses import dataclass
from pathlib import Path

import pytest

import config
from core import logo_prompt_runtime
from core.logo_prompt_bridge_client import LogoPromptBridgeClient, LogoPromptBridgeError


_FAKE_BRIDGE = textwrap.dedent(
    """
    import argparse
    import hashlib
    import json
    import os
    import sys
    import time
    from pathlib import Path

    parser = argparse.ArgumentParser()
    parser.add_argument("--request", required=True)
    parser.add_argument("--events", required=True)
    parser.add_argument("--result", required=True)
    args = parser.parse_args()
    request = json.loads(Path(args.request).read_text(encoding="utf-8"))
    capture = Path(args.request).parent / "bridge-capture.json"
    capture.write_text(json.dumps({
        "payload": request["payload"],
        "image_model": os.environ.get("IMAGE_MODEL"),
    }), encoding="utf-8")

    def result(value):
        Path(args.result).write_text(json.dumps(value), encoding="utf-8")

    if request["action"] == "publish_draft":
        print("traceback from stdout must not become an error detail")
        result({"ok": False, "error": {
            "code": "change_note_required", "message": "change note required",
            "retryable": False, "details": {"draft_id": "d1"}
        }})
    elif request["action"] == "compare":
        with open(args.events, "w", encoding="utf-8") as events:
            for event_type in [
                "comparison_started", "side_started", "side_compiled", "image_generated",
                "side_started", "side_compiled", "image_generated", "comparison_completed",
            ]:
                events.write(json.dumps({"schema_version": "1.0", "type": event_type}) + "\\n")
                events.flush()
                os.fsync(events.fileno())
                time.sleep(0.02)
        result({"ok": True, "data": {"comparison_id": "cmp-1"}})
    elif request["action"] == "ingest_asset":
        if set(request["payload"]) != {"upload_name"}:
            result({"ok": False, "error": {
                "code": "invalid_request", "message": "unexpected upload fields",
                "retryable": False, "details": {"fields": sorted(request["payload"])}
            }})
        else:
            upload = Path(args.request).parent / request["payload"]["upload_name"]
            if not upload.is_file():
                result({"ok": False, "error": {
                    "code": "upload_missing", "message": "upload missing", "retryable": False, "details": {}
                }})
            else:
                result({"ok": True, "data": {
                    "asset_id": "sha256:" + hashlib.sha256(upload.read_bytes()).hexdigest(),
                    "media_type": "image/png", "bytes": upload.stat().st_size
                }})
    elif request["action"] == "hold":
        (Path(args.request).parent / "child.pid").write_text(str(os.getpid()), encoding="utf-8")
        with open(args.events, "w", encoding="utf-8") as events:
            events.write(json.dumps({"schema_version": "1.0", "type": "started"}) + "\\n")
            events.flush()
            os.fsync(events.fileno())
        time.sleep(30)
    else:
        result({"ok": True, "data": {"action": request["action"]}})
    """
)


@dataclass
class FakeBridgeRuntime:
    root: Path
    job_root: Path

    @property
    def last_payload(self) -> dict:
        captures = sorted(self.job_root.glob("*/bridge-capture.json"))
        return json.loads(captures[-1].read_text(encoding="utf-8"))["payload"]

    @property
    def last_image_model(self):
        captures = sorted(self.job_root.glob("*/bridge-capture.json"))
        return json.loads(captures[-1].read_text(encoding="utf-8"))["image_model"]


@pytest.fixture()
def fake_bridge_runtime(tmp_path, monkeypatch) -> FakeBridgeRuntime:
    root = tmp_path / "chatgpt-image"
    root.mkdir()
    (root / "logo_prompt_bridge.py").write_text(_FAKE_BRIDGE, encoding="utf-8")
    job_root = tmp_path / "prompt-jobs"
    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", root)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", Path(sys.executable))
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_JOB_DIR", job_root)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_TIMEOUT_SECONDS", 2.0)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", True)
    return FakeBridgeRuntime(root=root, job_root=job_root)


def comparison_payload() -> dict:
    return {"left": {"theme": "word"}, "right": {"theme": "fruit"}}


def make_png_bytes() -> bytes:
    return b"\x89PNG\r\n\x1a\nminimal-valid-enough-for-the-client"


def test_bridge_client_maps_structured_error_and_never_parses_stdout(fake_bridge_runtime):
    client = LogoPromptBridgeClient()

    with pytest.raises(LogoPromptBridgeError) as error:
        client.call("publish_draft", {"draft_id": "d1"})

    assert error.value.code == "change_note_required"
    assert error.value.retryable is False
    assert "traceback" not in error.value.details


def test_bridge_client_preserves_incremental_events(fake_bridge_runtime):
    events = []

    result = LogoPromptBridgeClient().run(
        "compare", comparison_payload(), "cmpjob1", events.append, should_cancel=lambda: False
    )

    assert [event["type"] for event in events] == [
        "comparison_started", "side_started", "side_compiled", "image_generated",
        "side_started", "side_compiled", "image_generated", "comparison_completed",
    ]
    assert result["comparison_id"] == "cmp-1"


def test_ingest_asset_copies_upload_into_one_controlled_operation_dir(fake_bridge_runtime, tmp_path):
    source = tmp_path / "designer-upload.png"
    source.write_bytes(make_png_bytes())

    result = LogoPromptBridgeClient().ingest_asset(source, "image/png")

    assert result["asset_id"].startswith("sha256:")
    assert fake_bridge_runtime.last_payload == {"upload_name": "input.png"}
    assert not list(fake_bridge_runtime.job_root.glob("*/input.png"))
    assert "path" not in result


def test_ingest_asset_checks_write_access_before_creating_operation_files(
    fake_bridge_runtime, monkeypatch, tmp_path
):
    source = tmp_path / "designer-upload.png"
    source.write_bytes(make_png_bytes())
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", False)

    with pytest.raises(RuntimeError, match="WRITE_ENABLED"):
        LogoPromptBridgeClient().ingest_asset(source, "image/png")

    assert not fake_bridge_runtime.job_root.exists()


def test_bridge_client_removes_inherited_image_provider_variables(fake_bridge_runtime, monkeypatch):
    monkeypatch.setenv("IMAGE_MODEL", "main-project-provider")

    assert LogoPromptBridgeClient().call("catalog", {}) == {"action": "catalog"}

    assert fake_bridge_runtime.last_image_model is None


_READ_ACTIONS = (
    "catalog", "get_theme", "list_revisions", "get_revision", "diff_revisions",
    "get_draft", "compile_prompt", "resolve_asset", "analyze_logo", "suggest_prompt_fragment",
)
_WRITE_ACTIONS = (
    "create_draft", "update_module", "discard_draft", "validate_draft", "publish_draft",
    "restore_to_draft", "ingest_asset", "compare", "record_comparison_evaluation",
)


@pytest.mark.parametrize("action", _READ_ACTIONS)
def test_read_actions_fail_fast_without_read_access(fake_bridge_runtime, monkeypatch, action):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", False)

    with pytest.raises(RuntimeError, match="READ_ENABLED"):
        LogoPromptBridgeClient().call(action, {})

    assert not fake_bridge_runtime.job_root.exists()


@pytest.mark.parametrize("action", _READ_ACTIONS)
def test_read_actions_do_not_require_write_access(fake_bridge_runtime, monkeypatch, action):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", False)

    assert LogoPromptBridgeClient().call(action, {}) == {"action": action}


@pytest.mark.parametrize("action", _WRITE_ACTIONS)
def test_write_actions_fail_fast_without_write_access(fake_bridge_runtime, monkeypatch, action):
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", False)

    with pytest.raises(RuntimeError, match="WRITE_ENABLED"):
        LogoPromptBridgeClient().call(action, {})

    assert not fake_bridge_runtime.job_root.exists()


def _cleanup_child(pid_path: Path) -> None:
    if not pid_path.exists():
        return
    pid = int(pid_path.read_text(encoding="utf-8"))
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return
    os.kill(pid, signal.SIGKILL)
    try:
        os.waitpid(pid, 0)
    except ChildProcessError:
        pass


def _assert_child_reaped(pid_path: Path) -> None:
    pid = int(pid_path.read_text(encoding="utf-8"))
    with pytest.raises(ProcessLookupError):
        os.kill(pid, 0)


def test_event_callback_failure_reaps_child_and_maps_local_error(fake_bridge_runtime):
    pid_path = fake_bridge_runtime.job_root / "event-failure" / "child.pid"

    try:
        with pytest.raises(LogoPromptBridgeError) as error:
            LogoPromptBridgeClient().run(
                "hold", {}, "event-failure", lambda _event: (_ for _ in ()).throw(ValueError("boom")),
                should_cancel=lambda: False,
            )
    finally:
        try:
            _assert_child_reaped(pid_path)
        finally:
            _cleanup_child(pid_path)

    assert error.value.code == "event_callback_failed"


def test_cancel_check_failure_reaps_child_and_maps_local_error(fake_bridge_runtime):
    pid_path = fake_bridge_runtime.job_root / "cancel-failure" / "child.pid"

    def fail_cancel_check() -> bool:
        if not pid_path.exists():
            return False
        raise ValueError("boom")

    try:
        with pytest.raises(LogoPromptBridgeError) as error:
            LogoPromptBridgeClient().run(
                "hold", {}, "cancel-failure", lambda _event: None, fail_cancel_check
            )
    finally:
        try:
            _assert_child_reaped(pid_path)
        finally:
            _cleanup_child(pid_path)

    assert error.value.code == "cancel_check_failed"


def test_timeout_configuration_failure_reaps_started_child(fake_bridge_runtime, monkeypatch):
    pid_path = fake_bridge_runtime.job_root / "timeout-config" / "child.pid"

    def fail_after_child_starts() -> float:
        deadline = time.monotonic() + 1.0
        while not pid_path.exists() and time.monotonic() < deadline:
            time.sleep(0.01)
        assert pid_path.exists(), "bridge child did not start"
        raise ValueError("bad timeout configuration")

    monkeypatch.setattr(logo_prompt_runtime, "bridge_timeout_seconds", fail_after_child_starts)
    try:
        with pytest.raises(LogoPromptBridgeError) as error:
            LogoPromptBridgeClient().run(
                "hold", {}, "timeout-config", lambda _event: None, lambda: False
            )
    finally:
        try:
            _assert_child_reaped(pid_path)
        finally:
            _cleanup_child(pid_path)

    assert error.value.code == "bridge_client_error"


def test_cancelled_operation_reaps_child(fake_bridge_runtime):
    pid_path = fake_bridge_runtime.job_root / "cancelled" / "child.pid"

    with pytest.raises(LogoPromptBridgeError) as error:
        LogoPromptBridgeClient().run(
            "hold", {}, "cancelled", lambda _event: None, lambda: pid_path.exists()
        )

    assert error.value.code == "cancelled"
    _assert_child_reaped(pid_path)


def test_timed_out_operation_reaps_child(fake_bridge_runtime):
    pid_path = fake_bridge_runtime.job_root / "timed-out" / "child.pid"

    with pytest.raises(LogoPromptBridgeError) as error:
        LogoPromptBridgeClient().call("hold", {}, timeout=0.1)

    assert error.value.code == "bridge_timeout"
    pids = list(fake_bridge_runtime.job_root.glob("*/child.pid"))
    assert len(pids) == 1
    _assert_child_reaped(pids[0])


class _ForceKillProcess:
    def __init__(self):
        self.killed = False
        self.waited = False

    def poll(self):
        return None

    def kill(self):
        self.killed = True

    def wait(self, timeout=None):
        self.waited = True
        return -9


def test_forced_kill_waits_for_process_reaping():
    process = _ForceKillProcess()

    LogoPromptBridgeClient._cancel_process(process, force=True)

    assert process.killed is True
    assert process.waited is True
