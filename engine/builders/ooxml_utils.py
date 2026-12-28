from __future__ import annotations

import logging
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from docx.document import Document as DocxDocument
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt
from lxml import etree

logger = logging.getLogger("callidus")

W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
MC_NS = "http://schemas.openxmlformats.org/markup-compatibility/2006"

DEFAULT_FONT_NAME = "Times New Roman"


@dataclass
class OoxmlValidationReport:
    path: Path
    ok: bool = True
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    parts_checked: int = 0
    images_count: int = 0


def set_cell_borders(
    cell: Any,
    *,
    top: str = "single",
    bottom: str = "single",
    left: str = "single",
    right: str = "single",
    sz: str = "4",
    color: str = "000000",
) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    existing = tc_pr.find(qn("w:tcBorders"))
    if existing is not None:
        tc_pr.remove(existing)
    borders = OxmlElement("w:tcBorders")
    for side, val in (("top", top), ("left", left), ("bottom", bottom), ("right", right)):
        el = OxmlElement(f"w:{side}")
        el.set(qn("w:val"), val)
        if val != "none":
            el.set(qn("w:sz"), sz)
            el.set(qn("w:space"), "0")
            el.set(qn("w:color"), color)
        borders.append(el)
    tc_pr.append(borders)


def set_table_borders(table: Any, *, sz: str = "4", color: str = "000000", val: str = "single") -> None:
    tbl_pr = table._tbl.tblPr
    existing = tbl_pr.find(qn("w:tblBorders"))
    if existing is not None:
        tbl_pr.remove(existing)
    xml = (
        f"<w:tblBorders {nsdecls('w')}>"
        f'<w:top w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:left w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:bottom w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:right w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideH w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f'<w:insideV w:val="{val}" w:sz="{sz}" w:space="0" w:color="{color}"/>'
        f"</w:tblBorders>"
    )
    tbl_pr.append(parse_xml(xml))


def set_cell_shading(cell: Any, fill_hex: str) -> None:
    tc_pr = cell._tc.get_or_add_tcPr()
    existing = tc_pr.find(qn("w:shd"))
    if existing is not None:
        tc_pr.remove(existing)
    shd = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{fill_hex}"/>')
    tc_pr.append(shd)


def set_cell_margins(cell: Any, *, top: int = 45, bottom: int = 45, left: int = 80, right: int = 80) -> None:
    """Устанавливает внутренние отступы ячейки в dxa (1 pt = 20 dxa)."""
    tc_pr = cell._tc.get_or_add_tcPr()
    existing = tc_pr.find(qn("w:tcMar"))
    if existing is not None:
        tc_pr.remove(existing)
    mar = OxmlElement("w:tcMar")
    for side, val in (("top", top), ("bottom", bottom), ("left", left), ("right", right)):
        node = OxmlElement(f"w:{side}")
        node.set(qn("w:w"), str(val))
        node.set(qn("w:type"), "dxa")
        mar.append(node)
    tc_pr.append(mar)


def set_table_fixed_widths(table: Any, col_widths_cm: list[float]) -> None:
    """Фиксирует ширину колонок таблицы (w:tblLayout fixed + tblGrid + tcW)."""
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    tbl_pr = table._tbl.tblPr
    layout = tbl_pr.find(qn("w:tblLayout"))
    if layout is not None:
        tbl_pr.remove(layout)
    tbl_pr.append(parse_xml(f'<w:tblLayout {nsdecls("w")} w:type="fixed"/>'))

    total_dxa = int(round(sum(col_widths_cm) * 566.929))
    tbl_w = tbl_pr.find(qn("w:tblW"))
    if tbl_w is not None:
        tbl_pr.remove(tbl_w)
    tbl_pr.append(parse_xml(f'<w:tblW {nsdecls("w")} w:w="{total_dxa}" w:type="dxa"/>'))

    for row in table.rows:
        for idx, width_cm in enumerate(col_widths_cm):
            if idx < len(row.cells):
                row.cells[idx].width = Cm(width_cm)


