"""Validated, serializable contracts shared by generation engines."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any


_ENGINES = {"standard", "collage"}


def _json_safe(value: Any, name: str) -> Any:
    """Return an independent JSON-compatible value or reject unsupported input."""
    try:
        encoded = json.dumps(value, ensure_ascii=False, allow_nan=False)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} 必须是 JSON 可序列化数据") from exc
    return json.loads(encoded)


def _simple_component(value: Any, name: str) -> str:
    if not isinstance(value, str) or not value or value != value.strip():
        raise ValueError(f"{name} 必须为非空路径组件")
    if value in {".", ".."} or "/" in value or "\\" in value:
        raise ValueError(f"{name} 不能包含路径分隔符或遍历片段")
    return value


def _positive_int(value: Any, name: str) -> int:
    if not isinstance(value, int) or isinstance(value, bool) or value <= 0:
        raise ValueError(f"{name} 必须为正整数")
    return value


def _source_pages(value: Any, name: str = "source_pages") -> tuple[int, ...]:
    if not isinstance(value, tuple) or not value:
        raise ValueError(f"{name} 必须为非空 tuple[int, ...]")
    return tuple(_positive_int(page, f"{name}[{index}]") for index, page in enumerate(value))


def _safe_rel_path(value: Any) -> str:
    if not isinstance(value, str) or not value or value.startswith(("/", "\\")):
        raise ValueError("rel_path 必须为非空相对路径")
    if "\\" in value:
        raise ValueError("rel_path 不能包含反斜杠")
    path = PurePosixPath(value)
    if any(part in {"", ".", ".."} for part in path.parts):
        raise ValueError("rel_path 不能包含遍历片段")
    return str(path)


@dataclass(frozen=True)
class GenerationRequest:
    """A validated request dispatched to either the standard or collage runner."""

    engine: str
    product_id: str
    variants: int
    source_pages: tuple[int, ...]
    options: dict

    def __post_init__(self) -> None:
        if self.engine not in _ENGINES:
            raise ValueError(f"engine 必须是 {sorted(_ENGINES)!r}")
        object.__setattr__(self, "product_id", _simple_component(self.product_id, "product_id"))
        object.__setattr__(self, "variants", _positive_int(self.variants, "variants"))
        object.__setattr__(self, "source_pages", _source_pages(self.source_pages))
        if not isinstance(self.options, dict):
            raise ValueError("options 必须为 dict")
        object.__setattr__(self, "options", _json_safe(self.options, "options"))


@dataclass(frozen=True)
class TemplateArtifact:
    """One dynamically positioned artifact recorded by a template run."""

    position: int
    rel_path: str
    status: str
    error: dict | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "position", _positive_int(self.position, "position"))
        object.__setattr__(self, "rel_path", _safe_rel_path(self.rel_path))
        if not isinstance(self.status, str) or not self.status.strip():
            raise ValueError("status 必须为非空字符串")
        if self.error is not None:
            if not isinstance(self.error, dict):
                raise ValueError("error 必须为 dict 或 None")
            object.__setattr__(self, "error", _json_safe(self.error, "error"))

    def to_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "position": self.position,
            "rel_path": self.rel_path,
            "status": self.status,
        }
        if self.error is not None:
            payload["error"] = self.error
        return payload

    @classmethod
    def from_dict(cls, payload: Any) -> "TemplateArtifact":
        if not isinstance(payload, dict):
            raise ValueError("artifact 必须为 dict")
        return cls(
            position=payload.get("position"),
            rel_path=payload.get("rel_path"),
            status=payload.get("status"),
            error=payload.get("error"),
        )


@dataclass(frozen=True)
class TemplateRunManifest:
    """The complete, JSON-safe record for one collage template variant."""

    product_id: str
    batch_stamp: str
    variant: int
    engine: str
    source_pages: tuple[int, ...]
    artifacts: tuple[TemplateArtifact, ...]
    template_id: str
    template_sha256: str
    seed: int | None
    options: dict
    template_metadata: dict = field(default_factory=dict)
    warnings: tuple[dict, ...] = ()
    status: str = "done"
    capabilities: dict = field(default_factory=dict)
    schema_version: int = 1

    def __post_init__(self) -> None:
        object.__setattr__(self, "product_id", _simple_component(self.product_id, "product_id"))
        object.__setattr__(self, "batch_stamp", _simple_component(self.batch_stamp, "batch_stamp"))
        object.__setattr__(self, "variant", _positive_int(self.variant, "variant"))
        if self.engine != "collage":
            raise ValueError("engine 必须为 'collage'")
        object.__setattr__(self, "source_pages", _source_pages(self.source_pages))
        if not isinstance(self.artifacts, tuple):
            raise ValueError("artifacts 必须为 tuple[TemplateArtifact, ...]")
        if any(not isinstance(artifact, TemplateArtifact) for artifact in self.artifacts):
            raise ValueError("artifacts 必须只包含 TemplateArtifact")
        positions = [artifact.position for artifact in self.artifacts]
        if len(positions) != len(set(positions)):
            raise ValueError("artifacts.position 不能重复")
        object.__setattr__(self, "template_id", _simple_component(self.template_id, "template_id"))
        if (
            not isinstance(self.template_sha256, str)
            or not re.fullmatch(r"[0-9a-fA-F]{64}", self.template_sha256)
        ):
            raise ValueError("template_sha256 必须为 64 位十六进制字符串")
        if self.seed is not None:
            _positive_int(self.seed, "seed")
        if not isinstance(self.options, dict):
            raise ValueError("options 必须为 dict")
        if not isinstance(self.template_metadata, dict):
            raise ValueError("template_metadata 必须为 dict")
        if not isinstance(self.warnings, tuple) or any(not isinstance(item, dict) for item in self.warnings):
            raise ValueError("warnings 必须为 tuple[dict, ...]")
        if not isinstance(self.status, str) or not self.status.strip():
            raise ValueError("status 必须为非空字符串")
        if self.status == "done" and not self.artifacts:
            raise ValueError("status 为 done 时 artifacts 至少包含一个产物")
        if not isinstance(self.capabilities, dict):
            raise ValueError("capabilities 必须为 dict")
        _positive_int(self.schema_version, "schema_version")
        object.__setattr__(self, "options", _json_safe(self.options, "options"))
        object.__setattr__(self, "template_metadata", _json_safe(self.template_metadata, "template_metadata"))
        object.__setattr__(self, "warnings", tuple(_json_safe(item, "warnings") for item in self.warnings))
        object.__setattr__(self, "capabilities", _json_safe(self.capabilities, "capabilities"))

    def to_dict(self) -> dict[str, Any]:
        return {
            "schema_version": self.schema_version,
            "product_id": self.product_id,
            "batch_stamp": self.batch_stamp,
            "variant": self.variant,
            "engine": self.engine,
            "source_pages": list(self.source_pages),
            "artifacts": [artifact.to_dict() for artifact in self.artifacts],
            "template_id": self.template_id,
            "template_sha256": self.template_sha256,
            "seed": self.seed,
            "options": self.options,
            "template_metadata": self.template_metadata,
            "warnings": list(self.warnings),
            "status": self.status,
            "capabilities": self.capabilities,
        }

    @classmethod
    def from_dict(cls, payload: Any) -> "TemplateRunManifest":
        if not isinstance(payload, dict):
            raise ValueError("manifest 必须为 dict")
        source_pages = payload.get("source_pages")
        artifacts = payload.get("artifacts")
        warnings = payload.get("warnings", [])
        if not isinstance(source_pages, list) or not isinstance(artifacts, list) or not isinstance(warnings, list):
            raise ValueError("manifest 数组字段必须为 list")
        return cls(
            product_id=payload.get("product_id"),
            batch_stamp=payload.get("batch_stamp"),
            variant=payload.get("variant"),
            engine=payload.get("engine"),
            source_pages=tuple(source_pages),
            artifacts=tuple(TemplateArtifact.from_dict(item) for item in artifacts),
            template_id=payload.get("template_id"),
            template_sha256=payload.get("template_sha256"),
            seed=payload.get("seed"),
            options=payload.get("options"),
            template_metadata=payload.get("template_metadata", {}),
            warnings=tuple(warnings),
            status=payload.get("status", "done"),
            capabilities=payload.get("capabilities", {}),
            schema_version=payload.get("schema_version", 1),
        )
