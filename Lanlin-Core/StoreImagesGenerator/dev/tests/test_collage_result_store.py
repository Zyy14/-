"""Filesystem behavior for the isolated collage manifest archive."""

from __future__ import annotations

import json

import config
from core.collage_result_store import (
    delete_template_variant,
    list_template_artifacts,
    read_manifest,
    write_manifest_atomic,
)
from core.generation_contracts import TemplateArtifact, TemplateRunManifest


def _manifest() -> TemplateRunManifest:
    return TemplateRunManifest(
        product_id="focus-app",
        batch_stamp="20260814-120000",
        variant=1,
        engine="collage",
        source_pages=(1,),
        artifacts=(
            TemplateArtifact(1, "focus-app/collage/20260814-120000/v1/01.png", "done"),
            TemplateArtifact(2, "focus-app/collage/20260814-120000/v1/02.png", "done"),
        ),
        template_id="single-shot",
        template_sha256="b" * 64,
        seed=19,
        options={},
        template_metadata={},
        warnings=(),
        status="done",
        capabilities={"rerun_set": True},
    )


def test_manifest_store_round_trip_is_atomic_and_lists_existing_artifacts(tmp_path, monkeypatch):
    """Catches output lookup including stale manifest entries or writing outside collage."""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    manifest = _manifest()
    variant_dir = config.OUTPUT_DIR / "focus-app" / "collage" / "20260814-120000" / "v1"
    first = variant_dir / "01.png"
    first.parent.mkdir(parents=True)
    first.write_bytes(b"png")

    path = variant_dir / "meta.json"
    write_manifest_atomic(path, manifest)

    assert read_manifest(path) == manifest
    assert list_template_artifacts("focus-app", "20260814-120000", 1) == [
        manifest.artifacts[0]
    ]
    assert not list(variant_dir.glob("*.tmp"))


def test_read_manifest_returns_none_for_missing_or_corrupt_json(tmp_path, monkeypatch):
    """Catches a broken archived manifest crashing gallery/result consumers."""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    path = config.OUTPUT_DIR / "focus-app" / "collage" / "run" / "v1" / "meta.json"

    assert read_manifest(path) is None
    path.parent.mkdir(parents=True)
    path.write_text("{ not json", encoding="utf-8")
    assert read_manifest(path) is None


def test_delete_template_variant_refuses_traversal_and_preserves_collage_root(tmp_path, monkeypatch):
    """Catches deletion escaping the fixed product collage archive."""
    monkeypatch.setattr(config, "OUTPUT_DIR", tmp_path / "outputs")
    collage_root = config.OUTPUT_DIR / "focus-app" / "collage"
    owned = collage_root / "safe-run" / "v1"
    owned.mkdir(parents=True)
    (owned / "meta.json").write_text(json.dumps(_manifest().to_dict()), encoding="utf-8")
    sentinel = config.OUTPUT_DIR / "focus-app" / "keep.txt"
    sentinel.parent.mkdir(parents=True, exist_ok=True)
    sentinel.write_text("must remain", encoding="utf-8")

    assert delete_template_variant("focus-app", "../", 1) is False
    assert sentinel.read_text(encoding="utf-8") == "must remain"
    assert delete_template_variant("focus-app", "safe-run", 1) is True
    assert not owned.exists()
