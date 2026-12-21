from __future__ import annotations

from typing import Any

# Привязка типов документов к файлам правил и примеров в источниках NotebookLM
DOC_NOTEBOOK_REFS: dict[str, dict[str, str]] = {
    "passport": {"trigger": "ПС", "rules": "passport_rules.md", "example": "passport_example.md"},
    "manual": {"trigger": "РЭ", "rules": "manual_rules.md", "example": "manual_example.md"},
    "ve": {"trigger": "ВЭ", "rules": "ve_rules.md", "example": "ve_example.md"},
    "vrk": {"trigger": "ВРК", "rules": "vrk_rules.md", "example": "vrk_example.md"},
    "zik": {"trigger": "ЗИК", "rules": "zik_rules.md", "example": "zik_example.md"},
    "zk": {"trigger": "ЗК", "rules": "zk_rules.md", "example": "zk_example.md"},
    "mk": {"trigger": "МК", "rules": "mk_rules.md", "example": "mk_example.md"},
    "rk": {"trigger": "РК", "rules": "repair_manual_rules.md", "example": "repair_manual_example.md"},
    "rs": {"trigger": "РС", "rules": "repair_manual_rules.md", "example": "repair_manual_example.md"},
    "tk": {"trigger": "ТК", "rules": "tk_rules.md", "example": "tk_example.md"},
    "ts": {"trigger": "ТС", "rules": "tk_rules.md", "example": "tk_example.md"},
    "toir": {"trigger": "РГ", "rules": "toir_rules.md", "example": "toir_example.md"},
    "kttd": {"trigger": "КТТД", "rules": "kttd_rules.md", "example": "kttd_example.md"},
}

