from __future__ import annotations

from app.domain.doc_schema_catalog.common import DocTypeSchema, FieldSpec, SectionSpec

_TK_SECTIONS = (
    SectionSpec(
        "tk_introduction", "1. Вводная часть (ТУ)", "1. Introduction", True,
        fields=(
            FieldSpec("sphere_of_action", "Область распространения", "Sphere of action", "text_bi", True),
            FieldSpec("general_info", "Общие сведения", "General information", "text_bi", True),
            FieldSpec("design_variants", "Варианты исполнения", "Design variants", "text_bi", False),
            FieldSpec(
                "documents_list", "Перечень документов", "List of documents", "table_2d_bi", False,
                columns_rus=("Наименование документа", "Обозначение документа", "Номер пункта"),
                columns_eng=("Document title", "Designation", "Clause number"),
            ),
            FieldSpec("abbreviations", "Сокращения и обозначения", "Abbreviations", "text_bi", False),
        ),
    ),
    SectionSpec(
        "tk_technical_requirements", "2. Технические требования", "2. Technical requirements", True,
        fields=(
            FieldSpec(
                "otu_designation", "Обозначение ОТТ / НД", "General technical requirements", "text_bi", False,
                example_rus="НП-068-05 и СТО 1.1.1.01.003.1075-2015",
                example_eng="НП-068-05 and СТО 1.1.1.01.003.1075-2015",
            ),
            FieldSpec("defects", "Характерные дефекты", "Typical defects", "text_bi", True),
            FieldSpec("safety_reqs", "Требования безопасности", "Safety requirements", "text_bi", True),
            FieldSpec("decontamination", "Дезактивация", "Decontamination", "text_bi", False),
            FieldSpec("disassembly_assembly_stages", "Этапы разборки и сборки", "Disassembly and assembly stages", "text_bi", True),
            FieldSpec("special_disassembly_reqs", "Особые требования при разборке", "Special disassembly requirements", "text_bi", False),
            FieldSpec("protection_reqs", "Защита полостей и поверхностей", "Protection requirements", "text_bi", False),
            FieldSpec("cleaning_reqs", "Очистка и промывка", "Cleaning requirements", "text_bi", False),
            FieldSpec(
                "defectation_card_data", "Карта дефектации", "Defectation chart", "table_2d_bi", False,
                columns_rus=("Код", "Возможный дефект", "Метод контроля", "Средство контроля", "Метод ремонта", "Требования после ремонта"),
                columns_eng=("Code", "Possible defect", "Inspection method", "Inspection tool", "Repair method", "Post-repair requirements"),
            ),
            FieldSpec(
                "replaced_parts_data", "Обязательно заменяемые детали", "Mandatory replaced parts", "table_2d_bi", False,
                columns_rus=("СБ", "Поз.", "Наименование детали", "Обозначение", "Кол-во"),
                columns_eng=("Assembly drawing", "Pos.", "Part name", "Designation", "Qty"),
            ),
            FieldSpec("assembly_prep", "Подготовка к сборке", "Assembly preparation", "text_bi", False),
            FieldSpec("incoming_control", "Входной контроль", "Incoming inspection", "text_bi", False),
            FieldSpec(
                "clearances_data", "Нормы зазоров и натягов", "Clearance and interference norms", "table_2d_bi", False,
                columns_rus=("СБ", "Позиции", "Сопряжение", "Ном. размер", "Допуски", "Зазор по КД", "Зазор после ремонта"),
                columns_eng=("Assembly drawing", "Positions", "Mating", "Nominal size", "Tolerances", "Design clearance", "Post-repair clearance"),
            ),
            FieldSpec("locking_reqs", "Стопорение крепежа", "Fastener locking", "text_bi", False),
            FieldSpec(
                "torques_data", "Моменты затяжки", "Tightening torques", "table_2d_bi", False,
                columns_rus=("СБ", "Соединение", "Крепёж", "Момент, Н·м", "Примечание"),
                columns_eng=("Assembly drawing", "Joint", "Fasteners", "Torque, N·m", "Note"),
            ),
            FieldSpec(
                "materials_data", "Материалы и заменители", "Materials and substitutes", "table_2d_bi", False,
                columns_rus=("СБ", "Поз.", "Наименование", "Материал по КД", "Заменитель"),
                columns_eng=("Assembly drawing", "Pos.", "Name", "Design material", "Substitute"),
            ),
            FieldSpec("adjustment", "Регулирование и настройка", "Adjustment", "text_bi", False),
            FieldSpec(
                "measuring_instruments_data", "Средства измерений", "Measuring instruments", "table_2d_bi", False,
                columns_rus=("Наименование и НД средства измерений", "Пункты ТУ"),
                columns_eng=("Measuring instrument name and standard", "TS clauses"),
            ),
        ),
    ),
    SectionSpec(
        "tk_repair_cycle", "3. Ремонтный цикл", "3. Repair cycle", False,
        fields=(
            FieldSpec("additional_info", "Общие положения", "Additional info", "text_bi", False),
            FieldSpec("cycle_structure_data", "Структура цикла", "Cycle structure", "table_2d_bi", False, ("Год", "Вид ТОиР"), ("Year", "Category")),
            FieldSpec("scope_of_work_data", "Объём работ", "Scope of work", "table_2d_bi", False, ("Состав работ", "Документация", "Периодичность"), ("Scope of work", "Documentation", "Periodicity")),
        ),
    ),
    SectionSpec(
        "tk_special_requirements", "4. Специальные требования", "4. Special requirements", False,
        fields=(FieldSpec("indicators_norms", "Показатели и нормы", "Indicators and norms", "text_bi", False),),
    ),
    SectionSpec(
        "tk_quality_control", "5. Контроль качества", "5. Quality control", False,
        fields=(
            FieldSpec("control_reqs", "Требования контроля", "Control requirements", "text_bi", False),
            FieldSpec("checks", "Перечень проверок", "List of checks", "list_bi", False),
            FieldSpec("quality_indicators", "Показатели качества", "Quality indicators", "text_bi", False),
        ),
    ),
    SectionSpec(
        "tk_testing_and_acceptance", "6. Испытания и приёмка", "6. Testing and acceptance", False,
        fields=(
            FieldSpec("mandatory_tests_list", "Обязательные испытания", "Mandatory tests", "list_bi", False),
            FieldSpec("testing_instructions", "Указания по испытаниям", "Testing instructions", "text_bi", False),
            FieldSpec("tooling_reqs", "Стенды и оснастка", "Tooling requirements", "text_bi", False),
            FieldSpec("acceptance_criteria", "Критерии приёмки", "Acceptance criteria", "text_bi", False),
            FieldSpec("post_test_works", "Работы после испытаний", "Post-test works", "list_bi", False),
            FieldSpec("results_registration", "Оформление результатов", "Results registration", "text_bi", False),
            FieldSpec("acceptance_rules", "Правила приёмки", "Acceptance rules", "text_bi", False),
        ),
    ),
    SectionSpec(
        "tk_coatings_and_lubrication", "7. Покрытия и смазка", "7. Coatings and lubrication", False,
        fields=(
            FieldSpec("defectation_restoration", "Восстановление покрытий", "Coatings restoration", "text_bi", False),
            FieldSpec("lubrication", "Смазка", "Lubrication", "text_bi", False),
            FieldSpec("materials", "Материалы", "Materials", "text_bi", False),
        ),
    ),
    SectionSpec("tk_completeness", "8. Комплектность", "8. Completeness", False, kind="text_bi"),
    SectionSpec(
        "tk_marking_and_packaging", "9. Маркировка и упаковка", "9. Marking and packaging", False,
        fields=(
            FieldSpec("marking_restoration", "Восстановление маркировки", "Marking restoration", "text_bi", False),
            FieldSpec("container_marking", "Маркировка тары", "Container marking", "text_bi", False),
            FieldSpec("preservation", "Консервация", "Preservation", "text_bi", False),
            FieldSpec("preservation_materials", "Консервационные материалы", "Preservation materials", "text_bi", False),
            FieldSpec("packaging_methods", "Способы упаковки", "Packaging methods", "text_bi", False),
            FieldSpec("transportation", "Транспортирование", "Transportation", "text_bi", False),
            FieldSpec("storage_conditions", "Условия хранения", "Storage conditions", "text_bi", False),
        ),
    ),
    SectionSpec(
        "tk_warranties", "10. Гарантии", "10. Warranties", True,
        fields=(FieldSpec("warranty_period", "Гарантийный срок", "Warranty period", "text_bi", True),),
    ),
)

