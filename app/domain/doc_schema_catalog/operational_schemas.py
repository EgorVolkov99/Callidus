from __future__ import annotations

from app.domain.doc_schema_catalog.common import DocTypeSchema, FieldSpec, SectionSpec

_PASSPORT_SECTIONS = (
    SectionSpec(
        "passport_params", "Параметры паспорта", "Passport parameters", False, kind="flat_object",
        fields=(
            FieldSpec("product_name_2_rus", "Наименование (род. падеж, РУС)", "Product name (RUS gen.)", "scalar", False, default_rus="", example_rus="клапана запорного"),
            FieldSpec("product_name_2_eng", "Product name (ENG lower)", "Product name (ENG lower)", "scalar", False, default_rus="", example_rus="globe shut-off valve"),
            FieldSpec("warranty_text_rus", "Гарантийный срок (РУС)", "Warranty period (RUS)", "scalar", False, default_rus="", example_rus="24 месяца со дня ввода в эксплуатацию"),
            FieldSpec("warranty_text_eng", "Warranty period (ENG)", "Warranty period (ENG)", "scalar", False, default_rus="", example_rus="24 months from commissioning"),
            FieldSpec("manual_code", "Обозначение РЭ", "OM designation", "scalar", False, default_rus=""),
            FieldSpec("rr1_code", "Расчёт прочности (РР1)", "Strength calc (RR1)", "scalar", False, default_rus=""),
            FieldSpec("rr2_code", "Расчёт надёжности (РР2)", "Reliability calc (RR2)", "scalar", False, default_rus=""),
        ),
    ),
    SectionSpec(
        "basic_info", "1. Основные сведения об изделии", "1. Basic product information", True,
        kind="dict_list_bi", dict_keys=("name", "value"),
        example_rus=[{"name": "Наименование", "value": "..."}],
        example_eng=[{"name": "Item", "value": "..."}],
    ),
    SectionSpec(
        "technical_data", "2. Основные технические данные", "2. Main technical data", True,
        kind="kv_bi",
        example_rus={"Классификационные параметры оборудования АЭС": {"Класс безопасности по НП-001-15": "..."}},
        example_eng={"NPP equipment classification parameters": {"Safety class per НП-001-15": "..."}},
    ),
    SectionSpec(
        "main_parts", "3. Сведения об основных частях", "3. Main parts information", False,
        fields=(
            FieldSpec(
                "materials", "Сведения о материалах", "Materials", "columnar_bi", False,
                columns_rus=("Обозначение детали", "Наименование детали", "Количество деталей", "Марка материала, стандарт или ТУ", "№ сертификата", "Номер плавки"),
                columns_eng=("Designation", "Part Name", "Qty", "Material Grade, Standard", "Cert. No.", "Heat No."),
            ),
        ),
    ),
    SectionSpec(
        "approval_tests", "4. Приёмо-сдаточные испытания", "4. Results of approval tests", True,
        kind="columnar_bi",
        columns_rus=("Вид испытаний", "Среда испытательная", "Давление испытаний, МПа", "Температура испытаний, °C", "Результаты испытаний\nпо документации\nфактические:"),
        columns_eng=("Type of test", "Test medium", "Test pressure, MPa", "Test temperature, not less than, °C", "Test results\naccording to documentation\nactual:"),
    ),
    SectionSpec(
        "scope_of_delivery", "5. Комплектность", "5. Scope of delivery", True,
        fields=(
            FieldSpec(
                "units_set", "Комплект поставки изделия", "Unit delivery set", "columnar_bi", True,
                columns_rus=("Обозначение", "Наименование", "Серийный номер", "Код KKS", "Кол-во"),
                columns_eng=("Designation", "Description", "Serial No", "KKS code", "Qty"),
            ),
            FieldSpec(
                "document_set", "Сопроводительная документация", "Accompanying documentation", "columnar_bi", True,
                columns_rus=("Обозначение", "Наименование", "Кол-во", "Примечание"),
                columns_eng=("Designation", "Description", "Qty", "Note"),
            ),
        ),
    ),
)

