import pytest
from sqlalchemy import create_engine, event, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

import app.db.models  # noqa: F401
from app.db.base import Base
from app.db.models.document import (
    DocVersionStatus,
    Document,
    DocumentEquipment,
    DocumentLink,
    DocumentLinkType,
    DocumentVersion,
    DocumentVersionOverride,
    DriftStatus,
    EquipmentLinkRole,
    LinkSyncPolicy,
)
from app.db.models.equipment import Equipment, ProjectEquipment
from app.db.models.project import Project
from app.services.ssot_backfill import run_stage1_backfill


@pytest.fixture()
def mem_session():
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


def _seed_project_and_docs(session: Session):
    proj = Project(name="АЭС Тест", code="NPP-1")
    eq = Equipment(
        name_rus="Клапан запорный",
        ssot_data={"materials": {"body": "08Х18Н10Т"}},
    )
    session.add_all([proj, eq])
    session.flush()

    pe = ProjectEquipment(
        project_id=proj.id,
        equipment_id=eq.id,
        kks_code="00GMP30AA101",
        serial_number="SN-2026-01",
        ssot_overrides={"pressure": "16 МПа"},
    )
    d_tk = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.001 ТК")
    d_zk = Document(project_id=proj.id, doc_type="zk", designation="ТДГУ.001 ЗК", needs_rebuild=True)
    session.add_all([pe, d_tk, d_zk])
    session.flush()
    return proj, eq, pe, d_tk, d_zk


def test_ssot_schema_defaults_overrides_and_constraints(mem_session: Session):
    _, eq, pe, d_tk, d_zk = _seed_project_and_docs(mem_session)

    link_eq = DocumentEquipment(
        document_id=d_zk.id,
        project_equipment_id=pe.id,
        role=EquipmentLinkRole.PRIMARY,
    )
    link_doc = DocumentLink(
        source_doc_id=d_tk.id,
        target_doc_id=d_zk.id,
        link_type=DocumentLinkType.DERIVED_FROM,
        sync_policy=LinkSyncPolicy.STRICT,
    )
    ver = DocumentVersion(
        document_id=d_zk.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
    )
    ver.overrides.append(
        DocumentVersionOverride(
            field_path="unit.specifications.pressure",
            value_json="18 МПа",
            reason="Уточнение по договору",
            author="Volkov",
        )
    )
    mem_session.add_all([link_eq, link_doc, ver])
    mem_session.commit()

    # Проверка запрета петли документа на самого себя
    mem_session.add(
        DocumentLink(source_doc_id=d_tk.id, target_doc_id=d_tk.id, link_type=DocumentLinkType.REFERENCES)
    )
    with pytest.raises(IntegrityError):
        mem_session.commit()
    mem_session.rollback()

    # Проверка уникальности field_path внутри версии
    mem_session.add(
        DocumentVersionOverride(
            version_id=ver.id,
            field_path="unit.specifications.pressure",
            value_json="20 МПа",
        )
    )
    with pytest.raises(IntegrityError):
        mem_session.commit()
    mem_session.rollback()

    loaded = mem_session.scalar(select(DocumentVersion).where(DocumentVersion.id == ver.id))
    assert loaded is not None
    assert loaded.drift_status == DriftStatus.SYNCED
    assert loaded.rendered_builder_backend == "docxtpl"
    assert len(loaded.overrides) == 1
    assert eq.ssot_data["materials"]["body"] == "08Х18Н10Т"
    assert pe.serial_number == "SN-2026-01"
    assert DocVersionStatus.APPROVED.is_immutable is True
    assert DocVersionStatus.DRAFT.is_immutable is False


def test_stage1_backfill_dry_run_and_apply_preserves_approved(mem_session: Session):
    proj, eq, _, _, d_zk = _seed_project_and_docs(mem_session)
    # Дубль KKS для проверки аудита
    mem_session.add(
        ProjectEquipment(project_id=proj.id, equipment_id=eq.id, kks_code="00GMP30AA101")
    )
    v_approved = DocumentVersion(document_id=d_zk.id, version_num=1, status=DocVersionStatus.APPROVED)
    v_draft = DocumentVersion(document_id=d_zk.id, version_num=2, status=DocVersionStatus.DRAFT)
    mem_session.add_all([v_approved, v_draft])
    mem_session.commit()

    dry = run_stage1_backfill(mem_session, dry_run=True)
    assert dry.versions_marked_drifted == 1
    assert dry.immutable_versions_skipped == 1
    assert proj.id in dry.duplicate_kks_by_project
    mem_session.refresh(v_draft)
    assert v_draft.drift_status == DriftStatus.SYNCED

    applied = run_stage1_backfill(mem_session, dry_run=False)
    assert applied.versions_marked_drifted == 1
    mem_session.refresh(v_draft)
    mem_session.refresh(v_approved)
    assert v_draft.drift_status == DriftStatus.DRIFTED
    assert v_approved.drift_status == DriftStatus.SYNCED
