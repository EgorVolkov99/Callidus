# Callidus PDM v2.0 — Спецификация архитектуры и структуры ПО

Документ фиксирует целевую архитектуру, декомпозицию модулей, модель данных, API-контракты, доменные правила и UI/UX-систему **Callidus PDM** после масштабного рефакторинга.

---

## 1. Инженерные принципы разработки

1. **Строгое разделение слоёв (Clean Architecture Lite):**
   - `app/api/routers/` — только HTTP-маршрутизация, парсинг параметров, вызов сервисов и маппинг исключений в HTTP-коды. Никаких прямых SQL-запросов и бизнес-логики.
   - `app/services/` — оркестрация бизнес-сценариев, транзакции БД, координация доменных правил.
   - `app/domain/` — чистая бизнес-логика без зависимости от FastAPI и HTTP (декларативный каталог схем документов, пустые шаблоны JSON, разрешение наследования реквизитов, упрощение систем на титульном листе, поиск/замена и diff по JSON).
   - `app/db/` — ORM-модели SQLAlchemy 2.0, Alembic-миграции, единые фильтры `active()` (исключающие `deleted_at IS NOT NULL`).
   - `engine/` и `workers/` — изолированный движок сборки DOCX/PDF (COM) и фоновая очередь.
   - `frontend/` — модульный Vanilla ES Modules SPA без тяжёлых фреймворков и без внешних CDN-зависимостей (полная офлайн-автономность через `frontend/vendor/`).
2. **Контроль размера файлов:**
   - Целевой размер любого `.py`, `.js` и `.css` файла: **120–350 строк** (жёсткий потолок — 450 строк, кроме декларативных таблиц/справочников).
   - Никакого дублирования HTML-строк, CRUD-запросов или логики таблиц — переиспользуемые компоненты (`DataTable`, `Modal`, `EntityTile`, `ConfirmDeleteDialog`, `MonacoJsonEditor`, `VisualPreviewEditor`, `ProjectGraph`).
3. **Предсказуемость и защита данных:**
   - Автоматический бэкап SQLite перед каждой миграцией Alembic.
   - Мягкое удаление (`deleted_at`) для всех ключевых сущностей + единая корзина (30 дней).
   - Защита утверждённых версий по ГОСТ 2.051 (любая мутация `approved` порождает `v(N+1)` в статусе `draft`).
   - Вычисление канонического `context_hash` (SHA-256) для надёжного отслеживания устаревания PDF/DOCX.
   - Автотесты (`pytest`) на доменные правила, каскадное/некаскадное удаление, реактивный синк ВРК/ВЭ, глобальный поиск/замену и валидацию схем.

---

## 2. Целевая файловая структура проекта

### 2.1. Бэкенд (`app/`, `engine/`, `workers/`)

