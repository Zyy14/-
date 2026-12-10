from __future__ import annotations

from typing import List, Optional

from pydantic import BaseModel, Field


class FilterCondition(BaseModel):
    field: str
    operator: str = "is_any"
    values: List[str] = Field(default_factory=list)


class FieldFilter(BaseModel):
    field: str
    values: List[str] = Field(default_factory=list)


class FilterPreset(BaseModel):
    fields: List[FieldFilter] = Field(default_factory=list)


class QueryRequest(BaseModel):
    months: List[str] = Field(default_factory=list)
    progress: List[str] = Field(default_factory=list)
    statuses: List[str] = Field(default_factory=list)
    registration_category: Optional[str] = None
    field_filters: List[FieldFilter] = Field(default_factory=list)
    batch_accounts: List[str] = Field(default_factory=list)
    q: str = ""
    filters: List[FilterCondition] = Field(default_factory=list)
    logic: str = "and"
    page: int = 1
    page_size: int = 20
    sort_field: Optional[str] = None
    sort_direction: str = "asc"


class SyncResult(BaseModel):
    module: str
    status: str
    record_count: int
    synced_at: str
    source_rev: Optional[str] = None
    message: str


class PortalSettingsUpdate(BaseModel):
    base_url: str = Field(min_length=1, max_length=2048)
