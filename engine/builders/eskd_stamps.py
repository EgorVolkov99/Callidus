from __future__ import annotations

from pathlib import Path
from typing import Any

from docx.document import Document as DocxDocument
from docx.enum.section import WD_ORIENT
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from engine.builders.ooxml_utils import (
    DEFAULT_FONT_NAME,
    append_word_field,
    insert_signature_in_cell,
    resolve_signature_path,
    set_cell_borders,
    set_cell_margins,
    set_cell_shading,
    set_row_cant_split,
    set_row_height,
    set_row_repeat_header,
    set_table_borders,
    set_table_fixed_widths,
    write_cell_text,
)


def configure_eskd_page_setup(doc: DocxDocument) -> None:
    """Настраивает лист А4 по ГОСТ 2.104 (поля: левое 20 мм, правое 5 мм, верх/низ 15 мм)."""
    style = doc.styles["Normal"]
    style.font.name = DEFAULT_FONT_NAME
    style.font.size = Pt(10.5)
    style.paragraph_format.space_before = Pt(0)
    style.paragraph_format.space_after = Pt(4)
    style.paragraph_format.line_spacing = 1.15

    sec = doc.sections[0]
    sec.orientation = WD_ORIENT.PORTRAIT
    sec.page_width = Cm(21.0)
    sec.page_height = Cm(29.7)
    sec.left_margin = Cm(2.0)
    sec.right_margin = Cm(0.8)
    sec.top_margin = Cm(1.5)
    sec.bottom_margin = Cm(1.5)
    sec.header_distance = Cm(0.6)
    sec.footer_distance = Cm(0.6)
    sec.different_first_page_header_footer = True


def _add_spacer(doc: DocxDocument, pts: float = 10.0) -> None:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(pts)


