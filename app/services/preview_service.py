from __future__ import annotations

import copy
import json
import re
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

SECTION_TITLES: dict[str, tuple[str, str]] = {
    "repair_docs_data": ("Ведомость документов для ремонта (ВРК)", "List of repair documents (VRK)"),
    "zik_repair_data": ("Ведомость ЗИП на ремонт (ЗИК)", "List of spare parts for repair (ZIK)"),
    "zk_repair_data": ("Нормы расхода запасных частей (ЗК)", "Spare parts consumption rates (ZK)"),
    "mk_repair_data": ("Нормы расхода материалов на ремонт (МК)", "Material consumption rates (MK)"),
    "product_docs": ("Документы на изделие", "Documents for the product"),
    "component_docs": ("Документы на составные части изделия", "Documents for the product's components"),
    "spare_parts": ("Запасные части", "Spare parts"),
    "tools": ("Инструмент", "Tools"),
    "accessories": ("Принадлежности", "Accessories"),
    "materials": ("Материалы", "Materials"),
    "basic_info": ("1. Основные сведения об изделии", "1. Basic information"),
    "technical_data": ("2. Основные технические данные", "2. Main technical data"),
    "main_parts": ("3. Сведения об основных частях", "3. Main parts"),
    "approval_tests": ("4. Приемо-сдаточные испытания", "4. Acceptance tests"),
    "scope_of_delivery": ("5. Комплектность", "5. Scope of delivery"),
    "warranties": ("6. Гарантии изготовителя", "6. Warranties"),
    "preservation": ("7. Сведения о консервации", "7. Preservation"),
    "packing": ("8. Сведения об упаковке", "8. Packing"),
    "deviations": ("9. Отклонения от КД", "9. Deviations"),
    "conclusion": ("Заключение", "Conclusion"),
    "disposal": ("Сведения об утилизации", "Disposal"),
    "introduction": ("Введение", "Introduction"),
    "description_and_operation": ("Описание и работа", "Description and operation"),
    "usage": ("Использование по назначению", "Intended use"),
    "maintenance": ("Техническое обслуживание", "Maintenance"),
    "current_repair": ("Текущий ремонт", "Current repair"),
    "storage": ("Хранение", "Storage"),
    "transportation": ("Транспортирование", "Transportation"),
    "tk_introduction": ("1. Вводная часть (ТУ)", "1. Introduction"),
    "tk_technical_requirements": ("2. Технические требования", "2. Technical requirements"),
    "tk_repair_cycle": ("3. Ремонтный цикл", "3. Repair cycle"),
    "tk_special_requirements": ("4. Специальные требования", "4. Special requirements"),
    "tk_quality_control": ("5. Контроль качества", "5. Quality control"),
    "tk_testing_and_acceptance": ("6. Испытания и приемка", "6. Testing and acceptance"),
    "tk_coatings_and_lubrication": ("7. Покрытия и смазка", "7. Coatings and lubrication"),
    "tk_completeness": ("8. Комплектность", "8. Completeness"),
    "tk_marking_and_packaging": ("9. Маркировка и упаковка", "9. Marking and packaging"),
    "tk_warranties": ("10. Гарантии", "10. Warranties"),
    "toir_vd": ("Ведомость документов (ВД)", "List of documents (VD)"),
    "toir_op": ("Общие положения (ОП)", "General provisions (OP)"),
    "toir_po": ("Перечень оборудования (ПО)", "List of equipment (PO)"),
    "toir_ksc": ("Карта структуры цикла ТОиР (КСЦ)", "Repair cycle structure chart (KSC)"),
    "toir_ko": ("Карта технического обслуживания (КО)", "Maintenance chart (KO)"),
    "toir_vr": ("Ведомость объема работ (ВР)", "Scope of work (VR)"),
    "kttd_vtd": ("Ведомость технологических документов (ВТД)", "List of technological documents (VTD)"),
    "kttd_kti": ("Карта технической информации (КТИ)", "Technical information chart (KTI)"),
    "kttd_kttp": ("Карта типового техпроцесса (КТТП)", "Typical technological process chart (KTTP)"),
    "kttd_vd": ("Ведомость дефектов (ВД)", "Defect list (VD)"),
    "kttd_vok": ("Ведомость операций контроля (ВОК)", "List of control operations (VOK)"),
    "kttd_kk": ("Комплектовочная карта (КК)", "Picking list (KK)"),
    "kttd_vo": ("Ведомость оснастки (ВО)", "Tooling list (VO)"),
    "kttd_vm": ("Ведомость материалов (ВМ)", "Bill of materials (VM)"),
    "repair_introduction": ("Введение", "Introduction"),
    "repair_organization": ("1. Организация ремонта", "1. Organization of repair"),
    "repair_safety": ("2. Меры безопасности", "2. Safety measures"),
    "repair_requirements": ("3. Требования на ремонт", "3. Repair requirements"),
    "repair_process": ("4. Ремонт", "4. Repair"),
    "repair_replacement": ("5. Замена составных частей, доработка", "5. Replacement of components, modification"),
    "repair_assembly": ("6. Сборка, проверка, регулирование", "6. Assembly, inspection, adjustment"),
    "repair_testing": ("7. Испытания, проверка и приемка", "7. Testing, inspection and acceptance"),
    "repair_installation": ("8. Монтаж и испытания на объекте", "8. Installation and testing at the facility"),
    "repair_coatings": ("9. Защитные покрытия и смазка", "9. Protective coatings and lubrication"),
    "repair_marking": ("10. Маркировка, консервация", "10. Marking and preservation"),
    "repair_packaging": ("11. Комплектация, упаковка, транспортирование и хранение",
                         "11. Completeness, packaging, transportation and storage"),
    "equipment_flat_rus": ("Таблица 1.1 — Средства оснащения (РУС)", ""),
    "equipment_flat_eng": ("Table 1.1 — Repair equipment (ENG)", ""),
    "clearances_flat_rus": ("Таблица 3.1 — Нормы зазоров и натягов (РУС)", ""),
    "clearances_flat_eng": ("Table 3.1 — Clearance and interference norms (ENG)", ""),
    "torques_flat_rus": ("Таблица 3.2 — Моменты затяжки (РУС)", ""),
    "torques_flat_eng": ("Table 3.2 — Tightening torques (ENG)", ""),
    "ve_data": ("Ведомость эксплуатационных документов (ВЭ)", "List of operational documents (VE)"),
    "general_docs": ("Документация общая", "General documentation"),
    "folders_list": ("Перечень папок и футляров", "List of folders and cases"),
}

