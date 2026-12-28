from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.api.dependencies import get_db, get_worker
from app.api.routers import equipment as equipment_router
from app.api.routers import ssot as ssot_router
from app.db.base import Base
from app.db.models.company import Organization, Signer
from app.db.models.document import (
    DocVersionStatus,
    Document,
    DocumentEquipment,
    DocumentVersion,
)
from app.db.models.equipment import Equipment, ProjectEquipment
from app.db.models.project import Project


class _DummyWorker:
    def __init__(self) -> None:
        self.notified = 0

    def notify(self) -> None:
        self.notified += 1


@pytest.fixture()
def api_client():
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )

    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    dummy_worker = _DummyWorker()

    test_app = FastAPI()
    test_app.include_router(equipment_router.router, prefix="/api/equipment")
    test_app.include_router(ssot_router.router, prefix="/api")

    def _override_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    test_app.dependency_overrides[get_db] = _override_db
    test_app.dependency_overrides[get_worker] = lambda: dummy_worker

    with TestingSession() as db:
        seed = _seed_api_world(db)

    with TestClient(test_app) as client:
        yield client, TestingSession, dummy_worker, seed

    engine.dispose()


def _seed_api_world(db: Session) -> dict[str, int]:
    org = Organization(
        full_name_rus="ООО «ТД Групп»",
        short_name_rus="ТД Групп",
        is_issuer=True,
        is_default_issuer=True,
    )
    signer = Signer(
        last_name_rus="Волков",
        last_name_eng="Volkov",
        role="designer",
        signature_filename="Volkov.png",
        is_default_for_role=True,
    )
    proj = Project(code="AKK", name="АЭС Аккую", master_title="base", language="rus-eng")
    eq = Equipment(
        name_rus="Клапан запорный",
        kd_designation="ТДГУ.491.04",
        ssot_data={"specifications": {"pressure": "16 МПа"}},
    )
    db.add_all([org, signer, proj, eq])
    db.flush()

    pe = ProjectEquipment(project_id=proj.id, equipment_id=eq.id, kks_code="00GMP30AA101")
    d_draft = Document(project_id=proj.id, doc_type="zk", designation="ТДГУ.491 ЗК")
    d_approved = Document(project_id=proj.id, doc_type="passport", designation="ТДГУ.491 ПС")
    db.add_all([pe, d_draft, d_approved])
    db.flush()

    db.add_all([
        DocumentEquipment(document_id=d_draft.id, project_equipment_id=pe.id, sort_order=0),
        DocumentEquipment(document_id=d_approved.id, project_equipment_id=pe.id, sort_order=0),
    ])
    v_draft = DocumentVersion(
        document_id=d_draft.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
        user_content_json={"unit": {"product_name_rus": "Устаревшее имя"}},
    )
    v_approved = DocumentVersion(
        document_id=d_approved.id,
        version_num=1,
        status=DocVersionStatus.APPROVED,
        user_content_json={},
    )
    db.add_all([v_draft, v_approved])
    db.flush()
    d_draft.current_version_id = v_draft.id
    d_approved.current_version_id = v_approved.id
    db.commit()

    return {
        "proj_id": proj.id,
        "eq_id": eq.id,
        "d_draft_id": d_draft.id,
        "v_draft_id": v_draft.id,
        "d_approved_id": d_approved.id,
        "v_approved_id": v_approved.id,
    }


def test_stage4_ui_ssot_end_to_end_flow(api_client):
    client, session_cls, worker, ids = api_client

    r_rep = client.get(
        f"/api/docs/{ids['d_draft_id']}/versions/{ids['v_draft_id']}/resolution-report?include_context=true"
    )
    assert r_rep.status_code == 200
    rep_data = r_rep.json()
    assert "unit.product_name_rus" in rep_data["blocked_overrides"]
    assert rep_data["resolved_context"]["unit"]["specifications"]["pressure"] == "16 МПа"

    with session_cls() as db:
        ver = db.get(DocumentVersion, ids["v_draft_id"])
        ver.resolved_snapshot_json = rep_data["resolved_context"]
        ver.rendered_context_hash = rep_data["context_hash"]
        db.commit()

    r_patch = client.patch(
        f"/api/equipment/{ids['eq_id']}",
        json={
            "name_rus": "Клапан запорный фланцевый",
            "ssot_data": {"specifications": {"pressure": "20 МПа"}},
        },
    )
    assert r_patch.status_code == 200
    assert r_patch.json()["ssot_data"]["specifications"]["pressure"] == "20 МПа"

    r_imp = client.get(f"/api/ssot/equipment/{ids['eq_id']}/impact")
    assert r_imp.status_code == 200
    imp = r_imp.json()
    assert imp["total_documents"] == 2
    assert imp["drifted_count"] == 2
    assert imp["immutable_drifted_count"] == 1

    r_diff = client.get(f"/api/docs/{ids['d_draft_id']}/versions/{ids['v_draft_id']}/drift-diff")
    assert r_diff.status_code == 200
    diff = r_diff.json()
    assert diff["drift_status"] == "drifted"
    paths = {it["field_path"] for it in diff["items"]}
    assert "unit.product_name_rus" in paths
    assert "unit.specifications.pressure" in paths

    r_locked = client.put(
        f"/api/docs/{ids['d_draft_id']}/versions/{ids['v_draft_id']}/overrides",
        json={"field_path": "unit.kks_code", "value": ["FAKE"], "reason": "test", "author": "Volkov"},
    )
    assert r_locked.status_code == 409

    r_no_reason = client.put(
        f"/api/docs/{ids['d_draft_id']}/versions/{ids['v_draft_id']}/overrides",
        json={"field_path": "unit.specifications.pressure", "value": "25 МПа", "reason": "", "author": "Volkov"},
    )
    assert r_no_reason.status_code == 422

    r_ok = client.put(
        f"/api/docs/{ids['d_draft_id']}/versions/{ids['v_draft_id']}/overrides",
        json={
            "field_path": "unit.specifications.pressure",
            "value": "25 МПа",
            "reason": "Специальное испытание",
            "author": "Volkov",
        },
    )
    assert r_ok.status_code == 200
    ov_id = r_ok.json()["id"]

    r_list = client.get(f"/api/docs/{ids['d_draft_id']}/versions/{ids['v_draft_id']}/overrides")
    assert r_list.status_code == 200 and len(r_list.json()) == 1

    r_del = client.delete(f"/api/docs/{ids['d_draft_id']}/versions/{ids['v_draft_id']}/overrides/{ov_id}")
    assert r_del.status_code == 200 and r_del.json()["deleted"] is True

    r_imm = client.put(
        f"/api/docs/{ids['d_approved_id']}/versions/{ids['v_approved_id']}/overrides",
        json={
            "field_path": "unit.specifications.pressure",
            "value": "30 МПа",
            "reason": "После утверждения",
            "author": "Volkov",
        },
    )
    assert r_imm.status_code == 409

    r_reb = client.post(
        "/api/ssot/rebuild-drifted",
        json={"equipment_id": ids["eq_id"], "only_drifted": True, "exclude_immutable": True},
    )
    assert r_reb.status_code == 200
    reb = r_reb.json()
    assert reb["queued_count"] == 1
    assert reb["queued_doc_ids"] == [ids["d_draft_id"]]
    assert reb["skipped_immutable_doc_ids"] == [ids["d_approved_id"]]
    assert worker.notified == 1
