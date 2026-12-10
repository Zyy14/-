from __future__ import annotations

import re
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]


def test_all_project_commands_are_listed_in_command_documentation() -> None:
    pyproject = (PROJECT_ROOT / "pyproject.toml").read_text(encoding="utf-8")
    scripts_section = pyproject.split("[project.scripts]", 1)[1].split("\n[", 1)[0]
    commands = re.findall(r"^([a-z0-9-]+)\s*=", scripts_section, re.MULTILINE)
    documentation = (PROJECT_ROOT / "docs/commands.md").read_text(encoding="utf-8")

    assert commands
    for command in commands:
        assert f"`{command}`" in documentation


def test_agents_requires_command_documentation_updates() -> None:
    instructions = (PROJECT_ROOT / "AGENTS.md").read_text(encoding="utf-8")

    assert "命令文档同步要求" in instructions
    assert "docs/commands.md" in instructions
