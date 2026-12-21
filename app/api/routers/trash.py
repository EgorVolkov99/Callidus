from __future__ import annotations

import shutil
from datetime import datetime, timedelta, timezone
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db
from app.core.config import settings
from app.core.logger import logger
from app.db.models import Document

router = APIRouter()
TRASH_RETENTION_DAYS = 30


def purge_expired_trash(db: Session) -> int:
    """Удаляет документы, находящиеся в корзине более 30 дней, вместе с их файлами в vault."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=TRASH_RETENTION_DAYS)
    expired = db.scalars(
        select(Document).where(Document.deleted_at.is_not(None), Document.deleted_at < cutoff)
    ).all()
    count = 0
    for doc in expired:
        _hard_delete_document(db, doc)
        count += 1
    if count:
        db.commit()
        logger.info(f"[Trash] Автоочистка корзины: окончательно удалено документов: {count}")
    return count


def _hard_delete_document(db: Session, doc: Document) -> None:
    vault_doc_dir = settings.VAULT_DIR / f"p_{doc.project_id}" / f"d_{doc.id}"
    doc.current_version_id = None
    db.flush()
    db.delete(doc)
    if vault_doc_dir.exists():
        shutil.rmtree(vault_doc_dir, ignore_errors=True)


@router.get("")
def list_trash(db: Session = Depends(get_db)):
    docs = db.scalars(
        select(Document)
        .where(Document.deleted_at.is_not(None))
        .options(selectinload(Document.project), selectinload(Document.versions))
        .order_by(Document.deleted_at.desc())
    ).all()

    now = datetime.now(timezone.utc)
    result = []
    for d in docs:
        del_at = d.deleted_at
        if del_at and del_at.tzinfo is None:
            del_at = del_at.replace(tzinfo=timezone.utc)
        expires_at = del_at + timedelta(days=TRASH_RETENTION_DAYS)
        days_left = max(0, (expires_at - now).days)
        result.append({
            "id": d.id,
            "project_id": d.project_id,
            "project_code": d.project.code if d.project else "",
            "doc_type": d.doc_type,
            "designation": d.designation,
            "title_rus": d.title_rus,
            "versions_count": len(d.versions),
            "deleted_at": d.deleted_at,
            "days_left": days_left,
        })
    return result


@router.post("/docs/{document_id}/restore")
def restore_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc or doc.deleted_at is None:
        raise HTTPException(status_code=404, detail="Документ не найден в корзине.")
    doc.deleted_at = None
    db.commit()
    return {"restored": True, "id": doc.id}


@router.delete("/docs/{document_id}")
def permanently_delete_document(document_id: int, db: Session = Depends(get_db)):
    doc = db.get(Document, document_id)
    if not doc or doc.deleted_at is None:
        raise HTTPException(status_code=404, detail="Документ не найден в корзине.")
    _hard_delete_document(db, doc)
    db.commit()
    return {"permanently_deleted": True}


@router.post("/empty")
def empty_trash(db: Session = Depends(get_db)):
    docs = db.scalars(select(Document).where(Document.deleted_at.is_not(None))).all()
    for doc in docs:
        _hard_delete_document(db, doc)
    db.commit()
    return {"deleted_count": len(docs)}