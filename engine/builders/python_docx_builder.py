from __future__ import annotations

import logging
from pathlib import Path
from typing import Any

from docx import Document as create_docx

from engine.builders.eskd_stamps import (
    build_eskd_headers_and_footers,
    build_title_page,
    configure_eskd_page_setup,
)
from engine.builders.master_template_engine import (
    load_and_render_master_template,
    resolve_master_template_path,
)
from engine.builders.ooxml_utils import (
    append_word_field,
    ensure_unique_drawing_ids,
    validate_docx_ooxml,
)
from engine.builders.pydocx_tables import (
    add_section_heading,
    add_sub_heading,
    load_doc_schema_titles,
    render_basic_info,
    render_columnar_table,
    render_dict_list_table,
    render_grouped_kv,
    render_structured_value,
)
from engine.builders.style_profiles import (
    MasterStyleProfile,
    append_template_revision_sheet,
    apply_paragraph_style_id,
    resolve_style_profile,
)

logger = logging.getLogger("callidus")

BACKEND_NAME = "python_docx"
BUILDER_VERSION = "2.2.0"

_SKIP_TOP_KEYS = frozenset({
    "metadata",
    "company",
    "unit",
    "contents",
    "revision_sheet",
    "revision_history",
    "ve",
    "repair_docs",
    "zik_repair",
    "zk_repair",
    "mk_repair",
    "warranties",
    "preservation",
    "packing",
    "deviations",
    "conclusion",
    "disposal",
})

_LIST_4COL = [
    ("designation", "Обозначение", "Designation", 4.3),
    ("name", "Наименование", "Description", 7.38),
    ("quantity", "Кол-во", "Qty", 2.1),
    ("note", "Примечание", "Note", 4.1),
]
_RATE_4COL = [
    ("designation", "Обозначение", "Designation", 4.3),
    ("name", "Наименование", "Description", 7.38),
    ("rate", "Норма расхода", "Rate", 2.3),
    ("note", "Примечание", "Note", 3.9),
]


