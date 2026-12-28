from __future__ import annotations

import copy
from typing import Any

# Строго 6 кросс-документных модулей изделия (используются в 2+ типах ЭД/РД).
# Узкоспецифичные разделы одного документа (ПСИ паспорта, хранение/транспорт/утилизация РЭ,
# автосинхронизируемые ВРК/ВЭ) намеренно остаются внутри конкретных документов.

SHARED_MODULE_KEYS: tuple[str, ...] = (
    "identity",
    "technical_data",
    "materials",
    "spare_parts",
    "repair_materials",
    "tools",
)

TECH_GROUP_PRESETS: tuple[dict[str, Any], ...] = (
    {
        "rus": "Классификационные параметры оборудования АЭС",
        "eng": "NPP equipment classification parameters",
        "params": [
            ("Класс безопасности по НП-001-15", "Safety class per НП-001-15"),
            ("Группа оборудования по ПНАЭ Г-7-008-89 / НП-068-05", "Equipment group per ПНАЭ Г-7-008-89 / НП-068-05"),
            ("Категория сейсмостойкости по НП-031-01", "Seismic category per НП-031-01"),
            ("Категория обеспечения качества", "Quality assurance category"),
        ],
    },
    {
        "rus": "Основные рабочие параметры",
        "eng": "Basic operating parameters",
        "params": [
            ("Рабочая среда", "Working medium"),
            ("Условный проход DN, мм", "Nominal diameter DN, mm"),
            ("Расчётное давление Pp, МПа", "Design pressure Pp, MPa"),
            ("Расчётная температура Tp, °С", "Design temperature Tp, °C"),
            ("Тип привода", "Actuator type"),
        ],
    },
    {
        "rus": "Параметры окружающей среды",
        "eng": "Environmental parameters",
        "params": [
            ("Климатическое исполнение по ГОСТ 15150-69", "Climatic execution per ГОСТ 15150-69"),
        ],
    },
    {
        "rus": "Массогабаритные и присоединительные характеристики",
        "eng": "Dimensions, weight and connection",
        "params": [
            ("Масса (сухая / с рабочей средой), кг", "Mass (dry / with medium), kg"),
            ("Присоединение к трубопроводу", "End connection"),
            ("Размер присоединяемого трубопровода, мм", "Connecting pipe size, mm"),
        ],
    },
    {
        "rus": "Показатели надёжности",
        "eng": "Reliability parameters",
        "params": [
            ("Назначенный срок службы, лет", "Assigned service life, years"),
            ("Назначенный ресурс, циклов", "Assigned resource, cycles"),
        ],
    },
)

MATERIAL_CONTROL_COLUMN_PRESETS: tuple[dict[str, str], ...] = (
    {"rus": "Определение химического состава", "eng": "Chemical composition analysis"},
    {"rus": "Испытание на растяжение при норм. температуре", "eng": "Tensile testing at room temperature"},
    {"rus": "Испытание на ударный изгиб", "eng": "Impact testing"},
    {"rus": "Капиллярный контроль (ПВК)", "eng": "Liquid penetrant testing (PT)"},
    {"rus": "Ультразвуковой контроль (УЗК)", "eng": "Ultrasonic testing (UT)"},
    {"rus": "Радиографический контроль (РК)", "eng": "Radiographic testing (RT)"},
    {"rus": "Измерение твёрдости", "eng": "Hardness measurement"},
)

