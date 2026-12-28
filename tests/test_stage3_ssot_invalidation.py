from __future__ import annotations

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.models.company import Organization, Signer
from app.db.models.document import (
    DocVersionStatus,
    Document,
    DocumentEquipment,
    DocumentLink,
    DocumentLinkType,
    DocumentVersion,
    DriftStatus,
    LinkSyncPolicy,
)
from app.db.models.equipment import Equipment, ProjectEquipment
from app.db.models.project import Project
from app.domain.ssot_graph import (
    DependencyEdge,
    collect_downstream_impacts,
    detect_dependency_cycle,
    merge_drift_status,
)
from app.schemas.ssot_contract import RebuildDriftedIn
from app.services.ssot_impact_service import (
    collect_rebuild_targets,
    get_equipment_impact_matrix,
)
from app.services.ssot_invalidation_service import (
    SsotLinkCycleError,
    invalidate_downstream_for_document,
    invalidate_for_equipment,
    invalidate_for_organization,
    invalidate_for_project_equipment,
    invalidate_for_signer,
    validate_new_document_link,
)


def test_ssot_graph_cycle_detection_and_downstream_bfs():
    edges = [
        DependencyEdge(source_doc_id=2, target_doc_id=1, link_type="derived_from", sync_policy="strict"),
        DependencyEdge(source_doc_id=3, target_doc_id=2, link_type="derived_from", sync_policy="strict"),
        DependencyEdge(source_doc_id=4, target_doc_id=1, link_type="references", sync_policy="soft"),
        DependencyEdge(source_doc_id=5, target_doc_id=1, link_type="references", sync_policy="manual"),
        DependencyEdge(source_doc_id=6, target_doc_id=4, link_type="references", sync_policy="soft"),
        DependencyEdge(source_doc_id=6, target_doc_id=2, link_type="derived_from", sync_policy="strict"),
    ]
    assert detect_dependency_cycle(edges, source_doc_id=1, target_doc_id=1) is True
    assert detect_dependency_cycle(edges, source_doc_id=1, target_doc_id=3) is True
    assert detect_dependency_cycle(edges, source_doc_id=7, target_doc_id=3) is False

    impacts = collect_downstream_impacts(edges, [1])
    by_doc = {imp.document_id: imp for imp in impacts}
    assert set(by_doc.keys()) == {2, 3, 4, 6}
    assert by_doc[2].drift_status == "drifted" and by_doc[2].depth == 1
    assert by_doc[3].drift_status == "drifted" and by_doc[3].depth == 2
    assert by_doc[4].drift_status == "soft_drift" and by_doc[4].reason == "referenced_doc_updated"
    assert by_doc[6].drift_status == "drifted"
    assert merge_drift_status("drifted", "soft_drift") == "drifted"
    assert merge_drift_status("synced", "soft_drift") == "soft_drift"


@pytest.fixture()
def db_session():
    engine = create_engine("sqlite:///:memory:")

    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    with Session(engine) as session:
        yield session
    engine.dispose()


