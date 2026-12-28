from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from docx.document import Document as DocxDocument
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from docx.shared import Pt

from engine.builders.ooxml_utils import (
    DEFAULT_FONT_NAME,
    set_cell_shading,
    set_row_cant_split,
    set_row_height,
    set_row_repeat_header,
    set_table_borders,
    set_table_fixed_widths,
)


@dataclass(frozen=True)
class MasterStyleProfile:
    """Точные типографские параметры мастер-шаблона (base / nikimt)."""

    master_name: str
    is_nikimt: bool
    body_font_pt: float
    table_font_pt: float
    table_width_cm: float
    bilingual_col_cm: float
    header_fill: str
    group_fill: str
    header_height_cm: float
    data_row_height_cm: float
    lri_cols_mm: tuple[float, ...]
    lri_total_data_rows: int
    lri_header_h1_mm: float
    lri_header_h2_mm: float
    lri_row_h_mm: float
    lri_font_pt: float
    lri_header_fill: str | None


BASE_PROFILE = MasterStyleProfile(
    master_name="base",
    is_nikimt=False,
    body_font_pt=12.0,
    table_font_pt=11.0,
    table_width_cm=17.88,
    bilingual_col_cm=9.2,
    header_fill="F2F2F2",
    group_fill="E0E0E0",
    header_height_cm=1.0,
    data_row_height_cm=0.75,
    lri_cols_mm=(15.0, 25.0, 22.5, 17.5, 20.0, 20.0, 22.4, 20.0, 15.1),
    lri_total_data_rows=22,
    lri_header_h1_mm=7.5,
    lri_header_h2_mm=15.0,
    lri_row_h_mm=8.0,
    lri_font_pt=11.0,
    lri_header_fill="F2F2F2",
)

NIKIMT_PROFILE = MasterStyleProfile(
    master_name="nikimt",
    is_nikimt=True,
    body_font_pt=14.0,
    table_font_pt=12.0,
    table_width_cm=17.88,
    bilingual_col_cm=9.2,
    header_fill="F2F2F2",
    group_fill="E0E0E0",
    header_height_cm=1.0,
    data_row_height_cm=0.75,
    lri_cols_mm=(15.2, 19.0, 19.0, 19.0, 19.0, 20.7, 19.0, 23.0, 16.0, 15.0),
    lri_total_data_rows=24,
    lri_header_h1_mm=10.0,
    lri_header_h2_mm=30.0,
    lri_row_h_mm=8.0,
    lri_font_pt=10.0,
    lri_header_fill=None,
)


def resolve_style_profile(master_name: str | None) -> MasterStyleProfile:
    raw = str(master_name or "base").strip().lower()
    if "nikimt" in raw:
        return NIKIMT_PROFILE
    return BASE_PROFILE


def apply_paragraph_style_id(p: Any, doc: DocxDocument, style_ids: tuple[str, ...]) -> bool:
    """
    Назначает параграфу стиль по точному w:styleId из styles.xml мастер-шаблона
    ('Title0', 'Ttile1', 'Title2', 'Point', 'Tablecaption', 'Tableheader', 'Revisiontable', '11').
    """
    available = {st.style_id for st in doc.styles}
    for sid in style_ids:
        if sid in available:
            p_pr = p._p.get_or_add_pPr()
            existing = p_pr.find(qn("w:pStyle"))
            if existing is not None:
                p_pr.remove(existing)
            el = OxmlElement("w:pStyle")
            el.set(qn("w:val"), sid)
            p_pr.insert(0, el)
            return True
    return False


def set_table_cell_margins_default(table: Any, *, top: int = 57, bottom: int = 57, left: int = 57, right: int = 57) -> None:
    """Задаёт tblCellMar на уровне всей таблицы (в dxa; 57 dxa = 1 мм)."""
    tbl_pr = table._tbl.tblPr
    existing = tbl_pr.find(qn("w:tblCellMar"))
    if existing is not None:
        tbl_pr.remove(existing)
    mar = OxmlElement("w:tblCellMar")
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tbl_pr.append(mar)


