from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.doc_registry import doc_registry
from app.db.models import Organization, Signer
from app.domain.doc_schema_catalog import get_serialized_doc_schema
from app.services.ssot_invalidation_service import (
    invalidate_for_organization,
    invalidate_for_signer,
)
from app.schemas.pdm import (
    OrganizationCreate,
    OrganizationUpdate,
    OrganizationOut,
    SignerCreate,
    SignerUpdate,
    SignerOut,
)

router = APIRouter()



@router.get("/organizations", response_model=list[OrganizationOut])
def list_organizations(
    role: str | None = Query(default=None, description="issuer | manufacturer | supplier"),
    db: Session = Depends(get_db),
):
    stmt = select(Organization).order_by(Organization.short_name_rus, Organization.full_name_rus)
    if role == "issuer":
        stmt = stmt.where(Organization.is_issuer.is_(True))
    elif role == "manufacturer":
        stmt = stmt.where(Organization.is_manufacturer.is_(True))
    elif role == "supplier":
        stmt = stmt.where(Organization.is_supplier.is_(True))
    return db.scalars(stmt).all()


@router.post("/organizations", response_model=OrganizationOut, status_code=201)
def create_organization(payload: OrganizationCreate, db: Session = Depends(get_db)):
    if payload.is_default_issuer:
        for prev in db.scalars(select(Organization).where(Organization.is_default_issuer.is_(True))).all():
            prev.is_default_issuer = False

    org = Organization(**payload.model_dump())
    if org.is_default_issuer:
        org.is_issuer = True
    db.add(org)
    db.commit()
    db.refresh(org)
    return org


@router.patch("/organizations/{org_id}", response_model=OrganizationOut)
def update_organization(org_id: int, payload: OrganizationUpdate, db: Session = Depends(get_db)):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Организация не найдена.")

    updates = payload.model_dump(exclude_unset=True)
    if updates.get("is_default_issuer"):
        for prev in db.scalars(
            select(Organization).where(Organization.is_default_issuer.is_(True), Organization.id != org_id)
        ).all():
            prev.is_default_issuer = False
        updates["is_issuer"] = True

    prev_is_issuer = bool(org.is_issuer)
    prev_is_default_issuer = bool(org.is_default_issuer)
    for k, v in updates.items():
        setattr(org, k, v)
    db.flush()
    invalidate_for_organization(
        db,
        org_id,
        prev_is_issuer=prev_is_issuer,
        prev_is_default_issuer=prev_is_default_issuer,
        changed_fields=list(updates.keys()),
    )
    db.commit()
    db.refresh(org)
    return org


@router.delete("/organizations/{org_id}")
def delete_organization(org_id: int, db: Session = Depends(get_db)):
    org = db.get(Organization, org_id)
    if not org:
        raise HTTPException(status_code=404, detail="Организация не найдена.")
    db.delete(org)
    db.commit()
    return {"deleted": True}


# --- Подписанты (с редактированием и привязкой к организации) ---

