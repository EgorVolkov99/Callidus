from __future__ import annotations

from typing import Any

from docx.document import Document as DocxDocument
from docx.enum.table import WD_ALIGN_VERTICAL
from docx.enum.text import WD_ALIGN_PARAGRAPH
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
from engine.builders.pydocx_prose import (
    add_bilingual_clauses_block,
    add_bilingual_text,
    add_section_heading,
    add_sub_heading,
    add_table_caption,
    is_empty_val,
    is_internal_key,
    load_doc_schema_titles,
)
from engine.builders.style_profiles import (
    BASE_PROFILE,
    MasterStyleProfile,
    set_cell_double_bottom_border,
    set_table_cell_margins_default,
)

__all__ = [
    "add_bilingual_clauses_block",
    "add_bilingual_text",
    "add_grid_table",
    "add_section_heading",
    "add_sub_heading",
    "add_table_caption",
    "load_doc_schema_titles",
    "render_basic_info",
    "render_columnar_table",
    "render_dict_list_table",
    "render_grouped_kv",
    "render_structured_value",
]


def _write_table_cell(
    cell: Any,
    text: str,
    *,
    font_pt: float,
    bold: bool = False,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT,
) -> None:
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.first_line_indent = Pt(0)
    p.paragraph_format.space_before = Pt(3)
    p.paragraph_format.space_after = Pt(3)
    p.paragraph_format.line_spacing = 1.0
    run = p.add_run("" if text is None else str(text))
    run.bold = bold
    run.font.name = DEFAULT_FONT_NAME
    run.font.size = Pt(font_pt)