def set_row_repeat_header(row: Any) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:tblHeader")) is None:
        tr_pr.append(OxmlElement("w:tblHeader"))


def set_row_cant_split(row: Any) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    if tr_pr.find(qn("w:cantSplit")) is None:
        tr_pr.append(OxmlElement("w:cantSplit"))


def set_row_height(row: Any, height_cm: float, *, exact: bool = False) -> None:
    tr_pr = row._tr.get_or_add_trPr()
    existing = tr_pr.find(qn("w:trHeight"))
    if existing is not None:
        tr_pr.remove(existing)
    el = OxmlElement("w:trHeight")
    el.set(qn("w:val"), str(int(round(height_cm * 566.929))))
    el.set(qn("w:hRule"), "exact" if exact else "atLeast")
    tr_pr.append(el)


def write_cell_text(
    cell: Any,
    text: str,
    *,
    bold: bool = False,
    italic: bool = False,
    font_size: float = 9.0,
    align: WD_ALIGN_PARAGRAPH = WD_ALIGN_PARAGRAPH.LEFT,
    v_align: WD_ALIGN_VERTICAL = WD_ALIGN_VERTICAL.CENTER,
    font_name: str = DEFAULT_FONT_NAME,
    space_before: float = 0.0,
    space_after: float = 0.0,
) -> Any:
    cell.vertical_alignment = v_align
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(space_before)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.05
    run = p.add_run(str(text or ""))
    run.bold = bold
    run.italic = italic
    run.font.name = font_name
    run.font.size = Pt(font_size)
    return p


def append_word_field(
    paragraph: Any,
    instruction: str,
    *,
    placeholder: str = "1",
    font_size: float = 9.0,
    bold: bool = False,
    font_name: str = DEFAULT_FONT_NAME,
) -> None:
    """Добавляет динамическое поле Word (PAGE, NUMPAGES, TOC) без legacy-разметки."""
    r_begin = paragraph.add_run()
    r_begin.font.name = font_name
    r_begin.font.size = Pt(font_size)
    r_begin.bold = bold
    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    r_begin._r.append(fld_begin)

    r_instr = paragraph.add_run()
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = f" {instruction.strip()} "
    r_instr._r.append(instr)

    r_sep = paragraph.add_run()
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")
    r_sep._r.append(fld_sep)

    r_val = paragraph.add_run(placeholder)
    r_val.font.name = font_name
    r_val.font.size = Pt(font_size)
    r_val.bold = bold

    r_end = paragraph.add_run()
    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r_end._r.append(fld_end)


def resolve_signature_path(
    templates_dir: Path,
    explicit_filename: str | None,
    fallback_name: str | None,
) -> Path | None:
    """Ищет PNG-подпись в templates/signatures (регистронезависимо)."""
    sig_dir = templates_dir / "signatures"
    if not sig_dir.exists():
        return None
    candidates: list[str] = []
    if explicit_filename:
        raw = str(explicit_filename).strip()
        if raw:
            candidates.append(raw)
            if not raw.lower().endswith(".png"):
                candidates.append(f"{raw}.png")
    if fallback_name:
        clean = str(fallback_name).strip().split()[0]
        if clean:
            candidates.append(f"{clean}.png")

    for cand in candidates:
        direct = sig_dir / cand
        if direct.exists():
            return direct
    lower_map = {f.name.lower(): f for f in sig_dir.glob("*.png") if not f.name.startswith("~$")}
    for cand in candidates:
        hit = lower_map.get(cand.lower())
        if hit:
            return hit
    return None


def insert_signature_in_cell(cell: Any, img_path: Path | None, *, width_cm: float = 1.0) -> bool:
    """Вставляет PNG-подпись в ячейку через нативный python-docx run.add_picture."""
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    p = cell.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(0)
    if img_path is None or not img_path.exists():
        return False
    try:
        run = p.add_run()
        run.add_picture(str(img_path), width=Cm(width_cm))
        return True
    except Exception as exc:
        logger.warning(f"[PythonDocxBuilder] Не удалось вставить подпись {img_path.name}: {exc}")
        return False