```text
app/
├── main.py                                  # ~85 стр.  FastAPI app, lifespan (очистка очереди, корзины, старт воркера)
├── core/
│   ├── config.py                            # ~80 стр.  Настройки путей, COM, политики очистки очереди
│   ├── database.py                          # ~50 стр.  SQLite (WAL), SessionLocal, pragma foreign_keys
│   ├── logger.py                            # ~35 стр.  Логирование
│   ├── exceptions.py                        # ~45 стр.  Доменные исключения -> единый FastAPI exception handler
│   └── doc_registry.py                      # ~200 стр. Реестр 12 типов документов (метаданные, адаптеры, профили)
│
├── domain/                                  # Чистая доменная логика (без FastAPI)
│   ├── doc_schema_catalog/                  # Декларативный каталог схем разделов (заменяет 670-стр. монолит)
│   │   ├── __init__.py                      # ~80 стр.  Единая точка входа: get_schema(), build_empty_json()
│   │   ├── common.py                        # ~90 стр.  Типы узлов (text_bi, list_bi, table_2d, dict_table, kv_bi, columnar)
│   │   ├── repair_schemas.py                # ~260 стр. ТК/ТС, ТОиР, КТТД, РК/РС
│   │   ├── repair_lists_schemas.py          # ~160 стр. ВРК/ВРС, ЗИК/ЗИС, ЗК/ЗС, МК/МС
│   │   └── operational_schemas.py           # ~260 стр. ПС, РЭ, ВЭ
│   ├── context_policy.py                    # ~220 стр. Наследование (Doc -> Task -> Project -> None), упрощение систем для титульника (LCA)
│   ├── context_hasher.py                    # ~35 стр.  Фасад хэширования (делегирует в ssot_hasher) + is_version_pdf_stale
│   ├── ssot_policy.py                       # ~140 стр. Политика владения полями (SSOT_LOCKED / INHERITED_OVERRIDABLE / DOCUMENT_SCOPED) и матрица ролей подписантов
│   ├── ssot_hasher.py                       # ~165 стр. Канонический SHA-256 контекста (нормализация типов, фильтрация неактивных ролей, builder_backend/version)
│   ├── ssot_diff.py                         # ~115 стр. Канонический compute_drift_diff и classify_drift_status без волатильного шума
│   ├── ssot_graph.py                        # ~160 стр. Граф зависимостей документов (BFS downstream impact, защита от циклов, слияние дрифта)
│   ├── ssot_resolver.py                     # ~360 стр. Чистый резолвер SSOT, блокировка SSOT_LOCKED, проекция модулей изделия, предрендер-аудит
│   ├── equipment_schema_catalog.py          # ~215 стр. Каталог 6 кросс-документных модулей изделия (identity, technical_data, materials, spare_parts, repair_materials, tools)
│   ├── equipment_importer.py                # ~290 стр. Автораспознавание и извлечение 6 общих модулей из JSON карточки изделия, ПС, РЭ, ЗИК, МК, ЗК
│   ├── equipment_projector.py               # ~195 стр. Неразрушающая проекция общих модулей изделия в пустые разделы ПС, РЭ, ЗИК, МК
│   ├── json_search.py                       # ~180 стр. Рекурсивный поиск/замена по JSON (RegEx, регистр, путь, diff)
│   ├── kks_parser.py                        # ~50 стр.  Парсер списков и диапазонов KKS
│   └── notebook_prompts.py                  # ~120 стр. Сборка компактного промпта для NotebookLM
│
├── db/
│   ├── base.py                              # ~20 стр.  Base + SoftDeleteMixin (deleted_at, delete_batch_id)
│   ├── models/
│   │   ├── project.py                       # ~110 стр. Project (nullable master_title/language), ProjectSystem, ProjectAsset
│   │   ├── equipment.py                     # ~90 стр.  Equipment, ProjectEquipment (nullable system_id, soft-delete)
│   │   ├── task.py                          # ~100 стр. Task (overrides, soft-delete), TaskEquipment, TaskDocument
│   │   ├── document.py                      # ~190 стр. Document (system_display_override), DocumentVersion (context_hash, deleted_at), DocumentEquipment
│   │   ├── company.py                       # ~60 стр.  Organization, Signer
│   │   ├── job.py                           # ~60 стр.  GenerationJob, GenerationJobItem
│   │   └── change.py                        # ~120 стр. Remark, ChangeOrder, DocumentRevision, BulkPatchLog
│   └── migrations/                          # Alembic-миграции (+ скрипт автобэкапа БД)
│
├── schemas/                                 # Pydantic-схемы API (разделены по доменам вместо 320-стр. файла)
│   ├── common.py                            # ~60 стр.  BulkDeleteIn, DeletePolicyIn, CascadeImpactOut
│   ├── projects.py                          # ~120 стр. Project*, ProjectSystem*, ProjectGraphOut
│   ├── equipment.py                         # ~90 стр.  Equipment*, ProjectEquipment*
│   ├── tasks.py                             # ~90 стр.  Task*, Matrix*
│   ├── documents.py                         # ~130 стр. Document*, Version*, EquipmentSpreadIn, Preview*
│   ├── search.py                            # ~80 стр.  JsonSearchIn, JsonReplaceIn, JsonMatchOut
│   └── trash.py                             # ~70 стр.  TrashItemOut, TrashRestoreIn
│
├── services/
│   ├── media_service.py                     # ~130 стр. Единая загрузка/отдача/удаление обложек и фото (фикс HTTP 500)
│   ├── trash_service.py                     # ~240 стр. Универсальная корзина: Project, System, Equipment, Task, Document, Version + каскад/отвязка
│   ├── project_service.py                   # ~220 стр. CRUD проектов, систем, граф структуры проекта (nodes + edges)
│   ├── equipment_service.py                 # ~180 стр. Каталог, привязка к любому уровню проекта, массовое удаление
│   ├── equipment_ssot_service.py            # ~145 стр. Предпросмотр/применение JSON-импорта модулей изделия и промпт NotebookLM
│   ├── task_service.py                      # ~220 стр. Задачи, матрица комплектности, массовые операции
│   ├── document_service.py                  # ~250 стр. Документы, пустой шаблон JSON, удаление версий, распространение на изделия
│   ├── context_assembler.py                 # ~380 стр. Сборка контекста через SsotContextResolver (ResolutionReportDTO + обратная совместимость)
│   ├── context_unit_builder.py              # ~290 стр. Сборка блока unit из Equipment/ProjectEquipment (вкл. ssot_data, ssot_overrides, serial_number)
│   ├── ssot_service.py                      # ~275 стр. Оркестрация SSOT: resolution-report, dry-run drift-diff, CRUD переопределений с защитой ГОСТ 2.051
│   ├── ssot_invalidation_core.py            # ~230 стр. Ядро применения дрифта (ГОСТ 2.051), проверка циклов, downstream-распространение
│   ├── ssot_invalidation_service.py         # ~235 стр. Точечная инвалидация по Equipment/ProjectEquipment/Organization/Signer/DocumentLink
│   ├── ssot_impact_service.py               # ~165 стр. Матрица влияния изделия (#equipment/{id}) и безопасный отбор целей rebuild-drifted
│   ├── ssot_backfill.py                     # ~80 стр.  Миграционный бэкфилл legacy needs_rebuild -> drift_status с режимом --dry-run
│   ├── preview_service.py                   # ~280 стр. Предпросмотр с json_path, валидация Pydantic, привязка к doc_schema_catalog
│   ├── registry_sync_service.py             # ~180 стр. Реактивное автообновление ВРК и ВЭ (DRAFT на месте / новая версия для остальных)
│   ├── vrk_service.py                       # ~160 стр. Формирование строк ВРК и список кандидатов
│   ├── ve_service.py                        # ~160 стр. Формирование строк ВЭ и список кандидатов
│   ├── json_search_service.py               # ~210 стр. Глобальный поиск/замена по JSON + ГОСТ 2.051 + откат (Undo)
│   ├── job_service.py                       # ~150 стр. Постановка в очередь, отмена, очистка очереди, очистка при старте/стопе
│   ├── linter_service.py                    # ~210 стр. Pre-flight проверки (+ проверка незаданных master_title/language)
│   ├── project_package_service.py           # ~260 стр. Импорт/экспорт пакетов проекта
│   ├── equipment_package_service.py         # ~320 стр. Пакетный импорт оборудования и РД
│   ├── remark_service.py                    # ~220 стр. Замечания
│   └── change_service.py                    # ~320 стр. ИИ / УЛ (ГОСТ 2.503)
│
└── api/routers/
    ├── settings.py                          # ~110 стр. Дашборд, системные настройки
    ├── projects.py                          # ~220 стр. Проекты, системы, граф, обложка, пакеты, bulk-delete
    ├── equipment.py                         # ~160 стр. Оборудование, фото, применяемость, bulk-delete
    ├── tasks.py                             # ~240 стр. Задачи, матрица, серия ПС, bulk-delete
    ├── docs.py                              # ~260 стр. Документы, версии (вкл. DELETE), распространение на изделия, предпросмотр
    ├── ssot.py                              # ~225 стр. Тонкий SSOT-роутер: resolution-report, drift-diff, overrides, impact-матрица, rebuild-drifted
    ├── jobs.py                              # ~90 стр.  Очередь генерации + очистка (DELETE /api/jobs)
    ├── search.py                            # ~80 стр.  Глобальный поиск и замена по JSON + Undo
    ├── trash.py                             # ~120 стр. Универсальная корзина (все типы сущностей + оценка каскада)
    ├── directories.py                       # ~150 стр. Организации, подписанты, шаблоны
    └── quality.py                           # ~260 стр. Линтер, замечания, ИИ/УЛ

engine/
├── pipeline.py                              # ~90 стр.  Пайплайн сборки (роутинг docxtpl / python_docx + resolve_word_builder_spec)
├── builders/
│   ├── jinja_env.py                         # ~30 стр.
│   ├── modular_builder.py                   # ~350 стр. Legacy docxtpl-сборщик (сохраняется для обратной совместимости)
│   ├── ooxml_utils.py                       # ~285 стр. OOXML-утилиты python-docx, поля Word, PNG-подписи и валидатор целостности validate_docx_ooxml
│   ├── eskd_stamps.py                       # ~275 стр. Чистые табличные титульник, колонтитулы ГОСТ 2.104 Форма 2а и лист изменений ГОСТ 2.503
│   ├── style_profiles.py                    # ~275 стр. Типографские профили base/nikimt (Title0, Ttile1, Title2, Point, Tablecaption, точный ЛРИ 9/10 кол.)
│   ├── pydocx_prose.py                      # ~240 стр. Заголовки по стилям мастера, подписи таблиц и 2-колоночный текст 92+92 мм с разделителем
│   ├── pydocx_tables.py                     # ~285 стр. Таблицы ГОСТ (F2F2F2/E0E0E0 + двойная линия под шапкой, повторение шапки, неразрывность строк)
│   ├── header_signatures.py                 # ~180 стр. Вставка PNG-подписей в Форму 2 колонтитулов как sibling <w:drawing> (без вложенности)
│   ├── master_template_engine.py            # ~270 стр. Рендерер реальных мастер-шаблонов (base_*/nikimt_*) на чистом python-docx + Jinja2
│   ├── python_docx_builder.py               # ~300 стр. Программный сборщик DOCX (v2.2.0) поверх мастер-шаблонов ГОСТ 2.104 + doc_schema_catalog
│   ├── section_merger.py                    # ~220 стр. Склейка DOCX-секций, колонтитулы, нумерация
│   └── table_factory/                       # Декомпозиция 903-стр. table_factory.py
│       ├── __init__.py                      # ~40 стр.  Фасад TableFactory (обратная совместимость импортов!)
│       ├── base.py                          # ~160 стр. OOXML-утилиты, стили, повторение шапки, generic/grouped
│       ├── passport_tables.py               # ~260 стр. basic_info, approval_tests, materials, welds, valves
│       └── list_tables.py                   # ~260 стр. ve (+ return subdoc), repair_docs, zik, zk, mk
└── converters/
    └── docx2pdf.py                          # ~95 стр.

workers/
└── generation_worker.py                     # ~280 стр. COM-воркер (учитывает context_hash, пересборка DRAFT, graceful cleanup)
```

