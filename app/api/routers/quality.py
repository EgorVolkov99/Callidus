from __future__ import annotations

from datetime import date
from typing import Any
from urllib.parse import quote
from fastapi import APIRouter, Depends, HTTPException, Query, UploadFile, File, Form
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.dependencies import get_db
from app.core.config import settings
from app.db.models import (
    Project,
    Remark,
    RemarkDocument,
    RemarkStatus,
    ChangeOrder,
    ChangeOrderType,
    RevisionEntry,
)
from app.services.linter_service import lint_document, lint_task
from app.services.remark_service import import_remarks_from_file, build_remarks_response_docx
from app.services.patcher_service import run_bulk_patch
from app.services.change_service import (
    GOST_2503_REASON_CODES,
    REASON_TEXT_BY_CODE,
    issue_change_order,
)

router = APIRouter()


# --- Pydantic-схемы запросов Шага 5 ---

class RemarkCreateIn(BaseModel):
    project_id: int
    task_id: int | None = None
    raw_doc_ref: str = ""
    remark_text: str = Field(..., min_length=1)
    response_text: str = ""
    document_ids: list[int] = Field(default_factory=list)


class RemarkUpdateIn(BaseModel):
    status: str | None = None
    response_text: str | None = None
    remark_text: str | None = None
    raw_doc_ref: str | None = None
    change_order_id: int | None = None
    document_ids: list[int] | None = None


class BulkPatchIn(BaseModel):
    document_ids: list[int]
    mode: str = "replace_text"  # replace_text | set_field
    find_text: str = ""
    replace_with: str = ""
    field_path: str = ""
    field_value: Any = None
    section_filter: str = ""
    case_sensitive: bool = False
    use_regex: bool = False


class ChangeOrderCreateIn(BaseModel):
    project_id: int
    task_id: int | None = None
    order_type: str = ChangeOrderType.II  # ii | journal | pi
    designation: str = Field(..., min_length=1, max_length=128)
    reason_code: str = "7"
    reason_text: str = ""
    stock_instruction: str = "Не отражается"
    impl_instruction: str = "-"
    deadline: date | None = None


class ChangeOrderIssueIn(BaseModel):
    document_ids: list[int]
    sheets_replaced: str = "Все"
    generate_pdf: bool = False


# ============================================================================
# 1. PRE-FLIGHT ЛИНТЕР
# ============================================================================

