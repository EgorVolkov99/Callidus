from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db
from app.core.config import settings
from app.db.models import Equipment, ProjectEquipment, DocumentEquipment
from app.schemas.pdm import EquipmentCreate, EquipmentUpdate, EquipmentOut, BulkDeleteIn
from app.services.media_service import save_image_file, resolve_stored_media
from app.schemas.equipment_modules import (
    EquipmentImportApplyIn,
    EquipmentImportApplyOut,
    EquipmentImportPreviewIn,
    EquipmentImportPreviewOut,
    EquipmentNotebookPromptOut,
)
from app.services.equipment_ssot_service import (
    EquipmentNotFoundError,
    apply_equipment_json_import,
    build_equipment_notebook_prompt,
    get_schema_payload,
    preview_equipment_json_import,
)
from app.services.ssot_invalidation_service import invalidate_for_equipment
from app.services.trash_service import (
    EntityType,
    TrashNotFoundError,
    TrashValidationError,
    soft_delete_entities,
)

router = APIRouter()


@router.get("", response_model=list[EquipmentOut])
def list_equipment(
    q: str | None = Query(default=None, description="Поиск по наименованию, бренду, модели, обозначению"),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Equipment)
        .where(Equipment.deleted_at.is_(None))
        .order_by(Equipment.name_rus, Equipment.brand, Equipment.model)
    )
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Equipment.name_rus.ilike(pattern),
                Equipment.name_eng.ilike(pattern),
                Equipment.brand.ilike(pattern),
                Equipment.model.ilike(pattern),
                Equipment.kd_designation.ilike(pattern),
            )
        )
    return db.scalars(stmt).all()


@router.post("", response_model=EquipmentOut, status_code=201)
def create_equipment(payload: EquipmentCreate, db: Session = Depends(get_db)):
    eq = Equipment(**payload.model_dump())
    db.add(eq)
    db.commit()
    db.refresh(eq)
    return eq


@router.post("/bulk-delete")
def bulk_delete_equipment(payload: BulkDeleteIn, db: Session = Depends(get_db)):
    try:
        return soft_delete_entities(db, EntityType.EQUIPMENT.value, payload.ids, cascade=payload.cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))
    except TrashValidationError as exc:
        raise HTTPException(status_code=400, detail=str(exc))



@router.get("/schema")
def get_equipment_modules_schema():
    """Возвращает каталог общих (кросс-документных) модулей карточки изделия."""
    return get_schema_payload()


@router.get("/{equipment_id}", response_model=EquipmentOut)
def get_equipment(equipment_id: int, db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(status_code=404, detail="Изделие не найдено.")
    return eq


@router.patch("/{equipment_id}", response_model=EquipmentOut)
def update_equipment(equipment_id: int, payload: EquipmentUpdate, db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(status_code=404, detail="Изделие не найдено.")

    updates = payload.model_dump(exclude_unset=True)
    for k, v in updates.items():
        setattr(eq, k, v)

    db.flush()
    invalidate_for_equipment(db, equipment_id, changed_fields=list(updates.keys()))
    db.commit()
    db.refresh(eq)
    return eq


@router.delete("/{equipment_id}")
def delete_equipment(
    equipment_id: int,
    cascade: bool = Query(default=False, description="Удалить также позиции в проектах и связанные документы"),
    db: Session = Depends(get_db),
):
    try:
        return soft_delete_entities(db, EntityType.EQUIPMENT.value, [equipment_id], cascade=cascade)
    except TrashNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc))


@router.get("/{equipment_id}/usage")
def get_equipment_usage(equipment_id: int, db: Session = Depends(get_db)):
    """Карточка применяемости изделия по ГОСТ 2.501 (безопасно отражает ссылки на удалённые проекты/системы)."""
    eq = db.scalar(
        select(Equipment)
        .where(Equipment.id == equipment_id)
        .options(
            selectinload(Equipment.project_usages).selectinload(ProjectEquipment.project),
            selectinload(Equipment.project_usages).selectinload(ProjectEquipment.system),
            selectinload(Equipment.project_usages)
            .selectinload(ProjectEquipment.document_links)
            .selectinload(DocumentEquipment.document),
        )
    )
    if not eq:
        raise HTTPException(status_code=404, detail="Изделие не найдено.")

    active_usages = [pe for pe in eq.project_usages if pe.deleted_at is None]
    return {
        "equipment": EquipmentOut.model_validate(eq),
        "equipment_deleted": eq.is_deleted,
        "usages": [
            {
                "project_equipment_id": pe.id,
                "project_id": pe.project_id,
                "project_code": pe.project.code if pe.project else "",
                "project_name": pe.project.name if pe.project else "",
                "project_deleted": bool(pe.project and pe.project.is_deleted),
                "system_code": pe.system.code if pe.system else "",
                "system_deleted": bool(pe.system and pe.system.is_deleted),
                "kks_code": pe.kks_code,
                "documents": [
                    {
                        "id": lnk.document.id,
                        "doc_type": lnk.document.doc_type,
                        "designation": lnk.document.designation,
                        "needs_rebuild": lnk.document.needs_rebuild,
                    }
                    for lnk in pe.document_links
                    if lnk.document.deleted_at is None
                ],
            }
            for pe in active_usages
        ],
    }


@router.post("/{equipment_id}/image")
def upload_equipment_image(
    equipment_id: int,
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(status_code=404, detail="Изделие не найдено.")

    rel_path, short_hash = save_image_file(
        file,
        target_dir=settings.VAULT_DIR / "equipment" / f"eq_{equipment_id}",
        stem="photo",
    )
    eq.image_path = rel_path
    db.commit()
    return {"image_url": f"/api/equipment/{equipment_id}/image?v={short_hash}"}


@router.get("/{equipment_id}/image")
def get_equipment_image(equipment_id: int, db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    rel_path = eq.image_path if eq else None
    return resolve_stored_media(rel_path, not_found_detail="Изображение не загружено.")


@router.post("/{equipment_id}/import-preview", response_model=EquipmentImportPreviewOut)
def api_preview_equipment_import(
    equipment_id: int,
    body: EquipmentImportPreviewIn,
    db: Session = Depends(get_db),
):
    """Распознаёт формат JSON (карточка изделия, ПС, РЭ, ЗИК, МК, ЗК) и возвращает список найденных общих модулей."""
    try:
        return preview_equipment_json_import(db, equipment_id, body.payload)
    except EquipmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/{equipment_id}/import-apply", response_model=EquipmentImportApplyOut)
def api_apply_equipment_import(
    equipment_id: int,
    body: EquipmentImportApplyIn,
    db: Session = Depends(get_db),
):
    """Импортирует выбранные общие модули в карточку изделия и помечает связанные документы."""
    try:
        return apply_equipment_json_import(db, equipment_id, body)
    except EquipmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.get("/{equipment_id}/notebook-prompt", response_model=EquipmentNotebookPromptOut)
def api_equipment_notebook_prompt(equipment_id: int, db: Session = Depends(get_db)):
    """Генерирует компактный промпт NotebookLM для заполнения 6 общих модулей изделия."""
    try:
        return build_equipment_notebook_prompt(db, equipment_id)
    except EquipmentNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
