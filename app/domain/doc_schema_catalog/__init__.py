from __future__ import annotations

from typing import Any

from app.domain.doc_schema_catalog.common import (
    DocTypeSchema,
    FieldSpec,
    SectionSpec,
    build_empty_from_schema,
    build_skeleton_from_schema,
    serialize_schema_for_ui,
)
from app.domain.doc_schema_catalog.operational_schemas import OPERATIONAL_SCHEMAS
from app.domain.doc_schema_catalog.repair_lists_schemas import REPAIR_LISTS_SCHEMAS
from app.domain.doc_schema_catalog.repair_schemas import REPAIR_SCHEMAS

DOC_SCHEMAS: dict[str, DocTypeSchema] = {
    **OPERATIONAL_SCHEMAS,
    **REPAIR_SCHEMAS,
    **REPAIR_LISTS_SCHEMAS,
}

DOC_NOTEBOOK_REFS: dict[str, dict[str, str]] = {
    code: {
        "trigger": spec.trigger,
        "rules": spec.rules_file,
        "example": spec.example_file,
    }
    for code, spec in DOC_SCHEMAS.items()
}

DOC_JSON_SKELETONS: dict[str, dict[str, Any]] = {
    code: build_skeleton_from_schema(spec)
    for code, spec in DOC_SCHEMAS.items()
}


def get_doc_schema(doc_type: str) -> DocTypeSchema | None:
    return DOC_SCHEMAS.get((doc_type or "").lower())


def build_empty_json(doc_type: str) -> dict[str, Any]:
    """Возвращает чистый пустой JSON-каркас для нового документа/версии (А8)."""
    spec = get_doc_schema(doc_type)
    if not spec:
        return {}
    return build_empty_from_schema(spec)


def build_prompt_skeleton(doc_type: str) -> dict[str, Any]:
    spec = get_doc_schema(doc_type)
    if not spec:
        return {}
    return build_skeleton_from_schema(spec)


def get_serialized_doc_schema(doc_type: str) -> dict[str, Any] | None:
    spec = get_doc_schema(doc_type)
    if not spec:
        return None
    return serialize_schema_for_ui(spec)


__all__ = [
    "DocTypeSchema",
    "FieldSpec",
    "SectionSpec",
    "DOC_SCHEMAS",
    "DOC_NOTEBOOK_REFS",
    "DOC_JSON_SKELETONS",
    "get_doc_schema",
    "build_empty_json",
    "build_prompt_skeleton",
    "get_serialized_doc_schema",
]
