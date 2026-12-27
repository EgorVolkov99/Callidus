from __future__ import annotations

import logging
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

logger = logging.getLogger("callidus")


class BaseTableFactory:
    """
    Фабрика для безопасной генерации таблиц Word.
    Гарантирует соблюдение спецификации OOXML.
    """

    def __init__(self, tpl, master_name="base"):
        self.tpl = tpl
        self.master_name = master_name

        if self.tpl.docx is None:
            self.tpl.init_docx()

        # Задаем правила шрифтов в зависимости от титульника
        if self.master_name == "nikimt":
            self.font_name = 'Times New Roman'
            self.font_size = Pt(12)
        else:
            self.font_name = 'Times New Roman'
            self.font_size = Pt(11)

    def _create_stub(self):
        return self.tpl.new_subdoc()

    def _extract_headers_and_rows(self, data: dict):
        """Умный извлекатель: понимает и сырой JSON, и данные из адаптера."""
        if not data:
            return [], []

        # Если адаптер уже превратил словарь в формат {"headers": [...], "rows": [...]}
        if "headers" in data and "rows" in data and isinstance(data["headers"], list):
            return data["headers"], data["rows"]

        # Если пришел оригинальный JSON (словарь колонок)
        keys = [k for k, v in data.items() if isinstance(v, list)]
        if not keys:
            return [], []

        num_rows = len(data[keys[0]])
        rows_data = []
        for r in range(num_rows):
            row = [str(data[k][r]) if r < len(data[k]) else "" for k in keys]
            rows_data.append(row)

        return keys, rows_data

    # ==========================================
    # БЕЗОПАСНЫЕ ФОРМАТТЕРЫ ЯЧЕЕК (OOXML)
    # ==========================================
    def _set_table_full_width(self, table):
        tblPr = table._tbl.tblPr
        tblW = OxmlElement('w:tblW')
        tblW.set(qn('w:w'), '5000')
        tblW.set(qn('w:type'), 'pct')

        existing_tblW = tblPr.find(qn('w:tblW'))
        if existing_tblW is not None:
            tblPr.remove(existing_tblW)

        tblPr.append(tblW)

    def _insert_in_tcPr(self, tcPr, element):
        tags = [
            'w:cnfStyle', 'w:tcW', 'w:gridSpan', 'w:hMerge', 'w:vMerge',
            'w:tcBorders', 'w:shd', 'w:noWrap', 'w:tcMar', 'w:textDirection',
            'w:tcFitText', 'w:vAlign', 'w:hideMark', 'w:headers', 'w:cellIns',
            'w:cellDel', 'w:cellMerge', 'w:tcPrChange'
        ]
        tag_order = {qn(tag): i for i, tag in enumerate(tags)}
        element_tag = element.tag

        existing = tcPr.find(element_tag)
        if existing is not None:
            tcPr.remove(existing)

        if element_tag not in tag_order:
            tcPr.append(element)
            return

        for i, child in enumerate(tcPr):
            if child.tag in tag_order and tag_order[child.tag] > tag_order[element_tag]:
                tcPr.insert(i, element)
                return
        tcPr.append(element)

    def _format_cell(self, cell, text: str, is_header=False, align="center", bg_color=None, direction=None,
                     bottom_border=None):
        cell.text = ""
        p = cell.paragraphs[0]
        p.alignment = getattr(WD_ALIGN_PARAGRAPH, align.upper(), WD_ALIGN_PARAGRAPH.CENTER)
        fmt = p.paragraph_format
        fmt.first_line_indent = Cm(0)
        fmt.left_indent = Cm(0)
        fmt.right_indent = Cm(0)
        fmt.space_before = Pt(3)
        fmt.space_after = Pt(3)
        fmt.line_spacing = 1

        r = p.add_run(text)
        r.font.name = self.font_name
        r.font.size = self.font_size
        if is_header:
            r.bold = True

        tcPr = cell._tc.get_or_add_tcPr()

        if bg_color:
            shd = OxmlElement('w:shd')
            shd.set(qn('w:val'), 'clear')
            shd.set(qn('w:color'), 'auto')
            shd.set(qn('w:fill'), bg_color)
            self._insert_in_tcPr(tcPr, shd)

        if direction:
            textDirection = OxmlElement('w:textDirection')
            textDirection.set(qn('w:val'), direction)
            self._insert_in_tcPr(tcPr, textDirection)

        if bottom_border:
            tcBorders = tcPr.find(qn('w:tcBorders'))
            if tcBorders is None:
                tcBorders = OxmlElement('w:tcBorders')
                self._insert_in_tcPr(tcPr, tcBorders)
            bottom = OxmlElement('w:bottom')
            bottom.set(qn('w:val'), 'double')
            bottom.set(qn('w:sz'), str(bottom_border))
            bottom.set(qn('w:space'), '0')
            bottom.set(qn('w:color'), 'auto')
            tcBorders.append(bottom)

    def _set_repeat_header(self, row):
        trPr = row._tr.get_or_add_trPr()
        tblHeader = OxmlElement('w:tblHeader')
        tblHeader.set(qn('w:val'), "true")
        trPr.append(tblHeader)

    # ==========================================
    # 1. БАЗОВЫЕ И ГРУППИРОВАННЫЕ ТАБЛИЦЫ
    # ==========================================

    def build_generic_table(self, headers: list, rows_data: list, col_widths_cm: list | None = None,
                            table_name: str = "Generic"):
        logger.info(f"[TableFactory] Сборка: {table_name}")
        subdoc = self.tpl.new_subdoc()
        if not headers and not rows_data:
            return subdoc

        num_cols = len(headers) if headers else (len(rows_data[0]) if rows_data else 0)
        if num_cols == 0:
            return subdoc

        table = subdoc.add_table(rows=0, cols=num_cols)
        table.style = 'Table Grid'
        table.autofit = False
        self._set_table_full_width(table)

        if headers:
            hdr_row = table.add_row()
            self._set_repeat_header(hdr_row)
            for i, text in enumerate(headers):
                cell = hdr_row.cells[i]
                if col_widths_cm and i < len(col_widths_cm):
                    cell.width = Cm(col_widths_cm[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell, str(text), is_header=True, bg_color="F2F2F2", bottom_border="4")

        for item_row in rows_data:
            row = table.add_row()
            row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
            row.height = Cm(1.25)
            for i in range(num_cols):
                cell = row.cells[i]
                if col_widths_cm and i < len(col_widths_cm):
                    cell.width = Cm(col_widths_cm[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

                val = str(item_row[i]) if i < len(item_row) and item_row[i] is not None else ""
                if headers and ("Серийный номер" in headers or "Serial No" in headers) and i == 2 and not val:
                    val = "_______________"
                self._format_cell(cell, val)

        subdoc.add_paragraph("")
        return subdoc

    def build_grouped_table(self, data_dict: dict, headers: list, col_widths_cm: list | None = None,
                            table_name: str = "Grouped"):
        logger.info(f"[TableFactory] Сборка: {table_name}")
        subdoc = self.tpl.new_subdoc()
        if not data_dict:
            return subdoc

        num_cols = len(headers) if headers else 2
        table = subdoc.add_table(rows=0, cols=num_cols)
        table.style = 'Table Grid'
        table.autofit = False
        self._set_table_full_width(table)

        if not col_widths_cm:
            col_widths_cm = [10.4, 7.5]

        if headers:
            hdr_row = table.add_row()
            hdr_row.height_rule = WD_ROW_HEIGHT_RULE.EXACTLY
            hdr_row.height = Cm(1)
            self._set_repeat_header(hdr_row)
            for i, header_text in enumerate(headers):
                cell = hdr_row.cells[i]
                if i < len(col_widths_cm): cell.width = Cm(col_widths_cm[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell, str(header_text), is_header=True, bg_color="F2F2F2", bottom_border="4")

        for group_name, params in data_dict.items():
            grp_row = table.add_row()
            grp_row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
            grp_row.height = Cm(0.75)

            grp_row.cells[0].merge(grp_row.cells[-1])
            grp_cell = grp_row.cells[0]
            grp_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            self._format_cell(grp_cell, str(group_name), is_header=True, bg_color="E0E0E0")

            if isinstance(params, dict):
                for key, val in params.items():
                    param_row = table.add_row()
                    param_row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
                    param_row.height = Cm(0.75)

                    cell_left, cell_right = param_row.cells[0], param_row.cells[1]
                    if len(col_widths_cm) >= 2:
                        cell_left.width, cell_right.width = Cm(col_widths_cm[0]), Cm(col_widths_cm[1])
                    cell_left.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    cell_right.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

                    self._format_cell(cell_left, str(key), align="left")
                    self._format_cell(cell_right, str(val), align="center")

        subdoc.add_paragraph("")
        return subdoc

