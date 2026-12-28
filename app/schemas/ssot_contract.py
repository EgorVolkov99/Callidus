from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.domain.ssot_policy import FieldScope


class DriftStatus(str, Enum):
    SYNCED = "synced"
    SOFT_DRIFT = "soft_drift"
    DRIFTED = "drifted"


class LifecycleStatus(str, Enum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    ANNULLED = "annulled"

    @property
    def is_immutable(self) -> bool:
        return self in {
            LifecycleStatus.APPROVED,
            LifecycleStatus.SUPERSEDED,
            LifecycleStatus.ANNULLED,
        }


class PreRenderIssueDTO(BaseModel):
    level: Literal["error", "warning", "info"]
    code: str
    message: str
    path: str = ""


class FieldOverrideDTO(BaseModel):
    field_path: str
    value: Any
    reason: str | None = None
    author: str | None = None
    approved_by: str | None = None
    is_active: bool = True


class OverrideUpsertIn(BaseModel):
    field_path: str = Field(..., min_length=1, max_length=255)
    value: Any = None
    reason: str = Field(default="", max_length=1000)
    author: str = Field(default="", max_length=128)
    approved_by: str | None = Field(default=None, max_length=128)
    is_active: bool = True


class OverrideOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    version_id: int
    field_path: str
    value_json: Any = None
    reason: str = ""
    author: str = ""
    approved_by: str | None = None
    is_active: bool = True
    created_at: datetime | None = None
    updated_at: datetime | None = None


class DriftItemDTO(BaseModel):
    field_path: str
    old_value: Any = None
    new_value: Any = None
    source: str
    scope: FieldScope
    severity: Literal["blocking", "warning"] = "blocking"


class ResolutionReportDTO(BaseModel):
    doc_type: str
    builder_backend: str = "docxtpl"
    builder_version: str = "1.0.0"
    context_hash: str
    resolved_context: dict[str, Any] = Field(default_factory=dict)
    sources_used: dict[str, str] = Field(default_factory=dict)
    overrides_applied: list[str] = Field(default_factory=list)
    blocked_overrides: list[str] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    issues: list[PreRenderIssueDTO] = Field(default_factory=list)


class ResolutionSummaryOut(BaseModel):
    document_id: int
    version_id: int
    version_num: int
    doc_type: str
    builder_backend: str
    builder_version: str
    context_hash: str
    sources_used: dict[str, str] = Field(default_factory=dict)
    overrides_applied: list[str] = Field(default_factory=list)
    blocked_overrides: list[str] = Field(default_factory=list)
    missing_required: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)
    issues: list[PreRenderIssueDTO] = Field(default_factory=list)
    resolved_context: dict[str, Any] | None = None


class DriftDiffOut(BaseModel):
    document_id: int
    version_id: int
    version_num: int
    status: str
    is_immutable: bool
    has_baseline: bool
    drift_status: DriftStatus
    current_context_hash: str
    rendered_context_hash: str = ""
    builder_changed: bool = False
    blocking_count: int = 0
    warning_count: int = 0
    items: list[DriftItemDTO] = Field(default_factory=list)
    blocked_overrides: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class InvalidationSummaryOut(BaseModel):
    trigger: str
    source: str
    affected_documents: int = 0
    mutable_versions_marked: int = 0
    immutable_versions_flagged: int = 0
    soft_drifted_versions: int = 0
    downstream_documents: int = 0
    affected_doc_ids: list[int] = Field(default_factory=list)
    immutable_doc_ids: list[int] = Field(default_factory=list)


class EquipmentDocumentImpactOut(BaseModel):
    document_id: int
    project_id: int
    doc_type: str
    designation: str
    title_rus: str
    link_role: str = "primary"
    version_id: int | None = None
    version_num: int | None = None
    status: str = "draft"
    is_immutable: bool = False
    drift_status: str = "synced"
    needs_rebuild: bool = False
    rendered_context_hash: str = ""
    drift_reasons: list[dict[str, Any]] = Field(default_factory=list)


class EquipmentImpactOut(BaseModel):
    equipment_id: int
    name_rus: str
    kd_designation: str = ""
    total_documents: int = 0
    drifted_count: int = 0
    soft_drifted_count: int = 0
    immutable_drifted_count: int = 0
    items: list[EquipmentDocumentImpactOut] = Field(default_factory=list)


class RebuildDriftedIn(BaseModel):
    project_id: int | None = None
    equipment_id: int | None = None
    document_ids: list[int] = Field(default_factory=list)
    only_drifted: bool = True
    include_soft_drift: bool = False
    exclude_immutable: bool = True
    need_docx: bool = True
    need_pdf: bool = True
    need_zip: bool = False
    master_title: str | None = None
    language: str | None = None
    issuing_org_id: int | None = None


class RebuildDriftedOut(BaseModel):
    job_id: int | None = None
    batch_uuid: str | None = None
    queued_count: int = 0
    queued_doc_ids: list[int] = Field(default_factory=list)
    skipped_immutable_doc_ids: list[int] = Field(default_factory=list)
    skipped_synced_doc_ids: list[int] = Field(default_factory=list)
    skipped_incomplete_doc_ids: list[int] = Field(default_factory=list)