_SUBKEY_LABELS: dict[str, str] = {
    "unit": "Изделие",
    "parts": "Составные части",
    "personnel": "Требования к персоналу",
    "hazard": "Сведения об опасных воздействиях",
    "purpose": "Назначение изделия",
    "product_name": "Наименование изделия",
    "designation": "Обозначение",
    "application": "Область применения",
    "parameters": "Основные параметры",
    "dimensions": "Габаритные размеры",
    "operating_conditions": "Условия эксплуатации",
    "specifications": "Технические характеристики",
    "composition": "Состав изделия",
    "main_parts": "Основные составные части",
    "spare_parts_kits": "Комплекты ЗИП",
    "modifications_differences": "Отличия модификаций",
    "operation": "Устройство и работа / Использование",
    "tools": "Инструмент и СИ",
    "list": "Перечень",
    "marking_and_sealing": "Маркировка и пломбирование",
    "packaging": "Упаковка",
    "limitations": "Эксплуатационные ограничения",
    "limitations_list": "Перечень ограничений",
    "preparation": "Подготовка",
    "safety_measures": "Меры безопасности",
    "fuel_and_lubricants": "Заправка ГСМ",
    "fuel_and_lubricants_list": "Перечень ГСМ и смазок",
    "fuel_and_lubricants_maintenance": "Обслуживание ГСМ",
    "visual_inspection": "Внешний осмотр",
    "workplace_inspection": "Осмотр рабочего места",
    "readiness_check": "Проверка готовности",
    "controls_setup": "Положение органов управления",
    "orientation": "Ориентирование изделия",
    "readiness_states": "Степени готовности",
    "interconnections": "Взаимосвязь с другими изделиями",
    "turn_on_and_testing": "Включение и опробование",
    "troubleshooting": "Возможные неисправности",
    "personnel_actions": "Порядок действий персонала",
    "operability_control": "Контроль работоспособности",
    "operating_modes": "Режимы работы",
    "mode_switching": "Перевод режимов",
    "initial_state_return": "Приведение в исходное положение",
    "turn_off_and_inspection": "Выключение и осмотр",
    "extreme_conditions": "Действия в экстремальных условиях",
    "fire_actions": "Действия при пожаре",
    "system_failures": "Действия при отказах систем",
    "emergency_conditions": "Аварийные условия",
    "evacuation": "Экстренная эвакуация",
    "modified_product_features": "Особенности доработанного изделия",
    "general_instructions": "Общие указания",
    "system_characteristics": "Характеристика системы ТО",
    "personnel_requirements": "Требования к персоналу",
    "item_requirements": "Требования к изделию",
    "maintenance_procedure": "Порядок технического обслуживания",
    "procedure_table": "Таблица работ ТО",
    "operability_check": "Проверка работоспособности",
    "check_table": "Таблица проверок",
    "defectation_procedure": "Предремонтная дефектация",
    "technical_inspection": "Техническое освидетельствование",
    "preservation": "Консервация",
    "repair_requirements": "Требования к ремонту",
    "methods": "Методы ремонта",
    "personnel_qualifications": "Квалификация персонала",
    "diagnostic_capabilities": "Диагностирование",
    "specialized_repair_parts": "Узлы заводского/РТЦ ремонта",
    "storage_conditions": "Условия хранения",
    "max_storage_periods": "Сроки хранения",
    "placement_and_removal_rules": "Постановка и снятие с хранения",
    "storage_works": "Работы при хранении",
    "disposal_methods": "Утилизация при хранении",
    "limited_shelf_life_parts": "Части с ограниченным сроком хранения",
    "requirements_and_conditions": "Требования и условия транспортирования",
    "fastening_methods": "Способы крепления",
    "loading_unloading": "Погрузка и выгрузка",
    "transport_characteristics": "Транспортные характеристики",
    "mass": "Масса",
    "center_of_gravity": "Центр тяжести",
    "preparation_and_dispatch": "Подготовка и отправка на утилизацию",
    "calculated_disposed_parts": "Расчётный перечень утилизируемых частей",
    "operational_disposed_parts": "Утилизируемые части по результатам эксплуатации",
    "disposal_indicators": "Показатели утилизации",
    "hazardous_disposal_methods": "Утилизация опасных веществ",
    "units_set": "Комплект поставки изделия",
    "document_set": "Комплект сопроводительной документации",
    "welds": "Сварные соединения",
    "valves": "Арматура и КИП",
    "product_docs": "Документы на изделие",
    "component_docs": "Документы на составные части",
    "spare_parts": "Запасные части",
    "accessories": "Принадлежности",
    "materials": "Материалы",
    "general_docs": "Документация общая",
    "folders_list": "Перечень папок и футляров",

}

