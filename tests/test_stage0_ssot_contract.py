from datetime import date, datetime
from decimal import Decimal

from app.domain.ssot_hasher import compute_canonical_context_hash
from app.domain.ssot_policy import (
    FieldScope,
    SignerRole,
    classify_field_path,
    doc_types_using_role,
    validate_override_request,
)
from app.schemas.ssot_contract import DriftStatus, LifecycleStatus, ResolutionReportDTO


def test_hash_idempotent_across_key_order_blanks_and_volatile_keys():
    ctx_a = {
        "job_id": 1,
        "output_path": "D:/tmp/a.docx",
        "metadata": {"type": "ts", "document_designation": "ТДГУ.001", "note": ""},
        "unit": {"kks_code": ["00GMP30AA101"], "product_name_rus": "Клапан  ", "empty": None},
        "company": {"designer_eng": "Volkov", "norm_control_eng": "Ivanov"},
    }
    ctx_b = {
        "job_id": 999,
        "generated_at": "2026-12-27T12:00:00",
        "company": {"norm_control_eng": "Ivanov", "designer_eng": "Volkov"},
        "unit": {"product_name_rus": "  Клапан", "kks_code": ["00GMP30AA101"], "extra_blank": "   "},
        "metadata": {"document_designation": "ТДГУ.001", "type": "tk"},
    }
    assert compute_canonical_context_hash(ctx_a) == compute_canonical_context_hash(ctx_b)


def test_hash_changes_on_builder_backend_or_version():
    ctx = {"metadata": {"type": "zk"}, "unit": {"designation": "ТДГУ.491"}}
    h_legacy = compute_canonical_context_hash(ctx, builder_backend="docxtpl", builder_version="1.0.0")
    h_pydocx = compute_canonical_context_hash(ctx, builder_backend="python_docx", builder_version="2.0.0")
    assert h_legacy != h_pydocx


def test_hash_ignores_unused_signer_role_for_ve_and_tracks_for_zk():
    ve_1 = {"metadata": {"type": "ve"}, "company": {"designer_eng": "Volkov", "norm_control_eng": "Old"}}
    ve_2 = {"metadata": {"type": "ve"}, "company": {"designer_eng": "Volkov", "norm_control_eng": "New"}}
    assert compute_canonical_context_hash(ve_1) == compute_canonical_context_hash(ve_2)

    zk_1 = {"metadata": {"type": "zk"}, "company": {"designer_eng": "Volkov", "norm_control_eng": "Old"}}
    zk_2 = {"metadata": {"type": "zk"}, "company": {"designer_eng": "Volkov", "norm_control_eng": "New"}}
    assert compute_canonical_context_hash(zk_1) != compute_canonical_context_hash(zk_2)


def test_hash_normalizes_dates_and_numbers():
    c1 = {"signing_dates": {"approver": date(2026, 12, 24)}, "val": Decimal("10.00")}
    c2 = {"signing_dates": {"approver": datetime(2026, 12, 24, 15, 30)}, "val": 10}
    c3 = {"signing_dates": {"approver": "2026-12-24"}, "val": 10.0}
    assert compute_canonical_context_hash(c1) == compute_canonical_context_hash(c2) == compute_canonical_context_hash(c3)


def test_field_policy_and_override_validation():
    assert classify_field_path("unit.kks_code").scope == FieldScope.SSOT_LOCKED
    assert classify_field_path("unit.specifications.pressure").scope == FieldScope.INHERITED_OVERRIDABLE
    assert classify_field_path("signing_dates.approver").scope == FieldScope.DOCUMENT_SCOPED

    ok, err = validate_override_request("unit.kks_code", reason="fix", author="egor")
    assert not ok and "SSOT" in (err or "")

    ok, err = validate_override_request("unit.specifications", reason="", author="egor")
    assert not ok and "reason" in (err or "")

    ok, err = validate_override_request("unit.specifications", reason="уточнение по договору", author="egor")
    assert ok and err is None


def test_signer_matrix_reverse_index_and_dto():
    nc_docs = doc_types_using_role(SignerRole.NORM_CONTROL)
    assert "zk" in nc_docs and "ve" not in nc_docs

    report = ResolutionReportDTO(
        doc_type="zk",
        context_hash="abc123",
        resolved_context={"unit": {"designation": "ТДГУ.491"}},
    )
    assert report.builder_backend == "docxtpl"
    assert DriftStatus.DRIFTED.value == "drifted"
    assert LifecycleStatus.APPROVED.value == "approved"