EQUIPMENT_MODULE_CATALOG: tuple[dict[str, Any], ...] = (
    {
        "key": "identity",
        "title_rus": "Общие сведения и падежи",
        "title_eng": "General identity and grammar forms",
        "used_in": ["ПС", "РЭ", "ТК", "РК", "ВЭ"],
        "kind": "identity_form",
        "description": "Родительный падеж наименования, назначение, шифр ТЗ, гарантия и ссылки на расчёты РР1/РР2.",
        "fields": [
            {"key": "product_name_2", "kind": "bi_text", "label_rus": "Наименование (род. падеж)", "label_eng": "Name (lowercase)"},
            {"key": "purpose", "kind": "bi_textarea", "label_rus": "Назначение изделия", "label_eng": "Purpose"},
            {"key": "warranty_text", "kind": "bi_text", "label_rus": "Гарантийный срок", "label_eng": "Warranty period"},
            {"key": "tz_doc", "kind": "scalar", "label_rus": "Документ на изготовление и поставку (ТЗ)", "label_eng": "Technical specification (TZ)"},
            {"key": "rr1_code", "kind": "scalar", "label_rus": "Расчёт на прочность / сейсмостойкость (РР1)", "label_eng": "Strength calc (RR1)"},
            {"key": "rr2_code", "kind": "scalar", "label_rus": "Расчёт на надёжность (РР2)", "label_eng": "Reliability calc (RR2)"},
            {"key": "license_info", "kind": "bi_text", "label_rus": "Информация о лицензии", "label_eng": "License information"},
        ],
        "empty_value": {
            "product_name_2": {"rus": "", "eng": ""},
            "purpose": {"rus": "", "eng": ""},
            "warranty_text": {"rus": "", "eng": ""},
            "tz_doc": "",
            "rr1_code": "",
            "rr2_code": "",
            "license_info": {"rus": "—", "eng": "—"},
        },
    },
    {
        "key": "technical_data",
        "title_rus": "Технические характеристики",
        "title_eng": "Technical specifications",
        "used_in": ["ПС", "РЭ", "ТК", "РК", "ТОиР"],
        "kind": "grouped_kv_bi",
        "description": "Группированные параметры АЭС, рабочие режимы, масса, присоединения и надёжность.",
        "group_presets": list(TECH_GROUP_PRESETS),
        "empty_value": {
            "rus": {
                "Основные рабочие параметры": {
                    "Рабочая среда": "",
                    "Условный проход DN, мм": "",
                    "Расчётное давление Pp, МПа": "",
                    "Расчётная температура Tp, °С": "",
                }
            },
            "eng": {
                "Basic operating parameters": {
                    "Working medium": "",
                    "Nominal diameter DN, mm": "",
                    "Design pressure Pp, MPa": "",
                    "Design temperature Tp, °C": "",
                }
            },
        },
    },
    {
        "key": "materials",
        "title_rus": "Составные части и материалы деталей",
        "title_eng": "Main parts and materials",
        "used_in": ["ПС", "РЭ", "ТК", "РК", "КТТД"],
        "kind": "columnar_bi",
        "description": "Перечень основных деталей по СБ, марки сталей и стандартные колонки контроля металла.",
        "control_column_presets": list(MATERIAL_CONTROL_COLUMN_PRESETS),
        "empty_value": {
            "rus": {
                "Обозначение детали": [""],
                "Наименование детали": [""],
                "Количество деталей": ["1"],
                "Марка материала, стандарт или ТУ": [""],
                "№ сертификата": [""],
                "Номер плавки": [""],
            },
            "eng": {
                "Designation": [""],
                "Part Name": [""],
                "Qty": ["1"],
                "Material Grade, Standard": [""],
                "Cert. No.": [""],
                "Heat No.": [""],
            },
        },
    },
    {
        "key": "spare_parts",
        "title_rus": "Запасные части (ЗИП)",
        "title_eng": "Spare parts",
        "used_in": ["ЗИК/ЗИС", "ЗК/ЗС", "КТТД", "ТОиР", "РЭ"],
        "kind": "dict_list_bi",
        "description": "Детали и комплекты уплотнений, подлежащие замене при ТО и ремонте.",
        "columns": [
            {"key": "designation", "label_rus": "Обозначение", "label_eng": "Designation"},
            {"key": "name", "label_rus": "Наименование", "label_eng": "Part Name"},
            {"key": "quantity", "label_rus": "Кол-во / норма", "label_eng": "Qty / Rate"},
            {"key": "note", "label_rus": "Примечание", "label_eng": "Note"},
        ],
        "empty_value": {
            "rus": [{"designation": "", "name": "", "quantity": "1", "note": ""}],
            "eng": [{"designation": "", "name": "", "quantity": "1", "note": ""}],
        },
    },
    {
        "key": "repair_materials",
        "title_rus": "Расходные и вспомогательные материалы",
        "title_eng": "Consumable and auxiliary materials",
        "used_in": ["МК/МС", "ЗИК/ЗИС", "РЭ", "КТТД", "ТОиР"],
        "kind": "dict_list_bi",
        "description": "Смазки, промывочные жидкости, ветошь, притирочные пасты, консервационные масла.",
        "columns": [
            {"key": "designation", "label_rus": "ГОСТ / ТУ", "label_eng": "Standard"},
            {"key": "name", "label_rus": "Наименование", "label_eng": "Material Name"},
            {"key": "rate", "label_rus": "Норма расхода", "label_eng": "Rate / Qty"},
            {"key": "note", "label_rus": "Примечание", "label_eng": "Note"},
        ],
        "empty_value": {
            "rus": [{"designation": "", "name": "", "rate": "", "note": ""}],
            "eng": [{"designation": "", "name": "", "rate": "", "note": ""}],
        },
    },
    {
        "key": "tools",
        "title_rus": "Инструмент, СИ и принадлежности",
        "title_eng": "Tools, measuring instruments and accessories",
        "used_in": ["РЭ", "ЗИК/ЗИС", "КТТД", "ТОиР"],
        "kind": "dict_list_bi",
        "description": "Инструмент и средства измерений для монтажа, ТО и ремонта изделия.",
        "columns": [
            {"key": "designation", "label_rus": "Обозначение / ГОСТ", "label_eng": "Standard / Code"},
            {"key": "name", "label_rus": "Наименование", "label_eng": "Tool Name"},
            {"key": "quantity", "label_rus": "Кол-во", "label_eng": "Qty"},
            {"key": "purpose", "label_rus": "Назначение", "label_eng": "Purpose"},
            {"key": "specifications", "label_rus": "Характеристики", "label_eng": "Specs"},
            {"key": "note", "label_rus": "Примечание", "label_eng": "Note"},
        ],
        "empty_value": {
            "rus": [{"designation": "", "name": "", "quantity": "1", "purpose": "", "specifications": "", "note": ""}],
            "eng": [{"designation": "", "name": "", "quantity": "1", "purpose": "", "specifications": "", "note": ""}],
        },
    },
)

