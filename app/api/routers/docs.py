from __future__ import annotations

import copy
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db, get_worker
from app.core.config import settings
from app.core.doc_registry import doc_registry
from app.db.models import (
    Project,
    ProjectEquipment,
    ProjectSystem,
    Document,
    DocumentEquipment,
    DocumentLink,
    DocumentVersion,
    DocVersionStatus,
)
from app.schemas.pdm import (
    DocumentCreate,
    DocumentUpdate,
    DocumentVersionContentUpdate,
    DocumentVersionOut,
    DocumentLinkCreate,
    GenerateRequestIn,
    BulkDeleteIn,
)
from app.services.context_assembler import ContextAssembler
from app.domain.context_hasher import is_version_pdf_stale
from app.domain.doc_schema_catalog import build_empty_json
from app.services.registry_sync_service import (
    sync_registries_for_document,
    sync_registries_for_equipment,
)
from app.services.hash_service import build_export_filename
from workers.generation_worker import LocalGenerationWorker, enqueue_generation_job
from app.services.preview_service import validate_and_build_preview, validate_and_build_draft_preview
from app.services.equipment_package_service import build_notebook_prompt_for_document
from app.services.vrk_service import VrkRefreshIn, list_vrk_candidates, refresh_vrk_document
from app.services.ve_service import VeRefreshIn, list_ve_candidates, refresh_ve_document
from app.services.trash_service import (
    EntityType,
    TrashNotFoundError,
    TrashValidationError,
    soft_delete_entities,
)
from app.services.ssot_invalidation_service import SsotLinkCycleError, validate_new_document_link

router = APIRouter()


class EquipmentSpreadIn(BaseModel):
    project_equipment_ids: list[int] = Field(default_factory=list)


class DraftPreviewIn(BaseModel):
    user_content_json: dict = Field(default_factory=dict)
    version_id: int | None = None


def _content_disposition(filename: str) -> str:
    encoded = quote(filename)
    return f"attachment; filename=\"document\"; filename*=UTF-8''{encoded}"


# --- Реестр документов ---

@router.get("/docs")
def list_documents(
    project_id: int | None = Query(default=None),
    doc_type: str | None = Query(default=None),
    q: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Document)
        .where(Document.deleted_at.is_(None))  # <-- не показываем документы из корзины
        .options(
            selectinload(Document.project),
            selectinload(Document.current_version),
            selectinload(Document.equipment_links).selectinload(DocumentEquipment.project_equipment),
        )
        .order_by(Document.updated_at.desc())
    )
    if project_id is not None:
        stmt = stmt.where(Document.project_id == project_id)
    if doc_type:
        stmt = stmt.where(Document.doc_type == doc_type)

    docs = db.scalars(stmt).all()
    if q and q.strip():
        needle = q.strip().lower()
        docs = [
            d for d in docs
            if needle in (d.designation or "").lower()
            or needle in (d.document_kks or "").lower()
            or needle in (d.title_rus or "").lower()
            or any(needle in (lnk.project_equipment.kks_code or "").lower() for lnk in d.equipment_links)
        ]

    return [
        {
            "id": d.id,
            "project_id": d.project_id,
            "project_code": d.project.code if d.project else "",
            "project_deleted": bool(d.project and d.project.is_deleted),
            "doc_type": d.doc_type,
            "designation": d.designation,
            "document_kks": d.document_kks,
            "inv_num": d.inv_num,
            "title_rus": d.title_rus,
            "title_eng": d.title_eng,
            "is_group": d.is_group,
            "needs_rebuild": d.needs_rebuild,
            "kks_list": [lnk.project_equipment.kks_code for lnk in d.equipment_links if lnk.project_equipment.kks_code],
            "current_version": DocumentVersionOut.model_validate(d.current_version) if d.current_version else None,
        }
        for d in docs
    ]