SKIP_ROOT_KEYS = {
    "metadata", "company", "unit", "contents", "revision_sheet", "revision_history",
    "repair_docs", "zik_repair", "zk_repair", "mk_repair",
    "passport_params", "manual_params", "ve"
}

_DICT_COL_LABELS_RUS: dict[str, str] = {
    "designation": "Обозначение",
    "name": "Наименование",
    "value": "Значение",
    "quantity": "Кол-во",
    "rate": "Норма расхода",
    "sheets": "Листов",
    "holder": "Держатель подлинника",
    "note": "Примечание",
    "tool": "Инструмент / СИ",
    "purpose": "Назначение",
    "location": "Расположение",
    "specifications": "Характеристики",
    "parameter": "Параметр",
    "consequence": "Последствия",
    "problem": "Неисправность",
    "action": "Действия по устранению",
    "item_and_work": "Объект и работа",
    "maintenance_type": "Вид ТО",
    "work_name": "Наименование работы",
    "executor": "Исполнитель",
    "tools": "Инструмент",
    "control_values": "Контрольные значения",
    "part_name": "Наименование части",
    "shelf_life": "Срок хранения",
    "material": "Материал",
    "weight_kg": "Масса, кг",
    "recycling_type": "Вид переработки",
    "reason": "Причина утилизации",
    "failure_description": "Описание отказа",
    "consequences": "Последствия",
    "possible_causes": "Возможные причины",
    "detection_methods": "Способ обнаружения",
    "elimination_methods": "Способ устранения",
    "copy_number": "Номер экз.",
}

