from __future__ import annotations

import json
from typing import Any

from sqlalchemy.orm import Session

from app.db.models import Equipment
from app.domain.equipment_importer import (
    extract_equipment_modules_from_json,
    merge_equipment_modules,
    summarize_module_size,
)
from app.domain.equipment_schema_catalog import (
    MODULE_BY_KEY,
    SHARED_MODULE_KEYS,
    build_empty_equipment_module,
    get_equipment_schema_catalog,
    is_module_data_non_empty,
)
from app.schemas.equipment_modules import (
    EquipmentImportApplyIn,
    EquipmentImportApplyOut,
    EquipmentImportPreviewOut,
    EquipmentModulePreviewItemOut,
    EquipmentNotebookPromptOut,
)
from app.services.ssot_invalidation_service import invalidate_for_equipment

FORMAT_LABELS: dict[str, str] = {
    "equipment_canonical": "Карточка изделия (общие модули)",
    "passport": "Паспорт изделия (ПС)",
    "manual": "Руководство по эксплуатации (РЭ)",
    "zik": "Ведомость ЗИП на ремонт (ЗИК / ЗИС)",
    "mk": "Нормы расхода материалов (МК / МС)",
    "zk": "Нормы расхода запасных частей (ЗК / ЗС)",
}


class EquipmentNotFoundError(ValueError):
    """Изделие не найдено в каталоге."""


def get_schema_payload() -> dict[str, Any]:
    return get_equipment_schema_catalog()


def preview_equipment_json_import(
    db: Session,
    equipment_id: int,
    raw_payload: dict[str, Any],
) -> EquipmentImportPreviewOut:
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise EquipmentNotFoundError(f"Изделие id={equipment_id} не найдено.")

    extracted = extract_equipment_modules_from_json(raw_payload)
    cur_data = eq.ssot_data if isinstance(eq.ssot_data, dict) else {}

    preview_items: list[EquipmentModulePreviewItemOut] = []
    for key in SHARED_MODULE_KEYS:
        if key not in extracted.modules:
            continue
        spec = MODULE_BY_KEY[key]
        preview_items.append(
            EquipmentModulePreviewItemOut(
                key=key,
                title_rus=spec["title_rus"],
                used_in=list(spec["used_in"]),
                entries_count=summarize_module_size(key, extracted.modules[key]),
                already_filled=is_module_data_non_empty(key, cur_data.get(key)),
            )
        )

    return EquipmentImportPreviewOut(
        equipment_id=eq.id,
        detected_format=extracted.detected_format,
        detected_format_label=FORMAT_LABELS.get(extracted.detected_format, extracted.detected_format),
        modules=preview_items,
        skipped_single_doc_sections=extracted.skipped_single_doc_sections,
        warnings=extracted.warnings,
    )


def apply_equipment_json_import(
    db: Session,
    equipment_id: int,
    req: EquipmentImportApplyIn,
) -> EquipmentImportApplyOut:
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise EquipmentNotFoundError(f"Изделие id={equipment_id} не найдено.")

    extracted = extract_equipment_modules_from_json(req.payload)
    merged, applied, skipped_existing = merge_equipment_modules(
        eq.ssot_data if isinstance(eq.ssot_data, dict) else {},
        extracted.modules,
        selected_keys=req.selected_modules or None,
        mode=req.mode,
    )

    affected_docs = 0
    if applied:
        eq.ssot_data = merged
        db.flush()
        inv = invalidate_for_equipment(
            db,
            eq.id,
            changed_fields=[f"ssot_data.{k}" for k in applied],
        )
        affected_docs = inv.affected_documents
        db.commit()
        db.refresh(eq)

    return EquipmentImportApplyOut(
        equipment_id=eq.id,
        detected_format=extracted.detected_format,
        applied_modules=applied,
        skipped_existing_modules=skipped_existing,
        affected_documents=affected_docs,
        ssot_data=eq.ssot_data if isinstance(eq.ssot_data, dict) else {},
    )


def build_equipment_notebook_prompt(db: Session, equipment_id: int) -> EquipmentNotebookPromptOut:
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise EquipmentNotFoundError(f"Изделие id={equipment_id} не найдено.")

    skeleton = {key: build_empty_equipment_module(key) for key in SHARED_MODULE_KEYS}
    prompt_lines = [
        f"Сформируй JSON с общими (эталонными) данными изделия для Callidus PDM: {eq.name_rus}.",
        f"Обозначение КД: {eq.kd_designation or 'уточнить по КД'} | Модель: {eq.model or '—'} | Бренд: {eq.brand or '—'}.",
        "",
        "Правила заполнения:",
        "1. Заполняй ТОЛЬКО 6 общих модулей, используемых в нескольких документах (ПС, РЭ, ЗИК, ЗК, МК, ТК, КТТД, ТОиР).",
        "2. Не генерируй разделы одного документа (ПСИ, хранение, транспортирование, утилизацию, ВРК, ВЭ).",
        "3. Децимальные шифры КД, ГОСТ, НП, марки сталей и коды KKS в полях 'eng' НЕ ПЕРЕВОДЯТСЯ.",
        "4. Десятичный разделитель в 'rus' — запятая (1,5), в 'eng' — точка (1.5).",
        "5. В таблице materials колонки сертификатов/плавок/испытаний оставляй пустыми строками ''.",
        "6. Верни строго валидный JSON по каркасу ниже без комментариев:",
        "",
        "```json",
        json.dumps(skeleton, ensure_ascii=False, indent=2),
        "```",
    ]
    return EquipmentNotebookPromptOut(
        equipment_id=eq.id,
        name_rus=eq.name_rus,
        kd_designation=eq.kd_designation or "",
        prompt_text="\n".join(prompt_lines),
    )
