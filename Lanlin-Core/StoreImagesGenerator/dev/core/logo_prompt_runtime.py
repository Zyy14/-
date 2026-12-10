"""Deployment checks and controlled paths for the Prompt Studio bridge."""

from __future__ import annotations

import os
import re
from pathlib import Path

import config


BRIDGE_SCRIPT_NAME = "logo_prompt_bridge.py"
_OPERATION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,128}$")


class LogoPromptRuntimeError(RuntimeError):
    """The Prompt Studio bridge is unavailable or configured unsafely."""


def workflow_root() -> Path:
    return Path(config.LOGO_WORKFLOW_ROOT).expanduser()


def workflow_python() -> Path:
    return Path(config.LOGO_WORKFLOW_PYTHON).expanduser()


def bridge_script() -> Path:
    return workflow_root() / BRIDGE_SCRIPT_NAME


def job_root() -> Path:
    return Path(config.LOGO_PROMPT_STUDIO_JOB_DIR).expanduser()


def bridge_timeout_seconds() -> float:
    return float(config.LOGO_PROMPT_STUDIO_TIMEOUT_SECONDS)


def validate_runtime(write_required: bool = False) -> None:
    """Validate feature flags and bridge deployment without creating job files."""
    if not config.LOGO_PROMPT_STUDIO_READ_ENABLED:
        raise LogoPromptRuntimeError(
            "Prompt Studio read access is disabled; set LOGO_PROMPT_STUDIO_READ_ENABLED=true."
        )
    if write_required and not config.LOGO_PROMPT_STUDIO_WRITE_ENABLED:
        raise LogoPromptRuntimeError(
            "Prompt Studio write access is disabled; set LOGO_PROMPT_STUDIO_WRITE_ENABLED=true."
        )

    root = workflow_root()
    if not root.is_dir():
        raise LogoPromptRuntimeError(
            f"Prompt Studio workflow root does not exist: {root}. "
            "Set LOGO_WORKFLOW_ROOT to the chatgpt-image repository."
        )
    script = bridge_script()
    if not script.is_file():
        raise LogoPromptRuntimeError(
            f"Prompt Studio bridge script is missing: {script}. "
            f"Expected {BRIDGE_SCRIPT_NAME} under LOGO_WORKFLOW_ROOT."
        )
    python = workflow_python()
    if not python.is_file() or not os.access(python, os.X_OK):
        raise LogoPromptRuntimeError(
            f"Prompt Studio Python is not executable: {python}. "
            "Set LOGO_WORKFLOW_PYTHON to an executable interpreter."
        )


def job_dir(operation_id: str, *, create: bool = True) -> Path:
    """Return an operation directory that cannot escape the controlled root."""
    if not isinstance(operation_id, str) or not _OPERATION_ID_RE.fullmatch(operation_id):
        raise LogoPromptRuntimeError(
            "Invalid operation_id; use 1-128 letters, numbers, underscores, or hyphens."
        )
    root = job_root().resolve()
    target = (root / operation_id).resolve()
    if root not in target.parents:
        raise LogoPromptRuntimeError("operation_id resolves outside the Prompt Studio job directory.")
    if create:
        target.mkdir(parents=True, exist_ok=True)
    return target


def build_bridge_command(request_path: Path, events_path: Path, result_path: Path) -> list[str]:
    """Build the argv form required by the sibling bridge."""
    return [
        str(workflow_python()),
        str(bridge_script()),
        "--request",
        str(Path(request_path).resolve()),
        "--events",
        str(Path(events_path).resolve()),
        "--result",
        str(Path(result_path).resolve()),
    ]
