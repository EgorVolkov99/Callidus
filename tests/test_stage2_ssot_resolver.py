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
    DocumentVersion,
)
from app.db.models.equipment import Equipment, ProjectEquipment
from app.db.models.project import Project
from app.domain.context_hasher import compute_context_hash
from app.domain.ssot_diff import classify_drift_status, compute_drift_diff
from app.domain.ssot_policy import FieldScope
from app.domain.ssot_resolver import SsotContextResolver
from app.schemas.ssot_contract import DriftStatus, FieldOverrideDTO, OverrideUpsertIn
from app.services.context_assembler import ContextAssembler
from app.services.linter_service import lint_document
from app.services.ssot_service import (
    ImmutableVersionError,
    SsotLockedFieldError,
    SsotValidationError,
    compute_version_drift_diff,
    delete_version_override,
    get_version_resolution_report,
    list_version_overrides,
    upsert_version_override,
)


def test_resolver_blocks_ssot_locked_in_user_json_and_explicit_override():
    resolver = SsotContextResolver()
    report = resolver.resolve(
        doc_type="zk",
        metadata_block={
            "type": "zk",
            "document_designation": "ТДГУ.491.04.50.00.000 ЗК",
            "document_name_rus": "Нормы расхода ЗЧ",
            "master_title": "base",
            "language": "rus-eng",
        },
        company_block={
            "company_full_name_rus": "ООО «ТД Групп»",
            "designer_rus": "Волков",
            "designer_signature": "Volkov.png",
        },
        unit_block={
            "product_name_rus": "Клапан запорный",
            "kks_code": ["00GMP30AA101"],
            "specifications": {"pressure": "16 МПа"},
        },
        user_content={
            "unit": {
                "product_name_rus": "Левое название",
                "kks_code": ["99FAKE00AA999"],
                "warranty_text_rus": "10 лет",
            },
            "passport_params": {"climate": "УХЛ"},
        },
        version_overrides=[
            FieldOverrideDTO(
                field_path="unit.kks_code",
                value=["11HACK"],
                reason="попытка обхода",
                author="user",
            ),
            FieldOverrideDTO(
                field_path="unit.specifications.pressure",
                value="20 МПа",
                reason="Уточнение по договору",
                author="Volkov",
            ),
        ],
        base_sources={"unit": "equipment:10", "company": "organization:1"},
    )

    unit = report.resolved_context["unit"]
    assert unit["product_name_rus"] == "Клапан запорный"
    assert unit["kks_code"] == ["00GMP30AA101"]
    assert unit["warranty_text_rus"] == "10 лет"
    assert unit["climate"] == "УХЛ"
    assert unit["specifications"]["pressure"] == "20 МПа"
    assert report.context_hash == compute_context_hash(report.resolved_context)

    assert "unit.product_name_rus" in report.blocked_overrides
    assert "unit.kks_code" in report.blocked_overrides
    assert "unit.specifications.pressure" in report.overrides_applied
    assert report.sources_used["unit.specifications.pressure"] == "override:Volkov"


def test_resolver_pre_render_warnings_for_long_designation_and_missing_signature():
    resolver = SsotContextResolver()
    report = resolver.resolve(
        doc_type="zk",
        metadata_block={
            "type": "zk",
            "document_designation": "ОЧЕНЬ-ДЛИННОЕ-ОБОЗНАЧЕНИЕ-ДОКУМЕНТА-ДЛЯ-АЭС-АККУЮ-1234567890",
            "document_name_rus": "Нормы расхода",
        },
        company_block={
            "company_full_name_rus": "ООО «ТД Групп»",
            "approver_rus": "Иванов",
            "approver_signature": "",
        },
        unit_block={"product_name_rus": "Клапан"},
    )
    codes = {i.code for i in report.issues}
    assert "STAMP_DESIGNATION_TOO_LONG" in codes
    assert "MISSING_SIGNATURE_FILE" in codes


def test_compute_drift_diff_ignores_volatile_and_unused_roles_and_classifies_severity():
    baseline = {
        "job_id": 1,
        "metadata": {"type": "ve", "version_num": 1, "document_designation": "ТДГУ.001 ВЭ"},
        "company": {"designer_eng": "Volkov", "norm_control_eng": "OldNC"},
        "unit": {"product_name_rus": "Клапан", "kks_code": ["00GMP30AA101"]},
        "signing_dates": {"approver": "2026-12-20"},
    }
    same_semantically = {
        "job_id": 99,
        "metadata": {"type": "ve", "version_num": 2, "document_designation": "ТДГУ.001 ВЭ"},
        "company": {"designer_eng": "Volkov", "norm_control_eng": "NewNC"},
        "unit": {"product_name_rus": "  Клапан ", "kks_code": ["00GMP30AA101"]},
        "signing_dates": {"approver": "2026-12-20"},
    }
    assert compute_drift_diff(baseline, same_semantically, doc_type="ve") == []

    soft_changed = {
        **same_semantically,
        "signing_dates": {"approver": "2026-12-27"},
    }
    soft_diff = compute_drift_diff(baseline, soft_changed, doc_type="ve")
    assert len(soft_diff) == 1
    assert soft_diff[0].scope == FieldScope.DOCUMENT_SCOPED
    assert soft_diff[0].severity == "warning"
    assert classify_drift_status(soft_diff, has_baseline=True, current_hash="h2", rendered_hash="h1") == DriftStatus.SOFT_DRIFT

    hard_changed = {
        **same_semantically,
        "unit": {"product_name_rus": "Клапан модернизированный", "kks_code": ["00GMP30AA101"]},
    }
    hard_diff = compute_drift_diff(
        baseline,
        hard_changed,
        doc_type="ve",
        sources_used={"unit": "equipment:7"},
    )
    assert len(hard_diff) == 1
    assert hard_diff[0].field_path == "unit.product_name_rus"
    assert hard_diff[0].scope == FieldScope.SSOT_LOCKED
    assert hard_diff[0].severity == "blocking"
    assert hard_diff[0].source == "equipment:7"
    assert classify_drift_status(hard_diff, has_baseline=True, current_hash="h3", rendered_hash="h1") == DriftStatus.DRIFTED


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


