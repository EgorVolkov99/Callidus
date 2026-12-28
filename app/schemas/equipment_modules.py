from __future__ import annotations

from typing import Any, Literal

from pydantic import BaseModel, Field


class EquipmentImportPreviewIn(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)


class EquipmentModulePreviewItemOut(BaseModel):
    key: str
    title_rus: str
    used_in: list[str] = Field(default_factory=list)
    entries_count: int = 0
    already_filled: bool = False


class EquipmentImportPreviewOut(BaseModel):
    equipment_id: int
    detected_format: str
    detected_format_label: str
    modules: list[EquipmentModulePreviewItemOut] = Field(default_factory=list)
    skipped_single_doc_sections: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class EquipmentImportApplyIn(BaseModel):
    payload: dict[str, Any] = Field(default_factory=dict)
    selected_modules: list[str] = Field(default_factory=list)
    mode: Literal["fill_empty", "replace"] = "fill_empty"


class EquipmentImportApplyOut(BaseModel):
    equipment_id: int
    detected_format: str
    applied_modules: list[str] = Field(default_factory=list)
    skipped_existing_modules: list[str] = Field(default_factory=list)
    affected_documents: int = 0
    ssot_data: dict[str, Any] = Field(default_factory=dict)


class EquipmentNotebookPromptOut(BaseModel):
    equipment_id: int
    name_rus: str
    kd_designation: str = ""
    prompt_text: str