def build_title_page(
    doc: DocxDocument,
    context: dict[str, Any],
    *,
    templates_dir: Path,
    language: str = "rus-eng",
) -> None:
    """
    Формирует чистый табличный титульный лист (без mc:AlternateContent и VML TextBox)
    с организацией, наименованием, шифром, KKS, подписантами, датами и PNG-подписями.
    """
    meta = context.get("metadata") or {}
    comp = context.get("company") or {}
    unit = context.get("unit") or {}
    is_bi = language == "rus-eng"
    is_eng = language == "eng"

    # 1. Шапка выпускающей организации
    org_rus = str(comp.get("company_full_name_rus") or comp.get("company_short_name_rus") or "").strip()
    org_eng = str(comp.get("company_full_name_eng") or comp.get("company_short_name_eng") or "").strip()
    if is_bi:
        tbl_org = doc.add_table(rows=1, cols=2)
        set_table_borders(tbl_org, val="none")
        set_table_fixed_widths(tbl_org, [9.1, 9.1])
        write_cell_text(tbl_org.cell(0, 0), org_rus, bold=True, font_size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)
        write_cell_text(tbl_org.cell(0, 1), org_eng, bold=True, font_size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)
    else:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(org_eng if is_eng else org_rus)
        r.bold = True
        r.font.name = DEFAULT_FONT_NAME
        r.font.size = Pt(11.0)

    _add_spacer(doc, 14)

    # 2. Блок утверждения (УТВЕРЖДАЮ / APPROVED) с PNG-подписью утверждающего
    approver_rus = str(comp.get("approver_rus") or "").strip()
    approver_eng = str(comp.get("approver_eng") or "").strip()
    approve_date = str(comp.get("approve_date") or "").strip()
    approver_sig = resolve_signature_path(
        templates_dir, comp.get("approver_signature"), comp.get("approver_eng")
    )

    tbl_app = doc.add_table(rows=2, cols=3)
    set_table_borders(tbl_app, val="none")
    set_table_fixed_widths(tbl_app, [9.0, 4.6, 4.6])
    set_row_cant_split(tbl_app.rows[0])
    set_row_cant_split(tbl_app.rows[1])
    write_cell_text(tbl_app.cell(0, 0), "")
    app_hdr = "УТВЕРЖДАЮ / APPROVED" if is_bi else ("APPROVED" if is_eng else "УТВЕРЖДАЮ")
    write_cell_text(tbl_app.cell(0, 1), app_hdr, bold=True, font_size=9.5, align=WD_ALIGN_PARAGRAPH.LEFT)
    write_cell_text(tbl_app.cell(0, 2), approve_date, font_size=9.5, align=WD_ALIGN_PARAGRAPH.RIGHT)
    write_cell_text(tbl_app.cell(1, 0), "")
    insert_signature_in_cell(tbl_app.cell(1, 1), approver_sig, width_cm=1.3)
    app_name = f"{approver_rus} / {approver_eng}".strip(" /") if is_bi else (approver_eng if is_eng else approver_rus)
    write_cell_text(tbl_app.cell(1, 2), app_name, font_size=9.5, align=WD_ALIGN_PARAGRAPH.RIGHT)

    _add_spacer(doc, 28)

    # 3. Центральный блок: объект / система / изделие / документ / шифр / KKS
    plant = (
        f"{unit.get('product_building_rus') or ''} / {unit.get('product_building_eng') or ''}".strip(" /")
        if is_bi
        else str(unit.get("product_building_eng" if is_eng else "product_building_rus") or "")
    )
    if plant:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(plant)
        r.font.name = DEFAULT_FONT_NAME
        r.font.size = Pt(10.5)

    sys_txt = (
        f"{unit.get('product_system_rus') or ''} / {unit.get('product_system_eng') or ''}".strip(" /")
        if is_bi
        else str(unit.get("product_system_eng" if is_eng else "product_system_rus") or "")
    )
    if sys_txt:
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        r = p.add_run(sys_txt)
        r.font.name = DEFAULT_FONT_NAME
        r.font.size = Pt(10.0)

    _add_spacer(doc, 16)

    prod_rus = str(unit.get("product_name_rus") or "").strip()
    prod_eng = str(unit.get("product_name_eng") or "").strip()
    doc_rus = str(meta.get("document_name_rus") or "").strip()
    doc_eng = str(meta.get("document_name_eng") or "").strip()
    desig = str(meta.get("document_designation") or "").strip()
    kks_raw = unit.get("kks_code") or []
    kks_str = ", ".join(kks_raw) if isinstance(kks_raw, list) else str(kks_raw)
    if not kks_str:
        kks_str = str(meta.get("document_kks") or "").strip()

    for txt, sz, is_bold in (
        (prod_rus if not is_eng else "", 14.0, True),
        (prod_eng if (is_bi or is_eng) else "", 12.0, False),
        (doc_rus if not is_eng else "", 15.0, True),
        (doc_eng if (is_bi or is_eng) else "", 12.5, True),
        (desig, 13.0, True),
        (f"KKS: {kks_str}" if kks_str else "", 10.5, False),
    ):
        if not txt:
            continue
        p = doc.add_paragraph()
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_after = Pt(6)
        r = p.add_run(txt)
        r.bold = is_bold
        r.font.name = DEFAULT_FONT_NAME
        r.font.size = Pt(sz)

    _add_spacer(doc, 32)

    # 4. Табличный штамп подписантов титульного листа (ГОСТ 2.104, без текстовых полей)
    _build_title_signers_stamp(doc, comp, meta, templates_dir=templates_dir, language=language)
    doc.add_page_break()