### 2.2. Фронтенд (`frontend/`)

```text
frontend/
├── index.html                               # ~95 стр.  Оболочка, адаптивный док + мобильный drawer навигации, слои ауры
├── vendor/
│   └── monaco/                              # Локальный оффлайн-бандл Monaco Editor (подсветка, поиск, box-select колесиком)
├── css/
│   ├── tokens.css                           # ~120 стр. Палитры dark/light, шрифты, glass-токены
│   ├── aura.css                             # ~90 стр.  Живая медленная фоновая аура + хаотичная аура плиток (CSS vars)
│   ├── glass.css                            # ~120 стр. Единый слой Liquid Glass на все прямоугольники и squircle
│   ├── layout.css                           # ~160 стр. Док, сетки, боковое мобильное меню, футер
│   ├── components.css                       # ~220 стр. Кнопки (✚/✎/✖), бейджи, формы, модалки, drawer, тосты, штампы
│   ├── tables.css                           # ~200 стр. Единый стандарт таблиц (панель -> sticky thead -> строки), матрица
│   ├── tiles.css                            # ~170 стр. Медиа-плитки + плитка/строка создания ✚
│   ├── document.css                         # ~210 стр. Карточка документа, единая панель действий, предпросмотр, Monaco
│   ├── graph.css                            # ~120 стр. Графическая структура проекта (узлы, связи, pan/zoom контролы)
│   └── responsive.css                       # ~160 стр. Адаптация под узкое/мобильное окно (≤1100px, ≤768px, ≤540px)
│
└── js/
    ├── main.js                              # ~110 стр. Точка входа, инициализация темы, роутера, очереди, глобальных хоткеев
    ├── core/
    │   ├── state.js                         # ~80 стр.  Реактивное хранилище UI-состояния (тема, сортировки, выделения, dirty-guard)
    │   ├── router.js                        # ~100 стр. Hash SPA-маршрутизатор с защитой от ухода при несохранённых правках
    │   ├── http.js                          # ~40 стр.  Базовый fetch-клиент
    │   ├── api/                             # Разбиение api.js по доменам
    │   │   ├── index.js                     # ~40 стр.  Реэкспорт единого объекта api
    │   │   ├── projects.js                  # ~60 стр.
    │   │   ├── equipment.js                 # ~45 стр.
    │   │   ├── tasks.js                     # ~55 стр.
    │   │   ├── documents.js                 # ~85 стр.
    │   │   ├── trash.js                     # ~40 стр.
    │   │   ├── search.js                    # ~35 стр.
    │   │   └── quality.js                   # ~60 стр.
    │   └── utils.js                         # ~110 стр. $, $$, esc, fmtDate, детерминированный генератор хаотичной ауры
    │
    ├── components/
    │   ├── modal.js                         # ~70 стр.  Модальные окна + универсальный диалог каскадного удаления
    │   ├── toast.js                         # ~35 стр.  Уведомления
    │   ├── seg_glider.js                    # ~65 стр.  Плавный овал переключателей
    │   ├── data_table.js                    # ~240 стр. Единый компонент таблицы: панель управления + sticky thead + сортировка + bulk-selection
    │   ├── media_tile.js                    # ~140 стр. Универсальная плитка с хаотичной аурой + плитка/строка создания ✚
    │   ├── queue_drawer.js                  # ~160 стр. Боковая панель очереди + кнопка очистки очереди
    │   ├── generate_modal.js                # ~110 стр. Модалка запуска генерации (проверка незаданного шаблона/языка)
    │   ├── project_graph.js                 # ~290 стр. Интерактивный граф структуры проекта (pan/zoom, узлы, добавление)
    │   ├── monaco_editor.js                 # ~170 стр. Обёртка Monaco Editor (JSON, box-select средней кнопкой, маркеры ошибок)
    │   └── preview_editor.js                # ~340 стр. Интерактивный предпросмотр (РУС | ENG, левое выравнивание, inline-правки, +/- разделы)
    │
    └── views/
        ├── dashboard.js                     # ~160 стр. Главная
        ├── projects_list.js                 # ~210 стр. Проекты (плитки/список, плитка ✚, массовое удаление)
        ├── project_detail.js                # ~280 стр. Карточка проекта (Граф | Оборудование | Системы | Задачи | Документы)
        ├── equipment_list.js                # ~220 стр. Оборудование (плитки/список, колонка «Обозначение», массовое удаление)
        ├── equipment_detail.js              # ~345 стр. Полноценная страница #equipment/{id}: 6 общих блоков, Monaco JSON, документы и применяемость
        ├── equipment_modal.js               # ~190 стр. Быстрое создание/редактирование реквизитов изделия и импорт комплекта
        ├── tasks_list.js                    # ~190 стр. Задачи (список, строка ✚, массовое удаление, «✓ Все» в создании)
        ├── task_matrix.js                   # ~320 стр. Матрица комплектности (sticky-колонка, скролл, пресеты 9/12 типов)
        ├── documents_list.js                # ~210 стр. Реестр документов (массовое удаление, массовая генерация)
        ├── document_detail.js               # ~310 стр. Карточка документа (единая панель, группировка оборудования, распространение, версии)
        ├── global_search.js                 # ~260 стр. Глобальный поиск и замена по JSON (как в PyCharm) с diff и откатом
        ├── quality.js                       # ~280 стр. Замечания, Линтер, ИИ/УЛ (рефакторинг quality_views.js)
        ├── directories.js                   # ~220 стр. Организации, подписанты, шаблоны
        ├── trash.js                         # ~180 стр. Универсальная корзина (вкладки по типам сущностей + батчи)
        └── app_settings.js                  # ~100 стр. Настройки сервера и очереди
```

