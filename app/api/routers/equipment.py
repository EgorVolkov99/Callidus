from __future__ import annotations
import shutil

from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Path
from fastapi.responses import FileResponse
from sqlalchemy import select, or_
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db
from app.db.models import Equipment, ProjectEquipment, DocumentEquipment, Document
from app.schemas.pdm import EquipmentCreate, EquipmentUpdate, EquipmentOut
from app.core.config import settings

router = APIRouter()


@router.get("", response_model=list[EquipmentOut])
def list_equipment(
    q: str | None = Query(default=None, description="Поиск по наименованию, бренду, модели"),
    db: Session = Depends(get_db),
):
    stmt = select(Equipment).order_by(Equipment.name_rus, Equipment.brand, Equipment.model)
    if q and q.strip():
        pattern = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Equipment.name_rus.ilike(pattern),
                Equipment.name_eng.ilike(pattern),
                Equipment.brand.ilike(pattern),
                Equipment.model.ilike(pattern),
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

    for k, v in payload.model_dump(exclude_unset=True).items():
        setattr(eq, k, v)

    # Помечаем все документы, использующие это изделие, к пересборке
    affected_docs = db.scalars(
        select(Document)
        .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
        .join(ProjectEquipment, ProjectEquipment.id == DocumentEquipment.project_equipment_id)
        .where(ProjectEquipment.equipment_id == equipment_id)
    ).all()
    for doc in affected_docs:
        doc.needs_rebuild = True

    db.commit()
    db.refresh(eq)
    return eq


@router.delete("/{equipment_id}")
def delete_equipment(equipment_id: int, db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    if not eq:
        raise HTTPException(status_code=404, detail="Изделие не найдено.")

    in_use = db.scalar(
        select(ProjectEquipment.id).where(ProjectEquipment.equipment_id == equipment_id).limit(1)
    )
    if in_use is not None:
        raise HTTPException(
            status_code=409,
            detail="Нельзя удалить изделие: оно привязано к одному или нескольким проектам.",
        )

    db.delete(eq)
    db.commit()
    return {"deleted": True}


@router.get("/{equipment_id}/usage")
def get_equipment_usage(equipment_id: int, db: Session = Depends(get_db)):
    """Карточка применяемости изделия по ГОСТ 2.501: в каких проектах и документах используется."""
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

    return {
        "equipment": EquipmentOut.model_validate(eq),
        "usages": [
            {
                "project_equipment_id": pe.id,
                "project_id": pe.project_id,
                "project_code": pe.project.code,
                "project_name": pe.project.name,
                "system_code": pe.system.code if pe.system else "",
                "kks_code": pe.kks_code,
                "documents": [
                    {
                        "id": lnk.document.id,
                        "doc_type": lnk.document.doc_type,
                        "designation": lnk.document.designation,
                        "needs_rebuild": lnk.document.needs_rebuild,
                    }
                    for lnk in pe.document_links
                ],
            }
            for pe in eq.project_usages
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
    ext = Path(file.filename or "photo.png").suffix.lower()
    if ext not in {".png", ".jpg", ".jpeg", ".webp"}:
        raise HTTPException(status_code=400, detail="Допустимы только PNG, JPG, WEBP.")

    target_dir = settings.VAULT_DIR / "equipment" / f"eq_{equipment_id}"
    target_dir.mkdir(parents=True, exist_ok=True)
    target = target_dir / f"photo{ext}"
    with target.open("wb") as buf:
        shutil.copyfileobj(file.file, buf)

    eq.image_path = str(target.relative_to(settings.STORAGE_DIR).as_posix())
    db.commit()
    return {"image_url": f"/api/equipment/{equipment_id}/image"}


@router.get("/{equipment_id}/image")
def get_equipment_image(equipment_id: int, db: Session = Depends(get_db)):
    eq = db.get(Equipment, equipment_id)
    if not eq or not eq.image_path:
        raise HTTPException(status_code=404, detail="Изображение не загружено.")
    full_path = settings.STORAGE_DIR / eq.image_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл изображения отсутствует на диске.")
    return FileResponse(full_path)