@router.post("/linter/document/{document_id}")
def api_lint_document(
    document_id: int,
    version_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    try:
        return lint_document(db, document_id, version_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


@router.post("/linter/task/{task_id}")
def api_lint_task(task_id: int, db: Session = Depends(get_db)):
    try:
        return lint_task(db, task_id)
    except ValueError as e:
        raise HTTPException(status_code=404, detail=str(e))


# ============================================================================
# 2. РЕЕСТР ЗАМЕЧАНИЙ ЗАКАЗЧИКА (Импорт .docx/.xlsx + Ответный .docx)
# ============================================================================

@router.get("/remarks")
def list_remarks(
    project_id: int | None = Query(default=None),
    task_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = (
        select(Remark)
        .options(
            selectinload(Remark.project),
            selectinload(Remark.document_links).selectinload(RemarkDocument.document),
        )
        .order_by(Remark.id.desc())
    )
    if project_id is not None:
        stmt = stmt.where(Remark.project_id == project_id)
    if task_id is not None:
        stmt = stmt.where(Remark.task_id == task_id)
    if status:
        stmt = stmt.where(Remark.status == status)

    items = db.scalars(stmt).all()
    return [
        {
            "id": r.id,
            "project_id": r.project_id,
            "project_code": r.project.code if r.project else "",
            "task_id": r.task_id,
            "change_order_id": r.change_order_id,
            "source_filename": r.source_filename,
            "row_index": r.row_index,
            "raw_doc_ref": r.raw_doc_ref,
            "remark_text": r.remark_text,
            "status": r.status,
            "response_text": r.response_text,
            "documents": [
                {
                    "id": lnk.document.id,
                    "designation": lnk.document.designation,
                    "doc_type": lnk.document.doc_type,
                }
                for lnk in r.document_links
                if lnk.document and lnk.document.deleted_at is None
            ],
            "created_at": r.created_at,
        }
        for r in items
    ]


@router.post("/remarks", status_code=201)
def create_remark(payload: RemarkCreateIn, db: Session = Depends(get_db)):
    if not db.get(Project, payload.project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    rem = Remark(
        project_id=payload.project_id,
        task_id=payload.task_id,
        raw_doc_ref=payload.raw_doc_ref,
        remark_text=payload.remark_text,
        response_text=payload.response_text,
        status=RemarkStatus.NEW,
    )
    db.add(rem)
    db.flush()
    for doc_id in dict.fromkeys(payload.document_ids):
        db.add(RemarkDocument(remark_id=rem.id, document_id=doc_id))
    db.commit()
    return {"id": rem.id}


@router.post("/remarks/import", status_code=201)
async def import_remarks(
    project_id: int = Form(...),
    task_id: int | None = Form(default=None),
    file: UploadFile = File(...),
    db: Session = Depends(get_db),
):
    if not db.get(Project, project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    content = await file.read()
    try:
        return import_remarks_from_file(
            db,
            project_id=project_id,
            task_id=task_id,
            filename=file.filename or "remarks.docx",
            file_bytes=content,
        )
    except (ValueError, RuntimeError) as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.patch("/remarks/{remark_id}")
def update_remark(remark_id: int, payload: RemarkUpdateIn, db: Session = Depends(get_db)):
    rem = db.get(Remark, remark_id)
    if not rem:
        raise HTTPException(status_code=404, detail="Замечание не найдено.")
    updates = payload.model_dump(exclude_unset=True)
    doc_ids = updates.pop("document_ids", None)
    for k, v in updates.items():
        setattr(rem, k, v)
    if doc_ids is not None:
        old_links = db.scalars(select(RemarkDocument).where(RemarkDocument.remark_id == remark_id)).all()
        for lnk in old_links:
            db.delete(lnk)
        db.flush()
        for doc_id in dict.fromkeys(doc_ids):
            db.add(RemarkDocument(remark_id=remark_id, document_id=doc_id))
    db.commit()
    return {"updated": True, "id": rem.id}


@router.delete("/remarks/{remark_id}")
def delete_remark(remark_id: int, db: Session = Depends(get_db)):
    rem = db.get(Remark, remark_id)
    if not rem:
        raise HTTPException(status_code=404, detail="Замечание не найдено.")
    db.delete(rem)
    db.commit()
    return {"deleted": True}


@router.get("/remarks/export")
def export_remarks_docx(
    project_id: int = Query(...),
    task_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    proj = db.get(Project, project_id)
    if not proj:
        raise HTTPException(status_code=404, detail="Проект не найден.")
    data = build_remarks_response_docx(db, project_id=project_id, task_id=task_id)
    fname = f"Ответы_на_замечания_{proj.code}.docx"
    return Response(
        content=data,
        media_type="application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        headers={"Content-Disposition": f"attachment; filename=\"remarks.docx\"; filename*=UTF-8''{quote(fname)}"},
    )


# ============================================================================
# 3. BULK PATCHER (Массовое исправление JSON с предпросмотром Diff)
# ============================================================================

@router.post("/patcher/preview")
def api_patcher_preview(payload: BulkPatchIn, db: Session = Depends(get_db)):
    try:
        return run_bulk_patch(db, **payload.model_dump(), dry_run=True)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/patcher/apply")
def api_patcher_apply(payload: BulkPatchIn, db: Session = Depends(get_db)):
    try:
        return run_bulk_patch(db, **payload.model_dump(), dry_run=False)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


# ============================================================================
# 4. ИЗВЕЩЕНИЯ ОБ ИЗМЕНЕНИИ (ИИ), ЖУРНАЛ, ЛР И УЛ (ГОСТ 2.503 / 2.051)
# ============================================================================

@router.get("/changes/reason-codes")
def list_reason_codes():
    return GOST_2503_REASON_CODES


@router.get("/changes")
def list_change_orders(
    project_id: int | None = Query(default=None),
    db: Session = Depends(get_db),
):
    stmt = (
        select(ChangeOrder)
        .options(
            selectinload(ChangeOrder.project),
            selectinload(ChangeOrder.revision_entries).selectinload(RevisionEntry.document),
        )
        .order_by(ChangeOrder.id.desc())
    )
    if project_id is not None:
        stmt = stmt.where(ChangeOrder.project_id == project_id)

    orders = db.scalars(stmt).all()
    return [
        {
            "id": o.id,
            "project_id": o.project_id,
            "project_code": o.project.code if o.project else "",
            "task_id": o.task_id,
            "order_type": o.order_type,
            "designation": o.designation,
            "reason_code": o.reason_code,
            "reason_text": o.reason_text,
            "stock_instruction": o.stock_instruction,
            "impl_instruction": o.impl_instruction,
            "deadline": o.deadline,
            "status": o.status,
            "has_ii_docx": bool(o.ii_docx_path),
            "has_ii_pdf": bool(o.ii_pdf_path),
            "has_ul_docx": bool(o.ul_docx_path),
            "has_ul_pdf": bool(o.ul_pdf_path),
            "entries_count": len(o.revision_entries),
            "documents": [
                {
                    "document_id": e.document_id,
                    "designation": e.document.designation if e.document else f"#{e.document_id}",
                    "rev_label": e.rev_label,
                }
                for e in o.revision_entries
            ],
            "created_at": o.created_at,
        }
        for o in orders
    ]


@router.post("/changes", status_code=201)
def create_change_order(payload: ChangeOrderCreateIn, db: Session = Depends(get_db)):
    if not db.get(Project, payload.project_id):
        raise HTTPException(status_code=404, detail="Проект не найден.")
    reason_text = payload.reason_text.strip() or REASON_TEXT_BY_CODE.get(payload.reason_code, "Устранение ошибок")
    order = ChangeOrder(
        project_id=payload.project_id,
        task_id=payload.task_id,
        order_type=payload.order_type,
        designation=payload.designation.strip(),
        reason_code=payload.reason_code,
        reason_text=reason_text,
        stock_instruction=payload.stock_instruction,
        impl_instruction=payload.impl_instruction,
        deadline=payload.deadline,
        status="draft",
    )
    db.add(order)
    db.commit()
    db.refresh(order)
    return {"id": order.id, "designation": order.designation}


@router.post("/changes/{order_id}/issue")
def api_issue_change_order(
    order_id: int,
    payload: ChangeOrderIssueIn,
    db: Session = Depends(get_db),
):
    try:
        order = issue_change_order(
            db,
            order_id=order_id,
            document_ids=payload.document_ids,
            sheets_replaced=payload.sheets_replaced,
            generate_pdf=payload.generate_pdf,
        )
        return {
            "id": order.id,
            "status": order.status,
            "has_ii_docx": bool(order.ii_docx_path),
            "has_ii_pdf": bool(order.ii_pdf_path),
            "has_ul_docx": bool(order.ul_docx_path),
            "has_ul_pdf": bool(order.ul_pdf_path),
        }
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.get("/changes/{order_id}/download/{kind}")
def download_change_artifact(order_id: int, kind: str, db: Session = Depends(get_db)):
    order = db.get(ChangeOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Извещение не найдено.")

    mapping = {
        "ii_docx": (order.ii_docx_path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"ИИ_{order.designation}.docx"),
        "ii_pdf":  (order.ii_pdf_path,  "application/pdf", f"ИИ_{order.designation}.pdf"),
        "ul_docx": (order.ul_docx_path, "application/vnd.openxmlformats-officedocument.wordprocessingml.document", f"УЛ_{order.designation}.docx"),
        "ul_pdf":  (order.ul_pdf_path,  "application/pdf", f"УЛ_{order.designation}.pdf"),
    }
    if kind not in mapping:
        raise HTTPException(status_code=400, detail="Допустимые форматы: ii_docx, ii_pdf, ul_docx, ul_pdf.")

    rel_path, media_type, nice_name = mapping[kind]
    if not rel_path:
        raise HTTPException(status_code=404, detail="Файл ещё не сформирован. Сначала выполните выпуск ИИ/УЛ.")
    full_path = settings.STORAGE_DIR / rel_path
    if not full_path.exists():
        raise HTTPException(status_code=404, detail="Файл отсутствует на диске.")

    return FileResponse(
        path=full_path,
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename=\"doc\"; filename*=UTF-8''{quote(nice_name)}"},
    )


@router.delete("/changes/{order_id}")
def delete_change_order(order_id: int, db: Session = Depends(get_db)):
    order = db.get(ChangeOrder, order_id)
    if not order:
        raise HTTPException(status_code=404, detail="Извещение не найдено.")
    db.delete(order)
    db.commit()
    return {"deleted": True}