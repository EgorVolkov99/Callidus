"""Обратно совместимый фасад: единый каталог схем перенесён в app.domain.doc_schema_catalog."""
from app.domain.doc_schema_catalog import (
    DOC_JSON_SKELETONS,
    DOC_NOTEBOOK_REFS,
    build_empty_json,
    build_prompt_skeleton,
    get_doc_schema,
    get_serialized_doc_schema,
)

__all__ = [
    "DOC_NOTEBOOK_REFS",
    "DOC_JSON_SKELETONS",
    "build_empty_json",
    "build_prompt_skeleton",
    "get_doc_schema",
    "get_serialized_doc_schema",
]