@router.post("/docs", status_code=201)
def create_document(payload: DocumentCreate, db: Session = Depends(get_db)):
    if not db.get(Project, payload.project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    spec = doc_registry.get_optional(payload.doc_type)
    if not spec:
        raise HTTPException(status_code=400, detail=f"Неизвестный тип документа: {payload.doc_type}")

    pe_ids = list(dict.fromkeys(payload.project_equipment_ids))
    doc = Document(
        project_id=payload.project_id,
        doc_type=payload.doc_type,
        designation=payload.designation,
        document_kks=payload.document_kks,
        inv_num=payload.inv_num,
        title_rus=payload.title_rus or spec.default_name_rus,
        title_eng=payload.title_eng or spec.default_name_eng,
        master_title_override=payload.master_title_override,
        language_override=payload.language_override,
        is_group=payload.is_group or len(pe_ids) > 1,
    )
    db.add(doc)
    db.flush()

    for idx, pe_id in enumerate(pe_ids):
        pe = db.get(ProjectEquipment, pe_id)
        if pe and pe.project_id == payload.project_id:
            db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe_id, sort_order=idx))

    initial_json = payload.user_content_json or (
        {} if doc.doc_type in ("vrk", "vrs", "ve") else build_empty_json(doc.doc_type)
    )
    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        revision_num=0,
        status=DocVersionStatus.DRAFT,
        user_content_json=initial_json,
    )
    db.add(ver)
    db.flush()
    doc.current_version_id = ver.id
    db.commit()

    if doc.doc_type in ("vrk", "vrs") and not (payload.user_content_json or {}):
        refresh_vrk_document(db, doc.id)
    elif doc.doc_type == "ve" and not (payload.user_content_json or {}):
        refresh_ve_document(db, doc.id)
    else:
        sync_registries_for_equipment(db, doc.project_id, pe_ids, trigger_doc_id=doc.id)

    return {"id": doc.id, "version_id": ver.id}


@router.get("/docs/{document_id}")
def get_document_detail(document_id: int, db: Session = Depends(get_db)):
    doc = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .options(
            selectinload(Document.project),
            selectinload(Document.versions),
            selectinload(Document.equipment_links)
            .selectinload(DocumentEquipment.project_equipment)
            .selectinload(ProjectEquipment.equipment),
            selectinload(Document.outgoing_links).selectinload(DocumentLink.target_document),
        )
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    active_versions = [v for v in doc.versions if v.deleted_at is None]
    current_ver = next((v for v in active_versions if v.id == doc.current_version_id), None)
    if current_ver is None and active_versions:
        current_ver = active_versions[-1]

    assembler = ContextAssembler(db)
    eff_settings = assembler.resolve_settings(document_id)
    current_ctx_hash = (
        assembler.compute_version_context_hash(document_id, current_ver.id)
        if current_ver else ""
    )
    pdf_stale = is_version_pdf_stale(current_ctx_hash, current_ver) if current_ver else False

    return {
        "id": doc.id,
        "project_id": doc.project_id,
        "project_code": doc.project.code if doc.project else "",
        "project_deleted": bool(doc.project and doc.project.is_deleted),
        "doc_type": doc.doc_type,
        "designation": doc.designation,
        "document_kks": doc.document_kks,
        "inv_num": doc.inv_num,
        "title_rus": doc.title_rus,
        "title_eng": doc.title_eng,
        "master_title_override": doc.master_title_override,
        "language_override": doc.language_override,
        "system_display_override_rus": doc.system_display_override_rus,
        "system_display_override_eng": doc.system_display_override_eng,
        "is_group": doc.is_group,
        "needs_rebuild": doc.needs_rebuild,
        "current_version_id": doc.current_version_id,
        "current_user_content_json": current_ver.user_content_json if current_ver else {},
        "versions": [DocumentVersionOut.model_validate(v) for v in active_versions],
        "equipment": [
            {
                "project_equipment_id": lnk.project_equipment_id,
                "equipment_id": lnk.project_equipment.equipment_id,
                "kks_code": lnk.project_equipment.kks_code,
                "name_rus": lnk.project_equipment.equipment.name_rus,
                "brand": lnk.project_equipment.equipment.brand,
                "model": lnk.project_equipment.equipment.model,
                "kd_designation": lnk.project_equipment.equipment.kd_designation or "",
                "pe_deleted": lnk.project_equipment.is_deleted,
                "equipment_deleted": lnk.project_equipment.equipment.is_deleted,
            }
            for lnk in sorted(doc.equipment_links, key=lambda x: (x.sort_order, x.id))
        ],
        "links": [
            {
                "id": lnk.id,
                "target_doc_id": lnk.target_doc_id,
                "target_designation": lnk.target_document.designation,
                "target_doc_type": lnk.target_document.doc_type,
                "link_type": lnk.link_type,
            }
            for lnk in doc.outgoing_links
        ],
        "issuing_org_override_id": doc.issuing_org_override_id,
        "effective_settings": eff_settings.to_dict(),
        "current_context_hash": current_ctx_hash,
        "pdf_stale": pdf_stale,
    }


