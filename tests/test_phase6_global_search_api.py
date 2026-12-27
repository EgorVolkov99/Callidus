from __future__ import annotations

from app.db.models import (
    Document,
    DocumentEquipment,
    DocumentVersion,
    DocVersionStatus,
    Equipment,
    Project,
    ProjectEquipment,
)
from app.services.json_search_service import (
    JsonSearchApplyIn,
    JsonSearchPreviewIn,
    apply_json_replace,
    list_json_patch_logs,
    preview_json_search,
    undo_json_replace,
)


def _seed_search_docs(db):
    proj = Project(code="GS6", name="Поиск Фаза 6", master_title="base", language="rus-eng")
    db.add(proj)
    db.flush()

    eq1 = Equipment(name_rus="Клапан 491", kd_designation="ТДГУ.491.03.10.00.000", default_specs={"group_code": "491.03"})
    eq2 = Equipment(name_rus="Насос 100", kd_designation="ТДГУ.100.00.00.000", default_specs={"group_code": "100.00"})
    db.add_all([eq1, eq2])
    db.flush()

    pe1 = ProjectEquipment(project_id=proj.id, equipment_id=eq1.id, kks_code="00XJV10AA001")
    pe2 = ProjectEquipment(project_id=proj.id, equipment_id=eq2.id, kks_code="00KPG10AP001")
    db.add_all([pe1, pe2])
    db.flush()

    d1 = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.491.03 ТК")
    d2 = Document(project_id=proj.id, doc_type="manual", designation="ТДГУ.100.00 РЭ")
    db.add_all([d1, d2])
    db.flush()
    db.add_all([
        DocumentEquipment(document_id=d1.id, project_equipment_id=pe1.id),
        DocumentEquipment(document_id=d2.id, project_equipment_id=pe2.id),
    ])

    v1 = DocumentVersion(
        document_id=d1.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
        user_content_json={
            "tk_introduction": {
                "sphere_of_action": {"rus": "Клапан DN 50 по ГОСТ 9544", "eng": "Valve DN 50 per ГОСТ 9544"},
                "general_info": {"rus": "Давление DN 50 и DN 500", "eng": "Pressure DN 50"},
            }
        },
    )
    v2 = DocumentVersion(
        document_id=d2.id,
        version_num=1,
        status=DocVersionStatus.APPROVED,
        user_content_json={
            "introduction": {
                "personnel": {"rus": "Персонал для DN 50", "eng": "Personnel for DN 50"},
            }
        },
    )
    db.add_all([v1, v2])
    db.flush()
    d1.current_version_id = v1.id
    d2.current_version_id = v2.id
    db.commit()
    return proj, d1, d2, v1, v2


def test_scoped_filters_whole_word_and_selective_replace(db_session):
    proj, d1, d2, v1, v2 = _seed_search_docs(db_session)

    # Фильтр по kd_group + whole_word + lang_filter='rus'
    prev = preview_json_search(
        db_session,
        JsonSearchPreviewIn(
            project_id=proj.id,
            kd_group="491.03",
            query="DN 50",
            replace_with="DN 65",
            whole_word=True,
            lang_filter="rus",
        ),
    )
    assert prev["matched_documents"] == 1
    assert prev["items"][0]["document_id"] == d1.id
    assert prev["total_matches"] == 2
    # Проверяем, что whole_word не затронет "DN 500"
    gen_match = next(m for m in prev["items"][0]["matches"] if "general_info" in m["path"])
    assert gen_match["after"] == "Давление DN 65 и DN 500"

    # Выборочная замена только одного пути из двух
    only_path = prev["items"][0]["matches"][0]["path"]
    applied = apply_json_replace(
        db_session,
        JsonSearchApplyIn(
            project_id=proj.id,
            kd_group="491.03",
            query="DN 50",
            replace_with="DN 65",
            whole_word=True,
            lang_filter="rus",
            selected_paths_by_doc={str(d1.id): [only_path]},
        ),
    )
    assert applied["total_replacements"] == 1
    db_session.refresh(v1)
    # Первый путь изменён, второй остался прежним
    assert "DN 65" in v1.user_content_json["tk_introduction"]["sphere_of_action"]["rus"]
    assert "DN 50 и DN 500" in v1.user_content_json["tk_introduction"]["general_info"]["rus"]
    # Английское поле не тронуто
    assert "DN 50" in v1.user_content_json["tk_introduction"]["sphere_of_action"]["eng"]

    logs = list_json_patch_logs(db_session)
    assert len(logs) == 1 and logs[0]["id"] == applied["log_id"]

    # Откат (Undo)
    undo_json_replace(db_session, applied["log_id"])
    db_session.refresh(v1)
    assert "DN 50" in v1.user_content_json["tk_introduction"]["sphere_of_action"]["rus"]


def test_approved_skip_policy(db_session):
    proj, d1, d2, v1, v2 = _seed_search_docs(db_session)
    res = apply_json_replace(
        db_session,
        JsonSearchApplyIn(
            project_id=proj.id,
            doc_types=["manual"],
            query="DN 50",
            replace_with="DN 80",
            approved_policy="skip",
        ),
    )
    assert res["affected_documents"] == 0
    assert res["skipped_approved"] == 1
    assert res["log_id"] is None