def _seed_stage2_world(db: Session):
    org = Organization(
        full_name_rus="ООО «ТД Групп»",
        full_name_eng="TD Group LLC",
        short_name_rus="ООО «ТД Групп»",
        short_name_eng="TD Group",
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
        name_eng="Globe valve",
        kd_designation="ТДГУ.491.04",
        okpd_code="28.14.13",
        ssot_data={"specifications": {"pressure": "16 МПа", "dn": "50"}},
    )
    db.add_all([org, signer, proj, eq])
    db.flush()

    pe = ProjectEquipment(
        project_id=proj.id,
        equipment_id=eq.id,
        kks_code="00GMP30AA101",
        serial_number="SN-2026-070",
        ssot_overrides={"specifications": {"dn": "65"}},
    )
    doc = Document(
        project_id=proj.id,
        doc_type="zk",
        designation="ТДГУ.491.04.50.00.000 ЗК",
        title_rus="Нормы расхода ЗЧ",
        title_eng="Spare parts norms",
    )
    db.add_all([pe, doc])
    db.flush()
    db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe.id, sort_order=0))

    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
        user_content_json={
            "unit": {"product_name_rus": "Устаревшее название в JSON"},
            "zk_repair_data": {"spare_parts": []},
        },
    )
    db.add(ver)
    db.flush()
    doc.current_version_id = ver.id
    db.commit()
    return eq, pe, doc, ver


def test_context_assembler_ssot_service_overrides_and_drift(db_session: Session):
    eq, pe, doc, ver = _seed_stage2_world(db_session)

    summary = get_version_resolution_report(db_session, doc.id, ver.id, include_context=True)
    assert summary.resolved_context is not None
    assert summary.context_hash == compute_context_hash(summary.resolved_context)
    unit = summary.resolved_context["unit"]
    assert unit["product_name_rus"] == "Клапан запорный"
    assert unit["serial_number"] == "SN-2026-070"
    assert unit["specifications"] == {"pressure": "16 МПа", "dn": "65"}
    assert "unit.product_name_rus" in summary.blocked_overrides

    ver.resolved_snapshot_json = summary.resolved_context
    ver.rendered_context_hash = summary.context_hash
    db_session.commit()

    diff_clean = compute_version_drift_diff(db_session, doc.id, ver.id)
    assert diff_clean.drift_status == DriftStatus.SYNCED
    assert diff_clean.items == []

    eq.name_rus = "Клапан запорный фланцевый"
    db_session.commit()

    diff_after_eq = compute_version_drift_diff(db_session, doc.id, ver.id, persist_status=True)
    assert diff_after_eq.drift_status == DriftStatus.DRIFTED
    assert diff_after_eq.blocking_count >= 1
    assert any(i.field_path == "unit.product_name_rus" for i in diff_after_eq.items)

    with pytest.raises(SsotLockedFieldError):
        upsert_version_override(
            db_session,
            doc.id,
            ver.id,
            OverrideUpsertIn(field_path="unit.kks_code", value=["X"], reason="test", author="Volkov"),
        )

    with pytest.raises(SsotValidationError):
        upsert_version_override(
            db_session,
            doc.id,
            ver.id,
            OverrideUpsertIn(field_path="unit.specifications.pressure", value="25 МПа", reason="", author="Volkov"),
        )

    created = upsert_version_override(
        db_session,
        doc.id,
        ver.id,
        OverrideUpsertIn(
            field_path="unit.specifications.pressure",
            value="25 МПа",
            reason="Проектное давление блока 2",
            author="Volkov",
        ),
    )
    assert created.field_path == "unit.specifications.pressure"
    assert len(list_version_overrides(db_session, doc.id, ver.id)) == 1

    rep_with_ov, _, _ = ContextAssembler(db_session).build_resolution_report(doc.id, ver.id)
    assert rep_with_ov.resolved_context["unit"]["specifications"]["pressure"] == "25 МПа"
    assert "unit.specifications.pressure" in rep_with_ov.overrides_applied

    del_res = delete_version_override(db_session, doc.id, ver.id, created.id)
    assert del_res["deleted"] is True
    assert list_version_overrides(db_session, doc.id, ver.id) == []

    ver.status = DocVersionStatus.APPROVED
    db_session.commit()
    with pytest.raises(ImmutableVersionError):
        upsert_version_override(
            db_session,
            doc.id,
            ver.id,
            OverrideUpsertIn(
                field_path="unit.specifications.pressure",
                value="30 МПа",
                reason="После утверждения",
                author="Volkov",
            ),
        )


def test_linter_includes_ssot_blocked_override_and_drift(db_session: Session):
    eq, _, doc, ver = _seed_stage2_world(db_session)
    summary = get_version_resolution_report(db_session, doc.id, ver.id, include_context=True)
    ver.resolved_snapshot_json = summary.resolved_context
    ver.rendered_context_hash = summary.context_hash
    eq.name_rus = "Клапан обновлённый"
    db_session.commit()

    lint_res = lint_document(db_session, doc.id, ver.id)
    codes = {issue["code"] for issue in lint_res["issues"]}
    assert "SSOT_BLOCKED_OVERRIDE" in codes
    assert "SSOT_DRIFT_DETECTED" in codes