_DICT_COL_LABELS_ENG: dict[str, str] = {
    "designation": "Designation",
    "name": "Title / Name",
    "value": "Value",
    "quantity": "Qty",
    "rate": "Rate",
    "sheets": "Sheets",
    "holder": "Holder",
    "note": "Note",
    "tool": "Tool / Instrument",
    "purpose": "Purpose",
    "location": "Location",
    "specifications": "Specifications",
    "parameter": "Parameter",
    "consequence": "Consequence",
    "problem": "Malfunction",
    "action": "Corrective action",
    "item_and_work": "Item and work",
    "maintenance_type": "Maintenance type",
    "work_name": "Work name",
    "executor": "Executor",
    "tools": "Tools",
    "control_values": "Control values",
    "part_name": "Part name",
    "shelf_life": "Shelf life",
    "material": "Material",
    "weight_kg": "Weight, kg",
    "recycling_type": "Recycling type",
    "reason": "Disposal reason",
    "failure_description": "Failure description",
    "consequences": "Consequences",
    "possible_causes": "Possible causes",
    "detection_methods": "Detection method",
    "elimination_methods": "Elimination method",
    "copy_number": "Copy No.",
}

_SCHEMA_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _is_2d_table(val: Any) -> bool:
    return isinstance(val, list) and len(val) > 0 and all(isinstance(r, list) for r in val)


def _is_flat_dict_list(val: Any) -> bool:
    """True для списков плоских словарей (строки таблиц ВРК, ЗИК, ЗК, МК, РЭ, ПС)."""
    if not isinstance(val, list) or len(val) == 0:
        return False
    if not all(isinstance(r, dict) for r in val):
        return False
    return all(not isinstance(v, (dict, list)) for r in val for v in r.values())


def _is_columnar_table(val: Any) -> bool:
    """
    True только для колоночных таблиц паспорта вида {'Колонка': ['стр1', 'стр2']}
    (все значения — списки скаляров или None, без вложенных словарей и одиночных строк).
    """
    if not isinstance(val, dict) or not val:
        return False
    has_scalar_list = False
    for v in val.values():
        if v is None:
            continue
        if isinstance(v, list):
            if any(isinstance(el, (dict, list)) for el in v):
                return False
            if len(v) > 0:
                has_scalar_list = True
        else:
            return False
    return has_scalar_list


def _is_schema_dict_pair(rus: Any, eng: Any) -> bool:
    """Отличает структурированные подразделы РЭ (snake_case ключи схемы) от локализованных таблиц характеристик."""
    r_keys = list(rus.keys()) if isinstance(rus, dict) else []
    e_keys = list(eng.keys()) if isinstance(eng, dict) else []
    all_keys = r_keys + e_keys
    if not all_keys:
        return False
    return all(isinstance(k, str) and bool(_SCHEMA_KEY_RE.match(k)) for k in all_keys)


def _humanize_key(key: str) -> str:
    if not key:
        return ""
    parts = [p.strip() for p in key.split(" · ")]
    rendered: list[str] = []
    for p in parts:
        if p == "unit" and len(parts) > 1:
            continue
        if p in _SUBKEY_LABELS:
            rendered.append(_SUBKEY_LABELS[p])
        elif p in SECTION_TITLES:
            t_rus, _ = SECTION_TITLES[p]
            rendered.append(t_rus)
        else:
            rendered.append(p.replace("_", " ").strip().capitalize())
    return " · ".join(rendered)


def _dicts_to_table(items: list[dict[str, Any]], lang: str = "rus") -> list[list[str]]:
    """Преобразует list[dict] (ВРК, ЗИК, ЗК, МК, РЭ, ПС) в 2D-таблицу [заголовки, *строки]."""
    if not items:
        return []
    labels = _DICT_COL_LABELS_RUS if lang == "rus" else _DICT_COL_LABELS_ENG
    keys: list[str] = []
    for row in items:
        for k in row.keys():
            if k not in keys:
                keys.append(k)
    header = [labels.get(k, k) for k in keys]
    body = [[str(row.get(k, "") or "") for k in keys] for row in items]
    return [header, *body]


def _columnar_to_table(col_dict: dict[str, Any]) -> list[list[str]]:
    """Преобразует колоночный словарь паспорта {'Кол': [...]} в 2D-таблицу [шапка, *строки]."""
    headers = [str(k) for k, v in col_dict.items() if isinstance(v, list)]
    if not headers:
        return []
    n_rows = max((len(col_dict[h]) for h in headers), default=0)
    rows = [
        [str(col_dict[h][i]) if i < len(col_dict[h]) and col_dict[h][i] is not None else "" for h in headers]
        for i in range(n_rows)
    ]
    return [headers, *rows]


