from __future__ import annotations

import copy
import json
import re
from typing import Any
from pydantic import BaseModel, ConfigDict, Field, ValidationError
from sqlalchemy.orm import Session

from app.domain.doc_schema_catalog import get_doc_schema, get_serialized_doc_schema

SECTION_TITLES: dict[str, tuple[str, str]] = {
    "repair_docs_data": ("Ведомость документов для ремонта (ВРК)", "List of repair documents (VRK)"),
    "ve_data": ("Ведомость эксплуатационных документов (ВЭ)", "List of operational documents (VE)"),
    "zik_repair_data": ("Ведомость ЗИП на ремонт (ЗИК)", "List of spare parts for repair (ZIK)"),
    "zk_repair_data": ("Нормы расхода запасных частей (ЗК)", "Spare parts consumption rates (ZK)"),
    "mk_repair_data": ("Нормы расхода материалов на ремонт (МК)", "Material consumption rates (MK)"),
    "basic_info": ("1. Основные сведения об изделии", "1. Basic product information"),
    "technical_data": ("2. Основные технические данные", "2. Main technical data"),
    "main_parts": ("3. Сведения об основных частях", "3. Main parts information"),
    "approval_tests": ("4. Приемо-сдаточные испытания", "4. Acceptance tests"),
    "scope_of_delivery": ("5. Комплектность", "5. Scope of delivery"),
    "warranties": ("6. Гарантии изготовителя", "6. Warranties"),
    "preservation": ("7. Сведения о консервации", "7. Preservation"),
    "packing": ("8. Сведения об упаковке", "8. Packing"),
    "deviations": ("9. Отклонения от КД", "9. Deviations"),
    "conclusion": ("Заключение", "Conclusion"),
    "disposal": ("Сведения об утилизации", "Disposal"),
    "introduction": ("Введение", "Introduction"),
    "description_and_operation": ("1. Описание и работа", "1. Description and operation"),
    "usage": ("2. Использование по назначению", "2. Intended use"),
    "maintenance": ("3. Техническое обслуживание", "3. Maintenance"),
    "current_repair": ("4. Текущий ремонт", "4. Current repair"),
    "storage": ("5. Хранение", "5. Storage"),
    "transportation": ("6. Транспортирование", "6. Transportation"),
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
    "repair_replacement": ("5. Замена составных частей, доработка", "5. Replacement and modification"),
    "repair_assembly": ("6. Сборка, проверка, регулирование", "6. Assembly, inspection, adjustment"),
    "repair_testing": ("7. Испытания, проверка и приемка", "7. Testing, inspection and acceptance"),
    "repair_installation": ("8. Монтаж и испытания на объекте", "8. Installation and testing at facility"),
    "repair_coatings": ("9. Защитные покрытия и смазка", "9. Protective coatings and lubrication"),
    "repair_marking": ("10. Маркировка, консервация", "10. Marking and preservation"),
    "repair_packaging": ("11. Комплектация, упаковка, транспортирование и хранение", "11. Completeness, packaging, transportation and storage"),
}