def set_cell_double_bottom_border(cell: Any) -> None:
    """Ставит двойную нижнюю линию под шапкой таблицы (как в эталонных таблицах ГОСТ/НИКИМТ)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    borders = tc_pr.find(qn("w:tcBorders"))
    if borders is None:
        borders = OxmlElement("w:tcBorders")
        tc_pr.append(borders)
    old_b = borders.find(qn("w:bottom"))
    if old_b is not None:
        borders.remove(old_b)
    el = OxmlElement("w:bottom")
    el.set(qn("w:val"), "double")
    el.set(qn("w:sz"), "4")
    el.set(qn("w:space"), "0")
    el.set(qn("w:color"), "auto")
    borders.append(el)


def _write_lri_cell(
    cell: Any,
    doc: DocxDocument,
    lines: list[str],
    *,
    style_ids: tuple[str, ...],
    bold: bool = False,
    font_pt: float = 10.0,
    fill_hex: str | None = None,
    double_bottom: bool = False,
) -> None:
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    if fill_hex:
        set_cell_shading(cell, fill_hex)
    if double_bottom:
        set_cell_double_bottom_border(cell)
    p = cell.paragraphs[0]
    used_style = apply_paragraph_style_id(p, doc, style_ids)
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    for idx, line in enumerate(lines):
        if idx > 0:
            p.add_run().add_break()
        run = p.add_run(line)
        if not used_style or bold:
            run.bold = bold
            run.font.name = DEFAULT_FONT_NAME
            run.font.size = Pt(font_pt)


def append_template_revision_sheet(
    doc: DocxDocument,
    revision_history: list[dict[str, Any]],
    *,
    profile: MasterStyleProfile,
    language: str = "rus-eng",
) -> None:
    """
    Формирует точный Лист регистрации изменений (ГОСТ 2.503) по профилю шаблона:
    - base: 9 колонок (177,5 мм), 2 строки шапки с заливкой F2F2F2 + двойной линией и 22 строки данных;
    - nikimt: 10 колонок (184,9 мм, с колонкой «Входящий номер»), стиль Revisiontable, 24 строки данных.
    """
    doc.add_page_break()
    is_bi = language == "rus-eng"
    is_eng = language == "eng"

    p_hdr = doc.add_paragraph()
    has_t0 = apply_paragraph_style_id(p_hdr, doc, ("Title0", "1"))
    if profile.is_nikimt and is_bi:
        r1 = p_hdr.add_run("Лист регистрации изменений")
        p_hdr.add_run().add_break()
        r2 = p_hdr.add_run("Revision control sheet")
        if not has_t0:
            for r in (r1, r2):
                r.bold = True
                r.font.name = DEFAULT_FONT_NAME
                r.font.size = Pt(14.0)
    else:
        title = (
            "Лист регистрации изменений / Revision sheet"
            if is_bi
            else ("Revision sheet" if is_eng else "Лист регистрации изменений")
        )
        r = p_hdr.add_run(title)
        if not has_t0:
            p_hdr.alignment = WD_ALIGN_PARAGRAPH.CENTER
            r.bold = True
            r.font.name = DEFAULT_FONT_NAME
            r.font.size = Pt(14.0)

    cols_cm = [round(mm / 10.0, 3) for mm in profile.lri_cols_mm]
    n_cols = len(cols_cm)
    data_rows = list(revision_history or [])
    while len(data_rows) < profile.lri_total_data_rows:
        data_rows.append({})

    tbl = doc.add_table(rows=2 + len(data_rows), cols=n_cols)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, sz="4", color="auto")
    set_table_fixed_widths(tbl, cols_cm)
    if profile.is_nikimt:
        set_table_cell_margins_default(tbl, top=20, bottom=20, left=0, right=0)
    else:
        set_table_cell_margins_default(tbl, top=57, bottom=57, left=57, right=57)

    set_row_repeat_header(tbl.rows[0])
    set_row_cant_split(tbl.rows[0])
    set_row_cant_split(tbl.rows[1])
    set_row_height(tbl.rows[0], profile.lri_header_h1_mm / 10.0, exact=True)
    set_row_height(tbl.rows[1], profile.lri_header_h2_mm / 10.0, exact=True)

    tbl.cell(0, 1).merge(tbl.cell(0, 4))
    for c_idx in [0] + list(range(5, n_cols)):
        tbl.cell(0, c_idx).merge(tbl.cell(1, c_idx))

    if profile.is_nikimt:
        hdr_style = ("Revisiontable", "Tableheader")
        r0_labels = {
            0: ["Изм.", "Rev."] if is_bi else (["Rev."] if is_eng else ["Изм."]),
            1: ["Номера листов (страниц)", "Nos. of sheets (pages)"] if is_bi else (["Nos. of sheets (pages)"] if is_eng else ["Номера листов (страниц)"]),
            5: ["Всего листов (страниц) в докум.", "Total number of sheets (pages) in document"] if is_bi else (["Total sheets"] if is_eng else ["Всего листов в докум."]),
            6: ["№докум.", "Document No."] if is_bi else (["Document No."] if is_eng else ["№ докум."]),
            7: ["Входящий номер сопроводит. докум. и дата", "Ref. No. and date of accompanying document"] if is_bi else (["Ref. No. and date"] if is_eng else ["Входящий № сопровод. докум. и дата"]),
            8: ["Подпись", "Signature"] if is_bi else (["Signature"] if is_eng else ["Подпись"]),
            9: ["Дата", "Date"] if is_bi else (["Date"] if is_eng else ["Дата"]),
        }
        r1_labels = {
            1: ["измененных", "revised"] if is_bi else (["revised"] if is_eng else ["измененных"]),
            2: ["замененных", "replaced"] if is_bi else (["replaced"] if is_eng else ["замененных"]),
            3: ["новых", "new"] if is_bi else (["new"] if is_eng else ["новых"]),
            4: ["аннули–рованных", "canceled"] if is_bi else (["canceled"] if is_eng else ["аннулир."]),
        }
        data_keys = (
            "rev_label", "sheets_changed", "sheets_replaced", "sheets_new", "sheets_annulled",
            "total_sheets", "doc_number", "incoming_doc", "signer_name", "rev_date",
        )
        dbl = False
    else:
        hdr_style = ("Tableheader", "Tableheader1")
        r0_labels = {
            0: ["Изм. / Rev."] if is_bi else (["Rev."] if is_eng else ["Изм."]),
            1: ["Номера листов / Sheet numbers"] if is_bi else (["Sheet numbers"] if is_eng else ["Номера листов"]),
            5: ["Всего листов / Total sheets"] if is_bi else (["Total sheets"] if is_eng else ["Всего листов"]),
            6: ["№ докум. / Document No."] if is_bi else (["Document No."] if is_eng else ["№ докум."]),
            7: ["Подпись / Signature"] if is_bi else (["Signature"] if is_eng else ["Подпись"]),
            8: ["Дата / Date"] if is_bi else (["Date"] if is_eng else ["Дата"]),
        }
        r1_labels = {
            1: ["измененных / modified"] if is_bi else (["modified"] if is_eng else ["измененных"]),
            2: ["заменен. / replaced"] if is_bi else (["replaced"] if is_eng else ["замененных"]),
            3: ["новых / new"] if is_bi else (["new"] if is_eng else ["новых"]),
            4: ["аннулир. / canceled"] if is_bi else (["canceled"] if is_eng else ["аннулир."]),
        }
        data_keys = (
            "rev_label", "sheets_changed", "sheets_replaced", "sheets_new", "sheets_annulled",
            "total_sheets", "doc_number", "signer_name", "rev_date",
        )
        dbl = True

    for c_idx, lines in r0_labels.items():
        _write_lri_cell(
            tbl.cell(0, c_idx), doc, lines, style_ids=hdr_style,
            bold=not profile.is_nikimt, font_pt=profile.lri_font_pt,
            fill_hex=profile.lri_header_fill, double_bottom=(dbl and c_idx != 1),
        )
    for c_idx, lines in r1_labels.items():
        _write_lri_cell(
            tbl.cell(1, c_idx), doc, lines, style_ids=hdr_style,
            bold=not profile.is_nikimt, font_pt=profile.lri_font_pt,
            fill_hex=profile.lri_header_fill, double_bottom=dbl,
        )

    body_style = ("Revisiontable",) if profile.is_nikimt else ("Table1", "a")
    for r_idx, entry in enumerate(data_rows, start=2):
        row = tbl.rows[r_idx]
        set_row_cant_split(row)
        set_row_height(row, profile.lri_row_h_mm / 10.0, exact=False)
        for c_idx, key in enumerate(data_keys):
            _write_lri_cell(
                row.cells[c_idx], doc, [str(entry.get(key) or "")],
                style_ids=body_style, bold=False, font_pt=profile.lri_font_pt,
            )