def _extract_bilingual(rus: Any, eng: Any, prefix: str = "") -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    empty_vals = (None, "", [], {})
    if rus in empty_vals and eng in empty_vals:
        return blocks

    if _is_2d_table(rus) or _is_2d_table(eng):
        blocks.append({
            "kind": "table_bilingual",
            "label": _humanize_key(prefix),
            "rus": rus if isinstance(rus, list) else [],
            "eng": eng if isinstance(eng, list) else [],
        })
    elif _is_flat_dict_list(rus) or _is_flat_dict_list(eng):
        blocks.append({
            "kind": "table_bilingual",
            "label": _humanize_key(prefix),
            "rus": _dicts_to_table(rus, "rus") if _is_flat_dict_list(rus) else [],
            "eng": _dicts_to_table(eng, "eng") if _is_flat_dict_list(eng) else [],
        })
    elif _is_columnar_table(rus) or _is_columnar_table(eng):
        blocks.append({
            "kind": "table_bilingual",
            "label": _humanize_key(prefix),
            "rus": _columnar_to_table(rus) if _is_columnar_table(rus) else [],
            "eng": _columnar_to_table(eng) if _is_columnar_table(eng) else [],
        })
    elif isinstance(rus, dict) or isinstance(eng, dict):
        if _is_schema_dict_pair(rus, eng):
            r_dict = rus if isinstance(rus, dict) else {}
            e_dict = eng if isinstance(eng, dict) else {}
            for k in dict.fromkeys([*r_dict.keys(), *e_dict.keys()]):
                sub_prefix = k if not prefix else f"{prefix} · {k}"
                blocks.extend(_extract_bilingual(r_dict.get(k), e_dict.get(k), sub_prefix))
        else:
            blocks.append({
                "kind": "kv_bilingual",
                "label": _humanize_key(prefix),
                "rus": rus if isinstance(rus, dict) else {},
                "eng": eng if isinstance(eng, dict) else {},
            })
    elif isinstance(rus, list) or isinstance(eng, list):
        r_list = [str(x) for x in (rus or []) if x is not None and str(x).strip()]
        e_list = [str(x) for x in (eng or []) if x is not None and str(x).strip()]
        if r_list or e_list:
            blocks.append({
                "kind": "list_bilingual",
                "label": _humanize_key(prefix),
                "rus": r_list,
                "eng": e_list,
            })
    else:
        blocks.append({
            "kind": "text_bilingual",
            "label": _humanize_key(prefix),
            "rus": str(rus or ""),
            "eng": str(eng or ""),
        })
    return blocks


def _extract_blocks(obj: Any, prefix: str = "") -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    if obj is None or obj == "" or obj == [] or obj == {}:
        return blocks

    if isinstance(obj, dict):
        if obj.get("has_data") is False:
            return []
        # Если в объекте есть пара rus/eng (в т.ч. рядом с images, electrical, welding и т.д.)
        if "rus" in obj or "eng" in obj:
            rus, eng = obj.get("rus"), obj.get("eng")
            blocks.extend(_extract_bilingual(rus, eng, prefix))
            has_bilingual_content = bool(rus or eng)
            for k, v in obj.items():
                if k in ("rus", "eng", "has_data"):
                    continue
                if has_bilingual_content and isinstance(v, (bool, type(None))):
                    continue
                sub_prefix = k if not prefix else f"{prefix} · {k}"
                blocks.extend(_extract_blocks(v, sub_prefix))
            return blocks

        for k, v in obj.items():
            if k == "has_data":
                continue
            sub_prefix = k if not prefix else f"{prefix} · {k}"
            blocks.extend(_extract_blocks(v, sub_prefix))
        return blocks

    if _is_2d_table(obj):
        blocks.append({"kind": "table_single", "label": _humanize_key(prefix), "rows": obj})
    elif _is_flat_dict_list(obj):
        blocks.append({"kind": "table_single", "label": _humanize_key(prefix), "rows": _dicts_to_table(obj, "rus")})
    elif isinstance(obj, list):
        if all(isinstance(x, dict) for x in obj):
            for idx, item in enumerate(obj, 1):
                p_name = item.get("part_name_rus") or item.get("part_name_eng") or f"#{idx}"
                clean_item = {k: v for k, v in item.items() if k not in ("part_name_rus", "part_name_eng")}
                sub_prefix = f"{prefix} · {p_name}" if prefix else str(p_name)
                blocks.extend(_extract_blocks(clean_item, sub_prefix))
        else:
            blocks.append({"kind": "list_single", "label": _humanize_key(prefix), "items": [str(x) for x in obj]})
    else:
        blocks.append({"kind": "text_single", "label": _humanize_key(prefix), "text": str(obj)})

    return blocks