_TOIR_SECTIONS = (
    SectionSpec("toir_vd", "Ведомость документов (ВД)", "List of documents (VD)", True, fields=(
        FieldSpec("vd_data", "Таблица ВД", "VD table", "table_2d_bi", True, ("Обозначение документа", "Наименование документа", "Листов"), ("Document designation", "Document title", "Sheets")),
    )),
    SectionSpec("toir_op", "Общие положения (ОП)", "General provisions (OP)", True, fields=(
        FieldSpec("equipment_description", "Описание оборудования", "Equipment description", "text_bi", True),
        FieldSpec("associated_documents", "Связанные документы", "Associated documents", "list_bi", False),
        FieldSpec("execution_rules", "Правила выполнения ТОиР", "Execution rules", "list_bi", False),
        FieldSpec("abbreviations", "Сокращения", "Abbreviations", "list_bi", False),
    )),
    SectionSpec("toir_ksc", "Карта структуры цикла ТОиР (КСЦ)", "Repair cycle structure chart (KSC)", True, fields=(
        FieldSpec("cycle_scheme", "Схема цикла", "Cycle scheme", "text_bi", True),
        FieldSpec("notes", "Примечания", "Notes", "text_bi", False),
        FieldSpec("ksc_data", "Таблица КСЦ", "KSC table", "table_2d_bi", True, ("Год", "Вид ТОиР", "Условие"), ("Year", "Category", "Condition")),
    )),
    SectionSpec("toir_ko", "Карта технического обслуживания (КО)", "Maintenance chart (KO)", True, fields=(
        FieldSpec("ko_data", "Таблица КО", "KO table", "table_2d_bi", True, ("Наименование и объём работ по ТО", "Обозначение НД/КД/РЭ", "Примечания"), ("Maintenance work description", "Standard / KD / OM", "Notes")),
    )),
    SectionSpec("toir_vr", "Ведомость объёма работ (ВР)", "Scope of work (VR)", True, fields=(
        FieldSpec("vr_data", "Таблица ВР", "VR table", "table_2d_bi", True, ("Категория ремонта и объём работ", "Обозначение ТК/КТТД", "Примечания"), ("Repair category and scope", "TS / KTTD designation", "Notes")),
    )),
)

