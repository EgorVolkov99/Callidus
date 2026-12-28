from __future__ import annotations

from typing import Any

from docx.document import Document as DocxDocument
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Cm, Pt

from engine.builders.ooxml_utils import (
    DEFAULT_FONT_NAME,
    set_cell_borders,
    set_table_borders,
    set_table_fixed_widths,
)
from engine.builders.style_profiles import (
    BASE_PROFILE,
    MasterStyleProfile,
    apply_paragraph_style_id,
    set_table_cell_margins_default,
)

_INTERNAL_KEY_SUFFIXES = ("_flat_rus", "_flat_eng", "_word_rus", "_word_eng")
_INTERNAL_EXACT_KEYS = frozenset({"has_data", "has_extra_columns", "images", "text"})

_FALLBACK_TITLES: dict[str, tuple[str, str]] = {
    "repair_introduction": ("1. Введение", "Introduction"),
    "repair_organization": ("2. Организация ремонта", "Repair organization"),
    "repair_safety": ("3. Меры безопасности", "Safety measures"),
    "repair_requirements": ("4. Требования к ремонту", "Repair requirements"),
    "repair_process": ("5. Технологический процесс ремонта", "Repair process"),
    "repair_replacement": ("6. Замена составных частей", "Replacement of components"),
    "repair_assembly": ("7. Сборка и регулировка", "Assembly and adjustment"),
    "repair_testing": ("8. Испытания после ремонта", "Post-repair testing"),
    "repair_installation": ("9. Монтаж на месте эксплуатации", "Site installation"),
    "repair_coatings": ("10. Защитные покрытия и смазка", "Protective coatings and lubrication"),
    "repair_marking": ("11. Маркировка и консервация", "Marking and preservation"),
    "repair_packaging": ("12. Комплектность, упаковка, транспортирование и хранение", "Completeness, packaging, transportation and storage"),
    "tk_introduction": ("1. Введение", "Introduction"),
    "tk_technical_requirements": ("2. Технические требования", "Technical requirements"),
    "tk_repair_cycle": ("3. Ремонтный цикл и объём работ", "Repair cycle and scope of works"),
    "tk_special_requirements": ("4. Специальные требования", "Special requirements"),
    "tk_quality_control": ("5. Контроль качества", "Quality control"),
    "tk_testing_and_acceptance": ("6. Испытания и приёмка", "Testing and acceptance"),
    "tk_coatings_and_lubrication": ("7. Покрытия и смазка", "Coatings and lubrication"),
    "tk_completeness": ("8. Комплектность", "Completeness"),
    "tk_marking_and_packaging": ("9. Маркировка и упаковка", "Marking and packaging"),
    "tk_warranties": ("10. Гарантии ремонтного предприятия", "Repair warranties"),
}


def load_doc_schema_titles(doc_type: str) -> tuple[dict[str, tuple[str, str]], dict[tuple[str, str], tuple[str, str]]]:
    """Загружает русско-английские заголовки разделов и подразделов из app.domain.doc_schema_catalog."""
    sec_titles: dict[str, tuple[str, str]] = dict(_FALLBACK_TITLES)
    field_titles: dict[tuple[str, str], tuple[str, str]] = {}
    try:
        from app.domain.doc_schema_catalog import get_serialized_doc_schema

        schema = get_serialized_doc_schema(doc_type) or {}
        for sec in schema.get("sections") or []:
            skey = sec.get("key")
            if skey:
                sec_titles[skey] = (sec.get("title_rus") or skey, sec.get("title_eng") or "")
                for fld in sec.get("fields") or []:
                    fkey = fld.get("key")
                    if fkey:
                        field_titles[(skey, fkey)] = (fld.get("title_rus") or fkey, fld.get("title_eng") or "")
    except Exception:
        pass
    return sec_titles, field_titles


def is_internal_key(key: str) -> bool:
    low = str(key).strip().lower()
    return low in _INTERNAL_EXACT_KEYS or any(low.endswith(sfx) for sfx in _INTERNAL_KEY_SUFFIXES)


