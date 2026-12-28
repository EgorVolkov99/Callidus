from __future__ import annotations

from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models.document import (
    DocVersionStatus,
    Document,
    DocumentVersion,
    DocumentVersionOverride,
)
from app.domain.ssot_diff import classify_drift_status, compute_drift_diff
from app.domain.ssot_policy import FieldScope, classify_field_path, validate_override_request
from app.schemas.ssot_contract import (
    DriftDiffOut,
    OverrideOut,
    OverrideUpsertIn,
    ResolutionSummaryOut,
)
from app.services.context_assembler import ContextAssembler
from engine.pipeline import resolve_word_builder_spec


class SsotServiceError(Exception):
    """Базовое доменное исключение SSOT-сервиса."""


class SsotNotFoundError(SsotServiceError):
    """Документ, версия или переопределение не найдены."""


class SsotLockedFieldError(SsotServiceError):
    """Попытка локально переопределить поле, защищённое SSOT."""


class SsotValidationError(SsotServiceError):
    """Ошибка валидации параметров переопределения (например, отсутствует причина/автор)."""


class ImmutableVersionError(SsotServiceError):
    """Попытка изменить неизменяемую версию (ГОСТ 2.051)."""


def _load_doc_and_version(
    db: Session,
    document_id: int,
    version_id: int | None = None,
) -> tuple[Document, DocumentVersion]:
    doc = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .options(selectinload(Document.project), selectinload(Document.versions).selectinload(DocumentVersion.overrides))
    )
    if not doc:
        raise SsotNotFoundError(f"Документ id={document_id} не найден.")

    active_vers = [v for v in doc.versions if v.deleted_at is None]
    ver: DocumentVersion | None = None
    if version_id is not None:
        ver = next((v for v in active_vers if v.id == version_id), None)
    elif doc.current_version_id:
        ver = next((v for v in active_vers if v.id == doc.current_version_id), None)
    elif active_vers:
        ver = active_vers[-1]

    if not ver:
        raise SsotNotFoundError(f"Активная версия документа id={document_id} не найдена.")
    return doc, ver


def _is_version_immutable(ver: DocumentVersion) -> bool:
    try:
        return DocVersionStatus(ver.status).is_immutable
    except ValueError:
        return ver.status in ("approved", "superseded", "annulled")


def get_version_resolution_report(
    db: Session,
    document_id: int,
    version_id: int | None = None,
    *,
    include_context: bool = False,
    builder_backend: str | None = None,
    builder_version: str | None = None,
) -> ResolutionSummaryOut:
    doc, ver = _load_doc_and_version(db, document_id, version_id)
    report, _, _ = ContextAssembler(db).build_resolution_report(
        doc.id,
        ver.id,
        strict_template=False,
        builder_backend=builder_backend,
        builder_version=builder_version,
    )
    return ResolutionSummaryOut(
        document_id=doc.id,
        version_id=ver.id,
        version_num=ver.version_num,
        doc_type=report.doc_type,
        builder_backend=report.builder_backend,
        builder_version=report.builder_version,
        context_hash=report.context_hash,
        sources_used=report.sources_used,
        overrides_applied=report.overrides_applied,
        blocked_overrides=report.blocked_overrides,
        missing_required=report.missing_required,
        warnings=report.warnings,
        issues=report.issues,
        resolved_context=report.resolved_context if include_context else None,
    )


