from __future__ import annotations

import shutil
import zipfile
from pathlib import Path

from lxml import etree
from PIL import Image

from app.domain.ssot_hasher import compute_canonical_context_hash
from engine.builders.ooxml_utils import MC_NS, W_NS, validate_docx_ooxml
from engine.builders.python_docx_builder import BACKEND_NAME, BUILDER_VERSION, PythonDocxBuilder
from engine.pipeline import DocumentPipeline, resolve_word_builder_spec


def _make_templates_with_sig(tmp_path: Path, *, copy_real_masters: bool = False) -> Path:
    tpl_dir = tmp_path / "templates"
    sig_dir = tpl_dir / "signatures"
    sig_dir.mkdir(parents=True, exist_ok=True)
    Image.new("RGBA", (120, 48), (20, 60, 160, 255)).save(sig_dir / "Volkov.png")
    Image.new("RGBA", (120, 48), (15, 100, 70, 255)).save(sig_dir / "Kiselev.png")
    Image.new("RGBA", (120, 48), (120, 40, 40, 255)).save(sig_dir / "Medvedchenkova.png")

    if copy_real_masters:
        repo_masters = Path(__file__).resolve().parent.parent / "templates" / "ms_word" / "masters"
        if repo_masters.exists():
            dst_masters = tpl_dir / "ms_word" / "masters"
            dst_masters.mkdir(parents=True, exist_ok=True)
            for f in repo_masters.glob("*.docx"):
                if not f.name.startswith("~$"):
                    shutil.copy2(f, dst_masters / f.name)
    return tpl_dir


def _base_company() -> dict:
    return {
        "okpd_code": "28.14.13",
        "company_full_name_rus": "ООО «ТД Групп»",
        "company_full_name_eng": "TD Group LLC",
        "company_short_name_rus": "ООО «ТД Групп»",
        "company_short_name_eng": "TD Group",
        "designer_rus": "Волков",
        "designer_eng": "Volkov",
        "designer_signature": "Volkov.png",
        "inspector_rus": "Медведченкова",
        "inspector_eng": "Medvedchenkova",
        "inspector_signature": "Medvedchenkova.png",
        "norm_control_rus": "Медведченкова",
        "norm_control_eng": "Medvedchenkova",
        "norm_control_signature": "Medvedchenkova.png",
        "approver_rus": "Киселёв",
        "approver_eng": "Kiselev",
        "approver_signature": "Kiselev.png",
        "design_date": "27.12.26",
        "inspection_date": "27.12.26",
        "norm_control_date": "27.12.26",
        "approve_date": "28.12.26",
        "registration_date": "28.12.26",
        "inv_num": "ИНВ-070",
    }


def _base_unit() -> dict:
    return {
        "kks_code": ["00XJV35AA401"],
        "product_name_rus": "Клапан запорный",
        "product_name_eng": "Globe shut-off valve",
        "product_system_rus": "Масляная система РДГУ (00XJV)",
        "product_system_eng": "EDG lube oil system (00XJV)",
        "product_building_rus": "АЭС «АККУЮ» 1, 2, 3, 4",
        "product_building_eng": "AKKUYU NPP 1, 2, 3, 4",
    }


def _assert_valid_ooxml(docx_path: Path, *, expect_images: int = 1, forbid_mc_ac: bool = False) -> None:
    report = validate_docx_ooxml(docx_path)
    assert report.ok, f"OOXML validation failed: {report.errors}"
    assert report.images_count >= expect_images

    with zipfile.ZipFile(docx_path, "r") as zf:
        all_xml = [n for n in zf.namelist() if n.startswith("word/") and n.endswith(".xml")]
        has_page_field = False
        drawings_count = 0
        for part in all_xml:
            root = etree.fromstring(zf.read(part))
            if forbid_mc_ac:
                assert root.findall(f".//{{{MC_NS}}}AlternateContent") == [], f"{part} contains mc:AlternateContent"
            drawings_count += len(root.findall(f".//{{{W_NS}}}drawing"))
            all_text = "".join(t.text or "" for t in root.findall(f".//{{{W_NS}}}t"))
            assert "{{" not in all_text, f"{part} contains unrendered Jinja tag: {all_text[:120]}"
            assert "{%p" not in all_text, f"{part} contains unrendered docxtpl tag"
            for instr in root.findall(f".//{{{W_NS}}}instrText"):
                if instr.text and "PAGE" in instr.text:
                    has_page_field = True
        assert has_page_field, "Expected dynamic PAGE field in ESKD header/footer"
        assert drawings_count >= expect_images, f"Expected at least {expect_images} drawings, got {drawings_count}"