@router.patch("/docs/{document_id}")
def update_document(document_id: int, payload: DocumentUpdate, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    updates = payload.model_dump(exclude_unset=True)
    pe_ids = updates.pop("project_equipment_ids", None)
    signing_dates = updates.pop("signing_dates", None)
    target_ver_id = updates.pop("version_id", None)

    for k, v in updates.items():
        setattr(doc, k, v)

    if pe_ids is not None:
        old_links = db.scalars(
            select(DocumentEquipment).where(DocumentEquipment.document_id == document_id)
        ).all()
        for lnk in old_links:
            db.delete(lnk)
        db.flush()
        for idx, pe_id in enumerate(dict.fromkeys(pe_ids)):
            pe = db.get(ProjectEquipment, pe_id)
            if pe and pe.project_id == doc.project_id:
                db.add(DocumentEquipment(document_id=document_id, project_equipment_id=pe_id, sort_order=idx))
        doc.is_group = len(pe_ids) > 1

    if signing_dates is not None:
        ver_id = target_ver_id or doc.current_version_id
        ver = db.get(DocumentVersion, ver_id) if ver_id else None
        if ver and ver.document_id == doc.id and ver.deleted_at is None:
            if ver.status == DocVersionStatus.APPROVED:
                raise HTTPException(
                    status_code=409,
                    detail="Утверждённая версия неизменяема (ГОСТ 2.051): даты подписания нельзя менять.",
                )
            ver.signing_dates = {
                k: str(v).strip()
                for k, v in signing_dates.items()
                if k in ("design_date", "inspection_date", "norm_control_date", "approve_date", "registration_date")
            }

    doc.needs_rebuild = True
    db.commit()

    if any(k in updates for k in ("designation", "title_rus", "title_eng", "document_kks")) or pe_ids is not None:
        sync_registries_for_document(db, doc.id)
    return {"updated": True, "id": doc.id}


def _collect_doc_pe_map(db: Session, doc_ids: list[int]) -> dict[int, set[int]]:
    docs = db.scalars(
        select(Document)
        .where(Document.id.in_(doc_ids))
        .options(selectinload(Document.equipment_links))
    ).all()
    by_proj: dict[int, set[int]] = {}
    for d in docs:
        if d.doc_type in ("vrk", "vrs", "ve"):
            continue
        by_proj.setdefault(d.project_id, set()).update(
            lnk.project_equipment_id for lnk in d.equipment_links
        )
    return by_proj


@router.post("/docs/bulk-delete")
def bulk_delete_documents(payload: BulkDeleteIn, db: Session = Depends(get_db)):
    affected_by_proj = _collect_doc_pe_map(db, payload.ids)
    try:
        res = soft_delete_entities(db, EntityType.DOCUMENT.value, payload.ids, cascade=payload.cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except TrashValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    for pid, pe_ids in affected_by_proj.items():
        sync_registries_for_equipment(db, pid, pe_ids)
    return res


@router.delete("/docs/{document_id}")
def delete_document(document_id: int, db: Session = Depends(get_db)):
    affected_by_proj = _collect_doc_pe_map(db, [document_id])
    try:
        res = soft_delete_entities(db, EntityType.DOCUMENT.value, [document_id], cascade=False)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    for pid, pe_ids in affected_by_proj.items():
        sync_registries_for_equipment(db, pid, pe_ids)
    return res


# --- Версии документов (ГОСТ 2.051: утвержденную версию нельзя править, только создать новую) ---

@router.post("/docs/{document_id}/versions", response_model=DocumentVersionOut, status_code=201)
def create_new_version(document_id: int, db: Session = Depends(get_db)):
    """Создаёт следующую версию документа v(N+1), копируя user_content_json из текущей."""
    doc = db.scalar(
        select(Document).where(Document.id == document_id).options(selectinload(Document.versions))
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    active_vers = [v for v in doc.versions if v.deleted_at is None]
    source_ver = (
        next((v for v in active_vers if v.id == doc.current_version_id), None)
        or (active_vers[-1] if active_vers else None)
    )
    next_num = max((v.version_num for v in doc.versions), default=0) + 1
    next_rev = source_ver.revision_num if source_ver else 0
    cloned_content = (
        copy.deepcopy(source_ver.user_content_json)
        if (source_ver and source_ver.user_content_json)
        else build_empty_json(doc.doc_type)
    )

    new_ver = DocumentVersion(
        document_id=doc.id,
        version_num=next_num,
        revision_num=next_rev,
        status=DocVersionStatus.DRAFT,
        user_content_json=cloned_content,
    )
    db.add(new_ver)
    db.flush()
    doc.current_version_id = new_ver.id
    doc.needs_rebuild = True
    db.commit()
    db.refresh(new_ver)
    return new_ver


@router.delete("/docs/{document_id}/versions/{version_id}")
def delete_document_version(document_id: int, version_id: int, db: Session = Depends(get_db)):
    """Перемещает конкретную версию документа в корзину (нельзя удалить последнюю активную версию)."""
    ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == document_id,
            DocumentVersion.deleted_at.is_(None),
        )
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Версия документа не найдена.")
    try:
        res = soft_delete_entities(db, EntityType.VERSION.value, [version_id], cascade=False)
    except TrashValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))
    doc = db.get(Document, document_id)
    return {
        **res,
        "current_version_id": doc.current_version_id if doc else None,
    }


