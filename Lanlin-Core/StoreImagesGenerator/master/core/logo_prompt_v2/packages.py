from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from uuid import uuid4

from .schema import validate_package
from .store import PromptDataStore


class PromptPackageService:
    def __init__(self, store: PromptDataStore) -> None:
        self.store = store

    def _path(self, theme: str, *parts: str) -> tuple[str, ...]:
        return ("packages", theme, *parts)

    def create_draft(self, theme: str, base_revision_id: str | None) -> dict:
        try:
            current = self.store.read_json(self._path(theme, "draft.json"))
        except FileNotFoundError:
            current = {"theme": theme, "version": 0, "package": {"theme": theme, "dimensions": [], "rules": [], "template": ["product_context", "dimensions", "rules"]}}
        return current

    def save_draft(self, theme: str, expected_version: int, package: dict) -> dict:
        draft = self.create_draft(theme, None)
        if draft["version"] != expected_version:
            raise ValueError("version_conflict")
        package = validate_package(package)
        saved = {"theme": theme, "version": expected_version + 1, "package": package}
        self.store.write_json(self._path(theme, "draft.json"), saved)
        return saved

    def publish(self, theme: str, expected_version: int, publisher: str, change_note: str) -> dict:
        draft = self.create_draft(theme, None)
        if draft["version"] != expected_version:
            raise ValueError("version_conflict")
        package = draft["package"]
        canonical = json.dumps(package, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
        revision_id = f"rev_{datetime.now(timezone.utc).strftime('%Y%m%d%H%M%S')}_{uuid4().hex[:12]}"
        revision = {"revision_id": revision_id, "theme": theme, "package": package, "package_hash": hashlib.sha256(canonical.encode()).hexdigest(), "publisher": publisher, "change_note": change_note, "published_at": datetime.now(timezone.utc).isoformat()}
        self.store.write_json(self._path(theme, "revisions", f"{revision_id}.json"), revision)
        active = {"theme": theme, "revision_id": revision_id, "package": package, "package_hash": revision["package_hash"]}
        self.store.write_json(self._path(theme, "active.json"), active)
        return revision

    def active(self, theme: str) -> dict:
        return self.store.read_json(self._path(theme, "active.json"))

    def list_published(self) -> list[dict]:
        root = self.store.root / "packages"
        if not root.is_dir():
            return []
        published = []
        for theme_dir in sorted(p for p in root.iterdir() if p.is_dir()):
            active_path = theme_dir / "active.json"
            if not active_path.is_file():
                continue
            active = self.store.read_json(("packages", theme_dir.name, "active.json"))
            published.append({
                "theme": active["theme"],
                "revision_id": active["revision_id"],
                "package_hash": active.get("package_hash"),
            })
        return published