_SUBKEY_LABELS_BI: dict[str, tuple[str, str]] = {
    "unit": ("Изделие", "Product"),
    "parts": ("Составные части", "Product parts"),
    "personnel": ("Требования к персоналу", "Personnel requirements"),
    "hazard": ("Сведения об опасных воздействиях", "Hazardous effects"),
    "purpose": ("Назначение изделия", "Purpose of the product"),
    "product_name": ("Наименование изделия", "Product name"),
    "designation": ("Обозначение", "Designation"),
    "application": ("Область применения", "Field of application"),
    "parameters": ("Основные параметры", "Main parameters"),
    "dimensions": ("Габаритные размеры", "Dimensions"),
    "operating_conditions": ("Условия эксплуатации", "Operating conditions"),
    "specifications": ("Технические характеристики", "Technical specifications"),
    "composition": ("Состав изделия", "Composition of the product"),
    "main_parts": ("Основные составные части", "Main parts"),
    "spare_parts_kits": ("Комплекты ЗИП", "Spare parts kits"),
    "modifications_differences": ("Отличия модификаций", "Modification differences"),
    "operation": ("Устройство и работа", "Design and operation"),
    "tools": ("Инструмент и СИ", "Tools and instruments"),
    "list": ("Перечень", "List"),
    "marking_and_sealing": ("Маркировка и пломбирование", "Marking and sealing"),
    "packaging": ("Упаковка", "Packaging"),
    "limitations": ("Эксплуатационные ограничения", "Operating limitations"),
    "limitations_list": ("Перечень ограничений", "Limitations list"),
    "preparation": ("Подготовка", "Preparation"),
    "safety_measures": ("Меры безопасности", "Safety measures"),
    "fuel_and_lubricants": ("Заправка ГСМ", "Fuels and lubricants"),
    "fuel_and_lubricants_list": ("Перечень ГСМ и смазок", "Fuels and lubricants list"),
    "fuel_and_lubricants_maintenance": ("Обслуживание ГСМ", "Fuels and lubricants maintenance"),
    "visual_inspection": ("Внешний осмотр", "Visual inspection"),
    "workplace_inspection": ("Осмотр рабочего места", "Workplace inspection"),
    "readiness_check": ("Проверка готовности", "Readiness check"),
    "controls_setup": ("Положение органов управления", "Controls setup"),
    "orientation": ("Ориентирование изделия", "Product orientation"),
    "readiness_states": ("Степени готовности", "Readiness states"),
    "interconnections": ("Взаимосвязь с другими изделиями", "Interconnections"),
    "turn_on_and_testing": ("Включение и опробование", "Turn-on and testing"),
    "troubleshooting": ("Возможные неисправности", "Troubleshooting"),
    "personnel_actions": ("Порядок действий персонала", "Personnel actions"),
    "operability_control": ("Контроль работоспособности", "Operability control"),
    "operating_modes": ("Режимы работы", "Operating modes"),
    "mode_switching": ("Перевод режимов", "Mode switching"),
    "initial_state_return": ("Приведение в исходное положение", "Return to initial state"),
    "turn_off_and_inspection": ("Выключение и осмотр", "Turn-off and inspection"),
    "extreme_conditions": ("Действия в экстремальных условиях", "Actions in extreme conditions"),
    "fire_actions": ("Действия при пожаре", "Actions in case of fire"),
    "system_failures": ("Действия при отказах систем", "System failure actions"),
    "emergency_conditions": ("Аварийные условия", "Emergency conditions"),
    "evacuation": ("Экстренная эвакуация", "Emergency evacuation"),
    "general_instructions": ("Общие указания", "General instructions"),
    "system_characteristics": ("Характеристика системы ТО", "Maintenance system"),
    "personnel_requirements": ("Требования к персоналу", "Personnel requirements"),
    "item_requirements": ("Требования к изделию", "Product requirements"),
    "maintenance_procedure": ("Порядок технического обслуживания", "Maintenance procedure"),
    "procedure_table": ("Таблица работ ТО", "Maintenance table"),
    "operability_check": ("Проверка работоспособности", "Operability check"),
    "check_table": ("Таблица проверок", "Check table"),
    "defectation_procedure": ("Предремонтная дефектация", "Pre-repair defectation"),
    "technical_inspection": ("Техническое освидетельствование", "Technical inspection"),
    "preservation": ("Консервация", "Preservation"),
    "repair_requirements": ("Требования к ремонту", "Repair requirements"),
    "methods": ("Методы ремонта", "Repair methods"),
    "personnel_qualifications": ("Квалификация персонала", "Personnel qualification"),
    "diagnostic_capabilities": ("Диагностирование", "Diagnostics"),
    "specialized_repair_parts": ("Узлы заводского/РТЦ ремонта", "Specialized repair parts"),
    "storage_conditions": ("Условия хранения", "Storage conditions"),
    "max_storage_periods": ("Сроки хранения", "Maximum storage periods"),
    "placement_and_removal_rules": ("Постановка и снятие с хранения", "Placement and removal"),
    "limited_shelf_life_parts": ("Части с ограниченным сроком хранения", "Limited shelf-life parts"),
    "requirements_and_conditions": ("Требования и условия транспортирования", "Transport requirements"),
    "fastening_methods": ("Способы крепления", "Fastening methods"),
    "loading_unloading": ("Погрузка и выгрузка", "Loading and unloading"),
    "transport_characteristics": ("Транспортные характеристики", "Transport characteristics"),
    "mass": ("Масса", "Weight"),
    "center_of_gravity": ("Центр тяжести", "Center of gravity"),
    "preparation_and_dispatch": ("Подготовка и отправка на утилизацию", "Preparation and dispatch"),
    "calculated_disposed_parts": ("Расчётный перечень утилизируемых частей", "Calculated disposed parts"),
    "operational_disposed_parts": ("Утилизируемые части по результатам эксплуатации", "Operational disposed parts"),
    "disposal_indicators": ("Показатели утилизации", "Disposal indicators"),
    "hazardous_disposal_methods": ("Утилизация опасных веществ", "Hazardous disposal methods"),
    "units_set": ("Комплект поставки изделия", "Unit delivery set"),
    "document_set": ("Комплект сопроводительной документации", "Accompanying documentation"),
    "product_docs": ("Документы на изделие", "Documents for the product"),
    "component_docs": ("Документы на составные части", "Component documents"),
    "general_docs": ("Документация общая", "General documentation"),
    "folders_list": ("Перечень папок и футляров", "List of folders and cases"),
    "spare_parts": ("Запасные части", "Spare parts"),
    "accessories": ("Принадлежности", "Accessories"),
    "materials": ("Материалы", "Materials"),
    "welds": ("Сварные соединения", "Welded joints"),
    "valves": ("Арматура и КИП", "Valves and I&C"),
}