MODULE_BY_KEY: dict[str, dict[str, Any]] = {m["key"]: m for m in EQUIPMENT_MODULE_CATALOG}


def get_equipment_schema_catalog() -> dict[str, Any]:
    """Возвращает сериализуемое описание 6 кросс-документных модулей для UI и валидации."""
    return {
        "schema_version": "equipment-modules-v1",
        "module_keys": list(SHARED_MODULE_KEYS),
        "modules": copy.deepcopy(list(EQUIPMENT_MODULE_CATALOG)),
    }


def build_empty_equipment_module(module_key: str) -> dict[str, Any]:
    spec = MODULE_BY_KEY.get(module_key)
    if not spec:
        raise ValueError(f"Неизвестный модуль изделия: '{module_key}'.")
    return copy.deepcopy(spec["empty_value"])


def is_module_data_non_empty(module_key: str, data: Any) -> bool:
    """Проверяет, содержит ли блок осмысленные (непустые) значения."""
    if not isinstance(data, dict) or not data:
        return False
    if module_key == "identity":
        for v in data.values():
            if isinstance(v, dict) and any(str(x or "").strip() not in ("", "—") for x in v.values()):
                return True
            if isinstance(v, str) and v.strip() not in ("", "—"):
                return True
        return False
    if module_key == "technical_data":
        for side in ("rus", "eng"):
            groups = data.get(side)
            if isinstance(groups, dict):
                for grp in groups.values():
                    if isinstance(grp, dict) and any(str(v or "").strip() for v in grp.values()):
                        return True
        return False
    if module_key == "materials":
        for side in ("rus", "eng"):
            cols = data.get(side)
            if isinstance(cols, dict):
                for arr in cols.values():
                    if isinstance(arr, list) and any(str(v or "").strip() for v in arr):
                        return True
        return False
    if module_key in ("spare_parts", "repair_materials", "tools"):
        for side in ("rus", "eng"):
            rows = data.get(side)
            if isinstance(rows, list):
                for row in rows:
                    if isinstance(row, dict) and any(str(v or "").strip() for v in row.values()):
                        return True
        return False
    return True
