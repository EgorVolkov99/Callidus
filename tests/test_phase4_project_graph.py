from __future__ import annotations

from app.db.base import utcnow
from app.db.models import (
    Document,
    DocumentEquipment,
    Equipment,
    Project,
    ProjectEquipment,
    ProjectSystem,
)
from app.services.project_graph_service import build_project_structure_graph


def test_project_structure_graph_root_subsystems_and_soft_deleted_handling(db_session):
    proj = Project(code="G_PROJ", name="Граф проекта", plant_name_rus="АЭС «Аккую»")
    db_session.add(proj)
    db_session.flush()

    s_root = ProjectSystem(project_id=proj.id, code="00XJ", name_rus="Системы РДГУ")
    db_session.add(s_root)
    db_session.flush()

    s_sub = ProjectSystem(project_id=proj.id, parent_id=s_root.id, code="00XJV", name_rus="Масляная система")
    s_deleted = ProjectSystem(
        project_id=proj.id, parent_id=s_root.id, code="00XJD", name_rus="Удалённая система", deleted_at=utcnow()
    )
    db_session.add_all([s_sub, s_deleted])
    db_session.flush()

    eq1 = Equipment(name_rus="Клапан запорный", kd_designation="ТДГУ.491.03.10.00.000")
    eq2 = Equipment(name_rus="Дизель-генератор", kd_designation="ТДГУ.100.00.00.000")
    db_session.add_all([eq1, eq2])
    db_session.flush()

    # 1) Оборудование на верхнем уровне проекта (system_id=None)
    pe_root = ProjectEquipment(project_id=proj.id, equipment_id=eq2.id, system_id=None, kks_code="00XJA01EG001")
    # 2) Оборудование в подсистеме 2-го уровня (2 шт. одного типоразмера)
    pe_sub1 = ProjectEquipment(project_id=proj.id, equipment_id=eq1.id, system_id=s_sub.id, kks_code="00XJV35AA401")
    pe_sub2 = ProjectEquipment(project_id=proj.id, equipment_id=eq1.id, system_id=s_sub.id, kks_code="00XJV35AA402")
    # 3) Оборудование, чья система удалена в корзину (должно безопасно всплыть на корень с orphan_system=True)
    pe_orphan = ProjectEquipment(project_id=proj.id, equipment_id=eq1.id, system_id=s_deleted.id, kks_code="00XJD10AA001")
    db_session.add_all([pe_root, pe_sub1, pe_sub2, pe_orphan])
    db_session.flush()

    doc = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.491.03 ТК")
    db_session.add(doc)
    db_session.flush()
    db_session.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe_sub1.id))
    db_session.commit()

    graph = build_project_structure_graph(db_session, proj.id)

    assert graph["project"]["code"] == "G_PROJ"
    assert graph["stats"]["systems_count"] == 2  # s_deleted исключена
    assert graph["stats"]["equipment_positions_count"] == 4
    assert graph["stats"]["root_equipment_count"] == 2  # pe_root + pe_orphan

    orphan_entry = next(x for x in graph["root_equipment_items"] if x["kks_code"] == "00XJD10AA001")
    assert orphan_entry["orphan_system"] is True

    # Проверяем вложенность 00XJ -> 00XJV -> 2 клапана (1 группа КД, 1 документ)
    assert len(graph["systems"]) == 1
    sys0 = graph["systems"][0]
    assert sys0["code"] == "00XJ"
    assert sys0["total_equipment_count"] == 2
    assert len(sys0["subsystems"]) == 1
    sub0 = sys0["subsystems"][0]
    assert sub0["code"] == "00XJV"
    assert sub0["direct_equipment_count"] == 2
    assert len(sub0["equipment_groups"]) == 1
    assert sub0["equipment_groups"][0]["count"] == 2
    assert sub0["equipment_groups"][0]["docs_count"] == 1
