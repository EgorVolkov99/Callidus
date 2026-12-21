from __future__ import annotations

import io
from pathlib import Path
from typing import Any
from docx import Document as DocxDocument
from docx.enum.section import WD_ORIENT
from docx.shared import Cm, Pt
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Document, DocumentEquipment, Remark, RemarkDocument, RemarkStatus

_STATUS_RUS = {
    RemarkStatus.NEW: "Новое",
    RemarkStatus.IN_PROGRESS: "В работе",
    RemarkStatus.FIXED: "Устранено",
    RemarkStatus.QUESTION: "На уточнении",
    RemarkStatus.REJECTED: "Отклонено (обосновано)",
}


def set_table_borders(table) -> None:
    """Проставляет аккуратные тонкие границы таблицы Word (0.5 pt)."""
    tbl_pr = table._tbl.tblPr
    borders = OxmlElement("w:tblBorders")
    for side in ("top", "left", "bottom", "right", "insideH", "insideV"):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), "single")
        el.set(qn("w:sz"), "4")
        el.set(qn("w:space"), "0")
        el.set(qn("w:color"), "000000")
        borders.append(el)
    tbl_pr.append(borders)


def _detect_columns(header_cells: list[str]) -> tuple[int, int, int]:
    """Определяет индексы колонок: (doc_ref_col, remark_text_col, response_col)."""
    doc_col, text_col, resp_col = -1, -1, -1
    for i, raw in enumerate(header_cells):
        h = raw.lower().strip()
        if doc_col == -1 and any(k in h for k in ("документ", "шифр", "обозначен", "kks", "ккс")):
            doc_col = i
        elif text_col == -1 and any(k in h for k in ("замечан", "содержан", "описан", "суть", "текст", "comment")):
            text_col = i
        elif resp_col == -1 and any(k in h for k in ("ответ", "меры", "устранен", "решен", "response")):
            resp_col = i

    if text_col == -1:
        # Фолбэк для стандартной 3-4 колоночной таблицы (№ | Документ | Замечание | Ответ)
        n = len(header_cells)
        if n >= 3:
            doc_col = 1 if doc_col == -1 else doc_col
            text_col = 2
            resp_col = 3 if (resp_col == -1 and n >= 4) else resp_col
        elif n == 2:
            doc_col, text_col = 0, 1
        else:
            text_col = 0
    return doc_col, text_col, resp_col


def _extract_rows_from_docx(file_bytes: bytes) -> list[tuple[str, str, str]]:
    """Извлекает кортежи (raw_doc_ref, remark_text, response_text) из всех таблиц .docx."""
    doc = DocxDocument(io.BytesIO(file_bytes))
    extracted: list[tuple[str, str, str]] = []

    for tbl in doc.tables:
        if len(tbl.rows) < 2:
            continue
        headers = [c.text.strip() for c in tbl.rows[0].cells]
        doc_col, text_col, resp_col = _detect_columns(headers)

        for row in tbl.rows[1:]:
            cells = [c.text.strip() for c in row.cells]
            if not any(cells):
                continue
            raw_doc = cells[doc_col] if (0 <= doc_col < len(cells)) else ""
            remark_txt = cells[text_col] if (0 <= text_col < len(cells)) else ""
            resp_txt = cells[resp_col] if (0 <= resp_col < len(cells)) else ""
            if not remark_txt:
                continue
            extracted.append((raw_doc, remark_txt, resp_txt))
    return extracted


def _extract_rows_from_xlsx(file_bytes: bytes) -> list[tuple[str, str, str]]:
    try:
        import openpyxl
    except ImportError as exc:
        raise RuntimeError("Для импорта .xlsx установите пакет openpyxl (`pip install openpyxl`) или сохраните реестр в .docx.") from exc

    wb = openpyxl.load_workbook(io.BytesIO(file_bytes), read_only=True, data_only=True)
    ws = wb.active
    rows = [[str(c).strip() if c is not None else "" for c in r] for r in ws.iter_rows(values_only=True)]
    if len(rows) < 2:
        return []

    doc_col, text_col, resp_col = _detect_columns(rows[0])
    extracted: list[tuple[str, str, str]] = []
    for r in rows[1:]:
        if not any(r):
            continue
        raw_doc = r[doc_col] if (0 <= doc_col < len(r)) else ""
        remark_txt = r[text_col] if (0 <= text_col < len(r)) else ""
        resp_txt = r[resp_col] if (0 <= resp_col < len(r)) else ""
        if remark_txt:
            extracted.append((raw_doc, remark_txt, resp_txt))
    return extracted


