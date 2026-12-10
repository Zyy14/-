"""Atomic, path-contained JSON persistence for Logo Prompt v2."""

from __future__ import annotations

import json
import os
import tempfile
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .contracts import PromptContractError


class PromptDataStore:
    def __init__(self, root: Path) -> None:
        self.root = Path(root).expanduser().resolve()

    def _target(self, relative: Sequence[str]) -> Path:
        if not relative or any(not isinstance(part, str) or not part for part in relative):
            raise PromptContractError("relative path is invalid")
        target = (self.root.joinpath(*relative)).resolve()
        if target != self.root and self.root not in target.parents:
            raise PromptContractError("relative path escapes data root")
        return target

    def read_json(self, relative: Sequence[str]) -> dict[str, Any]:
        target = self._target(relative)
        try:
            value = json.loads(target.read_text(encoding="utf-8"))
        except FileNotFoundError:
            raise
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise PromptContractError(f"invalid JSON at {target.name}") from exc
        if not isinstance(value, dict):
            raise PromptContractError("stored JSON must be an object")
        return value

    def write_json(self, relative: Sequence[str], value: Mapping[str, Any]) -> None:
        if not isinstance(value, Mapping):
            raise PromptContractError("stored JSON must be an object")
        target = self._target(relative)
        target.parent.mkdir(parents=True, exist_ok=True)
        fd, temp_name = tempfile.mkstemp(prefix=f".{target.name}.", suffix=".tmp", dir=target.parent)
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as stream:
                json.dump(dict(value), stream, ensure_ascii=False, indent=2)
                stream.write("\n")
                stream.flush()
                os.fsync(stream.fileno())
            os.replace(temp_name, target)
        except Exception:
            try:
                os.unlink(temp_name)
            except FileNotFoundError:
                pass
            raise