---

## 3. Ключевые архитектурные решения и контракты

### 3.1. Модель данных и миграции (Alembic)

| Таблица | Изменения в схеме | Назначение |
| :--- | :--- | :--- |
| `projects` | `master_title` → `nullable=True`, `language` → `nullable=True`; добавить `deleted_at`, `delete_batch_id` | Необязательные настройки проекта; мягкое удаление в корзину |
| `project_systems` | добавить `deleted_at`, `delete_batch_id` | Мягкое удаление систем/подсистем |
| `equipment` | добавить `deleted_at`, `delete_batch_id` | Мягкое удаление изделий каталога |
| `project_equipment` | `system_id` остаётся `nullable=True` (NULL = верхний уровень проекта); добавить `deleted_at`, `delete_batch_id` | Оборудование на любом уровне иерархии; корзина |
| `tasks` | добавить `master_title_override`, `language_override`, `issuing_org_override_id`, `deleted_at`, `delete_batch_id` | Настройки на уровне задачи; мягкое удаление |
| `documents` | добавить `delete_batch_id`, `system_display_override_rus`, `system_display_override_eng` | Батчевое восстановление; ручное переопределение систем на титульнике |
| `document_versions` | добавить `rendered_context_hash` (String 64), `deleted_at` (DateTime) | Точная детекция устаревания PDF/DOCX на `DRAFT`; удаление отдельных версий |
| `bulk_patch_logs` | новая таблица (`id`, `created_at`, `query_meta_json`, `affected_versions_json`, `reverted_at`) | Журнал глобальных замен по JSON для безопасного отката (Undo) |

