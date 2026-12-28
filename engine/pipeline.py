from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict

from engine.builders.python_docx_builder import (
    BACKEND_NAME as PYDOCX_BACKEND,
    BUILDER_VERSION as PYDOCX_VERSION,
    PythonDocxBuilder,
)

logger = logging.getLogger("callidus")

LEGACY_BACKEND = "docxtpl"
LEGACY_VERSION = "1.0.0"


def resolve_word_builder_spec(render_backend: str | None) -> tuple[str, str]:
    """
    Возвращает целевую пару (builder_backend, builder_version).
    Основной зафиксированный сборщик Callidus PDM — программный PythonDocxBuilder ('python_docx', '2.2.0').
    Legacy-сборщик docxtpl ('docxtpl', '1.0.0') используется только при явном указании 'docxtpl' или 'legacy'.
    """
    raw = str(render_backend or "").strip().lower()
    if raw in ("docxtpl", "legacy"):
        return LEGACY_BACKEND, LEGACY_VERSION
    return PYDOCX_BACKEND, PYDOCX_VERSION


class DocumentPipeline:
    """Единый конвейер сборки документов (основной движок Word — PythonDocxBuilder)."""

    def __init__(self, templates_base_dir: Path, output_base_dir: Path) -> None:
        self.templates_dir = templates_base_dir
        self.output_dir = output_base_dir

    def _resolve_templates_root(self) -> Path:
        if (self.templates_dir / "ms_word").exists() or (self.templates_dir / "signatures").exists():
            return self.templates_dir
        return Path(__file__).resolve().parent.parent / "templates"

    def build_word(
        self,
        data: Dict[str, Any],
        doc_type: str,
        template_name: str,
        out_filename: str,
        *,
        builder_backend: str | None = None,
    ) -> Path:
        """Сборка Word-документа через зафиксированный движок PythonDocxBuilder (или явный docxtpl)."""
        meta = data.get("metadata") if isinstance(data.get("metadata"), dict) else {}
        backend, _ = resolve_word_builder_spec(builder_backend or meta.get("render_backend"))

        templates_root = self._resolve_templates_root()
        output_path = self.output_dir / "docx" / f"{out_filename}.docx"

        if backend == LEGACY_BACKEND:
            from engine.builders.modular_builder import ModularDocxBuilder

            builder = ModularDocxBuilder(templates_root)
            return builder.render_and_save(data, output_path)

        builder = PythonDocxBuilder(templates_root)
        return builder.render_and_save(data, output_path)

    def build_latex(self, data: Dict[str, Any], doc_type: str, template_name: str, out_filename: str) -> Path:
        """Сборка LaTeX документа."""
        from .builders.tex_builder import TexBuilder

        template_dir = self.templates_dir / doc_type / "latex"
        output_path = self.output_dir / "tex" / f"{out_filename}.tex"

        builder = TexBuilder(template_dir)
        return builder.build(template_name, data, output_path)

    def convert_to_pdf(self, source_path: Path) -> Path:
        """Автоматически определяет формат и конвертирует в PDF."""
        from .converters.docx2pdf import PdfConverter
        from .converters.tex2pdf import TexToPdfConverter

        output_pdf = self.output_dir / "pdf" / f"{source_path.stem}.pdf"

        if source_path.suffix == ".tex":
            converter = TexToPdfConverter()
        elif source_path.suffix == ".docx":
            converter = PdfConverter()
        else:
            raise ValueError("Неподдерживаемый формат для конвертации.")

        return converter.convert(source_path, output_pdf)