SKIP_ROOT_KEYS = {
    "metadata", "company", "unit", "contents", "revision_sheet", "revision_history",
    "repair_docs", "ve", "zik_repair", "zk_repair", "mk_repair",
    "passport_params", "manual_params",
}

_DICT_COL_LABELS_RUS: dict[str, str] = {
    "designation": "Обозначение", "name": "Наименование", "value": "Значение",
    "quantity": "Кол-во", "rate": "Норма расхода", "sheets": "Листов",
    "holder": "Держатель подлинника", "note": "Примечание", "copy_number": "Номер экз.",
    "tool": "Инструмент / СИ", "purpose": "Назначение", "location": "Расположение",
    "specifications": "Характеристики", "parameter": "Параметр", "consequence": "Последствия",
    "problem": "Неисправность", "action": "Действия по устранению",
    "item_and_work": "Объект и работа", "maintenance_type": "Вид ТО",
    "work_name": "Наименование работы", "executor": "Исполнитель", "tools": "Инструмент",
    "control_values": "Контрольные значения", "part_name": "Наименование части",
    "shelf_life": "Срок хранения", "material": "Материал", "weight_kg": "Масса, кг",
    "recycling_type": "Вид переработки", "reason": "Причина утилизации",
}

_DICT_COL_LABELS_ENG: dict[str, str] = {
    "designation": "Designation", "name": "Title / Name", "value": "Value",
    "quantity": "Qty", "rate": "Rate", "sheets": "Sheets",
    "holder": "Holder", "note": "Note", "copy_number": "Copy No.",
    "tool": "Tool / Instrument", "purpose": "Purpose", "location": "Location",
    "specifications": "Specifications", "parameter": "Parameter", "consequence": "Consequence",
    "problem": "Malfunction", "action": "Corrective action",
    "item_and_work": "Item and work", "maintenance_type": "Maintenance type",
    "work_name": "Work name", "executor": "Executor", "tools": "Tools",
    "control_values": "Control values", "part_name": "Part name",
    "shelf_life": "Shelf life", "material": "Material", "weight_kg": "Weight, kg",
    "recycling_type": "Recycling type", "reason": "Disposal reason",
}

_SCHEMA_KEY_RE = re.compile(r"^[a-z][a-z0-9_]*$")