def _build_title_signers_stamp(
    doc: DocxDocument,
    comp: dict[str, Any],
    meta: dict[str, Any],
    *,
    templates_dir: Path,
    language: str,
) -> None:
    is_eng = language == "eng"
    rows_spec = [
        (
            "Designed" if is_eng else "Разработал",
            comp.get("designer_eng" if is_eng else "designer_rus") or "",
            resolve_signature_path(templates_dir, comp.get("designer_signature"), comp.get("designer_eng")),
            comp.get("design_date") or "",
        ),
        (
            "Checked" if is_eng else "Проверил",
            comp.get("inspector_eng" if is_eng else "inspector_rus") or "",
            resolve_signature_path(templates_dir, comp.get("inspector_signature"), comp.get("inspector_eng")),
            comp.get("inspection_date") or "",
        ),
        (
            "Norm control" if is_eng else "Н. контр.",
            comp.get("norm_control_eng" if is_eng else "norm_control_rus") or "",
            resolve_signature_path(
                templates_dir,
                comp.get("norm_control_signature") or comp.get("inspector_signature"),
                comp.get("norm_control_eng") or comp.get("inspector_eng"),
            ),
            comp.get("norm_control_date") or comp.get("inspection_date") or "",
        ),
        (
            "Approved" if is_eng else "Утвердил",
            comp.get("approver_eng" if is_eng else "approver_rus") or "",
            resolve_signature_path(templates_dir, comp.get("approver_signature"), comp.get("approver_eng")),
            comp.get("approve_date") or "",
        ),
    ]

    tbl = doc.add_table(rows=len(rows_spec) + 1, cols=5)
    set_table_borders(tbl, sz="4", color="000000")
    set_table_fixed_widths(tbl, [3.0, 3.8, 2.2, 2.2, 7.0])

    headers = (
        ["Role", "Name", "Sign", "Date", "Designation / Inv. No."]
        if is_eng
        else ["Роль", "Фамилия", "Подпись", "Дата", "Обозначение / Инв. №"]
    )
    set_row_cant_split(tbl.rows[0])
    set_row_height(tbl.rows[0], 0.6)
    for c_idx, h_txt in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        set_cell_shading(cell, "F2F2F2")
        set_cell_margins(cell, top=30, bottom=30, left=60, right=60)
        write_cell_text(cell, h_txt, bold=True, font_size=8.5, align=WD_ALIGN_PARAGRAPH.CENTER)

    desig = str(meta.get("document_designation") or "")
    inv_num = str(comp.get("inv_num") or "")
    okpd = str(comp.get("okpd_code") or "")
    right_lines = [x for x in (desig, f"Инв. № {inv_num}" if inv_num else "", f"ОКПД2: {okpd}" if okpd else "") if x]

    for idx, (role_lbl, person_name, sig_path, dt_str) in enumerate(rows_spec, start=1):
        row = tbl.rows[idx]
        set_row_cant_split(row)
        set_row_height(row, 0.72)
        for c in row.cells:
            set_cell_margins(c, top=25, bottom=25, left=55, right=55)
        write_cell_text(row.cells[0], role_lbl, font_size=8.5)
        write_cell_text(row.cells[1], person_name, font_size=8.5)
        insert_signature_in_cell(row.cells[2], sig_path, width_cm=0.95)
        write_cell_text(row.cells[3], dt_str, font_size=8.5, align=WD_ALIGN_PARAGRAPH.CENTER)

    # Объединяем правую колонку для обозначения документа
    merged = tbl.cell(1, 4).merge(tbl.cell(len(rows_spec), 4))
    write_cell_text(merged, "\n".join(right_lines), bold=True, font_size=9.5, align=WD_ALIGN_PARAGRAPH.CENTER)