def _seed_stage3_world(db: Session):
    org_a = Organization(full_name_rus="ООО А", is_issuer=True, is_default_issuer=True)
    org_b = Organization(full_name_rus="ООО Б", is_issuer=True, is_default_issuer=False)
    mfr = Organization(full_name_rus="Завод-Изготовитель", is_manufacturer=True)

    proj = Project(code="AKK", name="АЭС Аккую", master_title="base", language="rus-eng")
    eq1 = Equipment(name_rus="Клапан 1", kd_designation="ТДГУ.001")
    eq2 = Equipment(name_rus="Насос 2", kd_designation="ТДГУ.002")
    db.add_all([org_a, org_b, mfr, proj, eq1, eq2])
    db.flush()

    eq1.manufacturer_id = mfr.id
    pe1 = ProjectEquipment(project_id=proj.id, equipment_id=eq1.id, kks_code="00GMP30AA101")
    pe2 = ProjectEquipment(project_id=proj.id, equipment_id=eq2.id, kks_code="00GMP30AP201")
    db.add_all([pe1, pe2])
    db.flush()

    def _make_doc(
        doc_type: str,
        desig: str,
        *,
        org_id: int | None = None,
        status: str = DocVersionStatus.DRAFT,
        pe: ProjectEquipment | None = None,
    ):
        d = Document(
            project_id=proj.id,
            doc_type=doc_type,
            designation=desig,
            issuing_org_override_id=org_id,
        )
        db.add(d)
        db.flush()
        if pe is not None:
            db.add(DocumentEquipment(document_id=d.id, project_equipment_id=pe.id, sort_order=0))
        v = DocumentVersion(document_id=d.id, version_num=1, status=status)
        db.add(v)
        db.flush()
        d.current_version_id = v.id
        return d, v

    d_tk, v_tk = _make_doc("tk", "ТДГУ.001 ТК", org_id=org_a.id, pe=pe1)
    d_zk, v_zk = _make_doc("zk", "ТДГУ.001 ЗК", org_id=org_a.id, pe=pe1)
    d_ve, v_ve = _make_doc("ve", "ТДГУ.001 ВЭ", org_id=org_a.id, pe=pe2)
    d_org_b, v_org_b = _make_doc("zk", "ТДГУ.002 ЗК", org_id=org_b.id, pe=pe2)
    d_approved, v_approved = _make_doc(
        "passport", "ТДГУ.001 ПС", org_id=org_a.id, status=DocVersionStatus.APPROVED, pe=pe1
    )

    db.add_all([
        DocumentLink(
            source_doc_id=d_zk.id,
            target_doc_id=d_tk.id,
            link_type=DocumentLinkType.DERIVED_FROM,
            sync_policy=LinkSyncPolicy.STRICT,
        ),
        DocumentLink(
            source_doc_id=d_ve.id,
            target_doc_id=d_tk.id,
            link_type=DocumentLinkType.REFERENCES,
            sync_policy=LinkSyncPolicy.SOFT,
        ),
    ])
    db.commit()
    return {
        "org_a": org_a, "org_b": org_b, "mfr": mfr, "proj": proj,
        "eq1": eq1, "eq2": eq2, "pe1": pe1, "pe2": pe2,
        "d_tk": d_tk, "v_tk": v_tk,
        "d_zk": d_zk, "v_zk": v_zk,
        "d_ve": d_ve, "v_ve": v_ve,
        "d_org_b": d_org_b, "v_org_b": v_org_b,
        "d_approved": d_approved, "v_approved": v_approved,
    }


def test_targeted_signer_invalidation_respects_role_matrix_and_org_scope(db_session: Session):
    w = _seed_stage3_world(db_session)

    s_insp = Signer(organization_id=w["org_a"].id, last_name_rus="Инспектор", role="inspector", is_default_for_role=True)
    s_nc = Signer(organization_id=w["org_a"].id, last_name_rus="Нормоконтроль", role="norm_control", is_default_for_role=True)
    db_session.add_all([s_insp, s_nc])
    db_session.commit()

    res = invalidate_for_signer(
        db_session,
        role="norm_control",
        organization_id=w["org_a"].id,
        signer_id=s_nc.id,
        propagate_downstream=False,
    )
    db_session.commit()

    assert w["d_tk"].id in res.affected_doc_ids
    assert w["d_zk"].id in res.affected_doc_ids
    assert w["d_approved"].id in res.affected_doc_ids
    assert w["d_ve"].id not in res.affected_doc_ids
    assert w["d_org_b"].id not in res.affected_doc_ids

    db_session.refresh(w["v_ve"])
    db_session.refresh(w["v_org_b"])
    db_session.refresh(w["v_approved"])
    assert w["v_ve"].drift_status == DriftStatus.SYNCED
    assert w["v_org_b"].drift_status == DriftStatus.SYNCED
    assert w["v_approved"].drift_status == DriftStatus.DRIFTED
    assert w["v_approved"].drift_reasons_json[-1]["requires_new_revision"] is True


