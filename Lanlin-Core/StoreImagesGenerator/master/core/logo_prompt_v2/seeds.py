"""Global, reusable Prompt Seed catalog."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Sequence

from .contracts import validate_id
from .store import PromptDataStore


@dataclass(frozen=True)
class SeedFilters:
    query: str = ""
    theme: str = ""
    dimension: str = ""
    enabled_only: bool = False


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def import_seed_records(paths: Sequence[Path]) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    for source_path in paths:
        path = Path(source_path)
        if path.is_dir():
            children = sorted(path.rglob("*.json"))
        else:
            children = [path]
        for child in children:
            try:
                value = json.loads(child.read_text(encoding="utf-8"))
            except (OSError, UnicodeDecodeError, json.JSONDecodeError):
                continue
            if isinstance(value, list):
                items = value
            elif isinstance(value, dict) and isinstance(value.get("logos"), list):
                items = value["logos"]
            else:
                items = [value]
            for index, item in enumerate(items):
                if not isinstance(item, dict):
                    continue
                prompt = str(item.get("prompt") or item.get("prompt_fragment") or "").strip()
                if not prompt:
                    continue
                digest = hashlib.sha256(f"{child.resolve()}:{index}:{prompt}".encode()).hexdigest()[:16]
                themes = item.get("themes") or item.get("theme") or []
                if isinstance(themes, str):
                    themes = [themes]
                records.append({
                    "id": f"seed_{digest}",
                    "name": str(item.get("name") or item.get("label") or child.stem),
                    "prompt": prompt,
                    "tags": list(item.get("tags") or []),
                    "themes": [str(v) for v in themes if v],
                    "dimensions": list(item.get("dimensions") or []),
                    "quality_score": item.get("quality_score", 0),
                    "notes": str(item.get("notes") or ""),
                    "enabled": True,
                    "source": {"kind": "legacy_local_prompt", "path": str(child), "index": index},
                })
    return records


class PromptSeedCatalog:
    def __init__(self, store: PromptDataStore) -> None:
        self.store = store

    def _path(self, seed_id: str) -> tuple[str, str]:
        return ("seeds", f"{validate_id(seed_id, 'seed_id')}.json")

    def create(self, payload: dict[str, Any]) -> dict[str, Any]:
        seed_id = validate_id(str(payload.get("id") or ""), "seed_id")
        prompt = str(payload.get("prompt") or "").strip()
        if not prompt:
            raise ValueError("prompt is required")
        try:
            existing = self.store.read_json(self._path(seed_id))
        except FileNotFoundError:
            existing = {}
        now = existing.get("updated_at") or _now()
        value = {**payload, "id": seed_id, "prompt": prompt, "enabled": payload.get("enabled", True), "created_at": existing.get("created_at", now), "updated_at": now}
        self.store.write_json(self._path(seed_id), value)
        return value

    def list(self, filters: SeedFilters | None = None) -> list[dict[str, Any]]:
        filters = filters or SeedFilters()
        root = self.store.root / "seeds"
        out = []
        for path in sorted(root.glob("*.json")) if root.is_dir() else []:
            try:
                value = self.store.read_json(("seeds", path.name))
            except Exception:
                continue
            haystack = " ".join([str(value.get("name", "")), str(value.get("prompt", "")), *map(str, value.get("tags", []))]).lower()
            if filters.query.lower() not in haystack or (filters.theme and filters.theme not in value.get("themes", [])) or (filters.dimension and filters.dimension not in value.get("dimensions", [])):
                continue
            if filters.enabled_only and value.get("enabled") is False:
                continue
            out.append(value)
        return out

    def disable(self, seed_id: str) -> dict[str, Any]:
        value = self.store.read_json(self._path(seed_id))
        value["enabled"] = False
        value["updated_at"] = _now()
        self.store.write_json(self._path(seed_id), value)
        return value
