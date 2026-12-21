from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from docx import Document as DocxDocument
from docx.shared import Cm, Pt
from docx.enum.text import WD_ALIGN_PARAGRAPH
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.config import settings
from app.core.logger import logger
from app.db.models import (
    ChangeOrder,
    ChangeOrderType,
    RevisionEntry,
    Document,
    DocumentVersion,
    DocVersionStatus,
    Organization,
    Signer,
)
from app.services.remark_service import set_table_borders
from app.services.hash_service import sha256_file
from engine.converters.docx2pdf import WordComSession

# Таблица Б.1 ГОСТ 2.503-2013 — Коды причин изменений
GOST_2503_REASON_CODES: list[dict[str, str]] = [
    {"code": "1",  "text": "Улучшение конструкции"},
    {"code": "2",  "text": "Улучшение технологии изготовления"},
    {"code": "3",  "text": "Унификация и стандартизация"},
    {"code": "4",  "text": "Внедрение новых технологических процессов"},
    {"code": "5",  "text": "Изменение схем и чертежей по результатам испытаний"},
    {"code": "6",  "text": "Замена материалов и комплектующих изделий"},
    {"code": "7",  "text": "Устранение ошибок"},
    {"code": "8",  "text": "По требованию заказчика"},
    {"code": "9",  "text": "По требованию производства"},
    {"code": "10", "text": "Изменение нормативных документов и стандартов"},
    {"code": "11", "text": "Изменение условий эксплуатации и ремонта"},
    {"code": "12", "text": "Повышение надежности и безопасности"},
    {"code": "13", "text": "Снижение трудоемкости и материалоемкости"},
    {"code": "14", "text": "Улучшение внешнего вида и эргономики"},
    {"code": "15", "text": "Изменение правил приемки и методов контроля"},
    {"code": "16", "text": "Прочие причины"},
]

REASON_TEXT_BY_CODE = {item["code"]: item["text"] for item in GOST_2503_REASON_CODES}


def _flatten_json(obj: Any, prefix: str = "") -> dict[str, str]:
    out: dict[str, str] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            sub = f"{prefix}.{k}" if prefix else str(k)
            out.update(_flatten_json(v, sub))
    elif isinstance(obj, list):
        for i, v in enumerate(obj):
            out.update(_flatten_json(v, f"{prefix}[{i}]"))
    elif obj is not None:
        out[prefix] = str(obj)
    return out


def compute_content_diff(old_json: dict[str, Any] | None, new_json: dict[str, Any] | None) -> list[dict[str, str]]:
    """Вычисляет атомарные изменения между двумя версиями контента для графы 18 ИИ."""
    if not old_json:
        return [{"label": "Документ", "old": "— (первичный выпуск)", "new": "Введён в действие"}]
    flat_old = _flatten_json(old_json)
    flat_new = _flatten_json(new_json or {})
    all_keys = sorted(set(flat_old.keys()) | set(flat_new.keys()))
    diffs: list[dict[str, str]] = []
    for k in all_keys:
        vo, vn = flat_old.get(k, ""), flat_new.get(k, "")
        if vo != vn:
            diffs.append({"label": k, "old": vo[:240], "new": vn[:240]})
    return diffs[:40] or [{"label": "Редакция", "old": "Предыдущая версия", "new": "Актуализированная версия"}]


def _resolve_issuer_and_signers(db: Session, project) -> tuple[Organization | None, dict[str, Signer]]:
    org = db.get(Organization, project.issuing_org_id) if project.issuing_org_id else None
    if not org:
        org = (
            db.scalar(select(Organization).where(Organization.is_default_issuer.is_(True)))
            or db.scalar(select(Organization).where(Organization.is_issuer.is_(True)))
        )
    signers = []
    if org:
        signers = list(db.scalars(
            select(Signer).where(Signer.organization_id == org.id, Signer.is_default_for_role.is_(True))
        ).all())
    if not signers:
        signers = list(db.scalars(
            select(Signer).where(Signer.organization_id.is_(None), Signer.is_default_for_role.is_(True))
        ).all())
    return org, {s.role: s for s in signers}