def add_grid_table(
    doc: DocxDocument,
    headers: list[str],
    rows: list[list[Any]],
    col_widths_cm: list[float] | None = None,
    *,
    font_size: float | None = None,
    profile: MasterStyleProfile = BASE_PROFILE,
    center_cols: set[int] | None = None,
) -> None:
    if not headers:
        return
    n_cols = len(headers)
    eff_fs = font_size if font_size is not None else (8.5 if n_cols >= 8 else profile.table_font_pt)

    if col_widths_cm and len(col_widths_cm) == n_cols:
        scale = profile.table_width_cm / sum(col_widths_cm)
        widths = [round(w * scale, 2) for w in col_widths_cm]
    else:
        widths = [round(profile.table_width_cm / n_cols, 2)] * n_cols

    safe_rows = rows if rows else [[""] * n_cols]
    tbl = doc.add_table(rows=len(safe_rows) + 1, cols=n_cols)
    set_table_borders(tbl, sz="4", color="000000")
    set_table_fixed_widths(tbl, widths)
    set_table_cell_margins_default(tbl, top=55, bottom=55, left=75, right=75)

    hdr_row = tbl.rows[0]
    set_row_repeat_header(hdr_row)
    set_row_cant_split(hdr_row)
    set_row_height(hdr_row, profile.header_height_cm, exact=False)
    for c_idx, h_txt in enumerate(headers):
        cell = hdr_row.cells[c_idx]
        set_cell_shading(cell, profile.header_fill)
        set_cell_double_bottom_border(cell)
        _write_table_cell(cell, str(h_txt), font_pt=eff_fs, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

    centered = center_cols or set()
    for r_idx, r_data in enumerate(safe_rows, start=1):
        row = tbl.rows[r_idx]
        set_row_cant_split(row)
        set_row_height(row, profile.data_row_height_cm, exact=False)
        for c_idx in range(n_cols):
            val = r_data[c_idx] if c_idx < len(r_data) else ""
            al = WD_ALIGN_PARAGRAPH.CENTER if c_idx in centered else WD_ALIGN_PARAGRAPH.LEFT
            _write_table_cell(row.cells[c_idx], "" if val is None else str(val), font_pt=eff_fs, align=al)


def render_basic_info(
    doc: DocxDocument,
    block: dict[str, Any],
    *,
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
    table_num: str = "1.1",
) -> None:
    rus_rows = block.get("rus") if isinstance(block.get("rus"), list) else []
    eng_rows = block.get("eng") if isinstance(block.get("eng"), list) else []
    if language in ("rus", "rus-eng") and rus_rows:
        add_table_caption(doc, f"Таблица {table_num} – Основные сведения об изделии", "Basic product information", language=language, profile=profile)
        add_grid_table(
            doc,
            ["Наименование показателя", "Значение"],
            [[r.get("name", ""), r.get("value", "")] for r in rus_rows if isinstance(r, dict)],
            [6.8, 11.08],
            profile=profile,
        )
    if language in ("eng", "rus-eng") and eng_rows:
        if language == "rus-eng" and rus_rows:
            add_table_caption(doc, f"Продолжение таблицы {table_num}", f"Continuation of the Table {table_num}", language="rus-eng", profile=profile)
        add_grid_table(
            doc,
            ["Parameter", "Value"],
            [[r.get("name", ""), r.get("value", "")] for r in eng_rows if isinstance(r, dict)],
            [6.8, 11.08],
            profile=profile,
        )


def render_grouped_kv(
    doc: DocxDocument,
    block: dict[str, Any],
    *,
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
    table_num: str = "1.1",
    caption_rus: str = "Технические характеристики",
    caption_eng: str = "Technical specifications",
) -> None:
    def _emit_side(groups: Any, headers: list[str]) -> None:
        if not isinstance(groups, dict) or not groups:
            return
        tbl = doc.add_table(rows=1, cols=2)
        set_table_borders(tbl, sz="4", color="000000")
        set_table_fixed_widths(tbl, [10.39, 7.49])
        set_table_cell_margins_default(tbl, top=55, bottom=55, left=75, right=75)
        set_row_repeat_header(tbl.rows[0])
        set_row_cant_split(tbl.rows[0])
        set_row_height(tbl.rows[0], profile.header_height_cm, exact=False)
        for i, h in enumerate(headers):
            set_cell_shading(tbl.cell(0, i), profile.header_fill)
            set_cell_double_bottom_border(tbl.cell(0, i))
            _write_table_cell(tbl.cell(0, i), h, font_pt=profile.table_font_pt, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)

        for grp_name, params in groups.items():
            if not isinstance(params, dict):
                continue
            g_row = tbl.add_row()
            set_row_cant_split(g_row)
            set_row_height(g_row, profile.data_row_height_cm, exact=False)
            merged = g_row.cells[0].merge(g_row.cells[1])
            set_cell_shading(merged, profile.group_fill)
            _write_table_cell(merged, str(grp_name), font_pt=profile.table_font_pt, bold=True, align=WD_ALIGN_PARAGRAPH.CENTER)
            for k, v in params.items():
                p_row = tbl.add_row()
                set_row_cant_split(p_row)
                set_row_height(p_row, profile.data_row_height_cm, exact=False)
                _write_table_cell(p_row.cells[0], str(k), font_pt=profile.table_font_pt, align=WD_ALIGN_PARAGRAPH.LEFT)
                _write_table_cell(p_row.cells[1], "" if v is None else str(v), font_pt=profile.table_font_pt, align=WD_ALIGN_PARAGRAPH.CENTER)

    if language in ("rus", "rus-eng") and isinstance(block.get("rus"), dict) and block["rus"]:
        add_table_caption(doc, f"Таблица {table_num} – {caption_rus}", caption_eng, language=language, profile=profile)
        _emit_side(block["rus"], ["Наименование параметра", "Значение параметра"])
    if language in ("eng", "rus-eng") and isinstance(block.get("eng"), dict) and block["eng"]:
        if language == "rus-eng":
            add_table_caption(doc, f"Продолжение таблицы {table_num}", f"Continuation of the Table {table_num}", language="rus-eng", profile=profile)
        _emit_side(block["eng"], ["Parameter name", "Parameter value"])


def render_columnar_table(
    doc: DocxDocument,
    block: dict[str, Any],
    *,
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
    table_num: str = "",
    caption_rus: str = "",
    caption_eng: str = "",
) -> None:
    def _emit_col_dict(col_dict: Any) -> None:
        if not isinstance(col_dict, dict):
            return
        headers = [k for k, v in col_dict.items() if isinstance(v, list)]
        if not headers:
            return
        n_rows = max((len(col_dict[h]) for h in headers), default=0)
        rows = [[col_dict[h][i] if i < len(col_dict[h]) else "" for h in headers] for i in range(n_rows)]
        fs = 8.0 if len(headers) >= 8 else profile.table_font_pt
        add_grid_table(doc, headers, rows, font_size=fs, profile=profile)

    if language in ("rus", "rus-eng") and isinstance(block.get("rus"), dict):
        if table_num and caption_rus:
            add_table_caption(doc, f"Таблица {table_num} – {caption_rus}", caption_eng, language=language, profile=profile)
        _emit_col_dict(block["rus"])
    if language in ("eng", "rus-eng") and isinstance(block.get("eng"), dict):
        if language == "rus-eng" and block.get("rus"):
            lbl_r = f"Продолжение таблицы {table_num}" if table_num else "Продолжение таблицы"
            lbl_e = f"Continuation of the Table {table_num}" if table_num else "Continuation of the Table"
            add_table_caption(doc, lbl_r, lbl_e, language="rus-eng", profile=profile)
        _emit_col_dict(block["eng"])


def render_dict_list_table(
    doc: DocxDocument,
    block: dict[str, Any],
    *,
    columns: list[tuple[str, str, str, float]],
    language: str = "rus-eng",
    profile: MasterStyleProfile = BASE_PROFILE,
    table_num: str = "",
    caption_rus: str = "",
    caption_eng: str = "",
) -> None:
    def _emit(rows_raw: Any, side_idx: int) -> None:
        if not isinstance(rows_raw, list) or not rows_raw:
            return
        hdrs = [c[side_idx] for c in columns]
        widths = [c[3] for c in columns]
        rows = [[r.get(c[0], "") if isinstance(r, dict) else "" for c in columns] for r in rows_raw]
        add_grid_table(doc, hdrs, rows, widths, profile=profile)

    if language in ("rus", "rus-eng") and block.get("rus"):
        if table_num and caption_rus:
            add_table_caption(doc, f"Таблица {table_num} – {caption_rus}", caption_eng, language=language, profile=profile)
        _emit(block.get("rus"), 1)
    if language in ("eng", "rus-eng") and block.get("eng"):
        if language == "rus-eng" and block.get("rus"):
            lbl_r = f"Продолжение таблицы {table_num}" if table_num else "Продолжение таблицы"
            lbl_e = f"Continuation of the Table {table_num}" if table_num else "Continuation of the Table"
            add_table_caption(doc, lbl_r, lbl_e, language="rus-eng", profile=profile)
        _emit(block.get("eng"), 2)


def _is_bi_prose_node(val: Any) -> bool:
    if not isinstance(val, dict) or val.get("has_data") is False:
        return False
    if not (set(val.keys()) <= {"rus", "eng", "has_data"} and ("rus" in val or "eng" in val)):
        return False
    rv, ev = val.get("rus"), val.get("eng")
    if isinstance(rv, str) or isinstance(ev, str):
        return True
    if isinstance(rv, list) and (not rv or isinstance(rv[0], str)):
        return True
    return False


def _extract_bi_lines(val: dict[str, Any]) -> tuple[list[str], list[str]]:
    rv, ev = val.get("rus"), val.get("eng")
    if isinstance(rv, list) or isinstance(ev, list):
        return (
            [f"– {x}" for x in (rv or []) if str(x or "").strip()],
            [f"– {x}" for x in (ev or []) if str(x or "").strip()],
        )
    return ([str(rv).strip()] if rv else []), ([str(ev).strip()] if ev else [])


def render_structured_value(
    doc: DocxDocument,
    value: Any,
    *,
    language: str = "rus-eng",
    section_key: str = "",
    field_titles: dict[tuple[str, str], tuple[str, str]] | None = None,
    profile: MasterStyleProfile = BASE_PROFILE,
    depth: int = 0,
) -> None:
    """
    Рендерит поддерево ЭД/РД с группировкой последовательных текстовых подразделов в единую
    2-колоночную таблицу ('Point' + 'Normal') и оформлением таблиц по профилю шаблона.
    """
    if is_empty_val(value):
        return
    if isinstance(value, str):
        add_bilingual_text(doc, value, "", language="rus", profile=profile)
        return
    if isinstance(value, dict):
        if value.get("has_data") is False:
            return
        if _is_bi_prose_node(value):
            lr, le = _extract_bi_lines(value)
            add_bilingual_clauses_block(doc, [("", "", lr, le)], language=language, profile=profile)
            return

        if set(value.keys()) <= {"rus", "eng", "has_data"} and ("rus" in value or "eng" in value):
            rv, ev = value.get("rus"), value.get("eng")
            if isinstance(rv, list) and rv and isinstance(rv[0], dict):
                keys = list(rv[0].keys())
                cols = [(k, k, k, round(profile.table_width_cm / max(1, len(keys)), 2)) for k in keys]
                render_dict_list_table(doc, value, columns=cols, language=language, profile=profile)
                return
            if isinstance(rv, list) and rv and isinstance(rv[0], list):
                if language in ("rus", "rus-eng") and len(rv) >= 1:
                    add_grid_table(doc, [str(x) for x in rv[0]], rv[1:], profile=profile)
                if language in ("eng", "rus-eng") and isinstance(ev, list) and len(ev) >= 1:
                    add_grid_table(doc, [str(x) for x in ev[0]], ev[1:], profile=profile)
                return
            if isinstance(rv, dict):
                if all(isinstance(v, dict) for v in rv.values()) and rv:
                    render_grouped_kv(doc, value, language=language, profile=profile)
                    return
                if all(isinstance(v, list) for v in rv.values()) and rv:
                    render_columnar_table(doc, value, language=language, profile=profile)
                    return
                rus_lines = [f"{k}: {v}" for k, v in rv.items() if v not in (None, "", [])]
                eng_lines = [f"{k}: {v}" for k, v in (ev or {}).items() if v not in (None, "", [])] if isinstance(ev, dict) else []
                add_bilingual_clauses_block(doc, [("", "", rus_lines, eng_lines)], language=language, profile=profile)
                return

        if depth < 4:
            ft_map = field_titles or {}
            prose_batch: list[tuple[str, str, list[str], list[str]]] = []

            def _flush_prose() -> None:
                if prose_batch:
                    add_bilingual_clauses_block(doc, prose_batch, language=language, profile=profile)
                    prose_batch.clear()

            for k, v in value.items():
                if is_internal_key(k) or is_empty_val(v):
                    continue
                t_rus, t_eng = ft_map.get((section_key, k), (k.replace("_", " ").capitalize(), ""))
                if _is_bi_prose_node(v):
                    lr, le = _extract_bi_lines(v)
                    prose_batch.append((t_rus, t_eng, lr, le))
                elif isinstance(v, (dict, list)):
                    _flush_prose()
                    add_sub_heading(doc, t_rus, t_eng, language=language, profile=profile)
                    render_structured_value(
                        doc, v, language=language, section_key=section_key,
                        field_titles=ft_map, profile=profile, depth=depth + 1,
                    )
                elif isinstance(v, str):
                    prose_batch.append((t_rus, t_eng, [v], []))
            _flush_prose()