class PythonDocxBuilder:
    """
    Программный сборщик DOCX (v2.2.0) с точным соответствием мастер-шаблонам (base_* / nikimt_*):
    - использует встроенные стили мастер-шаблона (Title0, Ttile1, Title2, Point, Tablecaption, Normal, Revisiontable);
    - формирует Содержание строго по 1-му уровню (TOC \\o "1-1" \\h \\z \\u);
    - группирует двуязычный текст в единую 2-колоночную таблицу 92+92 мм с центральной линией;
    - формирует таблицы с двойной линией под шапкой, заливкой F2F2F2/E0E0E0 и точным ЛРИ (9 или 10 колонок);
    - валидирует выходной OOXML (validate_docx_ooxml) для стабильной работы MS Word COM.
    """

    backend_name: str = BACKEND_NAME
    builder_version: str = BUILDER_VERSION

    def __init__(self, templates_dir: Path) -> None:
        self.templates_dir = templates_dir

    def render_and_save(self, context: dict[str, Any], output_path: Path) -> Path:
        meta = context.get("metadata") or {}
        doc_type = str(meta.get("type") or "passport").strip().lower()
        master_name = str(meta.get("master_title") or "base").strip()
        language = str(meta.get("language") or "rus-eng").strip().lower()
        profile = resolve_style_profile(master_name)

        master_path = resolve_master_template_path(self.templates_dir, master_name, language)
        logger.info(
            f"[PythonDocxBuilder v{self.builder_version}] Сборка doc_type={doc_type}, "
            f"master={master_path.name if master_path else 'programmatic'}, profile={profile.master_name}, "
            f"lang={language} -> {output_path.name}"
        )

        if master_path is not None:
            doc, anchor_el = load_and_render_master_template(
                master_path,
                context,
                templates_dir=self.templates_dir,
            )
        else:
            doc = create_docx()
            configure_eskd_page_setup(doc)
            build_title_page(doc, context, templates_dir=self.templates_dir, language=language)
            build_eskd_headers_and_footers(doc, context, language=language)
            anchor_el = None

        body_el = doc.element.body
        before_count = len(body_el)

        if context.get("contents"):
            self._append_toc(doc, language=language, profile=profile)

        if doc_type == "passport":
            self._render_passport(doc, context, language=language, profile=profile)
        elif doc_type in ("zk", "zs"):
            self._render_zk(doc, context, language=language, profile=profile)
        elif doc_type in ("zik", "zis"):
            self._render_zik(doc, context, language=language, profile=profile)
        elif doc_type in ("mk", "ms"):
            self._render_mk(doc, context, language=language, profile=profile)
        elif doc_type in ("vrk", "vrs"):
            self._render_vrk(doc, context, language=language, profile=profile)
        elif doc_type == "ve":
            self._render_ve(doc, context, language=language, profile=profile)
        elif doc_type == "manual":
            self._render_manual(doc, context, language=language, profile=profile)
        else:
            self._render_generic_document(doc, context, doc_type=doc_type, language=language, profile=profile)

        if context.get("revision_sheet", True):
            append_template_revision_sheet(
                doc,
                context.get("revision_history") or [],
                profile=profile,
                language=language,
            )

        if anchor_el is not None and anchor_el.getparent() is body_el and anchor_el is not body_el[-1]:
            new_elems = list(body_el)[before_count:]
            for el in new_elems:
                if el is not anchor_el:
                    anchor_el.addprevious(el)

        ensure_unique_drawing_ids(doc)
        output_path.parent.mkdir(parents=True, exist_ok=True)
        doc.save(str(output_path))

        val = validate_docx_ooxml(output_path)
        if not val.ok:
            raise ValueError(f"Нарушена целостность OOXML ({output_path.name}): {'; '.join(val.errors)}")

        logger.info(
            f"[PythonDocxBuilder] Готово: {output_path.name} "
            f"(частей проверено: {val.parts_checked}, изображений: {val.images_count})"
        )
        return output_path

    @staticmethod
    def _append_toc(doc: Any, *, language: str, profile: MasterStyleProfile) -> None:
        add_section_heading(
            doc,
            "Содержание",
            "Table of contents",
            language=language,
            numbered=False,
            profile=profile,
        )
        p_toc = doc.add_paragraph()
        apply_paragraph_style_id(p_toc, doc, ("11", "a"))
        append_word_field(
            p_toc,
            r'TOC \o "1-1" \h \z \u',
            placeholder="(Обновится автоматически в MS Word)",
            font_size=profile.body_font_pt,
        )
        doc.add_page_break()

    def _render_passport(
        self, doc: Any, ctx: dict[str, Any], *, language: str, profile: MasterStyleProfile
    ) -> None:
        first_sec = True
        if isinstance(ctx.get("basic_info"), dict):
            add_section_heading(doc, "1. Основные сведения об изделии", "Basic product information", language=language, profile=profile)
            render_basic_info(doc, ctx["basic_info"], language=language, profile=profile, table_num="1.1")
            first_sec = False

        if isinstance(ctx.get("technical_data"), dict):
            if not first_sec:
                doc.add_page_break()
            add_section_heading(doc, "2. Основные технические данные", "Main technical data", language=language, profile=profile)
            render_grouped_kv(
                doc, ctx["technical_data"], language=language, profile=profile,
                table_num="2.1", caption_rus="Основные технические данные", caption_eng="Main technical data",
            )
            first_sec = False

        mp = ctx.get("main_parts")
        if isinstance(mp, dict):
            if not first_sec:
                doc.add_page_break()
            add_section_heading(doc, "3. Сведения об основных частях и материалах", "Main parts and materials", language=language, profile=profile)
            if isinstance(mp.get("materials"), dict):
                add_sub_heading(doc, "3.1. Материалы деталей", "Part materials", language=language, profile=profile)
                render_columnar_table(doc, mp["materials"], language=language, profile=profile, table_num="3.1", caption_rus="Сведения о материалах", caption_eng="Materials")
            if isinstance(mp.get("welds"), dict):
                add_sub_heading(doc, "3.2. Сварные соединения", "Welded joints", language=language, profile=profile)
                render_columnar_table(doc, mp["welds"], language=language, profile=profile, table_num="3.2", caption_rus="Сварные соединения", caption_eng="Welded joints")
            if isinstance(mp.get("valves"), dict):
                add_sub_heading(doc, "3.3. Встроенная арматура и КИП", "Built-in valves and I&C", language=language, profile=profile)
                render_columnar_table(doc, mp["valves"], language=language, profile=profile, table_num="3.3", caption_rus="Встроенная арматура и КИП", caption_eng="Built-in valves and I&C")
            first_sec = False

        if isinstance(ctx.get("approval_tests"), dict):
            if not first_sec:
                doc.add_page_break()
            add_section_heading(doc, "4. Приёмо-сдаточные испытания", "Acceptance tests", language=language, profile=profile)
            render_columnar_table(doc, ctx["approval_tests"], language=language, profile=profile, table_num="4.1", caption_rus="Приёмо-сдаточные испытания", caption_eng="Acceptance tests")
            first_sec = False

        sod = ctx.get("scope_of_delivery")
        if isinstance(sod, dict):
            if not first_sec:
                doc.add_page_break()
            add_section_heading(doc, "5. Комплектность", "Scope of delivery", language=language, profile=profile)
            if isinstance(sod.get("units_set"), dict):
                render_columnar_table(doc, sod["units_set"], language=language, profile=profile, table_num="5.1", caption_rus="Состав изделия", caption_eng="Equipment set")
            if isinstance(sod.get("document_set"), dict):
                render_columnar_table(doc, sod["document_set"], language=language, profile=profile, table_num="5.2", caption_rus="Сопроводительная документация", caption_eng="Documentation set")

    def _render_zk(self, doc: Any, ctx: dict[str, Any], *, language: str, profile: MasterStyleProfile) -> None:
        zk = ctx.get("zk_repair_data") or {}
        add_section_heading(doc, "Нормы расхода запасных частей на ремонт", "Spare parts consumption rates", language=language, numbered=False, profile=profile)
        if isinstance(zk, dict) and isinstance(zk.get("spare_parts"), dict):
            render_dict_list_table(doc, zk["spare_parts"], columns=_RATE_4COL, language=language, profile=profile)

    def _render_mk(self, doc: Any, ctx: dict[str, Any], *, language: str, profile: MasterStyleProfile) -> None:
        mk = ctx.get("mk_repair_data") or {}
        add_section_heading(doc, "Нормы расхода материалов на ремонт", "Consumable materials consumption rates", language=language, numbered=False, profile=profile)
        if isinstance(mk, dict) and isinstance(mk.get("materials"), dict):
            render_dict_list_table(doc, mk["materials"], columns=_RATE_4COL, language=language, profile=profile)

    def _render_zik(self, doc: Any, ctx: dict[str, Any], *, language: str, profile: MasterStyleProfile) -> None:
        zik = ctx.get("zik_repair_data") or {}
        add_section_heading(doc, "Ведомость ЗИП на ремонт", "Repair spare parts list", language=language, numbered=False, profile=profile)
        if not isinstance(zik, dict):
            return
        for key, r_lbl, e_lbl in (
            ("spare_parts", "1. Запасные части", "Spare parts"),
            ("tools", "2. Инструмент", "Tools"),
            ("accessories", "3. Принадлежности", "Accessories"),
            ("materials", "4. Материалы", "Materials"),
        ):
            blk = zik.get(key)
            if isinstance(blk, dict) and (blk.get("rus") or blk.get("eng")):
                add_sub_heading(doc, r_lbl, e_lbl, language=language, profile=profile)
                render_dict_list_table(doc, blk, columns=_LIST_4COL, language=language, profile=profile)

    def _render_vrk(self, doc: Any, ctx: dict[str, Any], *, language: str, profile: MasterStyleProfile) -> None:
        vrk = ctx.get("repair_docs_data") or {}
        add_section_heading(doc, "Ведомость документов для ремонта", "List of repair documents", language=language, numbered=False, profile=profile)
        if not isinstance(vrk, dict):
            return
        for key, r_lbl, e_lbl in (
            ("product_docs", "1. Документы на изделие", "Product documents"),
            ("component_docs", "2. Документы на составные части", "Component documents"),
        ):
            blk = vrk.get(key)
            if isinstance(blk, dict) and (blk.get("rus") or blk.get("eng")):
                add_sub_heading(doc, r_lbl, e_lbl, language=language, profile=profile)
                render_dict_list_table(doc, blk, columns=_LIST_4COL, language=language, profile=profile)

    def _render_ve(self, doc: Any, ctx: dict[str, Any], *, language: str, profile: MasterStyleProfile) -> None:
        ve = ctx.get("ve_data") or {}
        add_section_heading(doc, "Ведомость эксплуатационных документов", "List of operational documents", language=language, numbered=False, profile=profile)
        if isinstance(ve, dict):
            render_structured_value(doc, ve, language=language, profile=profile)

    def _render_manual(self, doc: Any, ctx: dict[str, Any], *, language: str, profile: MasterStyleProfile) -> None:
        _, field_titles = load_doc_schema_titles("manual")
        sections = (
            ("introduction", "Введение", "Introduction", False),
            ("description_and_operation", "1. Описание и работа", "Description and operation", True),
            ("usage", "2. Использование по назначению", "Intended use", True),
            ("maintenance", "3. Техническое обслуживание", "Maintenance", True),
            ("current_repair", "4. Текущий ремонт", "Current repair", True),
            ("storage", "5. Хранение", "Storage", True),
            ("transportation", "6. Транспортирование", "Transportation", True),
            ("disposal", "7. Утилизация", "Disposal", True),
        )
        first = True
        for key, r_lbl, e_lbl, is_num in sections:
            val = ctx.get(key)
            if not val:
                continue
            if not first:
                doc.add_page_break()
            first = False
            add_section_heading(doc, r_lbl, e_lbl, language=language, numbered=is_num, profile=profile)
            render_structured_value(
                doc, val, language=language, section_key=key, field_titles=field_titles, profile=profile
            )

    def _render_generic_document(
        self,
        doc: Any,
        ctx: dict[str, Any],
        *,
        doc_type: str,
        language: str,
        profile: MasterStyleProfile,
    ) -> None:
        sec_titles, field_titles = load_doc_schema_titles(doc_type)
        first = True
        for key, val in ctx.items():
            if key in _SKIP_TOP_KEYS or not val or isinstance(val, bool):
                continue
            if not first:
                doc.add_page_break()
            first = False
            t_rus, t_eng = sec_titles.get(key, (key.replace("_", " ").capitalize(), ""))
            add_section_heading(doc, t_rus, t_eng, language=language, numbered=True, profile=profile)
            render_structured_value(
                doc, val, language=language, section_key=key, field_titles=field_titles, profile=profile
            )