def _generate_ii_docx(
    output_path: Path,
    order: ChangeOrder,
    org: Organization | None,
    signers_by_role: dict[str, Signer],
    entries: list[tuple[Document, DocumentVersion, RevisionEntry]],
) -> Path:
    """Генерирует Извещение об изменении (Форма 1 ГОСТ 2.503-2013) или выписку Журнала."""
    doc = DocxDocument()
    sec = doc.sections[0]
    sec.left_margin, sec.right_margin = Cm(2.0), Cm(1.0)
    sec.top_margin, sec.bottom_margin = Cm(1.5), Cm(1.5)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(10)

    is_journal = order.order_type == ChangeOrderType.JOURNAL
    title_text = "ЗАПИСЬ ЖУРНАЛА ИЗМЕНЕНИЙ" if is_journal else "ИЗВЕЩЕНИЕ ОБ ИЗМЕНЕНИИ (ГОСТ 2.503)"
    p_hdr = doc.add_paragraph()
    p_hdr.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_hdr = p_hdr.add_run(f"{title_text}\n{order.designation}")
    r_hdr.bold = True
    r_hdr.font.size = Pt(13)

    # Шапка реквизитов (графы 1–14 ГОСТ 2.503)
    org_name = (org.full_name_rus if org else "") or "Организация-разработчик"
    org_code = (org.org_code if org else "") or "—"
    today_str = datetime.now().strftime("%d.%m.%Y")
    deadline_str = order.deadline.strftime("%d.%m.%Y") if order.deadline else "С момента выпуска"
    desigs_str = ", ".join(d.designation or f"Док.#{d.id}" for d, _, _ in entries)

    meta_rows = [
        ("Организация-разработчик (код)", f"{org_name} (код: {org_code})"),
        ("Обозначение ИИ / Журнала (гр. 2)", order.designation),
        ("Обозначение изменяемых документов (гр. 3)", desigs_str),
        ("Дата выпуска (гр. 6)", today_str),
        ("Срок внесения изменений (гр. 7)", deadline_str),
        ("Причина изменения и код по Табл. Б.1 (гр. 10–11)", f"Код {order.reason_code} — {order.reason_text}"),
        ("Указание о заделе (гр. 12)", order.stock_instruction or "Не отражается"),
        ("Указание о внедрении (гр. 13)", order.impl_instruction or "-"),
    ]
    t_meta = doc.add_table(rows=len(meta_rows), cols=2)
    set_table_borders(t_meta)
    for idx, (k, v) in enumerate(meta_rows):
        t_meta.rows[idx].cells[0].width = Cm(6.5)
        t_meta.rows[idx].cells[1].width = Cm(11.5)
        r0 = t_meta.rows[idx].cells[0].paragraphs[0].add_run(k)
        r0.bold = True
        t_meta.rows[idx].cells[1].text = v

    # Графа 18 — Содержание изменения (по документам + Было / Стало)
    p_sec = doc.add_paragraph()
    p_sec.paragraph_format.space_before = Pt(10)
    r_sec = p_sec.add_run("Содержание изменения (графа 18):")
    r_sec.bold = True

    t_diff = doc.add_table(rows=1, cols=4)
    set_table_borders(t_diff)
    diff_headers = ["Документ / Изм.", "Раздел / Поле", "Было", "Стало (принято)"]
    diff_widths = [Cm(4.0), Cm(3.5), Cm(5.0), Cm(5.5)]
    for i, h in enumerate(diff_headers):
        t_diff.rows[0].cells[i].width = diff_widths[i]
        t_diff.rows[0].cells[i].paragraphs[0].add_run(h).bold = True

    for d, ver, rev in entries:
        diffs = rev.diff_summary_json or [{"label": "Документ", "old": "—", "new": f"Версия v{ver.version_num}"}]
        for item in diffs:
            row = t_diff.add_row().cells
            vals = [
                f"{d.designation or f'#{d.id}'}\n(Изм. {rev.rev_label}, v{ver.version_num})",
                str(item.get("label", "")),
                str(item.get("old", "")),
                str(item.get("new", "")),
            ]
            for i, val in enumerate(vals):
                row[i].width = diff_widths[i]
                row[i].text = val

    # Таблица подписей
    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(12)
    p_sig.add_run("Подписи ответственных лиц:").bold = True

    roles_order = [
        ("Составил (Разработал)", "designer"),
        ("Проверил", "inspector"),
        ("Нормоконтроль", "norm_control"),
        ("Утвердил", "approver"),
    ]
    t_sig = doc.add_table(rows=1 + len(roles_order), cols=4)
    set_table_borders(t_sig)
    for i, h in enumerate(["Роль", "Фамилия", "Подпись", "Дата"]):
        t_sig.rows[0].cells[i].paragraphs[0].add_run(h).bold = True
    for r_idx, (lbl, role_key) in enumerate(roles_order, start=1):
        s = signers_by_role.get(role_key)
        fio = f"{s.last_name_rus} {s.initials_rus}".strip() if s else ""
        t_sig.rows[r_idx].cells[0].text = lbl
        t_sig.rows[r_idx].cells[1].text = fio
        t_sig.rows[r_idx].cells[2].text = ""
        t_sig.rows[r_idx].cells[3].text = today_str if fio else ""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)
    return output_path