### 3.2. Политика каскадного и некаскадного удаления (Универсальная корзина)

1. Перед удалением любой контейнерной сущности (`Project`, `ProjectSystem`, `Task`, `Equipment`) фронтенд вызывает `GET /api/trash/impact/{entity_type}/{id}` (или batch-версию для множественного выделения), получая точный подсчёт связанных объектов (дочерние подсистемы, оборудование, задачи, документы).
2. Модальное окно удаления предлагает выбор:
   - **Удалить вместе со связанными (`cascade=true`):** все объекты получают единый `delete_batch_id` и `deleted_at = now`. В корзине их можно восстановить как по отдельности, так и целым пакетом.
   - **Оставить связанные (`cascade=false`):** в корзину уходит только выбранная сущность. Связанные документы/задачи остаются активными и в UI отображают пометку `[Проект/Система в корзине]`.
3. **Защита ссылочной целостности:**
   - `ContextAssembler` и API карточек подгружают связанные сущности без падения, даже если `deleted_at IS NOT NULL`.
   - Физическое удаление (`hard delete`) родителя из корзины запрещается (`HTTP 409`), если на него всё ещё ссылаются активные (неудалённые) документы, либо предлагает сначала отвязать/удалить их.

### 3.3. Наследование параметров оформления и инвалидация черновиков

Цепочка разрешения (`app/domain/context_policy.py`):
$$	ext{EffectiveValue} = 	ext{GenerationOverride} \;	riangleright\; 	ext{DocumentOverride} \;	riangleright\; 	ext{TaskOverride} \;	riangleright\; 	ext{ProjectDefault} \;	riangleright\; arnothing$$

* Если итоговый `master_title` или `language` равен $arnothing$:
  * Карточка документа подсвечивает предупреждение в блоке реквизитов;
  * Pre-flight Линтер возвращает блокирующую ошибку `MISSING_TEMPLATE_OR_LANG`;
  * При нажатии **▶ Сгенерировать** модалка требует выбрать шаблон/язык перед постановкой в очередь.
* **Перегенерация `DRAFT` после смены реквизитов:**
  * `context_hasher.compute_context_hash(resolved_raw)` вычисляет детерминированный SHA-256 от `metadata` (`master_title`, `language`, `document_designation`, `document_kks`), `company` (организация и подписанты), `unit` и `user_content_json`.
  * При сохранении реквизитов документа/проекта/задачи/подписантов или редактировании контента версии на стадии `DRAFT`:
    - `doc.needs_rebuild = True`;
    - при просмотре версии сравнивается `current_context_hash != version.rendered_context_hash` → флаг `pdf_stale = True`.
  * Вкладка **PDF** при `pdf_stale == true` **блокирует отображение старого PDF** и показывает баннер «Документ был изменён после последней сборки» с кнопкой `▶ Перегенерировать`.
  * URL `iframe` PDF всегда включает `?h=${ver.pdf_sha256}`, полностью исключая кэш браузера.
  * Воркер для `DRAFT` всегда перезаписывает DOCX/PDF актуальным контекстом и сохраняет новый `rendered_context_hash`.

### 3.4. Упрощённое отображение систем на титульном листе

В `app/domain/context_policy.py` реализуется функция `resolve_title_systems(doc, system_chains)`:
1. Если у документа задан `system_display_override_rus/eng` → используется он.
2. Уникальные листовые системы ($N$):
   - $N = 0$ → пустая строка;
   - $N \le 2$ → полное перечисление (`Система A (CODE1), Система B (CODE2)`);
   - $N \ge 3$ → поиск ближайшего общего родителя (LCA) в дереве `ProjectSystem`:
     * если найден непустой общий родитель (например, «Вспомогательные системы РДГУ») → формат: `«{LCA.name} ({CODE1}, {CODE2}, …)»` (при $>6$ кодах: `«{LCA.name} ({N} систем)»`);
     * если общего родителя нет → компактный перечень кодов: `«Системы {CODE1}, {CODE2}, … ({N} шт.)»`.
3. Полный перечень систем по-прежнему доступен в `unit.product_system_full_rus/eng` для разделов документа, где нужна детализация.

### 3.5. Единый каталог схем, пустые шаблоны и двустороннее редактирование (Предпросмотр ↔ Monaco JSON)

1. **`app/domain/doc_schema_catalog/`** — единый источник истины для всех 12 типов документов:
   - описывает дерево всех допустимых разделов, подразделов и пунктов (ключ, русское и английское название, тип узла, заголовки колонок, флаг обязательности);
   - генерирует чистый пустой JSON (`build_empty_json(doc_type)`) при создании нового документа/версии (вместо `{}` и вместо строк-заглушек `"..."`).