_KTTD_SECTIONS = (
    SectionSpec("kttd_vtd", "Ведомость технологических документов (ВТД)", "List of technological documents (VTD)", True, fields=(
        FieldSpec("vtd_data", "Таблица ВТД", "VTD table", "table_2d_bi", True, ("Обозначение документа", "Наименование документа", "Листов"), ("Document designation", "Document title", "Sheets")),
    )),
    SectionSpec("kttd_kti", "Карта технической информации (КТИ)", "Technical information chart (KTI)", True, fields=(
        FieldSpec("normative_docs", "Нормативные документы", "Normative documents", "list_bi", False),
        FieldSpec("abbreviations", "Сокращения", "Abbreviations", "list_bi", False),
        FieldSpec("general_requirements", "Общие требования", "General requirements", "text_bi", True),
        FieldSpec("personnel_requirements", "Требования к персоналу", "Personnel requirements", "text_bi", False),
        FieldSpec("tooling_requirements", "Оснастка и инструмент", "Tooling requirements", "text_bi", False),
        FieldSpec("material_requirements", "Материалы", "Material requirements", "text_bi", False),
        FieldSpec("safety_requirements", "Требования безопасности", "Safety requirements", "text_bi", False),
        FieldSpec("labor_protection", "Охрана труда", "Labor protection", "text_bi", False),
        FieldSpec("preparatory_works", "Подготовительные работы", "Preparatory works", "text_bi", False),
        FieldSpec("post_repair_checks", "Послеремонтные проверки", "Post-repair checks", "text_bi", False),
        FieldSpec("executive_documents", "Исполнительная документация", "Executive documents", "text_bi", False),
    )),
    SectionSpec("kttd_kttp", "Карта типового техпроцесса (КТТП)", "Typical technological process chart (KTTP)", True, fields=(
        FieldSpec("kttp_data", "Таблица КТТП", "KTTP table", "table_2d_bi", True, ("Операция", "Переходы", "Оснастка и материалы", "Исполнители и трудоёмкость"), ("Operation", "Steps", "Tooling & materials", "Personnel & labor")),
    )),
    SectionSpec("kttd_vd", "Ведомость дефектов (ВД)", "Defect list (VD)", True, fields=(
        FieldSpec("vd_data", "Таблица ВД", "VD table", "table_2d_bi", True, ("Деталь / СЕ", "Дефект", "Допуск", "Контроль", "Способ устранения"), ("Part / assembly", "Defect", "Limit", "Inspection", "Remedy")),
    )),
    SectionSpec("kttd_vok", "Ведомость операций контроля (ВОК)", "List of control operations (VOK)", True, fields=(
        FieldSpec("vok_data", "Таблица ВОК", "VOK table", "table_2d_bi", True, ("Операция контроля", "НД / ТК", "Объём", "Средство контроля", "Кол-во"), ("Control operation", "Standard", "Volume", "Tool", "Qty")),
    )),
    SectionSpec("kttd_kk", "Комплектовочная карта (КК)", "Picking list (KK)", False, fields=(
        FieldSpec("kk_data", "Таблица КК", "KK table", "table_2d_bi", False, ("Наименование", "На 1 изд.", "Ед. изм.", "Кол-во"), ("Name", "Per unit", "Unit", "Qty")),
    )),
    SectionSpec("kttd_vo", "Ведомость оснастки (ВО)", "Tooling list (VO)", True, fields=(
        FieldSpec("vo_data", "Таблица ВО", "VO table", "table_2d_bi", True, ("Наименование и марка", "Ед. изм.", "Кол-во"), ("Tooling name & grade", "Unit", "Qty")),
    )),
    SectionSpec("kttd_vm", "Ведомость материалов (ВМ)", "Bill of materials (VM)", True, fields=(
        FieldSpec("vm_data", "Таблица ВМ", "VM table", "table_2d_bi", True, ("Наименование и марка", "Ед. изм.", "Норма"), ("Material name & grade", "Unit", "Norm")),
    )),
)