def _generate_ul_docx(
    output_path: Path,
    order: ChangeOrder,
    org: Organization | None,
    signers_by_role: dict[str, Signer],
    entries: list[tuple[Document, DocumentVersion, RevisionEntry]],
) -> Path:
    """Генерирует Удостоверяющий лист электронного документа (ГОСТ 2.051-2013 Приложение Б)."""
    doc = DocxDocument()
    sec = doc.sections[0]
    sec.left_margin, sec.right_margin = Cm(2.0), Cm(1.0)
    sec.top_margin, sec.bottom_margin = Cm(1.5), Cm(1.5)
    doc.styles["Normal"].font.name = "Times New Roman"
    doc.styles["Normal"].font.size = Pt(9.5)

    org_name = (org.full_name_rus if org else "") or "Организация-разработчик"
    today_str = datetime.now().strftime("%d.%m.%Y")

    p_top = doc.add_paragraph()
    p_top.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r_top = p_top.add_run(f"{org_name}\n\nИНФОРМАЦИОННО-УДОСТОВЕРЯЮЩИЙ ЛИСТ (УЛ)\nпо ГОСТ 2.051\nк пакету {order.designation}")
    r_top.bold = True
    r_top.font.size = Pt(12)

    headers = [
        "№ п/п",
        "Обозначение документа",
        "Наименование документа",
        "Версия / Изм.",
        "Имя файла / Размер (байт) / Дата",
        "Контрольная сумма (SHA-256)",
    ]
    widths = [Cm(1.0), Cm(3.5), Cm(3.8), Cm(1.7), Cm(4.0), Cm(4.0)]

    tbl = doc.add_table(rows=1, cols=len(headers))
    set_table_borders(tbl)
    for i, h in enumerate(headers):
        tbl.rows[0].cells[i].width = widths[i]
        tbl.rows[0].cells[i].paragraphs[0].add_run(h).bold = True

    for idx, (d, ver, rev) in enumerate(entries, start=1):
        # Приоритет — PDF-артефакт, фолбэк — DOCX
        rel_path = ver.pdf_path or ver.docx_path
        checksum = ver.pdf_sha256 or ver.docx_sha256 or ""
        file_info = "Файл не сгенерирован"

        if rel_path:
            full = settings.STORAGE_DIR / rel_path
            if full.exists():
                st = full.stat()
                mtime = datetime.fromtimestamp(st.st_mtime).strftime("%d.%m.%Y %H:%M")
                if not checksum:
                    checksum = sha256_file(full)
                file_info = f"{full.name}\n{st.st_size} байт\n{mtime}"
            else:
                file_info = Path(rel_path).name

        row = tbl.add_row().cells
        vals = [
            str(idx),
            d.designation or f"Документ #{d.id}",
            d.title_rus or d.doc_type,
            f"v{ver.version_num} / {rev.rev_label}",
            file_info,
            checksum or "—",
        ]
        for i, val in enumerate(vals):
            row[i].width = widths[i]
            row[i].text = val

    p_sig = doc.add_paragraph()
    p_sig.paragraph_format.space_before = Pt(12)
    p_sig.add_run("Подписи лиц, удостоверяющих идентичность электронных документов:").bold = True

    roles_order = [
        ("Разработал", "designer"),
        ("Проверил", "inspector"),
        ("Нормоконтроль", "norm_control"),
        ("Утвердил", "approver"),
    ]
    t_sig = doc.add_table(rows=1 + len(roles_order), cols=4)
    set_table_borders(t_sig)
    for i, h in enumerate(["Характер работы", "Фамилия", "Подпись", "Дата"]):
        t_sig.rows[0].cells[i].paragraphs[0].add_run(h).bold = True
    for r_idx, (lbl, role_key) in enumerate(roles_order, start=1):
        s = signers_by_role.get(role_key)
        fio = f"{s.last_name_rus} {s.initials_rus}".strip() if s else ""
        t_sig.rows[r_idx].cells[0].text = lbl
        t_sig.rows[r_idx].cells[1].text = fio
        t_sig.rows[r_idx].cells[2].text = ""
        t_sig.rows[r_idx].cells[3].text = today_str if fio else ""

    output_path.parent.mkdir(parents=True, exist_ok=True)
    doc.save(output_path)
    return output_path