def _build_schema_label_map(doc_type: str) -> dict[str, tuple[str, str]]:
    """Собирает словарь (title_rus, title_eng) для всех секций и полей схемы типа документа."""
    out: dict[str, tuple[str, str]] = {**SECTION_TITLES, **_SUBKEY_LABELS_BI}
    schema = get_doc_schema(doc_type)
    if not schema:
        return out
    for sec in schema.sections:
        out[sec.key] = (sec.title_rus, sec.title_eng)
        for f in sec.fields:
            out[f.key] = (f.title_rus, f.title_eng)
            for sf in f.subfields:
                out[sf.key] = (sf.title_rus, sf.title_eng)
    return out


def _humanize_pair(keys: list[str], label_map: dict[str, tuple[str, str]]) -> tuple[str, str]:
    if not keys:
        return "", ""
    rus_parts: list[str] = []
    eng_parts: list[str] = []
    for k in keys:
        if k == "unit" and len(keys) > 1:
            continue
        if k in label_map:
            r, e = label_map[k]
            rus_parts.append(r)
            eng_parts.append(e or r)
        else:
            clean = k.replace("_", " ").strip().capitalize()
            rus_parts.append(clean)
            eng_parts.append(clean)
    return " · ".join(rus_parts), " · ".join(eng_parts)


def _is_2d_table(val: Any) -> bool:
    return isinstance(val, list) and len(val) > 0 and all(isinstance(r, list) for r in val)


def _is_flat_dict_list(val: Any) -> bool:
    if not isinstance(val, list) or len(val) == 0:
        return False
    return all(isinstance(r, dict) for r in val) and all(
        not isinstance(v, (dict, list)) for r in val for v in r.values()
    )


def _is_columnar_table(val: Any) -> bool:
    if not isinstance(val, dict) or not val:
        return False
    has_list = False
    for v in val.values():
        if v is None:
            continue
        if isinstance(v, list):
            if any(isinstance(el, (dict, list)) for el in v):
                return False
            has_list = True
        else:
            return False
    return has_list


def _is_schema_dict_pair(rus: Any, eng: Any) -> bool:
    r_keys = list(rus.keys()) if isinstance(rus, dict) else []
    e_keys = list(eng.keys()) if isinstance(eng, dict) else []
    all_keys = r_keys + e_keys
    return bool(all_keys) and all(isinstance(k, str) and bool(_SCHEMA_KEY_RE.match(k)) for k in all_keys)


def _dicts_to_table(items: list[dict[str, Any]], lang: str = "rus") -> tuple[list[str], list[list[str]]]:
    if not items:
        return [], []
    labels = _DICT_COL_LABELS_RUS if lang == "rus" else _DICT_COL_LABELS_ENG
    keys: list[str] = []
    for row in items:
        for k in row.keys():
            if k not in keys:
                keys.append(k)
    header = [labels.get(k, k) for k in keys]
    body = [[str(row.get(k, "") or "") for k in keys] for row in items]
    return keys, [header, *body]


def _columnar_to_table(col_dict: dict[str, Any]) -> tuple[list[str], list[list[str]]]:
    headers = [str(k) for k, v in col_dict.items() if isinstance(v, list)]
    if not headers:
        return [], []
    n_rows = max((len(col_dict[h]) for h in headers), default=0)
    rows = [
        [str(col_dict[h][i]) if i < len(col_dict[h]) and col_dict[h][i] is not None else "" for h in headers]
        for i in range(n_rows)
    ]
    return headers, [headers, *rows]


