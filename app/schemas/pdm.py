from __future__ import annotations

from datetime import date, datetime
from typing import Any
from pydantic import BaseModel, ConfigDict, Field


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


# --- Организации и подписанты (Справочники) ---

class OrganizationCreate(BaseModel):
    full_name_rus: str = Field(..., min_length=1, max_length=500)
    full_name_eng: str = ""
    short_name_rus: str = ""
    short_name_eng: str = ""
    org_code: str = ""
    notes: str = ""
    is_issuer: bool = False
    is_manufacturer: bool = False
    is_supplier: bool = False
    is_default_issuer: bool = False


class OrganizationUpdate(BaseModel):
    full_name_rus: str | None = None
    full_name_eng: str | None = None
    short_name_rus: str | None = None
    short_name_eng: str | None = None
    org_code: str | None = None
    notes: str | None = None
    is_issuer: bool | None = None
    is_manufacturer: bool | None = None
    is_supplier: bool | None = None
    is_default_issuer: bool | None = None


class OrganizationOut(ORMModel):
    id: int
    full_name_rus: str
    full_name_eng: str
    short_name_rus: str
    short_name_eng: str
    org_code: str
    notes: str
    is_issuer: bool
    is_manufacturer: bool
    is_supplier: bool
    is_default_issuer: bool


class SignerCreate(BaseModel):
    organization_id: int | None = None
    last_name_rus: str
    last_name_eng: str = ""
    initials_rus: str = ""
    initials_eng: str = ""
    position_rus: str = ""
    position_eng: str = ""
    role: str = "designer"
    signature_filename: str | None = None
    is_default_for_role: bool = False


class SignerUpdate(BaseModel):
    organization_id: int | None = None
    last_name_rus: str | None = None
    last_name_eng: str | None = None
    initials_rus: str | None = None
    initials_eng: str | None = None
    position_rus: str | None = None
    position_eng: str | None = None
    role: str | None = None
    signature_filename: str | None = None
    is_default_for_role: bool | None = None


class SignerOut(ORMModel):
    id: int
    organization_id: int | None
    last_name_rus: str
    last_name_eng: str
    initials_rus: str
    initials_eng: str
    position_rus: str
    position_eng: str
    role: str
    signature_filename: str | None
    is_default_for_role: bool


# --- Проекты и системы ---

class ProjectCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    name: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    master_title: str | None = None
    language: str | None = None
    render_backend: str = "python_docx"
    plant_name_rus: str = ""
    plant_name_eng: str = ""
    designation_masks: dict[str, Any] = Field(default_factory=dict)
    extra_config: dict[str, Any] = Field(default_factory=dict)
    issuing_org_id: int | None = None


class ProjectUpdate(BaseModel):
    name: str | None = None
    description: str | None = None
    master_title: str | None = None
    language: str | None = None
    render_backend: str | None = None
    plant_name_rus: str | None = None
    plant_name_eng: str | None = None
    designation_masks: dict[str, Any] | None = None
    extra_config: dict[str, Any] | None = None
    issuing_org_id: int | None = None


class ProjectOut(ORMModel):
    id: int
    code: str
    name: str
    description: str
    master_title: str | None = None
    language: str | None = None
    render_backend: str
    plant_name_rus: str
    plant_name_eng: str
    designation_masks: dict[str, Any]
    extra_config: dict[str, Any]
    created_at: datetime
    updated_at: datetime
    issuing_org_id: int | None = None


class ProjectSystemCreate(BaseModel):
    code: str = Field(..., min_length=1, max_length=64)
    name_rus: str
    name_eng: str = ""
    building_rus: str = ""
    building_eng: str = ""
    parent_id: int | None = None


class ProjectSystemUpdate(BaseModel):
    code: str | None = None
    name_rus: str | None = None
    name_eng: str | None = None
    building_rus: str | None = None
    building_eng: str | None = None
    parent_id: int | None = None


class ProjectSystemOut(ORMModel):
    id: int
    project_id: int
    code: str
    name_rus: str
    name_eng: str
    building_rus: str
    building_eng: str
    parent_id: int | None = None


# --- Оборудование (каталог и привязка к проекту) ---

class EquipmentCreate(BaseModel):
    name_rus: str
    name_eng: str = ""
    brand: str = ""
    model: str = ""
    okpd_code: str = ""
    kd_designation: str = ""
    notes: str = ""
    default_specs: dict[str, Any] = Field(default_factory=dict)
    ssot_data: dict[str, Any] = Field(default_factory=dict)
    manufacturer_id: int | None = None
    supplier_id: int | None = None


class EquipmentUpdate(BaseModel):
    name_rus: str | None = None
    name_eng: str | None = None
    brand: str | None = None
    model: str | None = None
    okpd_code: str | None = None
    kd_designation: str | None = None
    notes: str | None = None
    default_specs: dict[str, Any] | None = None
    ssot_data: dict[str, Any] | None = None
    manufacturer_id: int | None = None
    supplier_id: int | None = None


class EquipmentOut(ORMModel):
    id: int
    name_rus: str
    name_eng: str
    brand: str
    model: str
    okpd_code: str
    kd_designation: str
    notes: str
    default_specs: dict[str, Any]
    ssot_data: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    manufacturer_id: int | None
    supplier_id: int | None
    image_path: str | None
    manufacturer: OrganizationOut | None = None
    supplier: OrganizationOut | None = None