def compute_version_drift_diff(
    db: Session,
    document_id: int,
    version_id: int | None = None,
    *,
    target_builder_backend: str | None = None,
    target_builder_version: str | None = None,
    persist_status: bool = False,
) -> DriftDiffOut:
    doc, ver = _load_doc_and_version(db, document_id, version_id)
    cur_backend = getattr(ver, "rendered_builder_backend", "docxtpl") or "docxtpl"
    cur_bver = getattr(ver, "rendered_builder_version", "1.0.0") or "1.0.0"
    proj_backend_raw = doc.project.render_backend if getattr(doc, "project", None) else None
    proj_backend, proj_bver = resolve_word_builder_spec(proj_backend_raw)
    has_rendered_artifact = bool(getattr(ver, "docx_path", None) or getattr(ver, "pdf_path", None))
    if target_builder_backend:
        eff_backend = target_builder_backend
        eff_bver = target_builder_version or (proj_bver if eff_backend == proj_backend else cur_bver)
    elif has_rendered_artifact:
        eff_backend = proj_backend
        eff_bver = proj_bver
    else:
        eff_backend = cur_backend
        eff_bver = cur_bver

    report, _, _ = ContextAssembler(db).build_resolution_report(
        doc.id,
        ver.id,
        strict_template=False,
        builder_backend=eff_backend,
        builder_version=eff_bver,
    )

    baseline = ver.resolved_snapshot_json if isinstance(ver.resolved_snapshot_json, dict) else None
    has_baseline = bool(baseline)
    builder_changed = bool(
        ver.rendered_context_hash
        and (eff_backend != cur_backend or eff_bver != cur_bver)
    )

    diff_items = compute_drift_diff(
        baseline,
        report.resolved_context,
        doc_type=doc.doc_type,
        sources_used=report.sources_used,
        builder_backend=eff_backend,
        builder_version=eff_bver,
    )
    drift_status = classify_drift_status(
        diff_items,
        has_baseline=has_baseline,
        current_hash=report.context_hash,
        rendered_hash=ver.rendered_context_hash or "",
        builder_changed=builder_changed,
    )

    is_imm = _is_version_immutable(ver)
    if persist_status:
        ver.drift_status = drift_status.value
        ver.ssot_sources_json = report.sources_used
        ver.drift_reasons_json = [
            {
                "field_path": item.field_path,
                "source": item.source,
                "scope": item.scope.value,
                "severity": item.severity,
            }
            for item in diff_items
        ]
        db.commit()

    return DriftDiffOut(
        document_id=doc.id,
        version_id=ver.id,
        version_num=ver.version_num,
        status=str(ver.status),
        is_immutable=is_imm,
        has_baseline=has_baseline,
        drift_status=drift_status,
        current_context_hash=report.context_hash,
        rendered_context_hash=ver.rendered_context_hash or "",
        builder_changed=builder_changed,
        blocking_count=sum(1 for x in diff_items if x.severity == "blocking"),
        warning_count=sum(1 for x in diff_items if x.severity == "warning"),
        items=diff_items,
        blocked_overrides=report.blocked_overrides,
        warnings=report.warnings,
    )


def list_version_overrides(
    db: Session,
    document_id: int,
    version_id: int,
) -> list[OverrideOut]:
    _, ver = _load_doc_and_version(db, document_id, version_id)
    ordered = sorted(ver.overrides, key=lambda ov: (ov.field_path, ov.id))
    return [OverrideOut.model_validate(ov) for ov in ordered]


def upsert_version_override(
    db: Session,
    document_id: int,
    version_id: int,
    payload: OverrideUpsertIn,
) -> OverrideOut:
    doc, ver = _load_doc_and_version(db, document_id, version_id)
    if _is_version_immutable(ver):
        raise ImmutableVersionError(
            "Версия неизменяема (ГОСТ 2.051): создайте новую версию в статусе DRAFT для внесения переопределений."
        )

    clean_path = payload.field_path.strip().strip(".")
    rule = classify_field_path(clean_path)
    ok, err_msg = validate_override_request(
        clean_path,
        reason=payload.reason,
        author=payload.author,
    )
    if not ok:
        if rule.scope == FieldScope.SSOT_LOCKED:
            raise SsotLockedFieldError(err_msg)
        raise SsotValidationError(err_msg)

    existing = next((ov for ov in ver.overrides if ov.field_path == clean_path), None)
    if existing is not None:
        existing.value_json = payload.value
        existing.reason = payload.reason.strip()
        existing.author = payload.author.strip()
        existing.approved_by = payload.approved_by
        existing.is_active = payload.is_active
        ov_obj = existing
    else:
        ov_obj = DocumentVersionOverride(
            version_id=ver.id,
            field_path=clean_path,
            value_json=payload.value,
            reason=payload.reason.strip(),
            author=payload.author.strip(),
            approved_by=payload.approved_by,
            is_active=payload.is_active,
        )
        db.add(ov_obj)

    doc.needs_rebuild = True
    db.flush()
    compute_version_drift_diff(db, doc.id, ver.id, persist_status=True)
    db.refresh(ov_obj)
    return OverrideOut.model_validate(ov_obj)


def delete_version_override(
    db: Session,
    document_id: int,
    version_id: int,
    override_id: int,
) -> dict[str, Any]:
    doc, ver = _load_doc_and_version(db, document_id, version_id)
    if _is_version_immutable(ver):
        raise ImmutableVersionError(
            "Версия неизменяема (ГОСТ 2.051): удаление переопределений запрещено."
        )

    target = next((ov for ov in ver.overrides if ov.id == override_id), None)
    if target is None:
        raise SsotNotFoundError(f"Переопределение id={override_id} не найдено в версии id={ver.id}.")

    removed_path = target.field_path
    db.delete(target)
    doc.needs_rebuild = True
    db.flush()
    compute_version_drift_diff(db, doc.id, ver.id, persist_status=True)
    return {"deleted": True, "id": override_id, "field_path": removed_path}