def _extract_bilingual(
    rus: Any,
    eng: Any,
    rus_path: list[str | int],
    eng_path: list[str | int],
    base_path: list[str | int],
    label_keys: list[str],
    label_map: dict[str, tuple[str, str]],
) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    if rus is None and eng is None:
        return blocks

    lbl_rus, lbl_eng = _humanize_pair(label_keys, label_map)
    common = {
        "label": lbl_rus,
        "label_rus": lbl_rus,
        "label_eng": lbl_eng,
        "json_path": base_path,
        "rus_path": rus_path,
        "eng_path": eng_path,
    }

    if _is_2d_table(rus) or _is_2d_table(eng):
        blocks.append({
            **common,
            "kind": "table_bilingual",
            "table_format": "2d",
            "rus": rus if isinstance(rus, list) else [],
            "eng": eng if isinstance(eng, list) else [],
        })
    elif _is_flat_dict_list(rus) or _is_flat_dict_list(eng):
        r_keys, r_tbl = _dicts_to_table(rus, "rus") if _is_flat_dict_list(rus) else ([], [])
        e_keys, e_tbl = _dicts_to_table(eng, "eng") if _is_flat_dict_list(eng) else ([], [])
        blocks.append({
            **common,
            "kind": "table_bilingual",
            "table_format": "dict_list",
            "dict_keys_rus": r_keys,
            "dict_keys_eng": e_keys,
            "rus": r_tbl,
            "eng": e_tbl,
        })
    elif _is_columnar_table(rus) or _is_columnar_table(eng):
        r_cols, r_tbl = _columnar_to_table(rus) if _is_columnar_table(rus) else ([], [])
        e_cols, e_tbl = _columnar_to_table(eng) if _is_columnar_table(eng) else ([], [])
        blocks.append({
            **common,
            "kind": "table_bilingual",
            "table_format": "columnar",
            "col_keys_rus": r_cols,
            "col_keys_eng": e_cols,
            "rus": r_tbl,
            "eng": e_tbl,
        })
    elif isinstance(rus, dict) or isinstance(eng, dict):
        if _is_schema_dict_pair(rus, eng):
            r_dict = rus if isinstance(rus, dict) else {}
            e_dict = eng if isinstance(eng, dict) else {}
            for k in dict.fromkeys([*r_dict.keys(), *e_dict.keys()]):
                blocks.extend(
                    _extract_bilingual(
                        r_dict.get(k),
                        e_dict.get(k),
                        [*rus_path, k],
                        [*eng_path, k],
                        [*base_path, k],
                        [*label_keys, k],
                        label_map,
                    )
                )
        else:
            blocks.append({
                **common,
                "kind": "kv_bilingual",
                "rus": rus if isinstance(rus, dict) else {},
                "eng": eng if isinstance(eng, dict) else {},
            })
    elif isinstance(rus, list) or isinstance(eng, list):
        r_list = [str(x) for x in (rus or []) if x is not None]
        e_list = [str(x) for x in (eng or []) if x is not None]
        blocks.append({
            **common,
            "kind": "list_bilingual",
            "rus": r_list,
            "eng": e_list,
        })
    else:
        blocks.append({
            **common,
            "kind": "text_bilingual",
            "rus": "" if rus is None else str(rus),
            "eng": "" if eng is None else str(eng),
        })
    return blocks


def _extract_blocks(
    obj: Any,
    path: list[str | int],
    label_keys: list[str],
    label_map: dict[str, tuple[str, str]],
) -> list[dict[str, Any]]:
    blocks: list[dict[str, Any]] = []
    if obj is None:
        return blocks

    if isinstance(obj, dict):
        if obj.get("has_data") is False:
            return []
        if "rus" in obj or "eng" in obj:
            rus, eng = obj.get("rus"), obj.get("eng")
            blocks.extend(
                _extract_bilingual(
                    rus, eng, [*path, "rus"], [*path, "eng"], path, label_keys, label_map
                )
            )
            has_bi = bool(rus or eng)
            for k, v in obj.items():
                if k in ("rus", "eng", "has_data"):
                    continue
                if has_bi and isinstance(v, (bool, type(None))):
                    continue
                blocks.extend(_extract_blocks(v, [*path, k], [*label_keys, k], label_map))
            return blocks

        for k, v in obj.items():
            if k == "has_data":
                continue
            blocks.extend(_extract_blocks(v, [*path, k], [*label_keys, k], label_map))
        return blocks

    lbl_rus, lbl_eng = _humanize_pair(label_keys, label_map)
    if _is_2d_table(obj):
        blocks.append({
            "kind": "table_single",
            "table_format": "2d",
            "label": lbl_rus,
            "label_rus": lbl_rus,
            "label_eng": lbl_eng,
            "json_path": path,
            "rows": obj,
        })
    elif _is_flat_dict_list(obj):
        keys, tbl = _dicts_to_table(obj, "rus")
        blocks.append({
            "kind": "table_single",
            "table_format": "dict_list",
            "dict_keys": keys,
            "label": lbl_rus,
            "label_rus": lbl_rus,
            "label_eng": lbl_eng,
            "json_path": path,
            "rows": tbl,
        })
    elif isinstance(obj, list):
        if obj and all(isinstance(x, dict) for x in obj):
            for idx, item in enumerate(obj):
                p_name = item.get("part_name_rus") or item.get("part_name_eng") or f"#{idx + 1}"
                clean_item = {k: v for k, v in item.items() if k not in ("part_name_rus", "part_name_eng")}
                blocks.extend(_extract_blocks(clean_item, [*path, idx], [*label_keys, str(p_name)], label_map))
        else:
            blocks.append({
                "kind": "list_single",
                "label": lbl_rus,
                "label_rus": lbl_rus,
                "label_eng": lbl_eng,
                "json_path": path,
                "items": [str(x) for x in obj],
            })
    else:
        blocks.append({
            "kind": "text_single",
            "label": lbl_rus,
            "label_rus": lbl_rus,
            "label_eng": lbl_eng,
            "json_path": path,
            "text": str(obj),
        })
    return blocks


