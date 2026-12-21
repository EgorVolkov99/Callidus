from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable
from pydantic import BaseModel

from document_types.passport import PassportData
from document_types.manual import ManualData
from app.adapters.passport_adapter import prepare_passport_context
from app.adapters.manual_adapter import prepare_manual_context


def _passthrough_adapter(data: dict[str, Any]) -> dict[str, Any]:
    return data


@dataclass(frozen=True)
class DocumentTypeSpec:
    code: str
    short_label: str                              # Для Матрицы комплектности (ПС, РЭ, ТУ...)
    default_name_rus: str
    default_name_eng: str
    standard: str
    is_group_supported: bool = True               # True — может привязываться к N позициям
    schema_cls: type[BaseModel] | None = None
    adapter_fn: Callable[[dict[str, Any]], dict[str, Any]] = _passthrough_adapter
    prompt_subdir: str = ""                       # Папка в templates/prompts/
    sections_subdir: str = ""                     # Папка в templates/ms_word/sections/
    template_body_prefix: str = ""                # Префикс файла в templates/ms_word/bodies/
    linter_profile: tuple[str, ...] = field(default_factory=tuple)


class DocumentTypeRegistry:
    def __init__(self) -> None:
        self._specs: dict[str, DocumentTypeSpec] = {}

    def register(self, spec: DocumentTypeSpec) -> None:
        self._specs[spec.code] = spec

    def get(self, code: str) -> DocumentTypeSpec:
        if code not in self._specs:
            raise KeyError(f"Неизвестный тип документа: '{code}'")
        return self._specs[code]

    def get_optional(self, code: str) -> DocumentTypeSpec | None:
        return self._specs.get(code)

    def all(self) -> list[DocumentTypeSpec]:
        return list(self._specs.values())

    def codes(self) -> list[str]:
        return list(self._specs.keys())


doc_registry = DocumentTypeRegistry()

# --- Регистрация всех поддерживаемых типов документов Callidus ---
_SPECS = [
    DocumentTypeSpec(
        code="passport",
        short_label="ПС",
        default_name_rus="Паспорт",
        default_name_eng="Passport",
        standard="ГОСТ 2.601 / 2.610",
        is_group_supported=False,
        schema_cls=PassportData,
        adapter_fn=prepare_passport_context,
        prompt_subdir="passport",
        sections_subdir="passport",
        template_body_prefix="passport",
        linter_profile=("common", "passport"),
    ),
    DocumentTypeSpec(
        code="manual",
        short_label="РЭ",
        default_name_rus="Руководство по эксплуатации",
        default_name_eng="Operation manual",
        standard="ГОСТ 2.601 / 2.610",
        is_group_supported=True,
        schema_cls=ManualData,
        adapter_fn=prepare_manual_context,
        prompt_subdir="manual",
        sections_subdir="manual",
        template_body_prefix="manual",
        linter_profile=("common", "manual"),
    ),
    DocumentTypeSpec(
        code="ve",
        short_label="ВЭ",
        default_name_rus="Ведомость эксплуатационных документов",
        default_name_eng="List of operational documents",
        standard="ГОСТ 2.601",
        is_group_supported=True,
        prompt_subdir="ve",
        sections_subdir="ve",
        template_body_prefix="ve",
        linter_profile=("common",),
    ),
    DocumentTypeSpec(
        code="rk",
        short_label="РК",
        default_name_rus="Руководство по капитальному ремонту",
        default_name_eng="Overhaul manual",
        standard="ГОСТ 2.602",
        is_group_supported=True,
        prompt_subdir="repair_manual",
        sections_subdir="rk",
        template_body_prefix="rk",
        linter_profile=("common",),
    ),
    DocumentTypeSpec(
        code="tk",
        short_label="ТУ (ТК)",
        default_name_rus="Технические условия на ремонт",
        default_name_eng="Technical specifications for repair",
        standard="СТО 1.1.1.01.003.1075-2015",
        is_group_supported=True,
        prompt_subdir="tk",
        sections_subdir="tk",
        template_body_prefix="tk",
        linter_profile=("common", "tk"),
    ),
    DocumentTypeSpec(
        code="ts",
        short_label="ТУ (ТС)",
        default_name_rus="Технические условия на ремонт",
        default_name_eng="Technical specifications for repair",
        standard="СТО 1.1.1.01.003.1075-2015",
        is_group_supported=True,
        prompt_subdir="tk",
        sections_subdir="tk",
        template_body_prefix="tk",
        linter_profile=("common", "tk"),
    ),
    DocumentTypeSpec(
        code="toir",
        short_label="ТОиР",
        default_name_rus="Регламент технического обслуживания и ремонта",
        default_name_eng="Maintenance and repair regulations",
        standard="СТО 1.1.1.01.003.1073-2015",
        is_group_supported=True,
        prompt_subdir="toir",
        sections_subdir="toir",
        template_body_prefix="toir",
        linter_profile=("common",),
    ),
    DocumentTypeSpec(
        code="kttd",
        short_label="КТТД",
        default_name_rus="Комплект типовой технологической документации на ремонт",
        default_name_eng="Standard technological documentation set for repair",
        standard="СТО 1.1.1.01.003.1074-2015",
        is_group_supported=True,
        prompt_subdir="kttd",
        sections_subdir="kttd",
        template_body_prefix="kttd",
        linter_profile=("common",),
    ),
    DocumentTypeSpec(
        code="zik",
        short_label="ЗИК",
        default_name_rus="Ведомость ЗИП на ремонт",
        default_name_eng="List of spare parts for repair",
        standard="ГОСТ 2.602",
        is_group_supported=True,
        prompt_subdir="repair_docs",
        sections_subdir="repair",
        template_body_prefix="zik",
        linter_profile=("common",),
    ),
    DocumentTypeSpec(
        code="zk",
        short_label="ЗК",
        default_name_rus="Нормы расхода запасных частей на ремонт",
        default_name_eng="Spare parts consumption norms for repair",
        standard="ГОСТ 2.602",
        is_group_supported=True,
        prompt_subdir="repair_docs",
        sections_subdir="repair",
        template_body_prefix="zk",
        linter_profile=("common",),
    ),
    DocumentTypeSpec(
        code="mk",
        short_label="МК",
        default_name_rus="Нормы расхода материалов на ремонт",
        default_name_eng="Materials consumption norms for repair",
        standard="ГОСТ 2.602",
        is_group_supported=True,
        prompt_subdir="repair_docs",
        sections_subdir="repair",
        template_body_prefix="mk",
        linter_profile=("common",),
    ),
    DocumentTypeSpec(
        code="vrk",
        short_label="ВРК",
        default_name_rus="Ведомость документов для ремонта",
        default_name_eng="List of repair documents",
        standard="ГОСТ 2.602",
        is_group_supported=True,
        prompt_subdir="repair_docs",
        sections_subdir="repair",
        template_body_prefix="vrk",
        linter_profile=("common",),
    ),
]

for _spec in _SPECS:
    doc_registry.register(_spec)