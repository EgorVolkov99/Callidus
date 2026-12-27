from __future__ import annotations

import pytest
from datetime import timedelta
from sqlalchemy import select

from app.db.base import utcnow
from app.db.models import (
    Document,
    DocumentEquipment,
    DocumentVersion,
    DocVersionStatus,
    Equipment,
    Project,
    ProjectEquipment,
    ProjectSystem,
    Task,
    TaskDocument,
    TaskEquipment,
)
from app.services.trash_service import (
    EntityType,
    TrashConflictError,
    TrashValidationError,
    empty_trash,
    estimate_delete_impact,
    get_trash_counts,
    hard_delete_entity,
    list_trash_summary,
    purge_expired_trash,
    restore_entity,
    soft_delete_entities,
)


def _seed_sample_graph(db):
    proj = Project(code="AKKUYU_T1", name="Тест проект", master_title=None, language=None)
    db.add(proj)
    db.flush()

    sys_parent = ProjectSystem(project_id=proj.id, code="00XJ", name_rus="Системы РДГУ")
    db.add(sys_parent)
    db.flush()
    sys_child = ProjectSystem(
        project_id=proj.id, parent_id=sys_parent.id, code="00XJV", name_rus="Масляная система"
    )
    db.add(sys_child)
    db.flush()

    eq = Equipment(name_rus="Клапан запорный", kd_designation="ТДГУ.491.03.10.00.000")
    db.add(eq)
    db.flush()

    pe = ProjectEquipment(
        project_id=proj.id, equipment_id=eq.id, system_id=sys_child.id, kks_code="00XJV35AA401"
    )
    db.add(pe)
    db.flush()

    task = Task(project_id=proj.id, title="Выпуск комплекта РД")
    db.add(task)
    db.flush()
    db.add(TaskEquipment(task_id=task.id, project_equipment_id=pe.id))

    doc = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.491.03.00.00.000 ТК")
    db.add(doc)
    db.flush()
    db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe.id))

    v1 = DocumentVersion(
        document_id=doc.id, version_num=1, status=DocVersionStatus.DRAFT, user_content_json={"a": 1}
    )
    v2 = DocumentVersion(
        document_id=doc.id, version_num=2, status=DocVersionStatus.DRAFT, user_content_json={"a": 2}
    )
    db.add_all([v1, v2])
    db.flush()
    doc.current_version_id = v2.id
    db.add(TaskDocument(task_id=task.id, document_id=doc.id, target_version_id=v2.id))
    db.commit()

    return {
        "project": proj,
        "sys_parent": sys_parent,
        "sys_child": sys_child,
        "equipment": eq,
        "pe": pe,
        "task": task,
        "doc": doc,
        "v1": v1,
        "v2": v2,
    }


def test_project_nullable_defaults_and_non_cascade_delete_protects_active_refs(db_session):
    g = _seed_sample_graph(db_session)
    proj = g["project"]
    assert proj.master_title is None
    assert proj.language is None

    impact = estimate_delete_impact(db_session, EntityType.PROJECT.value, [proj.id])
    assert impact["can_cascade"] is True
    assert impact["impact"]["systems"] == 2
    assert impact["impact"]["documents"] == 1
    assert impact["impact"]["tasks"] == 1

    # Некаскадное удаление проекта: связанные сущности остаются активными
    soft_delete_entities(db_session, EntityType.PROJECT.value, [proj.id], cascade=False)
    db_session.refresh(proj)
    db_session.refresh(g["doc"])
    assert proj.deleted_at is not None
    assert g["doc"].deleted_at is None

    # Попытка окончательно удалить проект при живых документах -> ConflictError
    with pytest.raises(TrashConflictError):
        hard_delete_entity(db_session, EntityType.PROJECT.value, proj.id)

    # Восстановление проекта
    restore_entity(db_session, EntityType.PROJECT.value, proj.id)
    db_session.refresh(proj)
    assert proj.deleted_at is None


def test_cascade_delete_and_batch_restore(db_session):
    g = _seed_sample_graph(db_session)
    proj = g["project"]

    res = soft_delete_entities(db_session, EntityType.PROJECT.value, [proj.id], cascade=True)
    assert res["cascaded"]["systems"] == 2
    assert res["cascaded"]["project_equipment"] == 1
    assert res["cascaded"]["tasks"] == 1
    assert res["cascaded"]["documents"] == 1

    counts = get_trash_counts(db_session)
    assert counts["project"] == 1
    assert counts["system"] == 2
    assert counts["project_equipment"] == 1
    assert counts["task"] == 1
    assert counts["document"] == 1
    assert counts["total"] == 6

    # Восстановление всего пакета одним действием
    restored = restore_entity(db_session, EntityType.PROJECT.value, proj.id, restore_batch=True)
    assert restored["restored_counts"]["project"] == 1
    assert restored["restored_counts"]["documents" if "documents" in restored["restored_counts"] else "document"] == 1
    assert get_trash_counts(db_session)["total"] == 0


def test_version_soft_delete_switches_current_and_blocks_last_version(db_session):
    g = _seed_sample_graph(db_session)
    doc, v1, v2 = g["doc"], g["v1"], g["v2"]

    # Удаляем актуальную v2 -> current_version_id должен переключиться на v1
    soft_delete_entities(db_session, EntityType.VERSION.value, [v2.id])
    db_session.refresh(doc)
    db_session.refresh(v2)
    assert v2.deleted_at is not None
    assert doc.current_version_id == v1.id
    assert doc.needs_rebuild is True

    # Попытка удалить последнюю оставшуюся v1 должна быть заблокирована
    with pytest.raises(TrashValidationError):
        soft_delete_entities(db_session, EntityType.VERSION.value, [v1.id])

    # Восстановление v2 из корзины
    restore_entity(db_session, EntityType.VERSION.value, v2.id)
    db_session.refresh(v2)
    assert v2.deleted_at is None


def test_empty_trash_and_purge_expired_bottom_up(db_session, tmp_storage):
    g = _seed_sample_graph(db_session)

    # Каскадно удаляем весь проект и изделие каталога
    soft_delete_entities(db_session, EntityType.PROJECT.value, [g["project"].id], cascade=True)
    soft_delete_entities(db_session, EntityType.EQUIPMENT.value, [g["equipment"].id], cascade=False)

    summary = list_trash_summary(db_session)
    assert summary["counts"]["total"] == 7

    # Очистка корзины должна удалить всё в правильном порядке без FK-ошибок
    res = empty_trash(db_session)
    assert res["skipped_active_refs"] == 0
    assert res["deleted_count"] == 7
    assert get_trash_counts(db_session)["total"] == 0

    # Проверяем автоочистку >30 дней
    p2 = Project(code="OLD_PROJ", name="Старый проект")
    p2.deleted_at = utcnow() - timedelta(days=35)
    db_session.add(p2)
    db_session.commit()

    purged = purge_expired_trash(db_session)
    assert purged == 1
    assert db_session.scalar(select(Project).where(Project.code == "OLD_PROJ")) is None