@router.get("/signers", response_model=list[SignerOut])
def list_signers(
    organization_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = select(Signer).order_by(Signer.organization_id, Signer.role, Signer.last_name_rus)
    if organization_id is not None:
        stmt = stmt.where(Signer.organization_id == organization_id)
    return db.scalars(stmt).all()


@router.post("/signers", response_model=SignerOut, status_code=201)
def create_signer(payload: SignerCreate, db: Session = Depends(get_db)):
    if payload.is_default_for_role:
        _clear_default_signer(db, payload.organization_id, payload.role)
    signer = Signer(**payload.model_dump())
    db.add(signer)
    db.flush()
    if signer.is_default_for_role:
        invalidate_for_signer(
            db,
            role=signer.role,
            organization_id=signer.organization_id,
            signer_id=signer.id,
        )
    db.commit()
    db.refresh(signer)
    return signer


@router.patch("/signers/{signer_id}", response_model=SignerOut)
def update_signer(signer_id: int, payload: SignerUpdate, db: Session = Depends(get_db)):
    signer = db.get(Signer, signer_id)
    if not signer:
        raise HTTPException(status_code=404, detail="Подписант не найден.")

    updates = payload.model_dump(exclude_unset=True)
    prev_role = signer.role
    prev_org = signer.organization_id
    was_default = bool(signer.is_default_for_role)

    target_org = updates.get("organization_id", signer.organization_id)
    target_role = updates.get("role", signer.role)
    if updates.get("is_default_for_role"):
        _clear_default_signer(db, target_org, target_role, exclude_id=signer_id)

    for k, v in updates.items():
        setattr(signer, k, v)
    db.flush()
    if was_default or signer.is_default_for_role:
        invalidate_for_signer(
            db,
            role=signer.role,
            organization_id=signer.organization_id,
            signer_id=signer.id,
            prev_role=prev_role,
            prev_organization_id=prev_org,
        )
    db.commit()
    db.refresh(signer)
    return signer


@router.delete("/signers/{signer_id}")
def delete_signer(signer_id: int, db: Session = Depends(get_db)):
    signer = db.get(Signer, signer_id)
    if not signer:
        raise HTTPException(status_code=404, detail="Подписант не найден.")
    prev_role = signer.role
    prev_org = signer.organization_id
    was_default = bool(signer.is_default_for_role)
    db.delete(signer)
    db.flush()
    if was_default:
        invalidate_for_signer(
            db,
            role=prev_role,
            organization_id=prev_org,
            signer_id=signer_id,
        )
    db.commit()
    return {"deleted": True}


def _clear_default_signer(db: Session, org_id: int | None, role: str, exclude_id: int | None = None) -> None:
    stmt = select(Signer).where(Signer.role == role, Signer.is_default_for_role.is_(True))
    stmt = stmt.where(Signer.organization_id.is_(None) if org_id is None else Signer.organization_id == org_id)
    if exclude_id is not None:
        stmt = stmt.where(Signer.id != exclude_id)
    for s in db.scalars(stmt).all():
        s.is_default_for_role = False


# --- Справочник шаблонов, языков, PNG-подписей и типов документов ---

@router.get("/templates")
def list_available_templates():
    """Сканирует signatures для выпадающих списков UI."""
    masters_dir = settings.TEMPLATES_DIR / "ms_word" / "masters"
    sig_dirs = [
        settings.TEMPLATES_DIR / "signatures"
    ]

    masters: set[str] = set()
    languages: set[str] = {"rus-eng", "rus", "eng"}

    if masters_dir.exists():
        for f in masters_dir.glob("*.docx"):
            if f.name.startswith("~$"):
                continue
            parts = f.stem.split("_", 1)
            masters.add(parts[0])
            if len(parts) > 1:
                languages.add(parts[1])

    sig_names: set[str] = set()
    for sdir in sig_dirs:
        if sdir.exists():
            for f in sdir.glob("*.png"):
                if not f.name.startswith("~$"):
                    sig_names.add(f.name)
    signatures = sorted(sig_names)

    return {
        "masters": sorted(masters) or ["base", "nikimt"],
        "languages": sorted(languages),
        "signatures": signatures,
    }


@router.get("/doc-types")
def list_doc_types():
    return [
        {
            "code": s.code,
            "short_label": s.short_label,
            "default_name_rus": s.default_name_rus,
            "default_name_eng": s.default_name_eng,
            "standard": s.standard,
            "is_group_supported": s.is_group_supported,
        }
        for s in doc_registry.all()
    ]

@router.get("/doc-types/{doc_type}/schema")
def get_doc_type_schema(doc_type: str):
    """Возвращает декларативную схему разделов и пустой JSON-шаблон типа документа (А8, А15)."""
    schema = get_serialized_doc_schema(doc_type)
    if not schema:
        raise HTTPException(status_code=404, detail=f"Схема для типа документа '{doc_type}' не найдена.")
    return schema