# Эталонные каркасы JSON содержательной части (строго соответствуют адаптерам и шаблонам Word)
DOC_JSON_SKELETONS: dict[str, dict[str, Any]] = {
    "rk": {
        "repair_introduction": {
            "purpose_and_usage": {"rus": "...", "eng": "..."},
            "customer_reqs": {"rus": "...", "eng": "..."},
            "associated_docs": {"rus": "...", "eng": "..."},
            "abbreviations": {"rus": "...", "eng": "..."},
            "repair_object_characteristics": {"rus": "...", "eng": "..."},
            "design_differences": {"rus": "...", "eng": "..."},
        },
        "repair_organization": {
            "general_instructions": {"rus": "...", "eng": "..."},
            "defectation_instructions": {"rus": "...", "eng": "..."},
            "standard_repair_methods": {"rus": "...", "eng": "..."},
            "technical_measures": {"rus": "...", "eng": "..."},
            "equipment_flat_rus": [["Наименование и назначение", "Обозначение / ГОСТ", "Характеристика", "Примечание"]],
            "equipment_flat_eng": [["Name and purpose", "Designation / standard", "Specification", "Note"]],
        },
        "repair_safety": {
            "general_safety": {"rus": "...", "eng": "..."},
            "chemical_safety": {"rus": "...", "eng": "..."},
            "equipment_safety": {"rus": "...", "eng": "..."},
            "hazard_localization": {"rus": "...", "eng": "..."},
        },
        "repair_requirements": {
            "incoming_requirements": {"rus": "...", "eng": "..."},
            "repaired_requirements": {"rus": "...", "eng": "..."},
            "acceptance_and_storage": {"rus": "...", "eng": "..."},
            "dismantling_and_disassembly": {"rus": "...", "eng": "..."},
            "defectation": {"rus": "...", "eng": "..."},
            "troubleshooting": {"rus": "...", "eng": "..."},
            "clearances_flat_rus": [
                ["Обозначение сопряжения", "Позиции", "Размер по чертежу", "Предельный зазор / натяг"]],
            "clearances_flat_eng": [
                ["Mating designation", "Positions", "Drawing dimension", "Permissible clearance / interference"]],
            "torques_flat_rus": [["Обозначение соединения", "Позиция", "Момент затяжки, Н·м", "Примечание"]],
            "torques_flat_eng": [["Joint designation", "Position", "Tightening torque, N·m", "Note"]],
        },
        "repair_process": {
            "general_info": {"rus": "...", "eng": "..."},
            "repair_methods": {"rus": "...", "eng": "..."},
            "manufactured_parts": {"rus": "...", "eng": "..."},
            "coatings_and_finishing": {"rus": "...", "eng": "..."},
        },
        "repair_replacement": {
            "replacement": {"rus": "...", "eng": "..."},
            "modification": {"rus": "...", "eng": "..."},
        },
        "repair_assembly": {
            "assembly_rules": {"rus": "...", "eng": "..."},
            "quality_control": {"rus": "...", "eng": "..."},
            "adjustment_and_testing": {"rus": "...", "eng": "..."},
        },
        "repair_testing": {
            "inspections_and_acceptance": {"rus": "...", "eng": "..."},
            "testing_procedure": {"rus": "...", "eng": "..."},
            "results_and_final_works": {"rus": "...", "eng": "..."},
        },
        "repair_installation": {
            "preparation_and_installation": {"rus": "...", "eng": "..."},
            "inspection_and_acceptance": {"rus": "...", "eng": "..."},
            "testing_and_adjustment": {"rus": "...", "eng": "..."},
        },
        "repair_coatings": {
            "surface_preparation": {"rus": "...", "eng": "..."},
            "coatings_restoration": {"rus": "...", "eng": "..."},
            "lubrication": {"rus": "...", "eng": "..."},
        },
        "repair_marking": {
            "marking": {"rus": "...", "eng": "..."},
            "preservation": {"rus": "...", "eng": "..."},
        },
        "repair_packaging": {
            "completeness": {"rus": "...", "eng": "..."},
            "packaging": {"rus": "...", "eng": "..."},
            "transportation": {"rus": "...", "eng": "..."},
            "storage": {"rus": "...", "eng": "..."},
        },
    },
    "rs": {
        "repair_introduction": {
            "purpose_and_usage": {"rus": "...", "eng": "..."},
            "customer_reqs": {"rus": "...", "eng": "..."},
            "associated_docs": {"rus": "...", "eng": "..."},
            "abbreviations": {"rus": "...", "eng": "..."},
            "repair_object_characteristics": {"rus": "...", "eng": "..."},
            "design_differences": {"rus": "...", "eng": "..."},
        },
        "repair_organization": {
            "general_instructions": {"rus": "...", "eng": "..."},
            "defectation_instructions": {"rus": "...", "eng": "..."},
            "standard_repair_methods": {"rus": "...", "eng": "..."},
            "technical_measures": {"rus": "...", "eng": "..."},
            "equipment_flat_rus": [["Наименование и назначение", "Обозначение / ГОСТ", "Характеристика", "Примечание"]],
            "equipment_flat_eng": [["Name and purpose", "Designation / standard", "Specification", "Note"]],
        },
        "repair_safety": {
            "general_safety": {"rus": "...", "eng": "..."},
            "chemical_safety": {"rus": "...", "eng": "..."},
            "equipment_safety": {"rus": "...", "eng": "..."},
            "hazard_localization": {"rus": "...", "eng": "..."},
        },
        "repair_requirements": {
            "incoming_requirements": {"rus": "...", "eng": "..."},
            "repaired_requirements": {"rus": "...", "eng": "..."},
            "acceptance_and_storage": {"rus": "...", "eng": "..."},
            "dismantling_and_disassembly": {"rus": "...", "eng": "..."},
            "defectation": {"rus": "...", "eng": "..."},
            "troubleshooting": {"rus": "...", "eng": "..."},
            "clearances_flat_rus": [
                ["Обозначение сопряжения", "Позиции", "Размер по чертежу", "Предельный зазор / натяг"]],
            "clearances_flat_eng": [
                ["Mating designation", "Positions", "Drawing dimension", "Permissible clearance / interference"]],
            "torques_flat_rus": [["Обозначение соединения", "Позиция", "Момент затяжки, Н·м", "Примечание"]],
            "torques_flat_eng": [["Joint designation", "Position", "Tightening torque, N·m", "Note"]],
        },
        "repair_process": {
            "general_info": {"rus": "...", "eng": "..."},
            "repair_methods": {"rus": "...", "eng": "..."},
            "manufactured_parts": {"rus": "...", "eng": "..."},
            "coatings_and_finishing": {"rus": "...", "eng": "..."},
        },
        "repair_replacement": {
            "replacement": {"rus": "...", "eng": "..."},
            "modification": {"rus": "...", "eng": "..."},
        },
        "repair_assembly": {
            "assembly_rules": {"rus": "...", "eng": "..."},
            "quality_control": {"rus": "...", "eng": "..."},
            "adjustment_and_testing": {"rus": "...", "eng": "..."},
        },
        "repair_testing": {
            "inspections_and_acceptance": {"rus": "...", "eng": "..."},
            "testing_procedure": {"rus": "...", "eng": "..."},
            "results_and_final_works": {"rus": "...", "eng": "..."},
        },
        "repair_installation": {
            "preparation_and_installation": {"rus": "...", "eng": "..."},
            "inspection_and_acceptance": {"rus": "...", "eng": "..."},
            "testing_and_adjustment": {"rus": "...", "eng": "..."},
        },
        "repair_coatings": {
            "surface_preparation": {"rus": "...", "eng": "..."},
            "coatings_restoration": {"rus": "...", "eng": "..."},
            "lubrication": {"rus": "...", "eng": "..."},
        },
        "repair_marking": {
            "marking": {"rus": "...", "eng": "..."},
            "preservation": {"rus": "...", "eng": "..."},
        },
        "repair_packaging": {
            "completeness": {"rus": "...", "eng": "..."},
            "packaging": {"rus": "...", "eng": "..."},
            "transportation": {"rus": "...", "eng": "..."},
            "storage": {"rus": "...", "eng": "..."},
        },
    },
    "tk": {
        "tk_introduction": {
            "sphere_of_action": {"rus": "...", "eng": "..."},
            "general_info": {"rus": "...", "eng": "..."},
            "design_variants": {"rus": "...", "eng": "..."},
            "documents_list": {
                "rus": [["Наименование документа", "Обозначение документа", "Номер пункта"]],
                "eng": [["Document title", "Designation", "Clause number"]],
            },
            "abbreviations": {"rus": "...", "eng": "..."},
        },
        "tk_technical_requirements": {
            "otu_designation": {"rus": "НП-068-05 и СТО 1.1.1.01.003.1075-2015",
                                "eng": "НП-068-05 and СТО 1.1.1.01.003.1075-2015"},
            "defects": {"rus": "...", "eng": "..."},
            "safety_reqs": {"rus": "...", "eng": "..."},
            "decontamination": {"rus": "...", "eng": "..."},
            "disassembly_assembly_stages": {"rus": "...", "eng": "..."},
            "special_disassembly_reqs": {"rus": "...", "eng": "..."},
            "protection_reqs": {"rus": "...", "eng": "..."},
            "cleaning_reqs": {"rus": "...", "eng": "..."},
            "defectation_card_data": {
                "rus": [["А.1", "Возможный дефект", "ВИК, ПВК", "Средство контроля", "Метод ремонта",
                         "Требования после ремонта"]],
                "eng": [["A.1", "Possible defect", "VT, PT", "Inspection tool", "Repair method",
                         "Post-repair requirements"]],
            },
            "replaced_parts_data": {
                "rus": [["СБ", "Поз.", "Наименование детали", "Обозначение", "Кол-во"]],
                "eng": [["Assembly drawing", "Pos.", "Part name", "Designation", "Qty"]],
            },
            "assembly_prep": {"rus": "...", "eng": "..."},
            "incoming_control": {"rus": "...", "eng": "..."},
            "clearances_data": {
                "rus": [["СБ", "Позиции деталей", "Сопряжение", "Ном. размер", "Допуски", "Зазор по КД",
                         "Зазор после ремонта"]],
                "eng": [
                    ["Assembly drawing", "Part positions", "Mating", "Nominal size", "Tolerances", "Design clearance",
                     "Post-repair clearance"]],
            },
            "locking_reqs": {"rus": "...", "eng": "..."},
            "torques_data": {
                "rus": [["СБ", "Соединение", "Крепёж", "Момент, Н·м", "Примечание"]],
                "eng": [["Assembly drawing", "Joint", "Fasteners", "Torque, N·m", "Note"]],
            },
            "materials_data": {
                "rus": [["СБ", "Поз.", "Наименование", "Материал по КД", "Заменитель"]],
                "eng": [["Assembly drawing", "Pos.", "Name", "Design material", "Substitute"]],
            },
            "adjustment": {"rus": "...", "eng": "..."},
            "measuring_instruments_data": {
                "rus": [["Наименование и НД средства измерений", "Пункты ТУ"]],
                "eng": [["Measuring instrument name and standard", "TS clauses"]],
            },
        },
        "tk_repair_cycle": {
            "additional_info": {"rus": "...", "eng": "..."},
            "cycle_structure_data": {
                "rus": [["1-й год", "ТО"]],
                "eng": [["1st year", "MT"]],
            },
            "scope_of_work_data": {
                "rus": [["Состав работ по категории ТОиР", "Документация", "Периодичность"]],
                "eng": [["Scope of work by maintenance category", "Documentation", "Periodicity"]],
            },
        },
        "tk_special_requirements": {
            "indicators_norms": {"rus": "...", "eng": "..."},
        },
        "tk_quality_control": {
            "control_reqs": {"rus": "...", "eng": "..."},
            "checks": {
                "rus": ["проверка 1", "проверка 2"],
                "eng": ["check 1", "check 2"],
            },
            "quality_indicators": {"rus": "...", "eng": "..."},
        },
        "tk_testing_and_acceptance": {
            "mandatory_tests_list": {
                "rus": ["испытание 1", "испытание 2"],
                "eng": ["test 1", "test 2"],
            },
            "testing_instructions": {"rus": "...", "eng": "..."},
            "tooling_reqs": {"rus": "...", "eng": "..."},
            "acceptance_criteria": {"rus": "...", "eng": "..."},
            "post_test_works": {
                "rus": ["работа после испытаний 1"],
                "eng": ["post-test work 1"],
            },
            "results_registration": {"rus": "...", "eng": "..."},
            "acceptance_rules": {"rus": "...", "eng": "..."},
        },
        "tk_coatings_and_lubrication": {
            "defectation_restoration": {"rus": "...", "eng": "..."},
            "lubrication": {"rus": "...", "eng": "..."},
            "materials": {"rus": "...", "eng": "..."},
        },
        "tk_completeness": {"rus": "...", "eng": "..."},
        "tk_marking_and_packaging": {
            "marking_restoration": {"rus": "...", "eng": "..."},
            "container_marking": {"rus": "...", "eng": "..."},
            "preservation": {"rus": "...", "eng": "..."},
            "preservation_materials": {"rus": "...", "eng": "..."},
            "packaging_methods": {"rus": "...", "eng": "..."},
            "transportation": {"rus": "...", "eng": "..."},
            "storage_conditions": {"rus": "...", "eng": "..."},
        },
        "tk_warranties": {
            "warranty_period": {"rus": "...", "eng": "..."},
        },
    },
    "toir": {
        "toir_vd": {
            "vd_data": {
                "rus": [["Обозначение документа", "Наименование документа", "Листов"]],
                "eng": [["Document designation", "Document title", "Sheets"]],
            }
        },
        "toir_op": {
            "equipment_description": {"rus": "...", "eng": "..."},
            "associated_documents": {
                "rus": ["Документ 1", "Документ 2"],
                "eng": ["Document 1", "Document 2"],
            },
            "execution_rules": {
                "rus": ["Правило выполнения ТОиР 1", "Правило выполнения ТОиР 2"],
                "eng": ["M&R execution rule 1", "M&R execution rule 2"],
            },
            "abbreviations": {
                "rus": ["АС — атомная станция", "ТОиР — техническое обслуживание и ремонт"],
                "eng": ["NPP — nuclear power plant", "M&R — maintenance and repair"],
            },
        },
        "toir_ksc": {
            "cycle_scheme": {"rus": "КР — 12 мес. — ТО — 12 мес. — ТР — ... — КР",
                             "eng": "OH — 12 mo. — MT — 12 mo. — MR — ... — OH"},
            "notes": {"rus": "Примечание к структуре и периодичности цикла ТОиР",
                      "eng": "Note on maintenance cycle structure and periodicity"},
            "ksc_data": {
                "rus": [["1", "ТО", "ОР / ППР"]],
                "eng": [["1", "MT", "OR / PM"]],
            },
        },
        "toir_ko": {
            "ko_data": {
                "rus": [["1. Наименование и объем работ по ТО", "Обозначение НД/КД/РЭ", "Примечания"]],
                "eng": [["1. Maintenance work description", "Standard / KD / OM designation", "Notes"]],
            }
        },
        "toir_vr": {
            "vr_data": {
                "rus": [["1. Категория ремонта (ТР/СР/КР) и объем работ", "Обозначение ТК/КТТД", "Примечания"]],
                "eng": [["1. Repair category (MR/MdR/OH) and scope of work", "TS / KTTD designation", "Notes"]],
            }
        },
    },
    "kttd": {
        "kttd_vtd": {
            "vtd_data": {
                "rus": [["Обозначение документа", "Наименование документа", "Листов"]],
                "eng": [["Document designation", "Document title", "Sheets"]],
            }
        },
        "kttd_kti": {
            "normative_docs": {
                "rus": ["НП-068-05 ...", "СТО 1.1.1.01.003.1074-2015 ..."],
                "eng": ["НП-068-05 ...", "СТО 1.1.1.01.003.1074-2015 ..."],
            },
            "abbreviations": {
                "rus": ["АС — атомная станция", "КТТД — комплект типовой технологической документации"],
                "eng": ["NPP — nuclear power plant", "KTTD — standard technological documentation set"],
            },
            "general_requirements": {"rus": "...", "eng": "..."},
            "personnel_requirements": {"rus": "...", "eng": "..."},
            "tooling_requirements": {"rus": "...", "eng": "..."},
            "material_requirements": {"rus": "...", "eng": "..."},
            "safety_requirements": {"rus": "...", "eng": "..."},
            "labor_protection": {"rus": "...", "eng": "..."},
            "preparatory_works": {"rus": "...", "eng": "..."},
            "post_repair_checks": {"rus": "...", "eng": "..."},
            "executive_documents": {"rus": "...", "eng": "..."},
        },
        "kttd_kttp": {
            "kttp_data": {
                "rus": [["РТЦ, 010 Наименование операции", "01 Переход 1.\n02 Переход 2.", "Оснастка и материалы",
                         "Слесарь РТО 4 р. — 1; 1,5 чел.-ч"]],
                "eng": [["RTC, 010 Operation name", "01 Step 1.\n02 Step 2.", "Tooling and materials",
                         "Fitter 4g — 1; 1.5 man-h"]],
            }
        },
        "kttd_vd": {
            "vd_data": {
                "rus": [["Деталь / СЕ", "Наименование дефекта", "Допустимое значение", "Метод и средство контроля",
                         "Способ устранения"]],
                "eng": [["Part / assembly", "Defect description", "Permissible limit", "Inspection method and tool",
                         "Remedy"]],
            }
        },
        "kttd_vok": {
            "vok_data": {
                "rus": [["015 Наименование операции контроля", "Обозначение НД/ТК", "100 %", "Средство контроля",
                         "1 компл."]],
                "eng": [
                    ["015 Control operation name", "Standard / TS designation", "100%", "Inspection tool", "1 set"]],
            }
        },
        "kttd_kk": {
            "kk_data": {
                "rus": [["Наименование детали / уплотнения", "1 изд.", "компл.", "1"]],
                "eng": [["Part / seal name", "1 unit", "set", "1"]],
            }
        },
        "kttd_vo": {
            "vo_data": {
                "rus": [["Наименование и марка средства оснащения", "шт.", "1"]],
                "eng": [["Tooling name and grade", "pc", "1"]],
            }
        },
        "kttd_vm": {
            "vm_data": {
                "rus": [["Наименование и марка материала", "кг", "0,5"]],
                "eng": [["Material name and grade", "kg", "0.5"]],
            }
        },
    },
    "mk": {
        "mk_repair_data": {
            "materials": {
                "rus": [
                    {"designation": "ГОСТ 4643-75", "name": "Ветошь обтирочная", "rate": "0,5 кг",
                     "note": "На 1 ремонт"}
                ],
                "eng": [
                    {"designation": "ГОСТ 4643-75", "name": "Cleaning rags", "rate": "0.5 kg", "note": "Per 1 repair"}
                ],
            }
        }
    },
    "zik": {
        "zik_repair_data": {
            "spare_parts": {
                "rus": [
                    {"designation": "...", "name": "Комплект колец сальниковой набивки", "quantity": "1 компл.",
                     "note": "Заменяется при каждой разборке"}
                ],
                "eng": [
                    {"designation": "...", "name": "Stuffing box packing ring set", "quantity": "1 set",
                     "note": "Replaced at every disassembly"}
                ],
            },
            "tools": {"rus": [], "eng": []},
            "accessories": {"rus": [], "eng": []},
            "materials": {"rus": [], "eng": []},
        }
    },
    "zk": {
        "zk_repair_data": {
            "spare_parts": {
                "rus": [
                    {"designation": "...", "name": "Комплект колец сальниковой набивки", "rate": "1 компл.",
                     "note": "На 1 ремонт"}
                ],
                "eng": [
                    {"designation": "...", "name": "Stuffing box packing ring set", "rate": "1 set",
                     "note": "Per 1 repair"}
                ],
            },
            "tools": {"rus": [], "eng": []},
            "accessories": {"rus": [], "eng": []},
        }
    },
    "vrk": {
        "repair_docs_data": {
            "product_docs": {
                "rus": [{"designation": "...", "name": "...", "note": ""}],
                "eng": [{"designation": "...", "name": "...", "note": ""}],
            },
            "component_docs": {
                "rus": [],
                "eng": [],
            },
        }
    },
    "passport": {
        "passport_params": {
            "product_name_2_rus": "клапана запорного",
            "product_name_2_eng": "globe shut-off valve",
            "warranty_text_rus": "24 месяца со дня ввода в эксплуатацию, но не более 36 месяцев со дня отгрузки",
            "warranty_text_eng": "24 months from commissioning, not exceeding 36 months from shipment",
            "manual_code": "",
            "rr1_code": "",
            "rr2_code": "",
        },
        "basic_info": {
            "rus": [{"name": "Наименование", "value": "..."}],
            "eng": [{"name": "Item", "value": "..."}],
        },
        "technical_data": {
            "rus": {"Классификационные параметры оборудования АЭС": {"Класс безопасности по НП-001-15": "..."}},
            "eng": {"NPP equipment classification parameters": {"Safety class per НП-001-15": "..."}},
        },
        "main_parts": {
            "materials": {
                "rus": {"Обозначение детали": ["..."], "Наименование детали": ["..."], "Количество деталей": ["1"],
                        "Марка материала, стандарт или ТУ": ["..."], "№ сертификата": [""], "Номер плавки": [""]},
                "eng": {"Designation": ["..."], "Part Name": ["..."], "Qty": ["1"], "Material Grade, Standard": ["..."],
                        "Cert. No.": [""], "Heat No.": [""]},
            }
        },
        "approval_tests": {
            "rus": {
                "Вид испытаний": ["Визуальный и измерительный контроль"],
                "Среда испытательная": ["—"],
                "Давление испытаний, МПа": ["—"],
                "Температура испытаний, °C": ["—"],
                "Результаты испытаний\nпо документации\nфактические:": ["..."],
            },
            "eng": {
                "Type of test": ["Visual and dimensional inspection"],
                "Test medium": ["—"],
                "Test pressure, MPa": ["—"],
                "Test temperature, not less than, °C": ["—"],
                "Test results\naccording to documentation\nactual:": ["..."],
            },
        },
        "scope_of_delivery": {
            "units_set": {
                "rus": {"Обозначение": ["..."], "Наименование": ["..."], "Серийный номер": ["_______________"],
                        "Код KKS": ["..."], "Кол-во": ["1"]},
                "eng": {"Designation": ["..."], "Description": ["..."], "Serial No": ["_______________"],
                        "KKS code": ["..."], "Qty": ["1"]},
            },
            "document_set": {
                "rus": {"Обозначение": ["..."], "Наименование": ["..."], "Кол-во": ["1"], "Примечание": [""]},
                "eng": {"Designation": ["..."], "Description": ["..."], "Qty": ["1"], "Note": [""]},
            },
        },
    },
    "manual": {
        "manual_params": {
            "product_name_2_rus": "клапанов запорных",
            "product_name_2_eng": "globe shut-off valves",
        },
        "introduction": {
            "personnel": {"rus": "...", "eng": "...", "electrical": None, "welding": True},
            "hazard": {"rus": "...", "eng": "...", "high_pressure": True, "high_temperature": True, "radiation": False,
                       "voltage": False},
        },
        "description_and_operation": {
            "unit": {
                "purpose": {
                    "rus": {"text": None, "product_name": "...", "designation": "...", "purpose": "...",
                            "application": "...", "parameters": ["..."], "dimensions": None,
                            "operating_conditions": "..."},
                    "eng": {"text": None, "product_name": "...", "designation": "...", "purpose": "...",
                            "application": "...", "parameters": ["..."], "dimensions": None,
                            "operating_conditions": "..."},
                },
                "specifications": {
                    "rus": {"Основные технические параметры": {"Параметр": "Значение"}},
                    "eng": {"Basic technical parameters": {"Parameter": "Value"}},
                },
                "composition": {
                    "rus": {"text": None, "main_parts": [{"name": "...", "designation": "...", "location": "..."}],
                            "spare_parts_kits": "...", "modifications_differences": None,
                            "division_scheme_image": None},
                    "eng": {"text": None, "main_parts": [{"name": "...", "designation": "...", "location": "..."}],
                            "spare_parts_kits": "...", "modifications_differences": None,
                            "division_scheme_image": None},
                },
                "operation": {"rus": "...", "eng": "..."},
                "tools": {
                    "rus": {"text": None,
                            "list": [{"tool": "...", "purpose": "...", "location": "...", "specifications": "..."}]},
                    "eng": {"text": None,
                            "list": [{"tool": "...", "purpose": "...", "location": "...", "specifications": "..."}]},
                },
                "marking_and_sealing": {"rus": "...", "eng": "..."},
                "packaging": {"rus": "...", "eng": "..."},
            },
            "parts": None,
        },
        "usage": {
            "limitations": {
                "rus": {"text": None, "limitations_list": [{"parameter": "...", "value": "...", "consequence": "..."}]},
                "eng": {"text": None, "limitations_list": [{"parameter": "...", "value": "...", "consequence": "..."}]},
            },
            "preparation": {
                "rus": {"text": None, "safety_measures": "...", "visual_inspection": "...",
                        "turn_on_and_testing": "...", "troubleshooting": [{"problem": "...", "action": "..."}]},
                "eng": {"text": None, "safety_measures": "...", "visual_inspection": "...",
                        "turn_on_and_testing": "...", "troubleshooting": [{"problem": "...", "action": "..."}]},
            },
            "operation": {
                "rus": {"text": None, "personnel_actions": "...", "operability_control": "...",
                        "operating_modes": "...", "safety_measures": "...", "troubleshooting": None},
                "eng": {"text": None, "personnel_actions": "...", "operability_control": "...",
                        "operating_modes": "...", "safety_measures": "...", "troubleshooting": None},
            },
            "extreme_conditions": {
                "rus": {"text": None, "fire_actions": "...", "system_failures": "...", "emergency_conditions": "...",
                        "evacuation": "..."},
                "eng": {"text": None, "fire_actions": "...", "system_failures": "...", "emergency_conditions": "...",
                        "evacuation": "..."},
            },
            "modified_product_features": None,
        },
        "maintenance": {
            "unit": {
                "general_instructions": {
                    "rus": {"text": None, "system_characteristics": "...", "personnel_requirements": "...",
                            "item_requirements": "...", "fuel_and_lubricants_list": ["..."]},
                    "eng": {"text": None, "system_characteristics": "...", "personnel_requirements": "...",
                            "item_requirements": "...", "fuel_and_lubricants_list": ["..."]},
                },
                "safety_measures": {"rus": "...", "eng": "..."},
                "maintenance_procedure": {
                    "rus": {"text": None,
                            "procedure_table": [{"item_and_work": "...", "maintenance_type": "...", "note": "..."}]},
                    "eng": {"text": None,
                            "procedure_table": [{"item_and_work": "...", "maintenance_type": "...", "note": "..."}]},
                },
                "operability_check": {
                    "rus": {"text": None, "check_table": [
                        {"work_name": "...", "executor": "...", "tools": "...", "control_values": "..."}],
                            "defectation_procedure": "..."},
                    "eng": {"text": None, "check_table": [
                        {"work_name": "...", "executor": "...", "tools": "...", "control_values": "..."}],
                            "defectation_procedure": "..."},
                },
                "technical_inspection": {"rus": "...", "eng": "..."},
                "preservation": {"rus": "...", "eng": "..."},
            },
            "parts": None,
        },
        "current_repair": {
            "unit": {
                "general_instructions": {
                    "rus": {"text": None, "repair_requirements": "...", "methods": "...",
                            "personnel_qualifications": "...", "diagnostic_capabilities": "...",
                            "specialized_repair_parts": "..."},
                    "eng": {"text": None, "repair_requirements": "...", "methods": "...",
                            "personnel_qualifications": "...", "diagnostic_capabilities": "...",
                            "specialized_repair_parts": "..."},
                },
                "safety_measures": {"rus": "...", "eng": "..."},
            },
            "parts": None,
        },
        "storage": {
            "rus": {"text": None, "storage_conditions": "...", "max_storage_periods": "...",
                    "placement_and_removal_rules": "...", "storage_works": None, "disposal_methods": None,
                    "limited_shelf_life_parts": None},
            "eng": {"text": None, "storage_conditions": "...", "max_storage_periods": "...",
                    "placement_and_removal_rules": "...", "storage_works": None, "disposal_methods": None,
                    "limited_shelf_life_parts": None},
        },
        "transportation": {
            "rus": {"text": None, "requirements_and_conditions": "...", "preparation": "...",
                    "fastening_methods": "...", "loading_unloading": "...",
                    "transport_characteristics": {"mass": "...", "dimensions": "...", "center_of_gravity": "..."},
                    "towing_and_evacuation": None},
            "eng": {"text": None, "requirements_and_conditions": "...", "preparation": "...",
                    "fastening_methods": "...", "loading_unloading": "...",
                    "transport_characteristics": {"mass": "...", "dimensions": "...", "center_of_gravity": "..."},
                    "towing_and_evacuation": None},
            "images": {"fastening_scheme": None, "transport_scheme": None},
        },
        "disposal": {
            "rus": {"text": None, "safety_measures": "...", "preparation_and_dispatch": "...",
                    "calculated_disposed_parts": [
                        {"part_name": "...", "material": "...", "weight_kg": "...", "recycling_type": "..."}],
                    "operational_disposed_parts": None, "disposal_indicators": "...",
                    "hazardous_disposal_methods": None},
            "eng": {"text": None, "safety_measures": "...", "preparation_and_dispatch": "...",
                    "calculated_disposed_parts": [
                        {"part_name": "...", "material": "...", "weight_kg": "...", "recycling_type": "..."}],
                    "operational_disposed_parts": None, "disposal_indicators": "...",
                    "hazardous_disposal_methods": None},
        },
    },
    "ve": {
        "ve_data": {
            "general_docs": {
                "rus": [{"designation": "...", "name": "...", "quantity": "1", "copy_number": "1",
                         "location": "В комплекте поставки"}],
                "eng": [{"designation": "...", "name": "...", "quantity": "1", "copy_number": "1",
                         "location": "In delivery set"}],
            },
            "component_docs": {"rus": [], "eng": []},
            "folders_list": {"rus": [], "eng": []},
        }
    },
}