def test_signer_norm_control_fallback_hits_ve_when_no_inspector_exists(db_session: Session):
    w = _seed_stage3_world(db_session)
    s_nc = Signer(organization_id=w["org_a"].id, last_name_rus="Нормоконтроль", role="norm_control", is_default_for_role=True)
    db_session.add(s_nc)
    db_session.commit()

    res = invalidate_for_signer(
        db_session,
        role="norm_control",
        organization_id=w["org_a"].id,
        signer_id=s_nc.id,
        propagate_downstream=False,
    )
    db_session.commit()
    assert w["d_ve"].id in res.affected_doc_ids
    assert w["d_org_b"].id not in res.affected_doc_ids


def test_targeted_organization_invalidation_issuer_and_manufacturer(db_session: Session):
    w = _seed_stage3_world(db_session)

    res_b = invalidate_for_organization(
        db_session, w["org_b"].id, prev_is_issuer=True, changed_fields=["full_name_rus"], propagate_downstream=False
    )
    db_session.commit()
    assert res_b.affected_doc_ids == [w["d_org_b"].id]

    res_mfr = invalidate_for_organization(
        db_session, w["mfr"].id, changed_fields=["full_name_rus"], propagate_downstream=False
    )
    db_session.commit()
    assert set(res_mfr.affected_doc_ids) == {w["d_tk"].id, w["d_zk"].id, w["d_approved"].id}


def test_equipment_invalidation_downstream_propagation_impact_and_rebuild_filter(db_session: Session):
    w = _seed_stage3_world(db_session)

    res = invalidate_for_equipment(db_session, w["eq1"].id, changed_fields=["name_rus"], propagate_downstream=True)
    db_session.commit()

    assert w["d_tk"].id in res.affected_doc_ids
    assert w["d_zk"].id in res.affected_doc_ids
    assert w["d_approved"].id in res.affected_doc_ids
    assert w["d_ve"].id in res.affected_doc_ids
    assert w["d_org_b"].id not in res.affected_doc_ids

    db_session.refresh(w["v_ve"])
    db_session.refresh(w["v_zk"])
    db_session.refresh(w["v_approved"])
    assert w["v_zk"].drift_status == DriftStatus.DRIFTED
    assert w["v_ve"].drift_status == DriftStatus.SOFT_DRIFT
    assert w["v_approved"].drift_status == DriftStatus.DRIFTED
    assert w["d_approved"].needs_rebuild is False

    matrix = get_equipment_impact_matrix(db_session, w["eq1"].id)
    assert matrix.total_documents == 3
    assert matrix.drifted_count == 3
    assert matrix.immutable_drifted_count == 1

    targets, skip_imm, skip_sync, skip_inc = collect_rebuild_targets(
        db_session,
        RebuildDriftedIn(project_id=w["proj"].id, only_drifted=True, exclude_immutable=True),
    )
    assert {d_id for d_id, _ in targets} == {w["d_tk"].id, w["d_zk"].id}
    assert w["d_approved"].id in skip_imm
    assert w["d_org_b"].id in skip_sync
    assert w["d_ve"].id in skip_sync
    assert skip_inc == []


def test_project_equipment_invalidation_and_link_cycle_guard(db_session: Session):
    w = _seed_stage3_world(db_session)

    with pytest.raises(SsotLinkCycleError):
        validate_new_document_link(
            db_session,
            source_doc_id=w["d_tk"].id,
            target_doc_id=w["d_zk"].id,
            link_type=DocumentLinkType.DERIVED_FROM,
        )

    res_pe = invalidate_for_project_equipment(db_session, w["pe2"].id, changed_fields=["serial_number"])
    db_session.commit()
    assert set(res_pe.affected_doc_ids) == {w["d_ve"].id, w["d_org_b"].id}
    ds = invalidate_downstream_for_document(db_session, w["d_tk"].id, dry_run=True)
    assert set(ds.affected_doc_ids) == {w["d_zk"].id, w["d_ve"].id}