def is_empty_val(val: Any) -> bool:
    if val is None or val is False or val == "" or val == [] or val == {}:
        return True
    if isinstance(val, dict):
        return all(is_empty_val(v) for k, v in val.items() if not is_internal_key(k))
    if isinstance(val, list):
        return all(is_empty_val(x) for x in val)
    return False


def format_bi_title(title_rus: str, title_eng: str, language: str) -> str:
    r = (title_rus or "").strip()
    e = (title_eng or "").strip()
    if language == "eng":
        return e or r
    if language == "rus":
        return r or e
    if r and e and e.lower() != r.lower():
        return f"{r} / {e}"
    return r or e


def add_section_heading(
    doc: DocxDocument,
    title_rus: str,
    title_eng: str = "",
    *,
    language: str = "rus-eng",
    numbered: bool = True,
    profile: MasterStyleProfile = BASE_PROFILE,
) -> Any:
    """
    Заголовок раздела 1-го уровня (попадает в TOC \\o "1-1"):
    - нумерованный раздел -> стиль 'Ttile1' (выровнен влево, 14pt bold);
    - ненумерованный ('Введение', 'Содержание', 'ЛРИ') -> стиль 'Title0' (по центру).
    """
    text = format_bi_title(title_rus, title_eng, language)
    p = doc.add_paragraph()
    style_ids = ("Ttile1", "Title0", "1") if numbered else ("Title0", "Ttile1", "1")
    applied = apply_paragraph_style_id(p, doc, style_ids)
    run = p.add_run(text)
    if not applied:
        p.alignment = WD_ALIGN_PARAGRAPH.LEFT if numbered else WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6)
        p.paragraph_format.space_after = Pt(6)
        p.paragraph_format.keep_with_next = True
        run.bold = True
        run.font.name = DEFAULT_FONT_NAME
        run.font.size = Pt(14.0)
    return p


def add_sub_heading(
    doc: DocxDocument,
    title_rus: str,
    title_eng: str = "",
    *,
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
) -> Any:
    """Заголовок подраздела 2-го уровня — стиль 'Title2' (НЕ попадает в TOC, keepNext=True)."""
    text = format_bi_title(title_rus, title_eng, language)
    p = doc.add_paragraph()
    applied = apply_paragraph_style_id(p, doc, ("Title2", "Title3"))
    run = p.add_run(text)
    if not applied:
        p.paragraph_format.space_before = Pt(8)
        p.paragraph_format.space_after = Pt(4)
        p.paragraph_format.keep_with_next = True
        run.bold = True
        run.font.name = DEFAULT_FONT_NAME
        run.font.size = Pt(profile.body_font_pt)
    return p


def add_table_caption(
    doc: DocxDocument,
    caption_rus: str,
    caption_eng: str = "",
    *,
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
) -> Any:
    """Подпись таблицы в стиле 'Tablecaption' (жирная, без красной строки, keepNext=True)."""
    text = format_bi_title(caption_rus, caption_eng, language)
    p = doc.add_paragraph()
    applied = apply_paragraph_style_id(p, doc, ("Tablecaption", "TableCaption1"))
    run = p.add_run(text)
    if not applied:
        p.paragraph_format.first_line_indent = Pt(0)
        p.paragraph_format.space_before = Pt(3)
        p.paragraph_format.space_after = Pt(3)
        p.paragraph_format.keep_with_next = True
        run.bold = True
        run.font.name = DEFAULT_FONT_NAME
        run.font.size = Pt(profile.body_font_pt)
    return p


