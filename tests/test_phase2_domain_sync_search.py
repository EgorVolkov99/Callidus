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
)
from app.domain.context_hasher import compute_context_hash, is_version_pdf_stale
from app.domain.context_policy import resolve_effective_settings, resolve_title_systems
from app.domain.doc_schema_catalog import DOC_SCHEMAS, build_empty_json
from app.services.context_assembler import ContextAssembler
from app.services.json_search_service import (
    JsonSearchApplyIn,
    JsonSearchPreviewIn,
    apply_json_replace,
    preview_json_search,
    undo_json_replace,
)
from app.services.linter_service import lint_document
from app.services.registry_sync_service import sync_registries_for_equipment


def _seed_project_with_multi_systems(db):
    org1 = Organization(full_name_rus="ООО «ТД Групп»", short_name_rus="ТД Групп", is_issuer=True, is_default_issuer=True)
    org2 = Organization(full_name_rus="АО «НИКИМТ-Атомстрой»", short_name_rus="НИКИМТ", is_issuer=True)
    db.add_all([org1, org2])
    db.flush()

    sig1 = Signer(organization_id=org1.id, last_name_rus="Волков", role="designer", is_default_for_role=True)
    sig2 = Signer(organization_id=org2.id, last_name_rus="Иванов", role="designer", is_default_for_role=True)
    db.add_all([sig1, sig2])

    proj = Project(code="P_MULTI", name="Тест Фазы 2", master_title=None, language=None, issuing_org_id=org1.id)
    db.add(proj)
    db.flush()

    parent = ProjectSystem(project_id=proj.id, code="00XJ", name_rus="Вспомогательные системы РДГУ", name_eng="EDG auxiliary systems")
    db.add(parent)
    db.flush()

    s1 = ProjectSystem(project_id=proj.id, parent_id=parent.id, code="00XJG", name_rus="Система охлаждения", name_eng="Cooling")
    s2 = ProjectSystem(project_id=proj.id, parent_id=parent.id, code="00XJN", name_rus="Топливная система", name_eng="Fuel")
    s3 = ProjectSystem(project_id=proj.id, parent_id=parent.id, code="00XJV", name_rus="Масляная система", name_eng="Lube oil")
    db.add_all([s1, s2, s3])
    db.flush()

    eq = Equipment(name_rus="Клапан запорный", name_eng="Globe valve", kd_designation="ТДГУ.491.03.10.00.000")
    db.add(eq)
    db.flush()

    pe1 = ProjectEquipment(project_id=proj.id, equipment_id=eq.id, system_id=s1.id, kks_code="00XJG10AA001")
    pe2 = ProjectEquipment(project_id=proj.id, equipment_id=eq.id, system_id=s2.id, kks_code="00XJN10AA001")
    pe3 = ProjectEquipment(project_id=proj.id, equipment_id=eq.id, system_id=s3.id, kks_code="00XJV10AA001")
    db.add_all([pe1, pe2, pe3])
    db.flush()

    task = Task(project_id=proj.id, title="Задача 1", master_title_override="base", language_override="rus-eng")
    db.add(task)
    db.flush()

    doc = Document(
        project_id=proj.id,
        doc_type="tk",
        designation="ТДГУ.491.03.00.00.000 ТК",
        title_rus="Технические условия на ремонт",
        title_eng="Technical specifications for repair",
        is_group=True,
    )
    db.add(doc)
    db.flush()
    for i, pe in enumerate((pe1, pe2, pe3)):
        db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe.id, sort_order=i))

    # Намеренно кладём старые metadata/company в user_content_json, чтобы проверить приоритет БД (А12)
    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
        user_content_json={
            "metadata": {"master_title": "stale_tpl", "language": "rus"},
            "company": {"company_full_name_rus": "СТАРАЯ ОРГАНИЗАЦИЯ"},
            "tk_introduction": {
                "sphere_of_action": {"rus": "Клапан DN 50 для РДГУ", "eng": "Valve DN 50 for EDG"}
            },
        },
    )
    db.add(ver)
    db.flush()
    doc.current_version_id = ver.id
    db.add(TaskDocument(task_id=task.id, document_id=doc.id, target_version_id=ver.id))
    db.commit()

    return {"proj": proj, "task": task, "doc": doc, "ver": ver, "org1": org1, "org2": org2, "pes": [pe1, pe2, pe3]}