class ProjectEquipmentCreate(BaseModel):
    equipment_id: int
    system_id: int | None = None
    kks_code: str = ""
    serial_number: str = ""
    list_position: str = ""
    safety_class: str = ""
    seismic_category: str = ""
    pnae_group: str = ""
    climate_execution: str = ""
    extra_params: dict[str, Any] = Field(default_factory=dict)
    ssot_overrides: dict[str, Any] = Field(default_factory=dict)


class ProjectEquipmentUpdate(BaseModel):
    system_id: int | None = None
    kks_code: str | None = None
    serial_number: str | None = None
    list_position: str | None = None
    safety_class: str | None = None
    seismic_category: str | None = None
    pnae_group: str | None = None
    climate_execution: str | None = None
    extra_params: dict[str, Any] | None = None
    ssot_overrides: dict[str, Any] | None = None


class ProjectEquipmentOut(ORMModel):
    id: int
    project_id: int
    equipment_id: int
    system_id: int | None
    kks_code: str
    serial_number: str = ""
    list_position: str
    safety_class: str
    seismic_category: str
    pnae_group: str
    climate_execution: str
    extra_params: dict[str, Any]
    ssot_overrides: dict[str, Any] = Field(default_factory=dict)
    equipment: EquipmentOut | None = None
    system: ProjectSystemOut | None = None


# --- Задачи и Матрица комплектности ---

class TaskCreate(BaseModel):
    project_id: int
    title: str = Field(..., min_length=1, max_length=255)
    description: str = ""
    task_type: str = "initial_release"  # initial_release | remark_fix | revision
    due_date: date | None = None
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_override_id: int | None = None
    project_equipment_ids: list[int] = Field(default_factory=list)


class TaskUpdate(BaseModel):
    title: str | None = None
    description: str | None = None
    task_type: str | None = None
    status: str | None = None
    due_date: date | None = None
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_override_id: int | None = None


class TaskOut(ORMModel):
    id: int
    project_id: int
    title: str
    description: str
    task_type: str
    status: str
    due_date: date | None
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_override_id: int | None = None
    created_at: datetime
    updated_at: datetime


class TaskEquipmentBatchIn(BaseModel):
    project_equipment_ids: list[int]


class TaskRegisterDocumentIn(BaseModel):
    doc_type: str
    designation: str = ""
    document_kks: str = ""
    title_rus: str = ""
    title_eng: str = ""
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_override_id: int | None = None
    project_equipment_ids: list[int] = Field(default_factory=list)
    is_group: bool = False
    user_content_json: dict[str, Any] = Field(default_factory=dict)


class GenerateRequestIn(BaseModel):
    document_ids: list[int] = Field(default_factory=list)  # Пусто = все документы задачи
    need_docx: bool = True
    need_pdf: bool = True
    need_zip: bool = False
    master_title: str | None = None
    language: str | None = None
    issuing_org_id: int | None = None


# --- Документы и версии ---

class DocumentCreate(BaseModel):
    project_id: int
    doc_type: str
    designation: str = ""
    document_kks: str = ""
    inv_num: str | None = None
    title_rus: str = ""
    title_eng: str = ""
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_override_id: int | None = None
    is_group: bool = False
    project_equipment_ids: list[int] = Field(default_factory=list)
    user_content_json: dict[str, Any] = Field(default_factory=dict)


class DocumentUpdate(BaseModel):
    designation: str | None = None
    document_kks: str | None = None
    inv_num: str | None = None
    title_rus: str | None = None
    title_eng: str | None = None
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_override_id: int | None = None
    system_display_override_rus: str | None = None
    system_display_override_eng: str | None = None
    is_group: bool | None = None
    project_equipment_ids: list[int] | None = None
    signing_dates: dict[str, str] | None = None
    version_id: int | None = None


class DocumentVersionContentUpdate(BaseModel):
    user_content_json: dict[str, Any]
    status: str | None = None
    signing_dates: dict[str, str] | None = None


class DocumentLinkCreate(BaseModel):
    target_doc_id: int
    link_type: str = "references_manual"


class DocumentVersionOut(ORMModel):
    id: int
    document_id: int
    version_num: int
    revision_num: int
    status: str
    rendered_context_hash: str = ""
    drift_status: str = "synced"
    drift_reasons_json: list[dict[str, Any]] = Field(default_factory=list)
    rendered_builder_backend: str = "docxtpl"
    rendered_builder_version: str = "1.0.0"
    ssot_sources_json: dict[str, Any] = Field(default_factory=dict)
    template_bundle_hash: str
    docx_path: str | None
    pdf_path: str | None
    docx_sha256: str
    pdf_sha256: str
    page_count: int | None
    signing_dates: dict[str, str] = Field(default_factory=dict)
    linter_passed: bool
    deleted_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


# --- Документы и версии ---
class ProjectEquipmentBatchCreate(BaseModel):
    equipment_id: int
    system_id: int | None = None
    auto_match_system: bool = True
    kks_raw: str = ""
    safety_class: str = ""
    seismic_category: str = ""
    pnae_group: str = ""
    climate_execution: str = ""


class FanoutPassportsIn(BaseModel):
    project_equipment_ids: list[int]
    designation_template: str = ""
    start_seq: int = 1
    master_title_override: str | None = None
    language_override: str | None = None
    issuing_org_override_id: int | None = None
    base_content_json: dict[str, Any] = Field(default_factory=dict)
    overwrite_existing: bool = False


# --- Универсальная корзина и массовое удаление ---

class BulkDeleteIn(BaseModel):
    ids: list[int] = Field(..., min_length=1)
    cascade: bool = False


class TrashImpactIn(BaseModel):
    entity_type: str
    ids: list[int] = Field(default_factory=list)


class TrashRestoreIn(BaseModel):
    restore_batch: bool = False
