"""Runtime contracts for the Prompt Studio bridge boundary."""

from __future__ import annotations

import stat
import sys
from pathlib import Path

import pytest

import config
from core import logo_prompt_runtime
from core.logo_prompt_runtime import LogoPromptRuntimeError


def configure_prompt_runtime(monkeypatch, tmp_path: Path) -> tuple[Path, Path]:
    root = tmp_path / "chatgpt-image"
    root.mkdir()
    script = root / "logo_prompt_bridge.py"
    script.write_text("# fake bridge\n", encoding="utf-8")
    monkeypatch.setattr(config, "LOGO_WORKFLOW_ROOT", root)
    monkeypatch.setattr(config, "LOGO_WORKFLOW_PYTHON", Path(sys.executable))
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_JOB_DIR", tmp_path / "prompt-jobs")
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_TIMEOUT_SECONDS", 1.0)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", True)
    return root, script


def test_prompt_runtime_uses_dedicated_script_and_controlled_paths(monkeypatch, tmp_path):
    configure_prompt_runtime(monkeypatch, tmp_path)

    command = logo_prompt_runtime.build_bridge_command(
        tmp_path / "request.json", tmp_path / "events.jsonl", tmp_path / "result.json"
    )

    assert command[1].endswith("logo_prompt_bridge.py")
    assert all(
        Path(command[index + 1]).is_absolute()
        for index, value in enumerate(command)
        if value in {"--request", "--events", "--result"}
    )
    with pytest.raises(LogoPromptRuntimeError):
        logo_prompt_runtime.job_dir("../escape")


def test_prompt_runtime_rejects_disabled_read_or_write_mode(monkeypatch, tmp_path):
    configure_prompt_runtime(monkeypatch, tmp_path)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", False)

    with pytest.raises(LogoPromptRuntimeError, match="READ_ENABLED"):
        logo_prompt_runtime.validate_runtime()

    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_READ_ENABLED", True)
    monkeypatch.setattr(config, "LOGO_PROMPT_STUDIO_WRITE_ENABLED", False)
    with pytest.raises(LogoPromptRuntimeError, match="WRITE_ENABLED"):
        logo_prompt_runtime.validate_runtime(write_required=True)


def test_prompt_runtime_checks_distinct_bridge_script(monkeypatch, tmp_path):
    root, script = configure_prompt_runtime(monkeypatch, tmp_path)
    script.unlink()

    with pytest.raises(LogoPromptRuntimeError) as error:
        logo_prompt_runtime.validate_runtime()

    assert str(root / "logo_prompt_bridge.py") in str(error.value)
