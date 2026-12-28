from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.orm import Session

from app.api.dependencies import get_db, get_worker
from app.schemas.ssot_contract import (
    DriftDiffOut,
    EquipmentImpactOut,
    InvalidationSummaryOut,
    OverrideOut,
    OverrideUpsertIn,
    RebuildDriftedIn,
    RebuildDriftedOut,
    ResolutionSummaryOut,
)
from app.services.ssot_impact_service import (
    collect_rebuild_targets,
    get_equipment_impact_matrix,
)
from app.services.ssot_invalidation_service import (
    SsotLinkCycleError,
    invalidate_downstream_for_document,
    validate_new_document_link,
)
from app.services.ssot_service import (
    ImmutableVersionError,
    SsotLockedFieldError,
    SsotNotFoundError,
    SsotValidationError,
    compute_version_drift_diff,
    delete_version_override,
    get_version_resolution_report,
    list_version_overrides,
    upsert_version_override,
)
from workers.generation_worker import LocalGenerationWorker, enqueue_generation_job

router = APIRouter()


def _raise_http_for_ssot_error(exc: Exception) -> None:
    if isinstance(exc, SsotNotFoundError):
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    if isinstance(exc, (ImmutableVersionError, SsotLockedFieldError, SsotLinkCycleError)):
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    if isinstance(exc, SsotValidationError):
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get(
    "/docs/{document_id}/versions/{version_id}/resolution-report",
    response_model=ResolutionSummaryOut,
)
def api_get_resolution_report(
    document_id: int,
    version_id: int,
    include_context: bool = Query(default=False),
    builder_backend: str | None = Query(default=None),
    builder_version: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Возвращает отчёт сборки SSOT (источники, overrides, заблокированные поля, предупреждения)."""
    try:
        return get_version_resolution_report(
            db,
            document_id,
            version_id,
            include_context=include_context,
            builder_backend=builder_backend,
            builder_version=builder_version,
        )
    except Exception as exc:
        _raise_http_for_ssot_error(exc)


@router.get(
    "/docs/{document_id}/versions/{version_id}/drift-diff",
    response_model=DriftDiffOut,
)
def api_get_drift_diff(
    document_id: int,
    version_id: int,
    target_builder_backend: str | None = Query(default=None),
    target_builder_version: str | None = Query(default=None),
    persist: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    """Возвращает dry-run diff между последним рендером версии и текущими данными SSOT."""
    try:
        return compute_version_drift_diff(
            db,
            document_id,
            version_id,
            target_builder_backend=target_builder_backend,
            target_builder_version=target_builder_version,
            persist_status=persist,
        )
    except Exception as exc:
        _raise_http_for_ssot_error(exc)


@router.get(
    "/docs/{document_id}/versions/{version_id}/overrides",
    response_model=list[OverrideOut],
)
def api_list_version_overrides(
    document_id: int,
    version_id: int,
    db: Session = Depends(get_db),
):
    """Возвращает список аудируемых локальных переопределений версии."""
    try:
        return list_version_overrides(db, document_id, version_id)
    except Exception as exc:
        _raise_http_for_ssot_error(exc)


@router.put(
    "/docs/{document_id}/versions/{version_id}/overrides",
    response_model=OverrideOut,
)
def api_upsert_version_override(
    document_id: int,
    version_id: int,
    payload: OverrideUpsertIn,
    db: Session = Depends(get_db),
):
    """Создаёт или обновляет аудируемое переопределение (блокирует SSOT_LOCKED и APPROVED-версии)."""
    try:
        return upsert_version_override(db, document_id, version_id, payload)
    except Exception as exc:
        _raise_http_for_ssot_error(exc)


@router.delete("/docs/{document_id}/versions/{version_id}/overrides/{override_id}")
def api_delete_version_override(
    document_id: int,
    version_id: int,
    override_id: int,
    db: Session = Depends(get_db),
):
    """Удаляет локальное переопределение, возвращая поле к каноническому значению SSOT."""
    try:
        return delete_version_override(db, document_id, version_id, override_id)
    except Exception as exc:
        _raise_http_for_ssot_error(exc)


# --- Этап 3: Точечная инвалидация, матрица влияния и безопасная пересборка ---


@router.get(
    "/ssot/equipment/{equipment_id}/impact",
    response_model=EquipmentImpactOut,
)
def api_get_equipment_impact(
    equipment_id: int,
    db: Session = Depends(get_db),
):
    """Возвращает матрицу связанных документов и статусов дрифта для изделия."""
    try:
        return get_equipment_impact_matrix(db, equipment_id)
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post(
    "/docs/{document_id}/propagate-drift",
    response_model=InvalidationSummaryOut,
)
def api_propagate_document_drift(
    document_id: int,
    dry_run: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    """Распространяет дрифт (или считает dry-run план) по графу DocumentLink от указанного документа."""
    return invalidate_downstream_for_document(
        db, document_id, dry_run=dry_run, commit=not dry_run
    )


@router.get("/ssot/links/check-cycle")
def api_check_document_link_cycle(
    source_doc_id: int = Query(...),
    target_doc_id: int = Query(...),
    link_type: str = Query(default="references"),
    db: Session = Depends(get_db),
):
    """Проверяет, не создаст ли связь source_doc_id -> target_doc_id цикл в графе зависимостей."""
    try:
        validate_new_document_link(
            db,
            source_doc_id=source_doc_id,
            target_doc_id=target_doc_id,
            link_type=link_type,
        )
        return {"valid": True, "cycle_detected": False}
    except SsotLinkCycleError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc


@router.post(
    "/ssot/rebuild-drifted",
    response_model=RebuildDriftedOut,
)
def api_rebuild_drifted_documents(
    payload: RebuildDriftedIn,
    db: Session = Depends(get_db),
    worker: LocalGenerationWorker = Depends(get_worker),
):
    """
    Ставит в очередь пакетную пересборку устаревших документов (только DRAFT/IN_REVIEW
    при exclude_immutable=True), не затрагивая утверждённые версии (ГОСТ 2.051).
    """
    targets, skip_imm, skip_sync, skip_inc = collect_rebuild_targets(db, payload)
    if not targets:
        return RebuildDriftedOut(
            queued_count=0,
            skipped_immutable_doc_ids=skip_imm,
            skipped_synced_doc_ids=skip_sync,
            skipped_incomplete_doc_ids=skip_inc,
        )

    job = enqueue_generation_job(
        db,
        targets,
        project_id=payload.project_id,
        need_docx=payload.need_docx,
        need_pdf=payload.need_pdf,
        need_zip=payload.need_zip or len(targets) > 1,
        master_title_override=payload.master_title,
        language_override=payload.language,
        issuing_org_override_id=payload.issuing_org_id,
        worker=worker,
    )
    return RebuildDriftedOut(
        job_id=job.id,
        batch_uuid=job.batch_uuid,
        queued_count=len(targets),
        queued_doc_ids=[doc_id for doc_id, _ in targets],
        skipped_immutable_doc_ids=skip_imm,
        skipped_synced_doc_ids=skip_sync,
        skipped_incomplete_doc_ids=skip_inc,
    )