def build_readable_preview(resolved_context: dict[str, Any]) -> dict[str, Any]:
    """Строит чистую структуру документа для быстрого чтения без JSON-разметки."""
    sections: list[dict[str, Any]] = []
    for key, val in resolved_context.items():
        if key in SKIP_ROOT_KEYS or not val:
            continue
        if isinstance(val, dict) and val.get("has_data") is False:
            continue
        title_rus, title_eng = SECTION_TITLES.get(key, (_humanize_key(key), ""))
        if val is True:
            sections.append({
                "key": key,
                "title_rus": title_rus,
                "title_eng": title_eng,
                "blocks": [{
                    "kind": "text_bilingual",
                    "label": "",
                    "rus": "Типовой раздел документа — формируется автоматически из реквизитов БД и шаблона.",
                    "eng": "Standard document section — generated automatically from PDM database and template.",
                }],
            })
            continue
        blocks = _extract_blocks(val)
        if blocks:
            sections.append({
                "key": key,
                "title_rus": title_rus,
                "title_eng": title_eng,
                "blocks": blocks,
            })

    return {
        "metadata": resolved_context.get("metadata") or {},
        "company": resolved_context.get("company") or {},
        "unit": resolved_context.get("unit") or {},
        "sections": sections,
        "revision_history": resolved_context.get("revision_history") or [],
    }


class _MetadataContract(BaseModel):
    model_config = ConfigDict(extra="allow")
    document_name_rus: str = ""
    document_name_eng: str = ""
    document_designation: str = ""
    document_kks: str = ""
    master_title: str = "base"
    language: str = "rus-eng"


class _CompanyContract(BaseModel):
    model_config = ConfigDict(extra="allow")
    company_full_name_rus: str = ""
    company_full_name_eng: str = ""
    designer_rus: str = ""
    inspector_rus: str = ""
    approver_rus: str = ""


class _UnitContract(BaseModel):
    model_config = ConfigDict(extra="allow")
    kks_code: list[str] = Field(default_factory=list)
    product_system_rus: str = ""
    product_system_eng: str = ""
    product_building_rus: str = ""
    product_building_eng: str = ""
    product_name_rus: str = ""
    product_name_eng: str = ""
    product_brand: str = ""
    product_model: str = ""


class _BaseContextContract(BaseModel):
    model_config = ConfigDict(extra="allow")
    metadata: _MetadataContract
    company: _CompanyContract
    unit: _UnitContract


_PYDANTIC_MSG_RU: dict[str, str] = {
    "list_type": "Ожидался список (массив [...])",
    "string_type": 'Ожидалась строка ("...")',
    "dict_type": "Ожидался объект ({...})",
    "bool_type": "Ожидалось логическое значение (true / false)",
    "int_type": "Ожидалось целое число",
    "int_parsing": "Ожидалось целое число",
    "float_type": "Ожидалось число",
    "float_parsing": "Ожидалось число",
    "missing": "Отсутствует обязательное поле",
}

_RESERVED_PDM_BLOCKS = {"metadata", "company", "unit", "revision_history"}


def _format_loc(loc: tuple[Any, ...]) -> str:
    out = ""
    for part in loc:
        if isinstance(part, int):
            out += f"[{part}]"
        else:
            out = f"{out}.{part}" if out else str(part)
    return out or "root"


def _exists_in_json(data: Any, loc: tuple[Any, ...]) -> bool:
    curr = data
    for part in loc:
        if isinstance(part, int) and isinstance(curr, list) and 0 <= part < len(curr):
            curr = curr[part]
        elif isinstance(part, str) and isinstance(curr, dict) and part in curr:
            curr = curr[part]
        else:
            return False
    return True


