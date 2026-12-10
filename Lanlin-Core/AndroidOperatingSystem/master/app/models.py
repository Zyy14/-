from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class Batch(BaseModel):
    id: str
    name: str
    tag: str
    material_dir: str
    zip_start: str
    skip_compress: bool = False
    stage: str = "prep"
    prep_status: dict[str, Any] = Field(default_factory=dict)
    artifact_paths: dict[str, Any] = Field(default_factory=dict)
    created_at: str
    updated_at: str
