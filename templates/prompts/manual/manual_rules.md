{
  "_about": "Правила формирования содержательной части Руководства по эксплуатации (РЭ) по ГОСТ 2.601 / ГОСТ 2.610. ВАЖНО: Блоки metadata, company, unit, contents и revision_sheet НЕ ГЕНЕРИРОВАТЬ — их автоматически подставляет Callidus PDM из базы данных (включая наименование изделия, марку/модель, перечень обозначений КД, системы и коды KKS во вводном абзаце Введения). Опционально можно передать блок 'manual_params' с наименованием в родительном падеже ('product_name_2_rus', 'product_name_2_eng'). Для любого подраздела действует правило: либо заполняется общий текст ('text': '...'), либо 'text': null и заполняются структурированные подполя. Децимальные шифры, стандарты (ГОСТ, НП, СТО, ПНАЭ), марки сталей (ASTM A105N, Ст 20) и коды KKS в полях 'eng' НЕ ПЕРЕВОДЯТСЯ. Десятичный разделитель в 'rus' — запятая (1,5), в 'eng' — точка (1.5). Если в запросе указан язык 'rus' — заполняй поля 'rus'. Если 'rus-eng' — заполняй оба языка строго одинаковой длины и структуры.",
  "manual_params": {
    "product_name_2_rus": "Опционально: наименование изделия в родительном падеже со строчной буквы (например: 'клапанов запорных').",
    "product_name_2_eng": "Опционально: наименование изделия на английском со строчной буквы (например: 'globe shut-off valves')."
  },
  "introduction": {
    "personnel": {
      "rus": "Текстовое описание требований к подготовке и допускам обслуживающего персонала (если задан текст, поля electrical и welding не выводятся; иначе null).",
      "eng": "Английский перевод personnel.rus (или null).",
      "electrical": {
        "safety_group": "Используется при rus: null. Требуемая группа по электробезопасности (например 'III' или null, если изделие без электропривода).",
        "max_voltage": "Используется при rus: null. Максимальное напряжение электроустановки в Вольтах (например '380', '1000' или null)."
      },
      "welding": "Используется при rus: null. Булево значение (true/false): требуются ли аттестованные сварщики при приварке к трубопроводу."
    },
    "hazard": {
      "rus": "Текстовое описание опасных воздействий при эксплуатации (если задан текст, булевы флаги ниже не выводятся; иначе null).",
      "eng": "Английский перевод hazard.rus (или null).",
      "high_pressure": "Булево значение (true/false): опасность высокого давления рабочей среды.",
      "high_temperature": "Булево значение (true/false): опасность высокой температуры поверхности/среды.",
      "radiation": "Булево значение (true/false): ионизирующее излучение / зона контролируемого доступа.",
      "voltage": "Булево значение (true/false): опасность поражения электрическим током."
    }
  },
  "description_and_operation": {
    "unit": {
      "purpose": {
        "rus": {
          "text": "Свободный текст назначения изделия (или null — тогда используются структурированные поля ниже).",
          "product_name": "При text: null — наименование изделия.",
          "designation": "При text: null — обозначение по КД.",
          "purpose": "При text: null — прямое назначение (со строчной буквы, продолжение «предназначено для ...»).",
          "application": "При text: null — область применения и технологические системы.",
          "parameters": [
            "При text: null — массив строк основных параметров эксплуатации."
          ],
          "dimensions": [
            "При text: null — массив габаритных/присоединительных размеров (опционально)."
          ],
          "operating_conditions": "При text: null — условия эксплуатации со строчной буквы без точки в конце."
        },
        "eng": "Английский аналог purpose.rus с точно такими же ключами."
      },
      "specifications": {
        "rus": {
          "Группа параметров (напр. 'Классификационные параметры оборудования АЭС')": {
            "Наименование параметра": "Значение параметра (с единицами по ГОСТ 8.417)"
          }
        },
        "eng": {
          "Parameter group (e.g. 'NPP equipment classification parameters')": {
            "Parameter name": "Parameter value (strictly matching Russian groups and keys)"
          }
        }
      },
      "composition": {
        "rus": {
          "text": "Свободный текст о составе изделия (для простых/неразборных изделий), иначе null.",
          "main_parts": [
            {
              "name": "При text: null — наименование основной составной части/узла.",
              "designation": "Обозначение по СБ/КД или null.",
              "location": "Расположение в изделии или null."
            }
          ],
          "spare_parts_kits": "При text: null — сведения о комплектах ЗИП (или null).",
          "modifications_differences": "При text: null — конструктивные отличия типоразмеров/модификаций (или null).",
          "division_scheme_image": "null (если нет файла схемы деления)."
        },
        "eng": "Английский аналог composition.rus."
      },
      "operation": {
        "rus": "Устройство, принцип действия, режимы работы и взаимодействие основных узлов изделия.",
        "eng": "Английский перевод operation.rus."
      },
      "tools": {
        "rus": {
          "text": "Свободный текст о средствах измерений и инструменте, иначе null.",
          "list": [
            {
              "tool": "Наименование инструмента / СИ",
              "purpose": "Назначение (со строчной буквы, продолжение «предназначен для ...»)",
              "location": "Место хранения / размещения (или null)",
              "specifications": "Основные характеристики (или null)"
            }
          ]
        },
        "eng": "Английский аналог tools.rus."
      },
      "marking_and_sealing": {
        "rus": "Сведения о маркировке корпуса, таблички, тары и пломбировании.",
        "eng": "Английский перевод marking_and_sealing.rus."
      },
      "packaging": {
        "rus": "Описание транспортной тары, заглушек и упаковочных материалов.",
        "eng": "Английский перевод packaging.rus."
      }
    },
    "parts": "Массив описаний отдельных составных частей (если изделие сложное составное), иначе null. Элемент: {part_name_rus, part_name_eng, general_info: {rus, eng}, operation: {rus, eng}, marking_and_sealing: {rus, eng}, packaging: {rus, eng}}."
  },
  "usage": {
    "limitations": {
      "rus": {
        "text": "Свободный текст об ограничениях (или null — тогда выводится ссылка на Таблицу 2.1).",
        "limitations_list": [
          {
            "parameter": "Ограничиваемый параметр",
            "value": "Предельное допустимое значение",
            "consequence": "Последствия нарушения ограничения"
          }
        ]
      },
      "eng": "Английский аналог limitations.rus."
    },
    "preparation": {
      "rus": {
        "text": "Свободный текст (или null — тогда используются подполя ниже).",
        "safety_measures": "Меры безопасности при подготовке к использованию.",
        "fuel_and_lubricants": "Порядок заправки ГСМ/смазки (или null).",
        "visual_inspection": "Объём и порядок внешнего осмотра.",
        "workplace_inspection": "Осмотр места установки и трубопровода.",
        "readiness_check": "Проверка готовности к использованию.",
        "controls_setup": "Исходное положение органов управления (маховика/привода).",
        "orientation": "Требования к пространственной ориентации и направлению потока.",
        "readiness_states": "Степени готовности (или null).",
        "interconnections": "Порядок присоединения к трубопроводам / электросети.",
        "turn_on_and_testing": "Порядок ввода в работу, пробных циклов и опробования.",
        "troubleshooting": [
          {
            "problem": "Возможная неисправность при подготовке (для Таблицы 2.2)",
            "action": "Указания по устранению"
          }
        ]
      },
      "eng": "Английский аналог preparation.rus."
    },
    "operation": {
      "rus": {
        "text": "Свободный текст (или null).",
        "personnel_actions": "Порядок действий персонала при эксплуатации.",
        "operability_control": "Порядок контроля работоспособности.",
        "operating_modes": "Режимы работы изделия.",
        "mode_switching": "Порядок перевода режимов (или null).",
        "initial_state_return": "Порядок приведения в исходное положение.",
        "turn_off_and_inspection": "Порядок вывода из работы и осмотра.",
        "fuel_and_lubricants_maintenance": "Обслуживание ГСМ при эксплуатации (или null).",
        "safety_measures": "Меры безопасности при использовании.",
        "troubleshooting": "Массив {problem, action} для Таблицы 2.3 (или null)."
      },
      "eng": "Английский аналог operation.rus."
    },
    "extreme_conditions": {
      "rus": {
        "text": "Свободный текст (или null).",
        "fire_actions": "Действия персонала при пожаре.",
        "system_failures": "Действия при отказах системы / разгерметизации.",
        "emergency_conditions": "Действия в аварийных условиях (включая сейсмическое воздействие).",
        "evacuation": "Порядок экстренной эвакуации персонала."
      },
      "eng": "Английский аналог extreme_conditions.rus."
    },
    "modified_product_features": "Опциональный объект {rus: {text, design_differences, operation_features}, eng: {...}} или null."
  },
  "maintenance": {
    "unit": {
      "general_instructions": {
        "rus": {
          "text": "Свободный текст (или null).",
          "system_characteristics": "Виды, объёмы и периодичность ТО.",
          "personnel_requirements": "Требования к квалификации персонала для ТО.",
          "item_requirements": "Требования к подготовке изделия перед ТО.",
          "fuel_and_lubricants_list": [
            "Массив строк ГСМ и смазок для ТО (или null)."
          ]
        },
        "eng": "Английский аналог general_instructions.rus."
      },
      "safety_measures": {
        "rus": "Меры безопасности при выполнении ТО.",
        "eng": "Английский перевод safety_measures.rus."
      },
      "maintenance_procedure": {
        "rus": {
          "text": "Свободный текст (или null — тогда выводится Таблица 3.1).",
          "procedure_table": [
            {
              "item_and_work": "Объект и содержание работы по ТО",
              "maintenance_type": "Вид / периодичность ТО",
              "note": "Примечание / способ контроля"
            }
          ]
        },
        "eng": "Английский аналог maintenance_procedure.rus."
      },
      "operability_check": {
        "rus": {
          "text": "Свободный текст (или null — тогда выводится Таблица 3.2).",
          "check_table": [
            {
              "work_name": "Наименование проверки",
              "executor": "Исполнитель",
              "tools": "Инструмент / СИ",
              "control_values": "Контрольные значения / критерий годности"
            }
          ],
          "defectation_procedure": "Указания по предремонтной дефектации и отбраковке."
        },
        "eng": "Английский аналог operability_check.rus."
      },
      "technical_inspection": {
        "rus": "Порядок и периодичность технического освидетельствования / контроля металла.",
        "eng": "Английский перевод technical_inspection.rus."
      },
      "preservation": {
        "rus": "Указания по консервации, переконсервации и расконсервации при ТО.",
        "eng": "Английский перевод preservation.rus."
      }
    },
    "parts": "Массив ТО составных частей (или null)."
  },
  "current_repair": {
    "unit": {
      "general_instructions": {
        "rus": {
          "text": "Свободный текст (или null).",
          "repair_requirements": "Требования по проведению текущего ремонта (ссылки на ТК/КТТД).",
          "methods": "Методы текущего ремонта (замена уплотнений, притирка).",
          "personnel_qualifications": "Требования к квалификации ремонтного персонала.",
          "diagnostic_capabilities": "Средства и методы диагностирования неисправностей.",
          "specialized_repair_parts": "Узлы, ремонт которых выполняется только в РТЦ или на заводе."
        },
        "eng": "Английский аналог general_instructions.rus."
      },
      "safety_measures": {
        "rus": "Меры безопасности при текущем ремонте.",
        "eng": "Английский перевод safety_measures.rus."
      }
    },
    "parts": "Массив ремонта составных частей {part_name_rus, part_name_eng, rus: {text, fault_finding, fault_elimination, repair_table}, eng: {...}} или null."
  },
  "storage": {
    "rus": {
      "text": "Свободный текст (или null).",
      "storage_conditions": "Условия хранения по ГОСТ 15150.",
      "max_storage_periods": "Сроки хранения без переконсервации.",
      "placement_and_removal_rules": "Правила постановки на хранение и снятия с хранения.",
      "storage_works": "Опциональный объект {safety_measures, preparation, short_term_storage, long_term_storage, removal} или null.",
      "disposal_methods": "Утилизация негодных материалов при хранении (или null).",
      "limited_shelf_life_parts": "Массив {part_name, shelf_life, note} для Таблицы 5.1 или null."
    },
    "eng": "Английский аналог storage.rus."
  },
  "transportation": {
    "rus": {
      "text": "Свободный текст (или null).",
      "requirements_and_conditions": "Допустимые виды транспорта и климатические условия (ГОСТ 15150).",
      "preparation": "Порядок подготовки и упаковки к транспортированию.",
      "fastening_methods": "Способы крепления тары на транспортном средстве.",
      "loading_unloading": "Требования к погрузочно-разгрузочным работам и строповке.",
      "transport_characteristics": {
        "mass": "Масса изделия при транспортировании (строка или null).",
        "dimensions": "Габариты (строка или null).",
        "center_of_gravity": "Положение центра тяжести (строка или null)."
      },
      "towing_and_evacuation": "null (если неприменимо)."
    },
    "eng": "Английский аналог transportation.rus.",
    "images": {
      "fastening_scheme": null,
      "transport_scheme": null
    }
  },
  "disposal": {
    "rus": {
      "text": "Свободный текст (или null).",
      "safety_measures": "Меры безопасности при выводе из эксплуатации и утилизации.",
      "preparation_and_dispatch": "Подготовка, разборка, сортировка и отправка на переработку.",
      "calculated_disposed_parts": [
        {
          "part_name": "Наименование узла/детали (для Таблицы 7.1)",
          "material": "Материал",
          "weight_kg": "Масса, кг (в 'rus' с запятой, в 'eng' с точкой)",
          "recycling_type": "Вид переработки / утилизации"
        }
      ],
      "operational_disposed_parts": "Массив {part_name, reason, recycling_type} для Таблицы 7.2 или null.",
      "disposal_indicators": "Показатели утилизируемости (доля перерабатываемых металлов).",
      "hazardous_disposal_methods": "Методы утилизации опасных веществ (или null)."
    },
    "eng": "Английский аналог disposal.rus."
  }
}