def _locate_line_in_json(user_json: dict[str, Any], loc: tuple[Any, ...]) -> int | None:
    """Находит точную строку (1-based) для пути loc в отформатированном JSON (indent=2)."""
    if not user_json or not loc:
        return None
    lines = json.dumps(user_json, ensure_ascii=False, indent=2).splitlines()
    search_from = 0
    depth = 0
    matched_any = False

    for part in loc:
        expected_indent = "  " * (depth + 1)
        found_idx: int | None = None

        if isinstance(part, str):
            needle = f'{expected_indent}"{part}":'
            for i in range(search_from, len(lines)):
                ln = lines[i]
                if i > search_from and (len(ln) - len(ln.lstrip(" "))) < len(expected_indent):
                    break
                if ln.startswith(needle):
                    found_idx = i
                    break
        elif isinstance(part, int):
            item_idx = -1
            for i in range(search_from + 1, len(lines)):
                ln = lines[i]
                lead = len(ln) - len(ln.lstrip(" "))
                if lead < len(expected_indent):
                    break
                if lead == len(expected_indent) and ln[lead] not in ("}", "]"):
                    item_idx += 1
                    if item_idx == part:
                        found_idx = i
                        break

        if found_idx is None:
            return (search_from + 1) if matched_any else None
        search_from = found_idx
        depth += 1
        matched_any = True

    return search_from + 1 if matched_any else None


def _short_repr(val: Any) -> str:
    if val is None:
        return "null"
    tname = type(val).__name__
    txt = json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list, str, bool, int, float)) else str(val)
    if len(txt) > 90:
        txt = txt[:87] + "..."
    return f"{tname}: {txt}"


def _collect_validation_errors(
        exc: ValidationError,
        user_json: dict[str, Any],
) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for err in exc.errors():
        loc = tuple(err.get("loc") or ())
        path_str = _format_loc(loc)
        err_type = str(err.get("type") or "")
        msg = _PYDANTIC_MSG_RU.get(err_type, str(err.get("msg") or "Ошибка схемы"))
        in_user = _exists_in_json(user_json, loc)
        line = _locate_line_in_json(user_json, loc) if in_user else None

        hint = ""
        if loc and str(loc[0]) in _RESERVED_PDM_BLOCKS and in_user:
            hint = (
                f'Блок "{loc[0]}" в исходнике JSON переопределяет данные из БД Callidus. '
                f'Удалите блок "{loc[0]}" целиком (реквизиты и KKS подставятся автоматически) '
                f"или приведите значение к требуемому типу."
            )

        items.append({
            "path": path_str,
            "code": err_type,
            "message": msg,
            "received": _short_repr(err.get("input")),
            "in_user_json": in_user,
            "line": line,
            "hint": hint,
        })
    return items


def validate_and_build_preview(
        db: Session,
        document_id: int,
        version_id: int | None = None,
) -> dict[str, Any]:
    """
    Валидирует исходник документа по базовому контракту и схеме типа документа.
    Всегда возвращает структурированный результат — никогда не роняет страницу.
    """
    from app.services.context_assembler import ContextAssembler

    resolved_raw, spec, raw_user_json = ContextAssembler(db).build_raw_context(
        document_id, version_id
    )

    errors: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    def _add_errors(new_items: list[dict[str, Any]]) -> None:
        for it in new_items:
            key = (it["path"], it["code"])
            if key not in seen_keys:
                seen_keys.add(key)
                errors.append(it)

    # 1. Базовый контракт (metadata / company / unit)
    try:
        _BaseContextContract.model_validate(resolved_raw)
    except ValidationError as exc:
        _add_errors(_collect_validation_errors(exc, raw_user_json))

    # 2. Специфичная Pydantic-схема типа документа (если задана в doc_registry)
    validated_data = resolved_raw
    if spec.schema_cls is not None:
        try:
            validated_data = spec.schema_cls.model_validate(resolved_raw).model_dump()
        except ValidationError as exc:
            _add_errors(_collect_validation_errors(exc, raw_user_json))

    # 3. Проверка адаптера документа (отлавливает логические ошибки структуры разделов)
    if not errors:
        try:
            spec.adapter_fn(copy.deepcopy(validated_data))
        except Exception as exc:
            _add_errors([{
                "path": "root",
                "code": type(exc).__name__,
                "message": f"Ошибка адаптера документа ({spec.code}): {exc}",
                "received": "",
                "in_user_json": False,
                "line": None,
                "hint": "Проверьте соответствие ключей разделов схеме данного типа документа.",
            }])

    if errors:
        return {
            "valid": False,
            "errors": errors,
            "preview": None,
        }

    return {
        "valid": True,
        "errors": [],
        "preview": build_readable_preview(validated_data),
    }