def ensure_unique_drawing_ids(doc: DocxDocument) -> None:
    """Гарантирует уникальность docPr/@id и cNvPr/@id в основном документе и всех колонтитулах."""
    parts = [doc.part]
    seen_ids: set[int] = {id(doc.part)}
    for rel in list(doc.part.rels.values()):
        rtype = str(rel.reltype)
        if ("header" in rtype or "footer" in rtype) and id(rel.target_part) not in seen_ids:
            seen_ids.add(id(rel.target_part))
            parts.append(rel.target_part)

    next_id = 100
    for part in parts:
        used: set[str] = set()
        for el in part._element.iter():
            tag = str(el.tag)
            local = tag.rsplit("}", 1)[-1] if "}" in tag else tag
            if local in ("docPr", "cNvPr"):
                cur_id = el.get("id")
                if not cur_id or cur_id in used:
                    while str(next_id) in used:
                        next_id += 1
                    el.set("id", str(next_id))
                    used.add(str(next_id))
                    next_id += 1
                else:
                    used.add(cur_id)


def validate_docx_ooxml(docx_path: Path) -> OoxmlValidationReport:
    """
    Проверяет собранный DOCX на критические дефекты OOXML, вызывающие wdFileCorrupted в MS Word COM:
    1. Запрет вложенных <w:drawing> внутри <w:drawing>.
    2. Запрет <w:drawing> внутри <mc:Fallback>.
    3. Отсутствие висячих r:embed / r:id в document.xml и header*/footer*.xml.
    4. Уникальность docPr/@id и cNvPr/@id внутри каждой XML-части.
    """
    report = OoxmlValidationReport(path=docx_path)
    if not docx_path.exists():
        report.ok = False
        report.errors.append(f"Файл не найден: {docx_path}")
        return report

    with zipfile.ZipFile(docx_path, "r") as zf:
        names = set(zf.namelist())
        report.images_count = sum(1 for n in names if n.startswith("word/media/"))

        xml_parts = sorted(
            n for n in names
            if n == "word/document.xml"
            or (n.startswith("word/header") and n.endswith(".xml"))
            or (n.startswith("word/footer") and n.endswith(".xml"))
        )

        for part_name in xml_parts:
            report.parts_checked += 1
            root = etree.fromstring(zf.read(part_name))

            # 1. Вложенные w:drawing
            for drw in root.findall(f".//{{{W_NS}}}drawing"):
                if drw.find(f".//{{{W_NS}}}drawing") is not None:
                    report.errors.append(f"{part_name}: обнаружен вложенный <w:drawing>.")

            # 2. w:drawing внутри mc:Fallback
            for fb in root.findall(f".//{{{MC_NS}}}Fallback"):
                if fb.find(f".//{{{W_NS}}}drawing") is not None:
                    report.errors.append(f"{part_name}: обнаружен <w:drawing> внутри <mc:Fallback>.")

            # 3. Уникальность docPr / cNvPr id
            seen_ids: set[str] = set()
            for el in root.iter():
                local = el.tag.rsplit("}", 1)[-1] if "}" in str(el.tag) else str(el.tag)
                if local in ("docPr", "cNvPr"):
                    cid = el.get("id")
                    if cid in seen_ids:
                        report.errors.append(f"{part_name}: дублирующийся {local}/@id={cid}.")
                    elif cid:
                        seen_ids.add(cid)

            # 4. Валидность r:embed относительно .rels части
            rels_name = f"word/_rels/{Path(part_name).name}.rels"
            valid_rids: set[str] = set()
            if rels_name in names:
                rels_root = etree.fromstring(zf.read(rels_name))
                for rel_el in rels_root:
                    rid = rel_el.get("Id")
                    if rid:
                        valid_rids.add(rid)

            embed_attr = f"{{{R_NS}}}embed"
            for el in root.iter():
                rid = el.get(embed_attr)
                if rid and rid not in valid_rids:
                    report.errors.append(f"{part_name}: битая ссылка r:embed={rid} (отсутствует в {rels_name}).")

    report.ok = len(report.errors) == 0
    return report