2. **Двусторонний цикл синхронизации в `document_detail.js`:**
   - Единый объект состояния `docEditorState = { draftJson, isDirty, pdfInvalidated }`.
   - **`preview_service.py`** отдаёт дерево секций, где каждый блок/пункт/строка содержит точный `json_path` (массив ключей/индексов), а также список `available_sections` / `available_fields` (какие предусмотренные стандартом разделы/пункты ещё не добавлены и доступны для добавления кнопкой `✚`).
   - **`preview_editor.js`** рендерит двуязычный документ с левым выравниванием для обеих колонок (`РУС` | `ENG`) и отдельными заголовками пунктов над каждой колонкой:
     * клик по тексту или ячейке таблицы → inline-редактирование;
     * кнопки `✚ Добавить раздел`, `✚ Добавить пункт`, `✚ Строка`, `✖ Удалить` сразу мутируют `docEditorState.draftJson`;
     * переключение на вкладку **«JSON (исходник)»** мгновенно показывает обновлённый JSON в **Monaco Editor** (и наоборот — правка в Monaco сразу отражается в Предпросмотре);
     * любое изменение выставляет `isDirty = true` и `pdfInvalidated = true` (вкладка PDF недоступна до сохранения и новой генерации).
3. **Monaco Editor (`frontend/vendor/monaco/`):**
   - Офлайн-подключение без CDN;
   - Подсветка синтаксиса JSON в темах `callidus-dark` и `callidus-light`;
   - `Ctrl+F` / `Ctrl+H` (поиск/замена), сворачивание разделов, форматирование, **прямоугольное/мультикурсорное выделение средней кнопкой мыши** (`columnSelection` / `multiCursorModifier`);
   - Встроенные маркеры ошибок Pydantic (`monaco.editor.setModelMarkers`) с переходом к нужной строке.

### 3.6. Реактивное обновление ВРК и ВЭ (`registry_sync_service.py`)

Точки вызова `sync_registries_for_equipment(db, project_id, pe_ids)`:
* регистрация документа в матрице (`+`, групповой документ, серия ПС, пакетный импорт);
* изменение шифра, наименования или привязанного оборудования документа (`PATCH /api/docs/{id}`, `PUT /api/docs/{id}/equipment`);
* удаление документа в корзину или восстановление из корзины.

Логика обновления каждого затронутого документа `vrk`/`vrs` (и `ve`):
* если текущая версия `status == DRAFT` → `user_content_json` обновляется на месте, `needs_rebuild = True`;
* если текущая версия в любом другом статусе (`IN_REVIEW`, `APPROVED`, `SUPERSEDED`, `ANNULLED`) → автоматически создаётся новая версия `v(N+1)` в статусе `DRAFT` с обновлённым составом, `current_version_id` переключается на неё, `needs_rebuild = True`.

### 3.7. Глобальный поиск и замена по JSON (PyCharm-стиль)

* **API (`app/api/routers/search.py`):**
  - `POST /api/search/json/preview` — поиск по области (`project_id`, `task_id`, `kd_group`, `doc_types`, `document_ids`), параметры: `query`, `replace_with`, `is_regex`, `case_sensitive`, `whole_word`, `key_filter`, `lang_filter` (`all`/`rus`/`eng`). Возвращает сгруппированные по документам совпадения с точным `json_path`, строкой и diff `before` → `after`.
  - `POST /api/search/json/apply` — применяет выбранные совпадения (с выбором политики для `approved`: `branch_new_version` или `skip`), фиксирует снимок в `bulk_patch_logs`, выставляет `needs_rebuild = True` и запускает `sync_registries_for_equipment` при необходимости.
  - `POST /api/search/json/undo/{log_id}` — откат последней массовой замены.

### 3.8. Очередь генерации и медиафайлы

* **Очередь (`job_service.py`):**
  - `DELETE /api/jobs` — очистка завершённых/ошибочных/отменённых заданий (опционально `?include_active=true` для отмены стоящих в очереди);
  - `lifespan` при старте и остановке сервера автоматически переводит незавершённые джобы в `cancelled` и очищает историю очереди (флаг `CLEAR_QUEUE_ON_LIFECYCLE=True` в `config.py`).
* **Медиафайлы (`media_service.py`):**
  - Исправление критической ошибки `from fastapi import Path` → `from pathlib import Path` (перенос всей логики аплоада из роутеров в `media_service.py`);
  - Проверка расширения, MIME-типа и лимита размера (10 МБ), очистка старых файлов `cover.*` / `photo.*`, отдача с `Cache-Control: public, max-age=31536000, immutable` и версионированным URL `?v=<sha8>`.


### 3.9. Архитектура «Единого источника истины» (SSOT, Этапы 0–2)

1. **Политика владения полями (`app/domain/ssot_policy.py`):**
   - `SSOT_LOCKED` (`unit.product_name_*`, `unit.kks_code`, `unit.kd_designation_*`, `unit.serial_number`, `company.company_*`, `company.okpd_code`) — изменяются только в источнике истины (`Equipment`, `ProjectEquipment`, `Organization`); попытки локальной перезаписи в `DocumentVersionOverride` отклоняются (`HTTP 409`), а конфликтующие значения в `user_content_json` блокируются резолвером с фиксацией в `blocked_overrides`.
   - `INHERITED_OVERRIDABLE` (`unit.specifications`, `unit.materials`, `unit.welds`, `unit.valves`, `unit.delivery_set`, `company.designer/inspector/norm_control/approver_*`) — допускают локальный `DocumentVersionOverride` с обязательными `reason` и `author`.
   - `DOCUMENT_SCOPED` (`metadata.*`, `signing_dates.*`, разделы контента) — редактируются свободно на изменяемых версиях (`DRAFT` / `IN_REVIEW`).