def _append_clause_to_cell(
    cell: Any,
    doc: DocxDocument,
    *,
    heading: str = "",
    paragraphs: list[str] | None = None,
    is_first_in_cell: bool = False,
    profile: MasterStyleProfile = BASE_PROFILE,
) -> bool:
    """Добавляет подзаголовок 'Point' и абзацы 'Normal' (красная строка 1,25 см, выравнивание по ширине)."""
    used_first = not is_first_in_cell

    def _next_p() -> Any:
        nonlocal used_first
        if not used_first:
            used_first = True
            return cell.paragraphs[0]
        return cell.add_paragraph()

    if heading and heading.strip():
        p_h = _next_p()
        ok = apply_paragraph_style_id(p_h, doc, ("Point", "Title3"))
        r = p_h.add_run(heading.strip())
        if not ok:
            p_h.paragraph_format.keep_with_next = True
            p_h.paragraph_format.space_after = Pt(0)
            r.bold = True
            r.font.name = DEFAULT_FONT_NAME
            r.font.size = Pt(profile.body_font_pt)

    for line in paragraphs or []:
        for sub in str(line or "").split("\n"):
            txt = sub.strip()
            if not txt:
                continue
            p_b = _next_p()
            ok = apply_paragraph_style_id(p_b, doc, ("a",))
            r = p_b.add_run(txt)
            if not ok:
                p_b.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
                p_b.paragraph_format.first_line_indent = Cm(1.25)
                p_b.paragraph_format.space_after = Pt(4)
                p_b.paragraph_format.line_spacing = 1.15
                r.font.name = DEFAULT_FONT_NAME
                r.font.size = Pt(profile.body_font_pt)
    return used_first


def add_bilingual_clauses_block(
    doc: DocxDocument,
    clauses: list[tuple[str, str, list[str], list[str]]],
    *,
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
) -> None:
    """
    Рендерит последовательность двуязычных пунктов (heading_rus, heading_eng, rus_lines, eng_lines)
    в ОДНУ 2-колоночную таблицу (92 мм | 92 мм) с центральной вертикальной линией-разделителем,
    используя родные стили мастер-шаблона ('Point' и 'Normal').
    """
    clean = [
        (hr, he, [x for x in lr if str(x or "").strip()], [x for x in le if str(x or "").strip()])
        for hr, he, lr, le in clauses
        if any(str(x or "").strip() for x in lr) or any(str(x or "").strip() for x in le)
    ]
    if not clean:
        return

    if language != "rus-eng":
        is_eng = language == "eng"
        for hr, he, lr, le in clean:
            h = he if is_eng else hr
            lines = le if is_eng else lr
            if h:
                p_h = doc.add_paragraph()
                ok = apply_paragraph_style_id(p_h, doc, ("Point", "Title3"))
                r = p_h.add_run(h)
                if not ok:
                    r.bold = True
                    r.font.name = DEFAULT_FONT_NAME
                    r.font.size = Pt(profile.body_font_pt)
            for txt in lines:
                for sub in str(txt).split("\n"):
                    s = sub.strip()
                    if not s:
                        continue
                    p = doc.add_paragraph()
                    apply_paragraph_style_id(p, doc, ("a",))
                    p.add_run(s)
        return

    tbl = doc.add_table(rows=1, cols=2)
    tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(tbl, val="none")
    set_table_fixed_widths(tbl, [profile.bilingual_col_cm, profile.bilingual_col_cm])
    set_table_cell_margins_default(tbl, top=20, bottom=20, left=80, right=80)

    c_rus, c_eng = tbl.cell(0, 0), tbl.cell(0, 1)
    set_cell_borders(c_rus, top="none", bottom="none", left="none", right="single", sz="4", color="auto")
    set_cell_borders(c_eng, top="none", bottom="none", left="single", right="none", sz="4", color="auto")

    first_r = True
    first_e = True
    for hr, he, lr, le in clean:
        used_r = _append_clause_to_cell(c_rus, doc, heading=hr, paragraphs=lr, is_first_in_cell=first_r, profile=profile)
        first_r = not used_r
        used_e = _append_clause_to_cell(c_eng, doc, heading=he, paragraphs=le, is_first_in_cell=first_e, profile=profile)
        first_e = not used_e


def add_bilingual_text(
    doc: DocxDocument,
    rus_text: str,
    eng_text: str = "",
    *,
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
) -> None:
    add_bilingual_clauses_block(
        doc,
        [("", "", [rus_text] if rus_text else [], [eng_text] if eng_text else [])],
        language=language,
        profile=profile,
    )