def build_eskd_headers_and_footers(
    doc: DocxDocument,
    context: dict[str, Any],
    *,
    language: str = "rus-eng",
) -> None:
    """
    Добавляет чистые табличные колонтитулы (ГОСТ 2.104 Форма 2а) на последующие страницы.
    Полностью исключает mc:AlternateContent, VML и плавающие текстовые поля.
    """
    sec = doc.sections[0]
    meta = context.get("metadata") or {}
    desig = str(meta.get("document_designation") or "").strip()
    is_eng = language == "eng"

    # Верхний колонтитул: обозначение + Лист X из Y
    hdr = sec.header
    hdr.is_linked_to_previous = False
    tbl_h = hdr.add_table(rows=1, cols=2, width=Cm(18.2))
    set_table_borders(tbl_h, val="none")
    set_table_fixed_widths(tbl_h, [13.2, 5.0])
    set_cell_borders(tbl_h.cell(0, 0), top="none", left="none", right="none", bottom="single", sz="4")
    set_cell_borders(tbl_h.cell(0, 1), top="none", left="none", right="none", bottom="single", sz="4")
    write_cell_text(tbl_h.cell(0, 0), desig, bold=True, font_size=8.5, align=WD_ALIGN_PARAGRAPH.LEFT)

    p_pg = tbl_h.cell(0, 1).paragraphs[0]
    p_pg.alignment = WD_ALIGN_PARAGRAPH.RIGHT
    p_pg.paragraph_format.space_before = Pt(0)
    p_pg.paragraph_format.space_after = Pt(0)
    r1 = p_pg.add_run("Sheet " if is_eng else "Лист ")
    r1.font.name = DEFAULT_FONT_NAME
    r1.font.size = Pt(8.5)
    append_word_field(p_pg, "PAGE", placeholder="2", font_size=8.5)
    r2 = p_pg.add_run(" of " if is_eng else " из ")
    r2.font.name = DEFAULT_FONT_NAME
    r2.font.size = Pt(8.5)
    append_word_field(p_pg, "NUMPAGES", placeholder="2", font_size=8.5)

    # Нижний колонтитул: ГОСТ 2.104 Форма 2а (чистая таблица 2x7)
    ftr = sec.footer
    ftr.is_linked_to_previous = False
    tbl_f = ftr.add_table(rows=2, cols=7, width=Cm(18.2))
    set_table_borders(tbl_f, sz="4", color="000000")
    set_table_fixed_widths(tbl_f, [1.0, 1.0, 2.0, 1.5, 1.5, 9.7, 1.5])
    for r in tbl_f.rows:
        set_row_cant_split(r)
        set_row_height(r, 0.48)
        for c in r.cells:
            set_cell_margins(c, top=15, bottom=15, left=30, right=30)

    labels = (
        ["Rev", "Sh.", "Doc No.", "Sign", "Date"]
        if is_eng
        else ["Изм.", "Лист", "№ докум.", "Подп.", "Дата"]
    )
    for idx, lbl in enumerate(labels):
        write_cell_text(tbl_f.cell(0, idx), "", font_size=7.5, align=WD_ALIGN_PARAGRAPH.CENTER)
        write_cell_text(tbl_f.cell(1, idx), lbl, font_size=7.5, align=WD_ALIGN_PARAGRAPH.CENTER)

    desig_cell = tbl_f.cell(0, 5).merge(tbl_f.cell(1, 5))
    write_cell_text(desig_cell, desig, bold=True, font_size=10.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    write_cell_text(tbl_f.cell(0, 6), "Sheet" if is_eng else "Лист", font_size=7.5, align=WD_ALIGN_PARAGRAPH.CENTER)
    p_fp = tbl_f.cell(1, 6).paragraphs[0]
    p_fp.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_fp.paragraph_format.space_before = Pt(0)
    p_fp.paragraph_format.space_after = Pt(0)
    append_word_field(p_fp, "PAGE", placeholder="2", font_size=8.5, bold=True)


def append_revision_sheet(doc: DocxDocument, revision_history: list[dict[str, Any]], *, language: str = "rus-eng") -> None:
    """Добавляет Лист регистрации изменений (ГОСТ 2.503)."""
    doc.add_page_break()
    is_bi = language == "rus-eng"
    is_eng = language == "eng"
    title = (
        "Лист регистрации изменений / Revision sheet"
        if is_bi
        else ("Revision sheet" if is_eng else "Лист регистрации изменений")
    )
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(title)
    r.bold = True
    r.font.name = DEFAULT_FONT_NAME
    r.font.size = Pt(12.0)

    headers = (
        ["Rev", "Changed", "Replaced", "New", "Annulled", "Total", "Doc No.", "Incoming", "Sign", "Date"]
        if is_eng
        else ["Изм.", "Изм.", "Зам.", "Нов.", "Аннул.", "Всего", "№ докум.", "Вход. №", "Подп.", "Дата"]
    )
    rows_data = list(revision_history or [])
    while len(rows_data) < 4:
        rows_data.append({})

    tbl = doc.add_table(rows=len(rows_data) + 1, cols=10)
    set_table_borders(tbl, sz="4", color="000000")
    set_table_fixed_widths(tbl, [1.2, 1.5, 1.5, 1.4, 1.5, 1.5, 3.0, 2.4, 2.2, 2.0])
    set_row_repeat_header(tbl.rows[0])
    set_row_cant_split(tbl.rows[0])
    for c_idx, h in enumerate(headers):
        cell = tbl.cell(0, c_idx)
        set_cell_shading(cell, "F2F2F2")
        set_cell_margins(cell, top=30, bottom=30, left=35, right=35)
        write_cell_text(cell, h, bold=True, font_size=8.0, align=WD_ALIGN_PARAGRAPH.CENTER)

    keys = (
        "rev_label", "sheets_changed", "sheets_replaced", "sheets_new", "sheets_annulled",
        "total_sheets", "doc_number", "incoming_doc", "signer_name", "rev_date",
    )
    for r_idx, entry in enumerate(rows_data, start=1):
        row = tbl.rows[r_idx]
        set_row_cant_split(row)
        set_row_height(row, 0.55)
        for c_idx, k in enumerate(keys):
            set_cell_margins(row.cells[c_idx], top=25, bottom=25, left=35, right=35)
            write_cell_text(row.cells[c_idx], str(entry.get(k) or ""), font_size=8.0, align=WD_ALIGN_PARAGRAPH.CENTER)