def test_inheritance_chain_and_missing_template_block(db_session):
    g = _seed_project_with_multi_systems(db_session)
    doc, task = g["doc"], g["task"]

    # Наследуется от Task, т.к. у Project значения None
    eff = ContextAssembler(db_session).resolve_settings(doc.id)
    assert eff.is_complete is True
    assert eff.master_title == "base" and eff.master_title_source == "task"
    assert eff.language == "rus-eng" and eff.language_source == "task"

    # Убираем override у задачи -> становится неполным, Линтер и strict assemble блокируют
    task.master_title_override = None
    task.language_override = None
    db_session.commit()

    eff_missing = ContextAssembler(db_session).resolve_settings(doc.id)
    assert eff_missing.is_complete is False
    assert set(eff_missing.missing_fields) == {"master_title", "language"}

    lint_res = lint_document(db_session, doc.id)
    codes = {i["code"] for i in lint_res["issues"]}
    assert "MISSING_TEMPLATE" in codes
    assert "MISSING_LANGUAGE" in codes

    with pytest.raises(ValueError):
        ContextAssembler(db_session).assemble(doc.id, strict_template=True)


def test_draft_context_hash_staleness_and_pdm_priority_over_legacy_json(db_session):
    g = _seed_project_with_multi_systems(db_session)
    doc, ver, org2 = g["doc"], g["ver"], g["org2"]

    assembler = ContextAssembler(db_session)
    raw1, _ = assembler.assemble(doc.id, strict_template=True)
    # БД Callidus имеет приоритет над старыми metadata/company в user_content_json
    assert raw1["metadata"]["master_title"] == "base"
    assert raw1["company"]["company_full_name_rus"] == "ООО «ТД Групп»"
    assert raw1["company"]["designer_rus"] == "Волков"
    # Упрощение систем на титульном листе (3 системы -> LCA + коды)
    assert raw1["unit"]["product_system_rus"] == "Вспомогательные системы РДГУ (00XJG, 00XJN, 00XJV)"

    # Имитируем успешную сборку PDF
    h1 = compute_context_hash(raw1)
    ver.pdf_path = "vault/p_1/d_1/v_1/doc.pdf"
    ver.rendered_context_hash = h1
    db_session.commit()
    assert is_version_pdf_stale(assembler.compute_version_context_hash(doc.id), ver) is False

    # Меняем шаблон и выпускающую организацию на DRAFT -> хэш меняется, PDF становится устаревшим
    doc.master_title_override = "nikimt"
    doc.issuing_org_override_id = org2.id
    db_session.commit()

    raw2, _ = assembler.assemble(doc.id, strict_template=True)
    assert raw2["metadata"]["master_title"] == "nikimt"
    assert raw2["company"]["company_full_name_rus"] == "АО «НИКИМТ-Атомстрой»"
    assert raw2["company"]["designer_rus"] == "Иванов"

    h2 = compute_context_hash(raw2)
    assert h2 != h1
    assert is_version_pdf_stale(h2, ver) is True


