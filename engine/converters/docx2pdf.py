from __future__ import annotations

import logging
from pathlib import Path
import pythoncom
import win32com.client

logger = logging.getLogger("callidus")


class WordComSession:
    """
    Держит один невидимый процесс WINWORD.EXE на серию конвертаций
    и периодически перезапускает его, чтобы не накапливать утечки памяти Office.
    """

    def __init__(self, restart_every: int = 30) -> None:
        self.restart_every = max(1, restart_every)
        self._word = None
        self._processed = 0
        self._com_initialized = False

    def __enter__(self) -> "WordComSession":
        pythoncom.CoInitialize()
        self._com_initialized = True
        self._start_word()
        return self

    def __exit__(self, exc_type, exc_val, exc_tb) -> None:
        self._quit_word()
        if self._com_initialized:
            pythoncom.CoUninitialize()
            self._com_initialized = False

    def _start_word(self) -> None:
        self._word = win32com.client.DispatchEx("Word.Application")
        self._word.Visible = False
        self._word.DisplayAlerts = 0  # wdAlertsNone
        self._processed = 0

    def _quit_word(self) -> None:
        if self._word is not None:
            try:
                self._word.Quit()
            except Exception as e:
                logger.warning(f"[WordComSession] Ошибка при закрытии Word: {e}")
            finally:
                self._word = None

    def _ensure_word(self) -> None:
        if self._word is None or self._processed >= self.restart_every:
            self._quit_word()
            self._start_word()

    def update_and_export_pdf(
        self,
        source_docx: Path,
        output_pdf: Path | None = None,
    ) -> int:
        """
        Открывает DOCX, обновляет поля (включая колонтитулы) и оглавление,
        пересохраняет DOCX и (если задан output_pdf) экспортирует PDF.
        Возвращает количество страниц документа.
        """
        self._ensure_word()
        doc = None
        try:
            doc = self._word.Documents.Open(str(source_docx.resolve()))

            # 1. Обновляем поля в основном теле и колонтитулах
            doc.Fields.Update()
            for section in doc.Sections:
                for idx in (1, 2, 3):  # Primary, FirstPage, EvenPages
                    section.Headers(idx).Range.Fields.Update()
                    section.Footers(idx).Range.Fields.Update()

            # 2. Обновляем оглавление (TOC)
            if doc.TablesOfContents.Count > 0:
                for toc in doc.TablesOfContents:
                    toc.Update()

            # 3. Вычисляем итоговое число страниц (wdStatisticPages = 2)
            doc.Repaginate()
            page_count = int(doc.ComputeStatistics(2))

            # Сохраняем обновленный DOCX
            doc.Save()

            # Экспортируем PDF (wdFormatPDF = 17)
            if output_pdf is not None:
                output_pdf.parent.mkdir(parents=True, exist_ok=True)
                doc.SaveAs(str(output_pdf.resolve()), FileFormat=17)

            self._processed += 1
            return page_count

        except Exception:
            # При сбое COM перезапускаем процесс перед следующим файлом
            self._quit_word()
            raise
        finally:
            if doc is not None:
                try:
                    doc.Close(SaveChanges=0)
                except Exception:
                    pass


class PdfConverter:
    """Обратная совместимость для одиночной конвертации через pipeline.convert_to_pdf()."""

    def convert(self, source_path: Path, output_pdf: Path) -> Path:
        with WordComSession(restart_every=1) as session:
            session.update_and_export_pdf(source_path, output_pdf)
        return output_pdf