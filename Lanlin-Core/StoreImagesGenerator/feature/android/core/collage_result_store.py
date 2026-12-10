"""Persistence for collage manifests under each product's isolated archive."""

from __future__ import annotations

import json
import os
import shutil
import uuid
from pathlib import Path

import config
from core.generation_contracts import TemplateArtifact, TemplateRunManifest


def _component(value: object, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{name} 必须为非空路径组件")
    if value in {".", ".."} or "/" in value or "\\" in value:
        raise ValueError(f"{name} 不能包含路径分隔符或遍历片段")
    return value


def _variant_number(value: object) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError("variant 必须为正整数")
    return value


def _collage_root(product_id: str) -> Path:
    return config.OUTPUT_DIR / _component(product_id, "product_id") / "collage"


def _variant_dir(product_id: str, batch_stamp: str, variant: int) -> Path:
    root = _collage_root(product_id)
    batch = _component(batch_stamp, "batch_stamp")
    number = _variant_number(variant)
    target = root / batch / f"v{number}"
    try:
        target.resolve().relative_to(root.resolve())
    except (OSError, ValueError) as exc:
        raise ValueError("variant 路径越出 collage 根目录") from exc
    return target


def _manifest_path(product_id: str, batch_stamp: str, variant: int) -> Path:
    return _variant_dir(product_id, batch_stamp, variant) / "meta.json"


def _validated_manifest_path(path: str | Path) -> Path | None:
    """Accept only ``outputs/<pid>/collage/<batch>/vN/meta.json`` paths."""
    try:
        candidate = Path(path).resolve()
        output_root = config.OUTPUT_DIR.resolve()
        relative = candidate.relative_to(output_root)
    except (OSError, ValueError):
        return None
    parts = relative.parts
    if len(parts) != 5 or parts[1] != "collage" or parts[4] != "meta.json":
        return None
    product_id, _, batch_stamp, version_dir, _ = parts
    if not version_dir.startswith("v"):
        return None
    try:
        variant = int(version_dir[1:])
        expected = _manifest_path(product_id, batch_stamp, variant).resolve()
    except (ValueError, OSError):
        return None
    return candidate if candidate == expected else None


def write_manifest_atomic(path: str | Path, manifest: TemplateRunManifest) -> Path:
    """Atomically replace the one permitted manifest path for ``manifest``."""
    if not isinstance(manifest, TemplateRunManifest):
        raise ValueError("manifest 必须为 TemplateRunManifest")
    expected = _manifest_path(manifest.product_id, manifest.batch_stamp, manifest.variant)
    try:
        supplied = Path(path).resolve()
    except OSError as exc:
        raise ValueError("manifest 路径不可用") from exc
    if supplied != expected.resolve():
        raise ValueError("manifest 路径必须位于该 variant 的 collage 目录")

    expected.parent.mkdir(parents=True, exist_ok=True)
    temporary = expected.with_name(f".{expected.name}.{uuid.uuid4().hex}.tmp")
    try:
        temporary.write_text(
            json.dumps(manifest.to_dict(), ensure_ascii=False, indent=2, allow_nan=False),
            encoding="utf-8",
        )
        os.replace(temporary, expected)
    finally:
        if temporary.exists():
            temporary.unlink()
    return expected


def read_manifest(path: str | Path) -> TemplateRunManifest | None:
    """Read a valid archive manifest; missing, corrupt, and foreign paths return ``None``."""
    validated = _validated_manifest_path(path)
    if validated is None or not validated.is_file():
        return None
    try:
        manifest = TemplateRunManifest.from_dict(json.loads(validated.read_text(encoding="utf-8")))
        expected = _manifest_path(manifest.product_id, manifest.batch_stamp, manifest.variant).resolve()
        return manifest if validated == expected else None
    except (json.JSONDecodeError, OSError, TypeError, ValueError):
        return None


def list_template_artifacts(
    product_id: str,
    batch_stamp: str,
    variant: int,
) -> list[TemplateArtifact]:
    """Return manifest artifacts that still exist in this owned variant directory."""
    try:
        variant_dir = _variant_dir(product_id, batch_stamp, variant)
    except ValueError:
        return []
    manifest = read_manifest(variant_dir / "meta.json")
    if manifest is None:
        return []

    valid: list[TemplateArtifact] = []
    for artifact in manifest.artifacts:
        try:
            artifact_path = (config.OUTPUT_DIR / artifact.rel_path).resolve()
            artifact_path.relative_to(variant_dir.resolve())
        except (OSError, ValueError):
            continue
        if artifact_path.is_file():
            valid.append(artifact)
    return sorted(valid, key=lambda artifact: artifact.position)


def delete_template_variant(product_id: str, batch_stamp: str, variant: int) -> bool:
    """Delete one variant only after proving it remains below the collage root."""
    try:
        root = _collage_root(product_id)
        variant_dir = _variant_dir(product_id, batch_stamp, variant)
        if not variant_dir.exists() or variant_dir.is_symlink():
            return False
        variant_dir.resolve().relative_to(root.resolve())
    except (OSError, ValueError):
        return False
    try:
        shutil.rmtree(variant_dir)
    except OSError:
        return False
    return True


def list_template_manifests(product_id: str) -> list[TemplateRunManifest]:
    """Return valid manifests owned by one product, newest batches first."""
    try:
        root = _collage_root(product_id)
    except ValueError:
        return []
    manifests = []
    if root.is_dir():
        for path in root.glob("*/v*/meta.json"):
            manifest = read_manifest(path)
            if manifest is not None and manifest.product_id == product_id:
                manifests.append(manifest)
    return sorted(manifests, key=lambda item: (item.batch_stamp, item.variant), reverse=True)


def manifest_artifact_for_path(product_id: str, rel_path: str) -> TemplateArtifact | None:
    """Resolve a nested PNG only when its owning manifest names it."""
    if not isinstance(rel_path, str):
        return None
    parts = Path(rel_path).parts
    if len(parts) != 5 or parts[0] != product_id or parts[1] != "collage":
        return None
    batch_stamp, version_dir, filename = parts[2:]
    if not version_dir.startswith("v") or not filename.lower().endswith(".png"):
        return None
    try:
        variant = int(version_dir[1:])
        manifest = read_manifest(_manifest_path(product_id, batch_stamp, variant))
    except ValueError:
        return None
    if manifest is None:
        return None
    return next((artifact for artifact in manifest.artifacts if artifact.rel_path == rel_path), None)


def read_template_snapshot(product_id: str, batch_stamp: str, variant: int) -> dict | None:
    """Read the archived template owned by one validated collage variant."""
    try:
        path = _variant_dir(product_id, batch_stamp, variant) / "template.json"
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (ValueError, OSError, json.JSONDecodeError):
        return None
    return payload if isinstance(payload, dict) else None