def import_remarks_from_file(
    db: Session,
    *,
    project_id: int,
    task_id: int | None,
    filename: str,
    file_bytes: bytes,
) -> dict[str, Any]:
    """Парсит реестр замечаний (.docx/.xlsx), сохраняет в БД и автоматически сопоставляет с документами."""
    ext = Path(filename or "").suffix.lower()
    if ext == ".docx":
        parsed_rows = _extract_rows_from_docx(file_bytes)
    elif ext in (".xlsx", ".xlsm"):
        parsed_rows = _extract_rows_from_xlsx(file_bytes)
    else:
        raise ValueError("Поддерживаются только файлы .docx и .xlsx.")

    # Загружаем активные документы проекта для автопривязки
    project_docs = db.scalars(
        select(Document)
        .where(Document.project_id == project_id, Document.deleted_at.is_(None))
        .options(selectinload(Document.equipment_links).selectinload(DocumentEquipment.project_equipment))
    ).all()

    doc_tokens: list[tuple[int, list[str]]] = []
    for d in project_docs:
        toks = []
        if d.designation and len(d.designation.strip()) >= 4:
            toks.append(d.designation.strip().lower())
        if d.document_kks and len(d.document_kks.strip()) >= 5:
            toks.append(d.document_kks.strip().lower())
        for lnk in d.equipment_links:
            kks = (lnk.project_equipment.kks_code or "").strip().lower()
            if len(kks) >= 5:
                toks.append(kks)
        if toks:
            doc_tokens.append((d.id, list(dict.fromkeys(toks))))

    created_count = 0
    matched_links = 0

    for idx, (raw_doc, text, resp) in enumerate(parsed_rows, start=1):
        rem = Remark(
            project_id=project_id,
            task_id=task_id,
            source_filename=filename,
            row_index=idx,
            raw_doc_ref=raw_doc,
            remark_text=text,
            response_text=resp,
            status=RemarkStatus.NEW,
        )
        db.add(rem)
        db.flush()
        created_count += 1

        haystack = f"{raw_doc} {text}".lower()
        for doc_id, toks in doc_tokens:
            if any(t in haystack for t in toks):
                db.add(RemarkDocument(remark_id=rem.id, document_id=doc_id))
                matched_links += 1

    db.commit()
    return {
        "imported_remarks": created_count,
        "matched_document_links": matched_links,
        "source_filename": filename,
    }


def build_remarks_response_docx(
    db: Session,
    *,
    project_id: int,
    task_id: int | None = None,
) -> bytes:
    """Генерирует ответный Реестр замечаний в .docx (альбомный А4) для отправки заказчику."""
    stmt = (
        select(Remark)
        .where(Remark.project_id == project_id)
        .options(selectinload(Remark.document_links).selectinload(RemarkDocument.document))
        .order_by(Remark.row_index.asc(), Remark.id.asc())
    )
    if task_id is not None:
        stmt = stmt.where(Remark.task_id == task_id)
    remarks = db.scalars(stmt).all()

    doc = DocxDocument()
    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.LANDSCAPE
    sec.page_width, sec.page_height = Cm(29.7), Cm(21.0)
    sec.left_margin, sec.right_margin = Cm(1.5), Cm(1.5)
    sec.top_margin, sec.bottom_margin = Cm(1.5), Cm(1.5)

    style = doc.styles["Normal"]
    style.font.name = "Times New Roman"
    style.font.size = Pt(10)

    heading = doc.add_paragraph()
    run = heading.add_run("СВОДКА ОТРАБОТКИ ЗАМЕЧАНИЙ ЗАКАЗЧИКА")
    run.bold = True
    run.font.size = Pt(13)

    headers = ["№", "Обозначение документа", "Содержание замечания", "Статус", "Ответ разработчика / Принятые меры"]
    widths = [Cm(1.2), Cm(5.5), Cm(9.5), Cm(3.0), Cm(7.5)]

    tbl = doc.add_table(rows=1, cols=len(headers))
    set_table_borders(tbl)
    for i, h in enumerate(headers):
        cell = tbl.rows[0].cells[i]
        cell.width = widths[i]
        p = cell.paragraphs[0]
        r = p.add_run(h)
        r.bold = True

    for idx, rem in enumerate(remarks, start=1):
        linked_desigs = [
            lnk.document.designation
            for lnk in rem.document_links
            if lnk.document and lnk.document.designation
        ]
        doc_ref = ", ".join(dict.fromkeys(linked_desigs)) or rem.raw_doc_ref or "—"

        row_cells = tbl.add_row().cells
        values = [
            str(idx),
            doc_ref,
            rem.remark_text,
            _STATUS_RUS.get(rem.status, rem.status),
            rem.response_text or ("Учтено" if rem.status == RemarkStatus.FIXED else ""),
        ]
        for i, val in enumerate(values):
            row_cells[i].width = widths[i]
            row_cells[i].text = val

    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()