_RK_SECTIONS = (
    SectionSpec("repair_introduction", "Введение", "Introduction", True, fields=(
        FieldSpec("purpose_and_usage", "Назначение и порядок пользования", "Purpose and usage", "text_bi", True),
        FieldSpec("customer_reqs", "Требования заказчика", "Customer requirements", "text_bi", False),
        FieldSpec("associated_docs", "Связанные документы", "Associated documents", "text_bi", False),
        FieldSpec("abbreviations", "Условные обозначения и сокращения", "Abbreviations", "text_bi", False),
        FieldSpec("repair_object_characteristics", "Характеристика объекта ремонта", "Repair object characteristics", "text_bi", False),
        FieldSpec("design_differences", "Конструктивные различия", "Design differences", "text_bi", False),
    )),
    SectionSpec("repair_organization", "1. Организация ремонта", "1. Organization of repair", True, fields=(
        FieldSpec("general_instructions", "1.1. Указания по организации ремонта", "1.1. General instructions", "text_bi", True),
        FieldSpec("defectation_instructions", "1.2. Организация дефектации", "1.2. Defectation instructions", "text_bi", False),
        FieldSpec("standard_repair_methods", "1.3. Схемы и методики типового ремонта", "1.3. Standard repair methods", "text_bi", False),
        FieldSpec("technical_measures", "1.4. Технические мероприятия", "1.4. Technical measures", "text_bi", False),
        FieldSpec("equipment_flat_rus", "Таблица 1.1 — Оснащение (РУС)", "Table 1.1 — Equipment (RUS)", "table_2d_flat", False, ("Наименование и назначение", "Обозначение / ГОСТ", "Характеристика", "Примечание")),
        FieldSpec("equipment_flat_eng", "Table 1.1 — Equipment (ENG)", "Table 1.1 — Equipment (ENG)", "table_2d_flat", False, ("Name and purpose", "Designation / standard", "Specification", "Note")),
    )),
    SectionSpec("repair_safety", "2. Меры безопасности", "2. Safety measures", True, fields=(
        FieldSpec("general_safety", "Общие требования безопасности", "General safety", "text_bi", True),
        FieldSpec("chemical_safety", "Химическая безопасность", "Chemical safety", "text_bi", False),
        FieldSpec("equipment_safety", "Безопасность средств оснащения", "Equipment safety", "text_bi", False),
        FieldSpec("hazard_localization", "Локализация опасных факторов", "Hazard localization", "text_bi", False),
    )),
    SectionSpec("repair_requirements", "3. Требования на ремонт", "3. Repair requirements", True, fields=(
        FieldSpec("incoming_requirements", "3.1. Отправляемые в ремонт изделия", "3.1. Incoming requirements", "text_bi", True),
        FieldSpec("repaired_requirements", "3.2. Отремонтированные изделия", "3.2. Repaired requirements", "text_bi", True),
        FieldSpec("acceptance_and_storage", "3.3. Приёмка и хранение ремфонда", "3.3. Acceptance and storage", "text_bi", False),
        FieldSpec("dismantling_and_disassembly", "3.4. Демонтаж и разборка", "3.4. Dismantling and disassembly", "text_bi", False),
        FieldSpec("defectation", "3.5. Требования на дефектацию", "3.5. Defectation requirements", "text_bi", False),
        FieldSpec("troubleshooting", "3.6. Выявление последствий отказов", "3.6. Troubleshooting", "text_bi", False),
        FieldSpec("clearances_flat_rus", "Таблица 3.1 — Зазоры и натяги (РУС)", "Table 3.1 — Clearances (RUS)", "table_2d_flat", False, ("Обозначение сопряжения", "Позиции", "Размер по чертежу", "Предельный зазор / натяг")),
        FieldSpec("clearances_flat_eng", "Table 3.1 — Clearances (ENG)", "Table 3.1 — Clearances (ENG)", "table_2d_flat", False, ("Mating designation", "Positions", "Drawing dimension", "Permissible clearance / interference")),
        FieldSpec("torques_flat_rus", "Таблица 3.2 — Моменты затяжки (РУС)", "Table 3.2 — Torques (RUS)", "table_2d_flat", False, ("Обозначение соединения", "Позиция", "Момент затяжки, Н·м", "Примечание")),
        FieldSpec("torques_flat_eng", "Table 3.2 — Torques (ENG)", "Table 3.2 — Torques (ENG)", "table_2d_flat", False, ("Joint designation", "Position", "Tightening torque, N·m", "Note")),
    )),
    SectionSpec("repair_process", "4. Ремонт", "4. Repair", True, fields=(
        FieldSpec("general_info", "4.1. Общие сведения", "4.1. General info", "text_bi", True),
        FieldSpec("repair_methods", "4.2. Методы ремонта", "4.2. Repair methods", "text_bi", True),
        FieldSpec("manufactured_parts", "4.3. Изготавливаемые детали", "4.3. Manufactured parts", "text_bi", False),
        FieldSpec("coatings_and_finishing", "4.4. Защитные покрытия и отделка", "4.4. Coatings and finishing", "text_bi", False),
    )),
    SectionSpec("repair_replacement", "5. Замена составных частей, доработка", "5. Replacement and modification", False, fields=(
        FieldSpec("replacement", "5.1. Замена составных частей", "5.1. Replacement", "text_bi", False),
        FieldSpec("modification", "5.2. Доработка", "5.2. Modification", "text_bi", False),
    )),
    SectionSpec("repair_assembly", "6. Сборка, проверка, регулирование", "6. Assembly, inspection, adjustment", True, fields=(
        FieldSpec("assembly_rules", "6.1. Правила сборки", "6.1. Assembly rules", "text_bi", True),
        FieldSpec("quality_control", "6.2. Проверка качества сборки", "6.2. Quality control", "text_bi", False),
        FieldSpec("adjustment_and_testing", "6.3. Регулирование (настройка)", "6.3. Adjustment", "text_bi", False),
    )),
    SectionSpec("repair_testing", "7. Испытания, проверка и приёмка", "7. Testing, inspection and acceptance", True, fields=(
        FieldSpec("inspections_and_acceptance", "7.1. Обязательные проверки", "7.1. Mandatory inspections", "text_bi", True),
        FieldSpec("testing_procedure", "7.2. Порядок испытаний", "7.2. Testing procedure", "text_bi", True),
        FieldSpec("results_and_final_works", "7.3. Оформление результатов", "7.3. Results and final works", "text_bi", False),
    )),
    SectionSpec("repair_installation", "8. Монтаж и испытания на объекте", "8. Installation and testing at facility", False, fields=(
        FieldSpec("preparation_and_installation", "8.1. Подготовка и монтаж", "8.1. Preparation and installation", "text_bi", False),
        FieldSpec("inspection_and_acceptance", "8.2. Контроль и приёмка", "8.2. Inspection and acceptance", "text_bi", False),
        FieldSpec("testing_and_adjustment", "8.3. Настройка и испытания", "8.3. Testing and adjustment", "text_bi", False),
    )),
    SectionSpec("repair_coatings", "9. Защитные покрытия и смазка", "9. Protective coatings and lubrication", False, fields=(
        FieldSpec("surface_preparation", "Подготовка поверхностей", "Surface preparation", "text_bi", False),
        FieldSpec("coatings_restoration", "Восстановление покрытий", "Coatings restoration", "text_bi", False),
        FieldSpec("lubrication", "Смазка", "Lubrication", "text_bi", False),
    )),
    SectionSpec("repair_marking", "10. Маркировка, консервация", "10. Marking and preservation", True, fields=(
        FieldSpec("marking", "Маркировка", "Marking", "text_bi", True),
        FieldSpec("preservation", "Консервация", "Preservation", "text_bi", True),
    )),
    SectionSpec("repair_packaging", "11. Комплектация, упаковка, транспортирование и хранение", "11. Completeness, packaging, transportation and storage", True, fields=(
        FieldSpec("completeness", "Комплектация", "Completeness", "text_bi", True),
        FieldSpec("packaging", "Упаковка", "Packaging", "text_bi", True),
        FieldSpec("transportation", "Транспортирование", "Transportation", "text_bi", True),
        FieldSpec("storage", "Хранение", "Storage", "text_bi", True),
    )),
)

REPAIR_SCHEMAS: dict[str, DocTypeSchema] = {
    "tk": DocTypeSchema("tk", "ТК", "tk_rules.md", "tk_example.md", _TK_SECTIONS),
    "ts": DocTypeSchema("ts", "ТС", "tk_rules.md", "tk_example.md", _TK_SECTIONS),
    "toir": DocTypeSchema("toir", "РГ", "toir_rules.md", "toir_example.md", _TOIR_SECTIONS),
    "kttd": DocTypeSchema("kttd", "КТТД", "kttd_rules.md", "kttd_example.md", _KTTD_SECTIONS),
    "rk": DocTypeSchema("rk", "РК", "repair_manual_rules.md", "repair_manual_example.md", _RK_SECTIONS),
    "rs": DocTypeSchema("rs", "РС", "repair_manual_rules.md", "repair_manual_example.md", _RK_SECTIONS),
}