2. **Схема БД и версионность (миграция `c3d4e5f6a7b8_stage1_ssot_schema.py`):**
   - `equipment.ssot_data`, `project_equipment.serial_number`, `project_equipment.ssot_overrides`;
   - `document_equipment.role` (`primary` / `analog` / `component`), `document_links.sync_policy` + запрет петель `ck_doc_link_no_self_loop`;
   - `document_versions`: `signing_dates`, `drift_status` (`synced` / `soft_drift` / `drifted`), `drift_reasons_json`, `rendered_builder_backend`, `rendered_builder_version`, `ssot_sources_json`;
   - новая таблица `document_version_overrides` (`version_id`, `field_path`, `value_json`, `reason`, `author`, `approved_by`, `is_active`).
3. **Резолвер, `dry_run_diff` и API (`ssot_resolver.py`, `ssot_diff.py`, `ssot_service.py`, `app/api/routers/ssot.py`):**
   - `ContextAssembler.build_resolution_report(...)` возвращает `ResolutionReportDTO` с картой источников `sources_used`, применёнными и заблокированными переопределениями, каноническим `context_hash` и предрендер-предупреждениями (интегрированными в `linter_service.py`).
   - `GET /api/docs/{id}/versions/{vid}/drift-diff` вычисляет точный diff между `resolved_snapshot_json` и актуальным SSOT-контекстом без волатильного шума и неактивных ролей подписантов.
   - `GET/PUT/DELETE /api/docs/{id}/versions/{vid}/overrides` управляют локальными переопределениями с жёсткой проверкой ГОСТ 2.051 (`APPROVED`/`SUPERSEDED`/`ANNULLED` возвращают `HTTP 409`).


### 3.10. Точечная инвалидация, граф зависимостей и фиксация в воркере (SSOT, Этап 3)

1. **Граф зависимостей (`app/domain/ssot_graph.py`):**
   - Конвенция направления рёбер `DocumentLink`: `source_doc_id --[link_type]--> target_doc_id` означает «`source_doc_id` зависит от / ссылается на `target_doc_id`» (единообразно с `Document.outgoing_links` в `docs.py`).
   - При изменении `target_doc_id` BFS-обход (`collect_downstream_impacts`) помечает зависимые `source_doc_id`:
     * `derived_from` / `sync_policy="strict"` → `DRIFTED` (`upstream_doc_updated`);
     * `references` / `supplements` / `sync_policy="soft"` → `SOFT_DRIFT` (`referenced_doc_updated`);
     * `sync_policy="manual"` → пропускается.
   - `detect_dependency_cycle` предотвращает создание петель и циклов зависимостей.
2. **Целевая инвалидация без «широкого радиуса поражения» (`ssot_invalidation_core.py`, `ssot_invalidation_service.py`):**
   - `PATCH /api/equipment/{id}` → `invalidate_for_equipment`: помечает только документы, привязанные через активные `ProjectEquipment`, и распространяет дрифт вниз по `DocumentLink`.
   - `PATCH /api/organizations/{id}` → `invalidate_for_organization`: помечает только документы, где организация выступает эффективным `issuer`, либо привязанные к её `Equipment` как `manufacturer` / `supplier`.
   - `POST/PATCH/DELETE /api/signers` → `invalidate_for_signer`: учитывает матрицу ролей `DOC_TYPE_SIGNER_MATRIX` (плюс fallback `inspector → norm_control`), эффективную организацию документа и флаг `is_default_for_role` (не трогает неактивные типы, чужие организации и недефолтных подписантов).
3. **Матрица влияния, защита ГОСТ 2.051 и финализация в `workers/generation_worker.py`:**
   - `app/services/ssot_impact_service.py` обслуживает `GET /api/ssot/equipment/{id}/impact` и `POST /api/ssot/rebuild-drifted` (`only_drifted=True`, `exclude_immutable=True`).
   - Утверждённые/неизменяемые текущие версии (`APPROVED` / `SUPERSEDED` / `ANNULLED`) при дрифте получают пометку `requires_new_revision=True`, не перезаписываются на месте и пропускаются при пакетной пересборке.
   - Воркер собирает контекст через `ContextAssembler.build_resolution_report`, сохраняет `DOCX` и `docx_sha256` до запуска Word COM (защита артефакта при сбоях COM), а после успешного COM сбрасывает `drift_status = SYNCED`, фиксирует `rendered_builder_backend/version` и `ssot_sources_json`, и запускает downstream-инвалидацию.


### 3.11. UI-слой SSOT: матрица влияния, diff-аудит и переопределения (SSOT, Этап 4)

1. **API-клиент (`frontend/js/core/api/ssot.js`, реэкспорт в `api/index.js`):**
   - Подключает все эндпоинты `app/api/routers/ssot.py`: `getResolutionReport`, `getDriftDiff`, `listVersionOverrides`, `upsertVersionOverride`, `deleteVersionOverride`, `getEquipmentImpact`, `propagateDocumentDrift`, `checkDocumentLinkCycle`, `rebuildDriftedDocs`.
2. **Карточка изделия (`frontend/js/views/equipment_modal.js`):**
   - Отображает **SSOT-матрицу связанных документов** (`total`, `drifted`, `soft_drifted`, `immutable_drifted`), кнопку просмотра `Diff` по каждому документу и кнопку **`▶ Пересобрать устаревшие`** (`POST /api/ssot/rebuild-drifted` с `only_drifted=True, exclude_immutable=True`) с мгновенным открытием `QueueDrawer`.
   - Форма редактирования изделия включает валидируемое JSON-поле канонических `ssot_data` (`specifications`, `materials`, `welds`, `valves`, `delivery_set`).