def issue_change_order(
    db: Session,
    *,
    order_id: int,
    document_ids: list[int],
    sheets_replaced: str = "Все",
    generate_pdf: bool = False,
) -> ChangeOrder:
    """
    Выпускает ИИ/Журнал:
    1. Создаёт записи ЛР (RevisionEntry) и вычисляет Diff для графы 18 ИИ.
    2. Утверждает текущие версии документов (старые -> superseded).
    3. Генерирует II.docx и UL.docx (и при generate_pdf=True конвертирует их в PDF).
    """
    order = db.scalar(
        select(ChangeOrder)
        .where(ChangeOrder.id == order_id)
        .options(selectinload(ChangeOrder.project))
    )
    if not order:
        raise ValueError(f"Извещение/журнал id={order_id} не найдено.")
    if not document_ids:
        raise ValueError("Выберите хотя бы один документ для включения в ИИ / УЛ.")

    docs = db.scalars(
        select(Document)
        .where(
            Document.id.in_(document_ids),
            Document.project_id == order.project_id,
            Document.deleted_at.is_(None),
        )
        .options(selectinload(Document.versions))
    ).all()
    if not docs:
        raise ValueError("Активные документы проекта для выпуска не найдены.")

    org, signers_by_role = _resolve_issuer_and_signers(db, order.project)
    designer = signers_by_role.get("designer")
    signer_fio = f"{designer.last_name_rus} {designer.initials_rus}".strip() if designer else ""
    today_str = datetime.now().strftime("%d.%m.%Y")

    entries_for_docs: list[tuple[Document, DocumentVersion, RevisionEntry]] = []

    for d in docs:
        versions_sorted = sorted(d.versions, key=lambda v: v.version_num)
        if not versions_sorted:
            continue
        ver = next((v for v in versions_sorted if v.id == d.current_version_id), versions_sorted[-1])
        prev_ver = next((v for v in reversed(versions_sorted) if v.version_num < ver.version_num), None)

        # Вычисляем следующий официальный номер изменения
        max_rev = max((v.revision_num for v in versions_sorted), default=0)
        next_rev = max_rev + 1
        rev_label = f"{next_rev}Ж" if order.order_type == ChangeOrderType.JOURNAL else str(next_rev)

        diff_items = compute_content_diff(
            prev_ver.user_content_json if prev_ver else None,
            ver.user_content_json,
        )

        # Старые утверждённые версии переводим в SUPERSEDED
        for old_v in versions_sorted:
            if old_v.id != ver.id and old_v.status == DocVersionStatus.APPROVED:
                old_v.status = DocVersionStatus.SUPERSEDED

        ver.revision_num = next_rev
        ver.status = DocVersionStatus.APPROVED
        ver.change_order_id = order.id

        rev_entry = RevisionEntry(
            document_id=d.id,
            version_id=ver.id,
            change_order_id=order.id,
            rev_label=rev_label,
            sheets_changed="-",
            sheets_replaced=sheets_replaced,
            sheets_new="-",
            sheets_annulled="-",
            total_sheets=ver.page_count,
            doc_number=order.designation,
            incoming_doc="-",
            signer_name=signer_fio,
            rev_date=today_str,
            diff_summary_json=diff_items,
        )
        db.add(rev_entry)
        db.flush()
        entries_for_docs.append((d, ver, rev_entry))

    # Генерация ИИ и УЛ в storage/vault/p_{pid}/changes/co_{id}/
    out_dir = settings.VAULT_DIR / f"p_{order.project_id}" / "changes" / f"co_{order.id}"
    ii_docx = _generate_ii_docx(out_dir / "II.docx", order, org, signers_by_role, entries_for_docs)
    ul_docx = _generate_ul_docx(out_dir / "UL.docx", order, org, signers_by_role, entries_for_docs)

    order.ii_docx_path = str(ii_docx.relative_to(settings.STORAGE_DIR).as_posix())
    order.ul_docx_path = str(ul_docx.relative_to(settings.STORAGE_DIR).as_posix())

    if generate_pdf:
        try:
            with WordComSession(restart_every=10) as ws:
                ii_pdf = out_dir / "II.pdf"
                ul_pdf = out_dir / "UL.pdf"
                ws.update_and_export_pdf(ii_docx, ii_pdf)
                ws.update_and_export_pdf(ul_docx, ul_pdf)
                order.ii_pdf_path = str(ii_pdf.relative_to(settings.STORAGE_DIR).as_posix())
                order.ul_pdf_path = str(ul_pdf.relative_to(settings.STORAGE_DIR).as_posix())
        except Exception as e:
            logger.warning(f"[ChangeService] Не удалось экспортировать ИИ/УЛ в PDF: {e}")

    order.status = "issued"
    db.commit()
    db.refresh(order)
    return order