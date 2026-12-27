from __future__ import annotations

import pytest
from app.db.models import (
    Document,
    DocumentEquipment,
    DocumentVersion,
    DocVersionStatus,
    Equipment,
    Organization,
    Project,
    ProjectEquipment,
    ProjectSystem,
    Signer,
    Task,
    TaskDocument,
    TaskEquipment,
)
from app.domain.context_hasher import compute_context_hash, is_version_pdf_stale
from app.domain.doc_schema_catalog import build_empty_json
from app.services.context_assembler import ContextAssembler
from app.services.json_search_service import (
    JsonSearchApplyIn,
    JsonSearchPreviewIn,
    apply_json_replace,
    preview_json_search,
    undo_json_replace,
)
from app.services.linter_service import lint_document
from app.services.preview_service import validate_and_build_draft_preview
from app.services.project_graph_service import build_project_structure_graph
from app.services.registry_sync_service import sync_registries_for_equipment
from app.services.trash_service import (
    EntityType,
    TrashConflictError,
    empty_trash,
    estimate_delete_impact,
    get_trash_counts,
    hard_delete_entity,
    restore_entity,
    soft_delete_entities,
)


def test_full_akkuyu_pdm_v2_lifecycle(db_session, tmp_storage):
    """
    Сквозной тест Callidus PDM v2.0 (Фазы 0–7):
    1. Проект без дефолтного шаблона/языка + дерево систем + оборудование на корне и в 3 подсистемах.
    2. Граф структуры проекта (build_project_structure_graph).
    3. Документы с пустыми шаблонами JSON + блокировка без шаблона -> наследование от задачи.
    4. Упрощение 3 систем на титульнике (LCA) + перегенерация DRAFT (context_hash / pdf_stale).
    5. Реактивное автообновление ВРК (DRAFT на месте, IN_REVIEW -> ветвление v2).
    6. Двусторонний черновой предпросмотр (preview_draft) без мутации БД.
    7. Глобальный поиск и замена JSON + откат (Undo).
    8. Некаскадное и каскадное удаление в единую корзину + защита ссылок + пакетное восстановление + очистка.
    """
    # 1. Организация, подписант, проект без дефолтных шаблона/языка
    org = Organization(
        full_name_rus="ООО «ТД Групп»",
        full_name_eng="TD Group LLC",
        short_name_rus="ТД Групп",
        is_issuer=True,
        is_default_issuer=True,
    )
    db_session.add(org)
    db_session.flush()
    db_session.add(
        Signer(
            organization_id=org.id,
            last_name_rus="Волков",
            last_name_eng="Volkov",
            role="designer",
            is_default_for_role=True,
        )
    )

    proj = Project(
        code="AKKUYU_E2E",
        name="АЭС Аккую — Комплект РДГУ",
        plant_name_rus="АЭС «АККУЮ» 1, 2, 3, 4",
        plant_name_eng="AKKUYU NPP 1, 2, 3, 4",
        master_title=None,
        language=None,
        issuing_org_id=org.id,
    )
    db_session.add(proj)
    db_session.flush()

    s_root = ProjectSystem(
        project_id=proj.id,
        code="00XJ",
        name_rus="Вспомогательные системы РДГУ",
        name_eng="EDG auxiliary systems",
    )
    db_session.add(s_root)
    db_session.flush()
    s1 = ProjectSystem(project_id=proj.id, parent_id=s_root.id, code="00XJG", name_rus="Охлаждение", name_eng="Cooling")
    s2 = ProjectSystem(project_id=proj.id, parent_id=s_root.id, code="00XJN", name_rus="Топливная", name_eng="Fuel")
    s3 = ProjectSystem(project_id=proj.id, parent_id=s_root.id, code="00XJV", name_rus="Масляная", name_eng="Lube oil")
    db_session.add_all([s1, s2, s3])
    db_session.flush()

    eq_valve = Equipment(name_rus="Клапан запорный", name_eng="Globe valve", kd_designation="ТДГУ.491.03.10.00.000")
    eq_gen = Equipment(name_rus="РДГУ в сборе", name_eng="EDG assembly", kd_designation="ТДГУ.000.00.00.000")
    db_session.add_all([eq_valve, eq_gen])
    db_session.flush()

    pe_root = ProjectEquipment(project_id=proj.id, equipment_id=eq_gen.id, system_id=None, kks_code="00XJA01EG001")
    pe1 = ProjectEquipment(project_id=proj.id, equipment_id=eq_valve.id, system_id=s1.id, kks_code="00XJG10AA001")
    pe2 = ProjectEquipment(project_id=proj.id, equipment_id=eq_valve.id, system_id=s2.id, kks_code="00XJN10AA001")
    pe3 = ProjectEquipment(project_id=proj.id, equipment_id=eq_valve.id, system_id=s3.id, kks_code="00XJV10AA001")
    db_session.add_all([pe_root, pe1, pe2, pe3])
    db_session.flush()

    # 2. Проверяем граф структуры проекта
    graph = build_project_structure_graph(db_session, proj.id)
    assert graph["stats"]["root_equipment_count"] == 1
    assert graph["stats"]["systems_count"] == 4
    assert graph["systems"][0]["total_equipment_count"] == 3

    # 3. Задача и документы с пустым шаблоном JSON
    task = Task(project_id=proj.id, title="Выпуск комплекта РД")
    db_session.add(task)
    db_session.flush()
    for pe in (pe1, pe2, pe3):
        db_session.add(TaskEquipment(task_id=task.id, project_equipment_id=pe.id))

    doc_tk = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.491.03.00.00.000 ТК", title_rus="ТУ на ремонт", is_group=True)
    doc_vrk = Document(project_id=proj.id, doc_type="vrk", designation="ТДГУ.491.03.00.00.000 ВРК", title_rus="ВРК", is_group=True)
    db_session.add_all([doc_tk, doc_vrk])
    db_session.flush()
    for i, pe in enumerate((pe1, pe2, pe3)):
        db_session.add(DocumentEquipment(document_id=doc_tk.id, project_equipment_id=pe.id, sort_order=i))
        db_session.add(DocumentEquipment(document_id=doc_vrk.id, project_equipment_id=pe.id, sort_order=i))

    tk_json = build_empty_json("tk")
    tk_json["tk_introduction"]["sphere_of_action"] = {"rus": "Клапан DN 50 для АЭС", "eng": "Valve DN 50 for NPP"}
    v_tk = DocumentVersion(document_id=doc_tk.id, version_num=1, status=DocVersionStatus.DRAFT, user_content_json=tk_json)
    v_vrk = DocumentVersion(document_id=doc_vrk.id, version_num=1, status=DocVersionStatus.DRAFT, user_content_json={})
    db_session.add_all([v_tk, v_vrk])
    db_session.flush()
    doc_tk.current_version_id = v_tk.id
    doc_vrk.current_version_id = v_vrk.id
    db_session.add_all([
        TaskDocument(task_id=task.id, document_id=doc_tk.id, target_version_id=v_tk.id),
        TaskDocument(task_id=task.id, document_id=doc_vrk.id, target_version_id=v_vrk.id),
    ])
    db_session.commit()

    # Без шаблона/языка Линтер фиксирует ошибки, а strict assemble блокирует сборку
    lint_missing = lint_document(db_session, doc_tk.id)
    assert any(i["code"] == "MISSING_TEMPLATE" for i in lint_missing["issues"])
    with pytest.raises(ValueError):
        ContextAssembler(db_session).assemble(doc_tk.id, strict_template=True)

    # Назначаем шаблон/язык на задаче -> сборка проходит, системы свёрнуты через LCA
    task.master_title_override = "base"
    task.language_override = "rus-eng"
    db_session.commit()

    assembler = ContextAssembler(db_session)
    raw_ctx, _ = assembler.assemble(doc_tk.id, strict_template=True)
    assert raw_ctx["metadata"]["master_title"] == "base"
    assert raw_ctx["unit"]["product_system_rus"] == "Вспомогательные системы РДГУ (00XJG, 00XJN, 00XJV)"

    # 4. Имитация сборки PDF + проверка pdf_stale после смены шаблона на DRAFT
    v_tk.pdf_path = "vault/p_1/d_1/v_1/doc.pdf"
    v_tk.rendered_context_hash = compute_context_hash(raw_ctx)
    db_session.commit()
    assert is_version_pdf_stale(assembler.compute_version_context_hash(doc_tk.id), v_tk) is False

    doc_tk.master_title_override = "nikimt"
    db_session.commit()
    assert is_version_pdf_stale(assembler.compute_version_context_hash(doc_tk.id), v_tk) is True

    # 5. Реактивное автообновление ВРК (DRAFT -> на месте; IN_REVIEW -> новая v2)
    sync1 = sync_registries_for_equipment(db_session, proj.id, [pe1.id], trigger_doc_id=doc_tk.id)
    assert doc_vrk.id in sync1["updated_vrk_ids"] and sync1["branched_ids"] == []

    v_vrk.status = DocVersionStatus.IN_REVIEW
    doc_zik = Document(project_id=proj.id, doc_type="zik", designation="ТДГУ.491.03.00.00.000 ЗИК", title_rus="ЗИК")
    db_session.add(doc_zik)
    db_session.flush()
    db_session.add(DocumentEquipment(document_id=doc_zik.id, project_equipment_id=pe1.id))
    v_zik = DocumentVersion(document_id=doc_zik.id, version_num=1, status=DocVersionStatus.DRAFT, user_content_json=build_empty_json("zik"))
    db_session.add(v_zik)
    db_session.flush()
    doc_zik.current_version_id = v_zik.id
    db_session.commit()

    sync2 = sync_registries_for_equipment(db_session, proj.id, [pe1.id], trigger_doc_id=doc_zik.id)
    assert doc_vrk.id in sync2["branched_ids"]
    db_session.refresh(doc_vrk)
    v_vrk2 = db_session.get(DocumentVersion, doc_vrk.current_version_id)
    assert v_vrk2.version_num == 2
    assert any("ЗИК" in r["designation"] for r in v_vrk2.user_content_json["repair_docs_data"]["product_docs"]["rus"])

    # 6. Двусторонний черновой предпросмотр (без сохранения в БД)
    draft_copy = dict(v_tk.user_content_json)
    draft_copy["tk_warranties"] = {"warranty_period": {"rus": "36 месяцев", "eng": "36 months"}}
    pv_draft = validate_and_build_draft_preview(db_session, doc_tk.id, draft_copy, v_tk.id)
    assert pv_draft["valid"] is True
    assert any(s["key"] == "tk_warranties" for s in pv_draft["preview"]["sections"])

    # 7. Глобальный поиск, замена и Undo
    prev = preview_json_search(db_session, JsonSearchPreviewIn(project_id=proj.id, query="DN 50", replace_with="DN 100"))
    assert prev["total_matches"] == 2
    app_res = apply_json_replace(db_session, JsonSearchApplyIn(project_id=proj.id, query="DN 50", replace_with="DN 100"))
    assert app_res["affected_documents"] == 1 and app_res["log_id"] is not None
    db_session.refresh(v_tk)
    assert "DN 100" in v_tk.user_content_json["tk_introduction"]["sphere_of_action"]["rus"]

    undo_json_replace(db_session, app_res["log_id"])
    db_session.refresh(v_tk)
    assert "DN 50" in v_tk.user_content_json["tk_introduction"]["sphere_of_action"]["rus"]

    # 8. Универсальная корзина: некаскадное удаление -> защита -> восстановление -> каскадное -> очистка
    impact = estimate_delete_impact(db_session, EntityType.PROJECT.value, [proj.id])
    assert impact["can_cascade"] is True and impact["impact"]["documents"] == 3

    soft_delete_entities(db_session, EntityType.PROJECT.value, [proj.id], cascade=False)
    with pytest.raises(TrashConflictError):
        hard_delete_entity(db_session, EntityType.PROJECT.value, proj.id)
    restore_entity(db_session, EntityType.PROJECT.value, proj.id)

    soft_delete_entities(db_session, EntityType.PROJECT.value, [proj.id], cascade=True)
    assert get_trash_counts(db_session)["total"] > 0
    restore_entity(db_session, EntityType.PROJECT.value, proj.id, restore_batch=True)
    assert get_trash_counts(db_session)["total"] == 0

    soft_delete_entities(db_session, EntityType.PROJECT.value, [proj.id], cascade=True)
    emptied = empty_trash(db_session)
    assert emptied["skipped_active_refs"] == 0
    assert get_trash_counts(db_session)["total"] == 0
