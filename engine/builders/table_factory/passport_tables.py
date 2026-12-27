from __future__ import annotations

import logging
from docx.shared import Pt, Cm
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_CELL_VERTICAL_ALIGNMENT, WD_ROW_HEIGHT_RULE
from docx.oxml import OxmlElement
from docx.oxml.ns import qn

logger = logging.getLogger("callidus")


class PassportTablesMixin:
    """Таблицы паспорта (basic_info, ПСИ, материалы ТБ1, сварка ТБ2, арматура ТБ3)."""

    def build_basic_info_table(self, items: list):
        subdoc = self.tpl.new_subdoc()
        if not items:
            return subdoc

        table = subdoc.add_table(rows=0, cols=2)
        table.style = 'Table Grid'
        table.autofit = False
        self._set_table_full_width(table)

        for item in items:
            row = table.add_row()
            row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
            row.height = Cm(1)

            cell_left, cell_right = row.cells[0], row.cells[1]
            cell_left.width = Cm(7.5)
            cell_right.width = Cm(10.4)

            cell_left.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            cell_right.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER

            self._format_cell(cell_left, str(item.get('name', '')), is_header=True, align="left", bg_color="F2F2F2")
            self._format_cell(cell_right, str(item.get('value', '')), align="left")

        subdoc.add_paragraph("")
        return subdoc

    def build_approval_tests_table(self, test_data: list, unit_info: dict, has_extra: bool, is_eng=False):
        subdoc = self.tpl.new_subdoc()
        if not test_data: return subdoc

        cols = [
            {"hdr": "Name and designation" if is_eng else "Наименование и обозначение", "key": "stamp", "width": Cm(3.6)}]
        if has_extra:
            cols.extend([
                {"hdr": "Type of test" if is_eng else "Вид испытаний", "key": "test_type", "width": Cm(5.2)},
                {"hdr": "Test medium" if is_eng else "Среда испытательная", "key": "medium", "width": Cm(3)},
                {"hdr": "Test pressure, MPa" if is_eng else "Давление, МПа", "key": "pressure", "width": Cm(3)},
                {"hdr": "Test temperature, °C" if is_eng else "Температура, °C", "key": "temperature", "width": Cm(3)},
                {
                    "hdr": "Test results according to documentation actual:" if is_eng else "Результаты испытаний по документации фактические:",
                    "key": "result", "width": Cm(8.5)}
            ])
        else:
            cols.extend([
                {"hdr": "Type of test" if is_eng else "Вид испытаний", "key": "test_type", "width": Cm(11.8)},
                {
                    "hdr": "Test results:\naccording to documentation | actual:" if is_eng else "Результаты испытаний:\nпо документации | фактические:",
                    "key": "result", "width": Cm(11.7)}
            ])

        table = subdoc.add_table(rows=0, cols=len(cols))
        table.style = 'Table Grid'
        table.autofit = False
        self._set_table_full_width(table)

        hdr_row = table.add_row()
        self._set_repeat_header(hdr_row)
        for i, col in enumerate(cols):
            cell = hdr_row.cells[i]
            cell.width = col["width"]
            cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            self._format_cell(cell, col["hdr"], is_header=True, bg_color="F2F2F2", bottom_border="4")

        for data_item in test_data:
            row = table.add_row()
            row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
            row.height = Cm(3)
            for i, col in enumerate(cols):
                cell = row.cells[i]
                cell.width = col["width"]
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                key = col["key"]
                if key == "stamp":
                    pass
                elif key == "result":
                    self._format_cell(cell,
                                      str(data_item.get(key) or '') + "\n__________________________________\n\n",
                                      align="left")
                else:
                    val = str(data_item.get(key) or '-')
                    if not val or val == 'None': val = '-'
                    self._format_cell(cell, val)

        if len(test_data) > 0:
            start_cell = table.cell(1, 0)
            end_cell = table.cell(len(test_data), 0)
            if start_cell != end_cell:
                start_cell.merge(end_cell)

            start_cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
            prod_name = unit_info.get("product_name_eng" if is_eng else "product_name_rus", "")
            brand = unit_info.get("product_brand", "")
            model = unit_info.get("product_model", "")
            protocol = "Approval test protocol\nNo. _________ dated _________" if is_eng else "Протокол приёмо-сдаточных испытаний\n№ _________ от _________"

            text = f"{prod_name} \n{brand} {model}\n{protocol}"
            self._format_cell(start_cell, text, direction='btLr')

        subdoc.add_paragraph("")
        return subdoc

    # ==========================================
    # 2. УНИКАЛЬНЫЕ ТАБЛИЦЫ РАЗДЕЛА MAIN PARTS
    # ==========================================

    def build_materials_table(self, data: dict, is_eng: bool = False):
        """Таблица ТБ1: Сведения о материалах."""
        logger.info(f"[TableFactory] Сборка: materials (is_eng={is_eng})")
        subdoc = self.tpl.new_subdoc()

        headers, rows_data = self._extract_headers_and_rows(data)
        if not headers:
            return subdoc

        num_cols = len(headers)
        col_widths = [3.0, 3.0, 1.2, 2.5, 1.8, 1.8]
        if num_cols > 6:
            col_widths.extend([0.8] * (num_cols - 6))

        try:
            table = subdoc.add_table(rows=0, cols=num_cols)
            table.style = 'Table Grid'
            table.autofit = False
            self._set_table_full_width(table)

            # Шапка
            hdr_row = table.add_row()
            self._set_repeat_header(hdr_row)
            for i, text in enumerate(headers):
                cell = hdr_row.cells[i]
                if i < len(col_widths): cell.width = Cm(col_widths[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                direction = "btLr" if i >= 6 else None
                self._format_cell(cell, text, is_header=True, bg_color="F2F2F2", bottom_border="4", direction=direction)

            # Нумерация колонок
            num_row = table.add_row()
            self._set_repeat_header(num_row)
            for i in range(num_cols):
                cell = num_row.cells[i]
                if i < len(col_widths): cell.width = Cm(col_widths[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell, str(i + 1), is_header=True, bg_color="E0E0E0", bottom_border="4")

            # Данные
            for item_row in rows_data:
                row = table.add_row()
                row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
                row.height = Cm(0.75)
                for i in range(num_cols):
                    cell = row.cells[i]
                    if i < len(col_widths): cell.width = Cm(col_widths[i])
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    val = str(item_row[i]) if i < len(item_row) else ""
                    self._format_cell(cell, val)

            subdoc.add_paragraph("")
        except Exception as e:
            logger.error(f"[TableFactory] Ошибка в materials: {e}")

        return subdoc

    def build_welds_table(self, data: dict, is_eng: bool = False):
        """Таблица ТБ2: Сварные швы."""
        logger.info(f"[TableFactory] Сборка: welds (is_eng={is_eng})")
        subdoc = self.tpl.new_subdoc()

        headers, rows_data = self._extract_headers_and_rows(data)
        if not headers:
            return subdoc

        try:
            # --- ЧАСТЬ 1 ---
            headers1 = headers[:11]
            num_cols1 = len(headers1)
            col_widths1 = [1.2, 3.0, 1.5, 1.2, 2.5, 2.5, 2.0, 2.0, 2.0, 2.0, 2.0][:num_cols1]

            table1 = subdoc.add_table(rows=0, cols=num_cols1)
            table1.style = 'Table Grid'
            table1.autofit = False
            self._set_table_full_width(table1)

            hdr_row1 = table1.add_row()
            self._set_repeat_header(hdr_row1)
            for i, text in enumerate(headers1):
                cell = hdr_row1.cells[i]
                if i < len(col_widths1): cell.width = Cm(col_widths1[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell, text, is_header=True, bg_color="F2F2F2", bottom_border="4")

            num_row1 = table1.add_row()
            self._set_repeat_header(num_row1)
            for i in range(num_cols1):
                cell = num_row1.cells[i]
                if i < len(col_widths1): cell.width = Cm(col_widths1[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell, str(i + 1), is_header=True, bg_color="E0E0E0", bottom_border="4")

            for item_row in rows_data:
                row = table1.add_row()
                row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
                row.height = Cm(0.75)
                for i in range(num_cols1):
                    cell = row.cells[i]
                    if i < len(col_widths1): cell.width = Cm(col_widths1[i])
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    val = str(item_row[i]) if i < len(item_row) else ""
                    self._format_cell(cell, val)

            # --- ЧАСТЬ 2 ---
            if len(headers) > 11:
                text_continue = "Продолжение таблицы / Continuation of the table" if is_eng else "Продолжение таблицы"
                p = subdoc.add_paragraph(text_continue)
                p.paragraph_format.space_before = Pt(12)
                p.paragraph_format.space_after = Pt(6)
                p.paragraph_format.keep_with_next = True

                headers2 = [headers[0]] + headers[11:]
                num_cols2 = len(headers2)
                col_widths2 = [1.2] + [0.8] * (num_cols2 - 1)

                table2 = subdoc.add_table(rows=0, cols=num_cols2)
                table2.style = 'Table Grid'
                table2.autofit = False
                self._set_table_full_width(table2)

                hdr_row2 = table2.add_row()
                self._set_repeat_header(hdr_row2)
                for i, text in enumerate(headers2):
                    cell = hdr_row2.cells[i]
                    if i < len(col_widths2): cell.width = Cm(col_widths2[i])
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    direction = "btLr" if i > 0 else None
                    self._format_cell(cell, text, is_header=True, bg_color="F2F2F2", bottom_border="4",
                                      direction=direction)

                num_row2 = table2.add_row()
                self._set_repeat_header(num_row2)

                cell_0 = num_row2.cells[0]
                if 0 < len(col_widths2): cell_0.width = Cm(col_widths2[0])
                cell_0.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell_0, "1", is_header=True, bg_color="E0E0E0", bottom_border="4")

                for i in range(1, num_cols2):
                    cell = num_row2.cells[i]
                    if i < len(col_widths2): cell.width = Cm(col_widths2[i])
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    self._format_cell(cell, str(11 + i), is_header=True, bg_color="E0E0E0", bottom_border="4")

                for item_row in rows_data:
                    row = table2.add_row()
                    row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
                    row.height = Cm(0.75)

                    cell_0 = row.cells[0]
                    if 0 < len(col_widths2): cell_0.width = Cm(col_widths2[0])
                    cell_0.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    val_0 = str(item_row[0]) if 0 < len(item_row) else ""
                    self._format_cell(cell_0, val_0)

                    for c in range(1, num_cols2):
                        cell = row.cells[c]
                        if c < len(col_widths2): cell.width = Cm(col_widths2[c])
                        cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                        val = str(item_row[11 + c - 1]) if (11 + c - 1) < len(item_row) else ""
                        self._format_cell(cell, val)

            subdoc.add_paragraph("")
        except Exception as e:
            logger.error(f"[TableFactory] Ошибка в welds: {e}")

        return subdoc

    def build_valves_table(self, data: dict, is_eng: bool = False):
        """Таблица ТБ3: Арматура и КИП."""
        logger.info(f"[TableFactory] Сборка: valves (is_eng={is_eng})")
        subdoc = self.tpl.new_subdoc()

        headers, rows_data = self._extract_headers_and_rows(data)
        if not headers:
            return subdoc

        num_cols = len(headers)
        col_widths = [3.0, 3.0, 1.5, 2.0, 1.5, 2.0, 2.0, 2.0, 2.0, 2.0][:num_cols]

        try:
            table = subdoc.add_table(rows=0, cols=num_cols)
            table.style = 'Table Grid'
            table.autofit = False
            self._set_table_full_width(table)

            hdr_row = table.add_row()
            self._set_repeat_header(hdr_row)
            for i, text in enumerate(headers):
                cell = hdr_row.cells[i]
                if i < len(col_widths): cell.width = Cm(col_widths[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell, text, is_header=True, bg_color="F2F2F2", bottom_border="4")

            num_row = table.add_row()
            self._set_repeat_header(num_row)
            for i in range(num_cols):
                cell = num_row.cells[i]
                if i < len(col_widths): cell.width = Cm(col_widths[i])
                cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                self._format_cell(cell, str(i + 1), is_header=True, bg_color="E0E0E0", bottom_border="4")

            for item_row in rows_data:
                row = table.add_row()
                row.height_rule = WD_ROW_HEIGHT_RULE.AT_LEAST
                row.height = Cm(0.75)
                for i in range(num_cols):
                    cell = row.cells[i]
                    if i < len(col_widths): cell.width = Cm(col_widths[i])
                    cell.vertical_alignment = WD_CELL_VERTICAL_ALIGNMENT.CENTER
                    val = str(item_row[i]) if i < len(item_row) else ""
                    self._format_cell(cell, val)

            subdoc.add_paragraph("")
        except Exception as e:
            logger.error(f"[TableFactory] Ошибка в valves: {e}")

        return subdoc