def test_python_docx_builder_programmatic_fallback_when_no_master_files(tmp_path: Path):
    tpl_dir = _make_templates_with_sig(tmp_path, copy_real_masters=False)
    out_path = tmp_path / "out" / "passport_fallback.docx"

    ctx = {
        "metadata": {
            "type": "passport",
            "document_name_rus": "Паспорт",
            "document_name_eng": "Data sheet (Passport)",
            "document_designation": "ТДГУ.491.03.10.00.000 ПС",
            "master_title": "base",
            "language": "rus-eng",
        },
        "company": _base_company(),
        "unit": _base_unit(),
        "contents": True,
        "revision_sheet": True,
        "basic_info": {
            "rus": [{"name": "Наименование", "value": "Клапан запорный"}],
            "eng": [{"name": "Item", "value": "Globe shut-off valve"}],
        },
        "technical_data": {
            "rus": {"Основные рабочие параметры": {"DN, мм": "15"}},
            "eng": {"Basic operating parameters": {"DN, mm": "15"}},
        },
    }

    built = PythonDocxBuilder(tpl_dir).render_and_save(ctx, out_path)
    assert built.exists() and built.stat().st_size > 10_000
    _assert_valid_ooxml(built, expect_images=2, forbid_mc_ac=True)


def test_pipeline_routes_python_docx_and_applies_master_styles_toc_and_lri(tmp_path: Path):
    tpl_dir = _make_templates_with_sig(tmp_path, copy_real_masters=True)
    pipeline = DocumentPipeline(tpl_dir, tmp_path / "output")

    assert resolve_word_builder_spec("python_docx") == (BACKEND_NAME, BUILDER_VERSION)
    assert resolve_word_builder_spec("word") == (BACKEND_NAME, BUILDER_VERSION)
    assert resolve_word_builder_spec(None) == (BACKEND_NAME, BUILDER_VERSION)
    assert resolve_word_builder_spec("docxtpl") == ("docxtpl", "1.0.0")

    rk_ctx = {
        "metadata": {
            "type": "rk",
            "document_name_rus": "Руководство по капитальному ремонту",
            "document_name_eng": "Overhaul manual",
            "document_designation": "ТДГУ.494.04.00.00.000 РК",
            "document_kks": "00XJG36AA601",
            "master_title": "base",
            "language": "rus-eng",
        },
        "company": _base_company(),
        "unit": _base_unit(),
        "contents": True,
        "revision_sheet": True,
        "repair_introduction": {
            "purpose_and_usage": {"rus": "Назначение руководства.", "eng": "Purpose of manual."},
            "customer_reqs": {"rus": "Требования заказчика.", "eng": "Customer requirements."},
        },
        "repair_organization": {
            "general_instructions": {"rus": "Общие указания.", "eng": "General instructions."},
            "equipment_flat_rus": [],
            "equipment_flat_eng": [],
        },
    }

    rk_path = pipeline.build_word(rk_ctx, "rk", "base", "rk_base_master")
    _assert_valid_ooxml(rk_path, expect_images=2)

    with zipfile.ZipFile(rk_path) as zf:
        root = etree.fromstring(zf.read("word/document.xml"))
        doc_text = "".join(t.text or "" for t in root.findall(f".//{{{W_NS}}}t"))
        assert "Equipment flat rus" not in doc_text
        assert "1. Введение" in doc_text or "Введение" in doc_text

        instrs = "".join(i.text or "" for i in root.findall(f".//{{{W_NS}}}instrText"))
        assert 'TOC \\o "1-1"' in instrs

        tbls = root.findall(f".//{{{W_NS}}}tbl")
        lri_tbl = tbls[-1]
        assert len(lri_tbl.findall(f"{{{W_NS}}}tr")) == 24
        assert len(lri_tbl.findall(f"{{{W_NS}}}tblGrid/{{{W_NS}}}gridCol")) == 9

        # Проверяем, что в колонтитулах с боковым штампом «Подп. и дата» вставлена повёрнутая подпись утверждающего
        for h_part in [n for n in zf.namelist() if n.startswith("word/header") and n.endswith(".xml")]:
            h_root = etree.fromstring(zf.read(h_part))
            h_txt = "".join(t.text or "" for t in h_root.findall(f".//{{{W_NS}}}t")).lower()
            if "подп" in h_txt and "инв" in h_txt and "подл" in h_txt:
                h_drawings = len(h_root.findall(f".//{{{W_NS}}}drawing"))
                assert h_drawings >= 2, f"Ожидалась рамка + подпись в боковом штампе в {h_part}, найдено {h_drawings}"

    h_legacy = compute_canonical_context_hash(rk_ctx, builder_backend="docxtpl", builder_version="1.0.0")
    h_pydocx = compute_canonical_context_hash(rk_ctx, builder_backend=BACKEND_NAME, builder_version=BUILDER_VERSION)
    assert h_legacy != h_pydocx