@router.put("/docs/{document_id}/versions/{version_id}", response_model=DocumentVersionOut)
def update_version_content(
    document_id: int,
    version_id: int,
    payload: DocumentVersionContentUpdate,
    db: Session = Depends(get_db),
):
    ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == document_id,
            DocumentVersion.deleted_at.is_(None),
        )
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Версия документа не найдена.")

    if ver.status == DocVersionStatus.APPROVED:
        raise HTTPException(
            status_code=409,
            detail="Утверждённая версия неизменяема (ГОСТ 2.051). Создайте новую версию документа.",
        )

    ver.user_content_json = payload.user_content_json
    if payload.status:
        ver.status = payload.status
    if payload.signing_dates is not None:
        ver.signing_dates = {
            k: str(v).strip()
            for k, v in payload.signing_dates.items()
            if k in ("design_date", "inspection_date", "norm_control_date", "approve_date", "registration_date")
        }

    doc = db.get(Document, document_id)
    if doc:
        doc.needs_rebuild = True

    db.commit()
    db.refresh(ver)
    return ver


@router.get("/docs/{document_id}/preview-context")
def preview_assembled_context(
    document_id: int,
    version_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Предпросмотр 4-уровневого склеенного JSON (удобно для отладки без запуска Word)."""
    try:
        resolved_raw, _ = ContextAssembler(db).assemble(document_id, version_id)
        return resolved_raw
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))


# --- Перекрёстные связи документов (например, ПС -> РЭ) ---

@router.post("/docs/{document_id}/links", status_code=201)
def add_document_link(document_id: int, payload: DocumentLinkCreate, db: Session = Depends(get_db)):
    if document_id == payload.target_doc_id:
        raise HTTPException(status_code=400, detail="Документ не может ссылаться сам на себя.")
    if not db.get(Document, document_id) or not db.get(Document, payload.target_doc_id):
        raise HTTPException(status_code=404, detail="Один из документов не найден.")

    validate_new_document_link(db, source_doc_id=document_id, target_doc_id=payload.target_doc_id,
                               link_type=payload.link_type)

    link = DocumentLink(
        source_doc_id=document_id,
        target_doc_id=payload.target_doc_id,
        link_type=payload.link_type,
    )
    db.add(link)
    db.commit()
    return {"id": link.id}


@router.delete("/docs/{document_id}/links/{link_id}")
def delete_document_link(document_id: int, link_id: int, db: Session = Depends(get_db)):
    link = db.scalar(
        select(DocumentLink).where(DocumentLink.id == link_id, DocumentLink.source_doc_id == document_id)
    )
    if not link:
        raise HTTPException(status_code=404, detail="Связь не найдена.")
    db.delete(link)
    db.commit()
    return {"deleted": True}


# --- Генерация документов и скачивание из vault ---

@router.post("/docs/generate")
def generate_documents(
    payload: GenerateRequestIn,
    db: Session = Depends(get_db),
    worker: LocalGenerationWorker = Depends(get_worker),
):
    if not payload.document_ids:
        raise HTTPException(status_code=400, detail="Укажите document_ids для генерации.")

    docs = db.scalars(
        select(Document).where(Document.id.in_(payload.document_ids), Document.deleted_at.is_(None))
    ).all()
    targets = [(d.id, d.current_version_id) for d in docs if d.current_version_id]
    if not targets:
        raise HTTPException(status_code=400, detail="Не найдено версий для генерации.")

    assembler = ContextAssembler(db)
    for doc_id, _ in targets:
        eff = assembler.resolve_settings(
            doc_id,
            master_title_override=payload.master_title,
            language_override=payload.language,
            issuing_org_override_id=payload.issuing_org_id,
        )
        if not eff.is_complete:
            missing_lbl = ", ".join(eff.missing_fields)
            raise HTTPException(
                status_code=400,
                detail=f"Невозможно запустить генерацию: для документа #{doc_id} не заданы {missing_lbl}. "
                f"Выберите шаблон и язык в проекте, документе или окне генерации.",
            )

    job = enqueue_generation_job(
        db,
        targets,
        project_id=docs[0].project_id if len({d.project_id for d in docs}) == 1 else None,
        need_docx=payload.need_docx,
        need_pdf=payload.need_pdf,
        need_zip=payload.need_zip or len(targets) > 1,
        worker=worker,
        master_title_override=payload.master_title,
        language_override=payload.language,
        issuing_org_override_id=payload.issuing_org_id
    )
    return {"job_id": job.id, "batch_uuid": job.batch_uuid, "total_items": job.total_items}


@router.get("/docs/versions/{version_id}/download/{fmt}")
def download_version_artifact(version_id: int, fmt: str, db: Session = Depends(get_db)):
    ver = db.get(DocumentVersion, version_id)
    if not ver:
        raise HTTPException(status_code=404, detail="Версия документа не найдена.")

    if fmt == "docx":
        rel_path, media_type = ver.docx_path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
    elif fmt == "pdf":
        rel_path, media_type = ver.pdf_path, "application/pdf"
    else:
        raise HTTPException(status_code=400, detail="Формат должен быть 'docx' или 'pdf'.")

    if not rel_path:
        raise HTTPException(status_code=404, detail=f"Файл {fmt.upper()} ещё не сгенерирован.")

    full_path = settings.STORAGE_DIR / rel_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл отсутствует на диске.")

    nice_base = build_export_filename(ver.resolved_snapshot_json or {}, fallback_id=ver.document_id)
    filename = f"{nice_base}_v{ver.version_num}.{fmt}"
    return FileResponse(
        path=full_path,
        media_type=media_type,
        headers={"Content-Disposition": _content_disposition(filename), "Cache-Control": "no-store"},
    )


@router.get("/docs/{document_id}/versions/{version_id}")
def get_version_detail(document_id: int, version_id: int, db: Session = Depends(get_db)):
    ver = db.scalar(
        select(DocumentVersion).where(
            DocumentVersion.id == version_id,
            DocumentVersion.document_id == document_id,
            DocumentVersion.deleted_at.is_(None),
        )
    )
    if not ver:
        raise HTTPException(status_code=404, detail="Версия не найдена.")
    ctx_hash = ContextAssembler(db).compute_version_context_hash(document_id, version_id)
    return {
        **DocumentVersionOut.model_validate(ver).model_dump(),
        "user_content_json": ver.user_content_json or {},
        "signing_dates": ver.signing_dates or {},
        "current_context_hash": ctx_hash,
        "pdf_stale": is_version_pdf_stale(ctx_hash, ver),
    }


@router.get("/docs/{document_id}/preview-readable")
def preview_readable_document(
    document_id: int,
    version_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    """Валидирует исходник документа и возвращает либо предпросмотр, либо точный список ошибок."""
    try:
        return validate_and_build_preview(db, document_id, version_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/docs/{document_id}/preview-draft")
def preview_draft_document(
    document_id: int,
    payload: DraftPreviewIn,
    db: Session = Depends(get_db),
):
    """Мгновенно валидирует и строит предпросмотр несохранённого чернового JSON (А15)."""
    try:
        return validate_and_build_draft_preview(
            db, document_id, payload.user_content_json, payload.version_id
        )
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/docs/versions/{version_id}/view/pdf")
def view_version_pdf_inline(version_id: int, db: Session = Depends(get_db)):
    """Отдаёт PDF inline для встроенного просмотрщика на странице документа."""
    ver = db.get(DocumentVersion, version_id)
    if not ver or not ver.pdf_path:
        raise HTTPException(status_code=404, detail="PDF для этой версии ещё не сгенерирован.")
    full_path = settings.STORAGE_DIR / ver.pdf_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл PDF отсутствует на диске.")
    return FileResponse(
        path=full_path,
        media_type="application/pdf",
        headers={"Content-Disposition": "inline", "Cache-Control": "no-store"},
    )


@router.get("/docs/{document_id}/notebook-prompt")
def api_get_notebook_prompt(document_id: int, db: Session = Depends(get_db)):
    """Генерирует готовый инженерный промпт + каркас JSON для NotebookLM по конкретному документу."""
    try:
        return build_notebook_prompt_for_document(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.get("/docs/{document_id}/vrk-candidates")
def api_list_vrk_candidates(document_id: int, db: Session = Depends(get_db)):
    """Возвращает связанные ремонтные и эксплуатационные документы для обновления ВРК."""
    try:
        return list_vrk_candidates(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/docs/{document_id}/vrk-refresh")
def api_refresh_vrk(
    document_id: int,
    payload: VrkRefreshIn,
    db: Session = Depends(get_db),
):
    """Обновляет структуру ВРК с учётом имеющихся ремонтных документов."""
    try:
        return refresh_vrk_document(db, document_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/docs/{document_id}/ve-candidates")
def api_list_ve_candidates(document_id: int, db: Session = Depends(get_db)):
    """Возвращает связанные эксплуатационные и ремонтные документы для обновления ВЭ."""
    try:
        return list_ve_candidates(db, document_id)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/docs/{document_id}/ve-refresh")
def api_refresh_ve(
    document_id: int,
    payload: VeRefreshIn,
    db: Session = Depends(get_db),
):
    """Обновляет структуру ВЭ с учётом имеющихся эксплуатационных документов."""
    try:
        return refresh_ve_document(db, document_id, payload)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))

@router.get("/docs/{document_id}/spread-candidates")
def get_document_spread_candidates(document_id: int, db: Session = Depends(get_db)):
    """Возвращает всё активное оборудование проекта для распространения документа на другие изделия (А16)."""
    doc = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .options(selectinload(Document.equipment_links))
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    linked_ids = {lnk.project_equipment_id for lnk in doc.equipment_links}
    pes = db.scalars(
        select(ProjectEquipment)
        .where(ProjectEquipment.project_id == doc.project_id, ProjectEquipment.deleted_at.is_(None))
        .options(
            selectinload(ProjectEquipment.equipment),
            selectinload(ProjectEquipment.system).selectinload(ProjectSystem.parent),
        )
        .order_by(ProjectEquipment.kks_code, ProjectEquipment.id)
    ).all()

    return {
        "document_id": doc.id,
        "project_id": doc.project_id,
        "linked_pe_ids": sorted(linked_ids),
        "items": [
            {
                "project_equipment_id": pe.id,
                "equipment_id": pe.equipment_id,
                "kks_code": pe.kks_code,
                "equipment_name_rus": pe.equipment.name_rus if pe.equipment else "",
                "kd_designation": pe.equipment.kd_designation if pe.equipment else "",
                "brand": pe.equipment.brand if pe.equipment else "",
                "model": pe.equipment.model if pe.equipment else "",
                "system_id": pe.system_id,
                "system_code": pe.system.code if pe.system else "",
                "system_name_rus": pe.system.name_rus if pe.system else "Верхний уровень проекта",
                "linked": pe.id in linked_ids,
            }
            for pe in pes
        ],
    }


@router.put("/docs/{document_id}/equipment")
def spread_document_equipment(
    document_id: int,
    payload: EquipmentSpreadIn,
    db: Session = Depends(get_db),
):
    """Обновляет состав оборудования документа прямо со страницы документа (А16) и синхронизирует ВРК/ВЭ."""
    doc = db.scalar(
        select(Document)
        .where(Document.id == document_id, Document.deleted_at.is_(None))
        .options(selectinload(Document.equipment_links))
    )
    if not doc:
        raise HTTPException(status_code=404, detail="Документ не найден.")

    old_pe_ids = {lnk.project_equipment_id for lnk in doc.equipment_links}
    new_pe_ids = list(dict.fromkeys(payload.project_equipment_ids))

    for lnk in list(doc.equipment_links):
        db.delete(lnk)
    db.flush()

    attached_ids: list[int] = []
    for idx, pe_id in enumerate(new_pe_ids):
        pe = db.get(ProjectEquipment, pe_id)
        if pe and pe.project_id == doc.project_id and pe.deleted_at is None:
            db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe_id, sort_order=idx))
            attached_ids.append(pe_id)

    doc.is_group = len(attached_ids) > 1
    doc.needs_rebuild = True
    db.commit()

    affected_pe = old_pe_ids | set(attached_ids)
    sync_res = sync_registries_for_equipment(db, doc.project_id, affected_pe, trigger_doc_id=doc.id)
    return {
        "document_id": doc.id,
        "attached_count": len(attached_ids),
        "is_group": doc.is_group,
        "registries_synced": sync_res,
    }