_MANUAL_SECTIONS = (
    SectionSpec(
        "manual_params", "Параметры РЭ", "Manual parameters", False, kind="flat_object",
        fields=(
            FieldSpec("product_name_2_rus", "Наименование (род. падеж, РУС)", "Product name (RUS gen.)", "scalar", False, default_rus="", example_rus="клапанов запорных"),
            FieldSpec("product_name_2_eng", "Product name (ENG lower)", "Product name (ENG lower)", "scalar", False, default_rus="", example_rus="globe shut-off valves"),
        ),
    ),
    SectionSpec(
        "introduction", "Введение", "Introduction", True,
        fields=(
            FieldSpec("personnel", "Требования к персоналу", "Personnel requirements", "text_bi", True),
            FieldSpec("hazard", "Сведения об опасных воздействиях", "Hazard information", "text_bi", True),
        ),
    ),
    SectionSpec(
        "description_and_operation", "1. Описание и работа", "1. Description and operation", True,
        fields=(
            FieldSpec(
                "unit", "Описание изделия", "Product description", "scalar", True,
                default_rus={
                    "purpose": {
                        "rus": {"text": None, "product_name": "", "designation": "", "purpose": "", "application": "", "parameters": [], "dimensions": None, "operating_conditions": ""},
                        "eng": {"text": None, "product_name": "", "designation": "", "purpose": "", "application": "", "parameters": [], "dimensions": None, "operating_conditions": ""},
                    },
                    "specifications": {"rus": {}, "eng": {}},
                    "composition": {
                        "rus": {"text": None, "main_parts": [], "spare_parts_kits": "", "modifications_differences": None, "division_scheme_image": None},
                        "eng": {"text": None, "main_parts": [], "spare_parts_kits": "", "modifications_differences": None, "division_scheme_image": None},
                    },
                    "operation": {"rus": "", "eng": ""},
                    "tools": {"rus": {"text": None, "list": []}, "eng": {"text": None, "list": []}},
                    "marking_and_sealing": {"rus": "", "eng": ""},
                    "packaging": {"rus": "", "eng": ""},
                },
            ),
            FieldSpec("parts", "Составные части", "Product parts", "scalar", False, default_rus=None),
        ),
    ),
    SectionSpec(
        "usage", "2. Использование по назначению", "2. Intended use", True,
        fields=(
            FieldSpec("limitations", "Эксплуатационные ограничения", "Operating limitations", "object_bi", True, subfields=(
                FieldSpec("text", "Общий текст", "General text", "scalar", False, default_rus=None, default_eng=None),
                FieldSpec("limitations_list", "Перечень ограничений", "Limitations list", "dict_list_bi", False, dict_keys=("parameter", "value", "consequence")),
            )),
            FieldSpec("preparation", "Подготовка к использованию", "Preparation for use", "object_bi", True, subfields=(
                FieldSpec("text", "Общий текст", "General text", "scalar", False, default_rus=None, default_eng=None),
                FieldSpec("safety_measures", "Меры безопасности", "Safety measures", "text_bi", False),
                FieldSpec("visual_inspection", "Внешний осмотр", "Visual inspection", "text_bi", False),
                FieldSpec("turn_on_and_testing", "Включение и опробование", "Turn-on and testing", "text_bi", False),
                FieldSpec("troubleshooting", "Возможные неисправности", "Troubleshooting", "dict_list_bi", False, dict_keys=("problem", "action")),
            )),
            FieldSpec("operation", "Использование изделия", "Product operation", "object_bi", True, subfields=(
                FieldSpec("text", "Общий текст", "General text", "scalar", False, default_rus=None, default_eng=None),
                FieldSpec("personnel_actions", "Порядок действий персонала", "Personnel actions", "text_bi", False),
                FieldSpec("operability_control", "Контроль работоспособности", "Operability control", "text_bi", False),
                FieldSpec("operating_modes", "Режимы работы", "Operating modes", "text_bi", False),
                FieldSpec("safety_measures", "Меры безопасности", "Safety measures", "text_bi", False),
                FieldSpec("troubleshooting", "Неисправности при работе", "Troubleshooting", "dict_list_bi", False, dict_keys=("problem", "action")),
            )),
            FieldSpec("extreme_conditions", "Действия в экстремальных условиях", "Actions in extreme conditions", "object_bi", False, subfields=(
                FieldSpec("text", "Общий текст", "General text", "scalar", False, default_rus=None, default_eng=None),
                FieldSpec("fire_actions", "Действия при пожаре", "Fire actions", "text_bi", False),
                FieldSpec("system_failures", "Отказы систем", "System failures", "text_bi", False),
                FieldSpec("emergency_conditions", "Аварийные условия", "Emergency conditions", "text_bi", False),
                FieldSpec("evacuation", "Эвакуация", "Evacuation", "text_bi", False),
            )),
            FieldSpec("modified_product_features", "Особенности доработанного изделия", "Modified product features", "scalar", False, default_rus=None),
        ),
    ),
    SectionSpec(
        "maintenance", "3. Техническое обслуживание", "3. Maintenance", True,
        fields=(
            FieldSpec(
                "unit", "ТО изделия", "Product maintenance", "scalar", True,
                default_rus={
                    "general_instructions": {
                        "rus": {"text": None, "system_characteristics": "", "personnel_requirements": "", "item_requirements": "", "fuel_and_lubricants_list": []},
                        "eng": {"text": None, "system_characteristics": "", "personnel_requirements": "", "item_requirements": "", "fuel_and_lubricants_list": []},
                    },
                    "safety_measures": {"rus": "", "eng": ""},
                    "maintenance_procedure": {"rus": {"text": None, "procedure_table": []}, "eng": {"text": None, "procedure_table": []}},
                    "operability_check": {"rus": {"text": None, "check_table": [], "defectation_procedure": ""}, "eng": {"text": None, "check_table": [], "defectation_procedure": ""}},
                    "technical_inspection": {"rus": "", "eng": ""},
                    "preservation": {"rus": "", "eng": ""},
                },
            ),
            FieldSpec("parts", "ТО составных частей", "Parts maintenance", "scalar", False, default_rus=None),
        ),
    ),
    SectionSpec(
        "current_repair", "4. Текущий ремонт", "4. Current repair", True,
        fields=(
            FieldSpec(
                "unit", "Текущий ремонт изделия", "Product current repair", "scalar", True,
                default_rus={
                    "general_instructions": {
                        "rus": {"text": None, "repair_requirements": "", "methods": "", "personnel_qualifications": "", "diagnostic_capabilities": "", "specialized_repair_parts": ""},
                        "eng": {"text": None, "repair_requirements": "", "methods": "", "personnel_qualifications": "", "diagnostic_capabilities": "", "specialized_repair_parts": ""},
                    },
                    "safety_measures": {"rus": "", "eng": ""},
                },
            ),
            FieldSpec("parts", "Ремонт составных частей", "Parts repair", "scalar", False, default_rus=None),
        ),
    ),
    SectionSpec(
        "storage", "5. Хранение", "5. Storage", True, kind="flat_object",
        fields=(
            FieldSpec("rus", "Хранение (РУС)", "Storage (RUS)", "scalar", True, default_rus={"text": None, "storage_conditions": "", "max_storage_periods": "", "placement_and_removal_rules": "", "storage_works": None, "disposal_methods": None, "limited_shelf_life_parts": []}),
            FieldSpec("eng", "Storage (ENG)", "Storage (ENG)", "scalar", True, default_rus={"text": None, "storage_conditions": "", "max_storage_periods": "", "placement_and_removal_rules": "", "storage_works": None, "disposal_methods": None, "limited_shelf_life_parts": []}),
        ),
    ),
    SectionSpec(
        "transportation", "6. Транспортирование", "6. Transportation", True, kind="flat_object",
        fields=(
            FieldSpec("rus", "Транспортирование (РУС)", "Transportation (RUS)", "scalar", True, default_rus={"text": None, "requirements_and_conditions": "", "preparation": "", "fastening_methods": "", "loading_unloading": "", "transport_characteristics": {"mass": "", "dimensions": "", "center_of_gravity": ""}, "towing_and_evacuation": None}),
            FieldSpec("eng", "Transportation (ENG)", "Transportation (ENG)", "scalar", True, default_rus={"text": None, "requirements_and_conditions": "", "preparation": "", "fastening_methods": "", "loading_unloading": "", "transport_characteristics": {"mass": "", "dimensions": "", "center_of_gravity": ""}, "towing_and_evacuation": None}),
            FieldSpec("images", "Схемы", "Schemes", "scalar", False, default_rus={"fastening_scheme": None, "transport_scheme": None}),
        ),
    ),
    SectionSpec(
        "disposal", "7. Утилизация", "7. Disposal", True, kind="flat_object",
        fields=(
            FieldSpec("rus", "Утилизация (РУС)", "Disposal (RUS)", "scalar", True, default_rus={"text": None, "safety_measures": "", "preparation_and_dispatch": "", "calculated_disposed_parts": [], "operational_disposed_parts": None, "disposal_indicators": "", "hazardous_disposal_methods": None}),
            FieldSpec("eng", "Disposal (ENG)", "Disposal (ENG)", "scalar", True, default_rus={"text": None, "safety_measures": "", "preparation_and_dispatch": "", "calculated_disposed_parts": [], "operational_disposed_parts": None, "disposal_indicators": "", "hazardous_disposal_methods": None}),
        ),
    ),
)