def test_reactive_vrk_sync_draft_inplace_and_non_draft_branches(db_session):
    g = _seed_project_with_multi_systems(db_session)
    proj, pes = g["proj"], g["pes"]

    # Создаём ВРК на те же изделия
    vrk = Document(project_id=proj.id, doc_type="vrk", designation="ТДГУ.491.03.00.00.000 ВРК", title_rus="Ведомость документов для ремонта")
    db_session.add(vrk)
    db_session.flush()
    db_session.add(DocumentEquipment(document_id=vrk.id, project_equipment_id=pes[0].id))
    vrk_v1 = DocumentVersion(document_id=vrk.id, version_num=1, status=DocVersionStatus.DRAFT, user_content_json={})
    db_session.add(vrk_v1)
    db_session.flush()
    vrk.current_version_id = vrk_v1.id
    db_session.commit()

    # 1. ВРК в статусе DRAFT -> обновляется на месте
    sync1 = sync_registries_for_equipment(db_session, proj.id, [pes[0].id])
    assert vrk.id in sync1["updated_vrk_ids"]
    assert sync1["branched_ids"] == []
    db_session.refresh(vrk)
    db_session.refresh(vrk_v1)
    assert vrk.current_version_id == vrk_v1.id
    rows_rus = vrk_v1.user_content_json["repair_docs_data"]["product_docs"]["rus"]
    assert any("ТК" in r["designation"] for r in rows_rus)

    # 2. Переводим ВРК в IN_REVIEW и добавляем новый документ ЗИК -> должна выпуститься v2 (DRAFT)
    vrk_v1.status = DocVersionStatus.IN_REVIEW
    zik = Document(project_id=proj.id, doc_type="zik", designation="ТДГУ.491.03.00.00.000 ЗИК", title_rus="Ведомость ЗИП")
    db_session.add(zik)
    db_session.flush()
    db_session.add(DocumentEquipment(document_id=zik.id, project_equipment_id=pes[0].id))
    zik_v1 = DocumentVersion(document_id=zik.id, version_num=1, status=DocVersionStatus.DRAFT, user_content_json=build_empty_json("zik"))
    db_session.add(zik_v1)
    db_session.flush()
    zik.current_version_id = zik_v1.id
    db_session.commit()

    sync2 = sync_registries_for_equipment(db_session, proj.id, [pes[0].id], trigger_doc_id=zik.id)
    assert vrk.id in sync2["branched_ids"]
    db_session.refresh(vrk)
    assert vrk.current_version_id != vrk_v1.id
    vrk_v2 = db_session.get(DocumentVersion, vrk.current_version_id)
    assert vrk_v2.version_num == 2 and vrk_v2.status == DocVersionStatus.DRAFT
    rows_v2 = vrk_v2.user_content_json["repair_docs_data"]["product_docs"]["rus"]
    assert any("ЗИК" in r["designation"] for r in rows_v2)


def test_global_json_search_replace_approved_branch_and_undo(db_session):
    g = _seed_project_with_multi_systems(db_session)
    doc, ver = g["doc"], g["ver"]

    # Утверждаем v1 -> замена должна автоматически создать v2
    ver.status = DocVersionStatus.APPROVED
    db_session.commit()

    prev = preview_json_search(
        db_session,
        JsonSearchPreviewIn(project_id=g["proj"].id, query="DN 50", replace_with="DN 80"),
    )
    assert prev["matched_documents"] == 1
    assert prev["total_matches"] == 2
    assert prev["items"][0]["will_branch_new_version"] is True

    applied = apply_json_replace(
        db_session,
        JsonSearchApplyIn(project_id=g["proj"].id, query="DN 50", replace_with="DN 80", approved_policy="branch"),
    )
    assert applied["affected_documents"] == 1
    assert applied["branched_versions"] == 1
    assert applied["log_id"] is not None

    db_session.refresh(doc)
    assert doc.current_version_id != ver.id
    v2 = db_session.get(DocumentVersion, doc.current_version_id)
    assert "DN 80" in v2.user_content_json["tk_introduction"]["sphere_of_action"]["rus"]

    # Откат (Undo) должен вернуть v1 как актуальную и убрать v2 в корзину
    undone = undo_json_replace(db_session, applied["log_id"])
    assert undone["reverted"] is True
    db_session.refresh(doc)
    db_session.refresh(v2)
    assert doc.current_version_id == ver.id
    assert v2.deleted_at is not None


def test_empty_json_templates_cover_all_doc_types():
    for code in ("passport", "manual", "ve", "vrk", "zik", "zk", "mk", "rk", "tk", "toir", "kttd"):
        assert code in DOC_SCHEMAS
        tpl = build_empty_json(code)
        assert isinstance(tpl, dict) and len(tpl) > 0