def build_readable_preview(
    resolved_context: dict[str, Any],
    *,
    doc_type: str = "",
    user_json: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Строит интерактивную структуру документа с json_path и двуязычными заголовками (А15, U10)."""
    eff_type = doc_type or str((resolved_context.get("metadata") or {}).get("type") or "")
    label_map = _build_schema_label_map(eff_type)
    user_keys = set((user_json or {}).keys())

    sections: list[dict[str, Any]] = []
    for key, val in resolved_context.items():
        if key in SKIP_ROOT_KEYS or val is None:
            continue
        if isinstance(val, dict) and val.get("has_data") is False:
            continue
        title_rus, title_eng = label_map.get(key, (_humanize_pair([key], label_map)))
        editable = key in user_keys

        if val is True:
            sections.append({
                "key": key,
                "title_rus": title_rus,
                "title_eng": title_eng,
                "editable": False,
                "blocks": [{
                    "kind": "text_bilingual",
                    "label": "",
                    "label_rus": "",
                    "label_eng": "",
                    "json_path": [key],
                    "rus_path": None,
                    "eng_path": None,
                    "rus": "Типовой раздел документа — формируется автоматически из реквизитов БД и шаблона.",
                    "eng": "Standard document section — generated automatically from PDM database and template.",
                }],
            })
            continue

        blocks = _extract_blocks(val, [key], [], label_map)
        if blocks or editable:
            sections.append({
                "key": key,
                "title_rus": title_rus,
                "title_eng": title_eng,
                "editable": editable,
                "blocks": blocks,
            })

    return {
        "doc_type": eff_type,
        "metadata": resolved_context.get("metadata") or {},
        "company": resolved_context.get("company") or {},
        "unit": resolved_context.get("unit") or {},
        "sections": sections,
        "schema": get_serialized_doc_schema(eff_type),
        "revision_history": resolved_context.get("revision_history") or [],
    }


# --- Контрактная валидация и локализация ошибок ---

class _MetadataContract(BaseModel):
    model_config = ConfigDict(extra="allow")
    document_name_rus: str = ""
    document_name_eng: str = ""
    document_designation: str = ""
    document_kks: str = ""
    master_title: str = ""
    language: str = ""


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
        out += f"[{part}]" if isinstance(part, int) else (f"{out}.{part}" if out else str(part))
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
    if not user_json or not loc:
        return None
    lines = json.dumps(user_json, ensure_ascii=False, indent=2).splitlines()
    search_from, depth, matched_any = 0, 0, False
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
    txt = json.dumps(val, ensure_ascii=False) if isinstance(val, (dict, list, str, bool, int, float)) else str(val)
    if len(txt) > 90:
        txt = txt[:87] + "..."
    return f"{type(val).__name__}: {txt}"


def _collect_validation_errors(exc: ValidationError, user_json: dict[str, Any]) -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for err in exc.errors():
        loc = tuple(err.get("loc") or ())
        err_type = str(err.get("type") or "")
        in_user = _exists_in_json(user_json, loc)
        hint = ""
        if loc and str(loc[0]) in _RESERVED_PDM_BLOCKS and in_user:
            hint = f'Блок "{loc[0]}" переопределяет реквизиты из БД Callidus — удалите его целиком.'
        items.append({
            "path": _format_loc(loc),
            "code": err_type,
            "message": _PYDANTIC_MSG_RU.get(err_type, str(err.get("msg") or "Ошибка схемы")),
            "received": _short_repr(err.get("input")),
            "in_user_json": in_user,
            "line": _locate_line_in_json(user_json, loc) if in_user else None,
            "hint": hint,
        })
    return items


def _validate_resolved_and_build(
    resolved_raw: dict[str, Any],
    spec: Any,
    raw_user_json: dict[str, Any],
) -> dict[str, Any]:
    errors: list[dict[str, Any]] = []
    seen_keys: set[tuple[str, str]] = set()

    def _add(new_items: list[dict[str, Any]]) -> None:
        for it in new_items:
            key = (it["path"], it["code"])
            if key not in seen_keys:
                seen_keys.add(key)
                errors.append(it)

    try:
        _BaseContextContract.model_validate(resolved_raw)
    except ValidationError as exc:
        _add(_collect_validation_errors(exc, raw_user_json))

    validated_data = resolved_raw
    if spec.schema_cls is not None:
        try:
            validated_data = spec.schema_cls.model_validate(resolved_raw).model_dump()
        except ValidationError as exc:
            _add(_collect_validation_errors(exc, raw_user_json))

    if not errors:
        try:
            spec.adapter_fn(copy.deepcopy(validated_data))
        except Exception as exc:
            _add([{
                "path": "root",
                "code": type(exc).__name__,
                "message": f"Ошибка адаптера документа ({spec.code}): {exc}",
                "received": "",
                "in_user_json": False,
                "line": None,
                "hint": "Проверьте соответствие ключей разделов схеме данного типа документа.",
            }])

    if errors:
        return {"valid": False, "errors": errors, "preview": None}

    return {
        "valid": True,
        "errors": [],
        "preview": build_readable_preview(validated_data, doc_type=spec.code, user_json=raw_user_json),
    }


def validate_and_build_preview(
    db: Session,
    document_id: int,
    version_id: int | None = None,
) -> dict[str, Any]:
    from app.services.context_assembler import ContextAssembler

    resolved_raw, spec, raw_user_json = ContextAssembler(db).build_raw_context(document_id, version_id)
    return _validate_resolved_and_build(resolved_raw, spec, raw_user_json)


def validate_and_build_draft_preview(
    db: Session,
    document_id: int,
    draft_json: dict[str, Any],
    version_id: int | None = None,
) -> dict[str, Any]:
    """
    Валидирует и строит предпросмотр из несохранённого чернового JSON (А15),
    используя актуальные реквизиты БД документа без записи в базу.
    """
    from app.services.context_assembler import ContextAssembler

    assembler = ContextAssembler(db)
    base_resolved, spec, _ = assembler.build_raw_context(document_id, version_id)

    # Пересобираем resolved_raw с подменой пользовательского контента на draft_json
    user_copy = copy.deepcopy(draft_json or {})
    user_copy.pop("metadata", None)
    user_copy.pop("company", None)
    user_copy.pop("unit", None)
    user_copy.pop("revision_history", None)

    draft_resolved: dict[str, Any] = {
        "metadata": base_resolved["metadata"],
        "company": base_resolved["company"],
        "unit": base_resolved["unit"],
        **user_copy,
        "revision_history": base_resolved.get("revision_history") or [],
    }
    doc = assembler._load_document(document_id)
    assembler._apply_doc_type_defaults(doc, draft_resolved, draft_resolved["unit"])
    return _validate_resolved_and_build(draft_resolved, spec, draft_json or {})