_VE_SECTIONS = (
    SectionSpec(
        "ve_data", "Ведомость эксплуатационных документов (ВЭ)", "List of operational documents (VE)", True,
        fields=(
            FieldSpec(
                "general_docs", "Документация общая", "General documentation", "dict_list_bi", True,
                dict_keys=("designation", "name", "quantity", "copy_number", "location"),
                example_rus=[{"designation": "...", "name": "...", "quantity": "1", "copy_number": "1", "location": "В комплекте поставки"}],
                example_eng=[{"designation": "...", "name": "...", "quantity": "1", "copy_number": "1", "location": "In delivery set"}],
            ),
            FieldSpec("component_docs", "Документация на составные части", "Component documentation", "dict_list_bi", False, dict_keys=("designation", "name", "quantity", "copy_number", "location"), example_rus=[], example_eng=[]),
            FieldSpec("folders_list", "Перечень папок и футляров", "List of folders and cases", "dict_list_bi", False, dict_keys=("designation", "name", "quantity", "copy_number", "location"), example_rus=[], example_eng=[]),
        ),
    ),
)

OPERATIONAL_SCHEMAS: dict[str, DocTypeSchema] = {
    "passport": DocTypeSchema("passport", "ПС", "passport_rules.md", "passport_example.md", _PASSPORT_SECTIONS),
    "manual": DocTypeSchema("manual", "РЭ", "manual_rules.md", "manual_example.md", _MANUAL_SECTIONS),
    "ve": DocTypeSchema("ve", "ВЭ", "ve_rules.md", "ve_example.md", _VE_SECTIONS, auto_managed=True),
}