3. **Карточка документа (`document_detail.js`, `doc_editor_tabs.js`, `doc_meta_sidebar.js`, `ssot_modals.js`, `doc_spread_modal.js`):**
   - Декомпозирована с 781 строки на модули по 145–305 строк без потери функциональности.
   - Показывает верхний баннер дрифта/заблокированных SSOT-правок, блок **«SSOT и переопределения»** (статус, билдер, хэш, источники, активные overrides, кнопка `Diff`, кнопка `Overrides` с быстрым сбросом *«✖ К SSOT»*), а также бейджи `SSOT` / `Override` на наследуемых реквизитах и защиту утверждённых версий по ГОСТ 2.051 (предлагает создать `v(N+1)` в статусе `DRAFT`).


### 3.12. Программный сборщик `python-docx` и стыковка с эталонными данными (Этап 5)

1. **Два движка сборки в `engine/pipeline.py`:**
   - **Зафиксированный стандартный движок:** `PythonDocxBuilder v2.2.0` (`"python_docx"`, `"2.2.0"`) используется по умолчанию для всех проектов (`render_backend = "python_docx"` / `"word"` / `None`), без выбора движка в UI.
   - Legacy-сборщик `ModularDocxBuilder` (`"docxtpl"`, `"1.0.0"`) доступен только при явном указании `render_backend = "docxtpl"` / `"legacy"`.
2. **Нулевые риски `wdFileCorrupted` (`ooxml_utils.py`, `eskd_stamps.py`, `pydocx_tables.py`, `python_docx_builder.py`):**
   - Титульный лист, блок утверждения с PNG-подписями, колонтитулы ГОСТ 2.104 (Форма 2а с полями `PAGE`/`NUMPAGES`) и лист регистрации изменений (ГОСТ 2.503) строятся на чистых таблицах `python-docx` без `mc:AlternateContent`, VML и текстовых полей.
   - После каждого `doc.save()` автоматически выполняется `ensure_unique_drawing_ids()` и `validate_docx_ooxml()` (проверяет отсутствие вложенных `<w:drawing>`, отсутствие `<w:drawing>` внутри `<mc:Fallback>`, валидность всех `r:embed` и уникальность `docPr/@id` / `cNvPr/@id`).
3. **Интеграция с хэшем и воркером:**
   - `LocalGenerationWorker` определяет целевой движок по `project.render_backend`, передаёт `(builder_backend, builder_version)` в `ContextAssembler.build_resolution_report(...)` и `DocumentPipeline.build_word(...)`, а `ssot_service.compute_version_drift_diff` автоматически фиксирует смену билдера (`builder_changed = True`) при переключении проекта с `word` на `python_docx`.

---

## 4. UX/UI-система (Callidus Design Engine v3.0)

1. **Единый Liquid Glass:** все карточки, панели таблиц, модальные окна, дроверы, поля ввода и плитки оформлены в едином стеклянном стиле (`.glass-panel`). Для плавности 60 FPS `backdrop-filter` применяется к контейнерам-оболочкам, а не к отдельным ячейкам таблиц.
2. **Живая аура фона + хаотичная аура плиток:**
   - Фон: отдельный fixed-слой `.ambient-aura` с 3 медленно дрейфующими радиальными пятнами (CSS-анимация `transform` + `opacity`, цикл 32–48 с, пауза при `prefers-reduced-motion`).
   - Плитки: детерминированный генератор по `id` сущности задаёт уникальные координаты центров свечения, угол, радиус и баланс акцентов (`--aura-x1/y1`, `--aura-x2/y2`, `--aura-angle`, `--aura-alpha`).
3. **Унифицированные кнопки-символы:**
   - `✚` — Создать / Добавить (`aria-label` + `title`);
   - `✎` — Изменить / Заменить;
   - `✖` — Удалить / В корзину.
4. **Плитка и строка создания:** в «Проектах», «Оборудовании» и «Задачах» вместо верхней кнопки «+ Создать...» первой или последней позицией рендерится пунктирная стеклянная плитка/строка с крупной иконкой `✚`.
5. **Единый компонент таблиц (`DataTable`):**
   - Вертикальная структура: `[Верхняя панель управления: поиск, фильтры, тумблеры, панель массовых действий]` → `[Липкая шапка <thead>]` → `[Скроллируемые строки с чекбоксами]`.
   - Применяется во всех списках: Проекты, Оборудование (столбец «Обозначение»), Системы, Задачи, Документы, Корзина, Справочники, Матрица.
6. **Единая панель управления на странице документа:**
   - Группа 1 (проверка и наполнение): `[✓ Линтер]` `[Промпт NotebookLM | ↻ Обновить ВРК/ВЭ]`
   - Группа 2 (версии и выпуск): `[✚ Версия]` `[▶ Сгенерировать]`
   - Группа 3 (опасные действия, отделена разделителем): `[✖ В корзину]`
7. **Группировка оборудования в карточке документа:**
   - Оборудование сгруппировано по типоразмеру `Equipment` (клик по заголовку группы или по конкретному бейджу KKS открывает карточку оборудования);
   - Рядом с заголовком блока — кнопка `✚` («Распространить документ на другие изделия»).
8. **Адаптивная вёрстка (узкое окно / мобильный формат):**
   - `≤ 1100px`: карточка документа перестраивается в 1 колонку, боковая панель версий/реквизитов переходит в компактный аккордеон или выдвижную панель.
   - `≤ 820px`: верхний док сворачивается в компактную шапку с кнопкой меню `☰`, открывающей левую выдвижную стеклянную панель навигации; двуязычный предпросмотр переключается в вертикальный стек или табы `РУС / ENG`; матрица сохраняет скролл и липкую левую колонку с уменьшенной шириной.
