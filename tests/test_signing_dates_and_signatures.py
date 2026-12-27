from __future__ import annotations

from pathlib import Path
from app.db.models import Document, DocumentVersion, DocVersionStatus, Organization, Project, Signer
from app.services.context_assembler import ContextAssembler, format_stamp_date
from engine.builders.modular_builder import ModularDocxBuilder


def test_format_stamp_date_dd_mm_yy():
    assert format_stamp_date("2026-12-24") == "24.12.26"
    assert format_stamp_date("24.12.2026") == "24.12.26"
    assert format_stamp_date("24.12.26") == "24.12.26"
    assert format_stamp_date("") == ""
    assert format_stamp_date(None) == ""


def test_context_assembler_passes_signing_dates_and_signature_filenames(db_session):
    org = Organization(
        full_name_rus="ООО «ТД Групп»",
        full_name_eng="TD Group LLC",
        short_name_rus="ТД Групп",
        is_issuer=True,
        is_default_issuer=True,
    )
    db_session.add(org)
    db_session.flush()

    db_session.add_all([
        Signer(
            organization_id=org.id,
            last_name_rus="Волков",
            last_name_eng="Volkov",
            role="designer",
            signature_filename="Volkov.png",
            is_default_for_role=True,
        ),
        Signer(
            organization_id=org.id,
            last_name_rus="Баукина",
            last_name_eng="Baukina",
            role="norm_control",
            signature_filename="Baukina.png",
            is_default_for_role=True,
        ),
        Signer(
            organization_id=org.id,
            last_name_rus="Киселёв",
            last_name_eng="Kiselev",
            role="approver",
            signature_filename="Kiselev.png",
            is_default_for_role=True,
        ),
    ])

    proj = Project(code="SIG_TEST", name="Подписи и даты", master_title="base", language="rus-eng", issuing_org_id=org.id)
    db_session.add(proj)
    db_session.flush()

    doc = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.491.03 ТК")
    db_session.add(doc)
    db_session.flush()

    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
        user_content_json={},
        signing_dates={
            "design_date": "2026-12-24",
            "inspection_date": "2026-12-25",
            "approve_date": "2026-12-26",
            "registration_date": "2026-12-27",
        },
    )
    db_session.add(ver)
    db_session.flush()
    doc.current_version_id = ver.id
    db_session.commit()

    raw_ctx, _, _ = ContextAssembler(db_session).build_raw_context(doc.id, ver.id)
    comp = raw_ctx["company"]
    assert comp["design_date"] == "24.12.26"
    assert comp["inspection_date"] == "25.12.26"
    assert comp["approve_date"] == "26.12.26"
    assert comp["registration_date"] == "27.12.26"
    assert comp["designer_signature"] == "Volkov.png"
    assert comp["inspector_signature"] == "Baukina.png"  # fallback на norm_control
    assert comp["approver_signature"] == "Kiselev.png"


def test_modular_builder_resolves_signatures_from_templates_signatures(tmp_path: Path):
    sig_dir = tmp_path / "signatures"
    sig_dir.mkdir(parents=True)
    volkov_png = sig_dir / "Volkov.png"
    volkov_png.write_bytes(b"png")

    builder = ModularDocxBuilder.__new__(ModularDocxBuilder)
    builder.templates_dir = tmp_path

    # Находит по явному имени файла и по фамилии (включая регистронезависимый fallback)
    assert builder._resolve_signature_path("Volkov.png", None) == volkov_png
    assert builder._resolve_signature_path(None, "volkov") == volkov_png
    assert builder._resolve_signature_path("Missing.png", "Volkov") == volkov_png
    assert builder._resolve_signature_path(None, "Unknown") is None


def test_header_footer_sanitizer_removes_fallback_drawing_and_dedups_docpr():
    from types import SimpleNamespace
    from lxml import etree

    xml = b"""<w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"
        xmlns:mc="http://schemas.openxmlformats.org/markup-compatibility/2006"
        xmlns:wp="http://schemas.openxmlformats.org/drawingml/2006/wordprocessingDrawing"
        xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"
        xmlns:pic="http://schemas.openxmlformats.org/drawingml/2006/picture"
        xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
      <w:p><w:r><mc:AlternateContent>
        <mc:Choice Requires="wps">
          <w:drawing><wp:anchor><wp:docPr id="1" name="Frame"/></wp:anchor></w:drawing>
          <w:r><w:drawing><wp:inline><wp:docPr id="1" name="Picture 1"/><a:blip r:embed="rId99"/><pic:cNvPr id="0" name="sig"/></wp:inline></w:drawing></w:r>
        </mc:Choice>
        <mc:Fallback>
          <w:pict><w:r><w:drawing><wp:inline><wp:docPr id="1" name="Picture 1"/><a:blip r:embed="rId99"/></wp:inline></w:drawing></w:r></w:pict>
        </mc:Fallback>
      </mc:AlternateContent></w:r></w:p>
    </w:hdr>"""

    hdr_el = etree.fromstring(xml)
    body_el = etree.fromstring(b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"/>')

    img_target = object()
    class _FakeRels(dict):
        pass

    hdr_rels = _FakeRels()
    def _relate_to(target, reltype):
        rid = f"rId{len(hdr_rels) + 1}"
        hdr_rels[rid] = SimpleNamespace(reltype=reltype, target_part=target)
        return rid

    hdr_part = SimpleNamespace(_element=hdr_el, rels=hdr_rels, relate_to=_relate_to)
    doc_rels = {
        "rId1": SimpleNamespace(reltype="http://schemas.openxmlformats.org/officeDocument/2006/relationships/header", target_part=hdr_part),
        "rId99": SimpleNamespace(reltype="http://schemas.openxmlformats.org/officeDocument/2006/relationships/image", target_part=img_target),
    }
    fake_tpl = SimpleNamespace(docx=SimpleNamespace(part=SimpleNamespace(_element=body_el, rels=doc_rels)))

    ModularDocxBuilder._fix_header_footer_image_rels(fake_tpl)

    # 1) Fallback больше не содержит <w:drawing>
    assert hdr_el.xpath(".//*[local-name()='Fallback']//*[local-name()='drawing']") == []
    # 2) Choice сохранил <w:drawing> с новым rId1 из hdr_rels
    blips = hdr_el.xpath(".//*[local-name()='Choice']//*[local-name()='blip']")
    assert len(blips) == 1
    assert blips[0].get("{http://schemas.openxmlformats.org/officeDocument/2006/relationships}embed") == "rId1"
    # 3) Все docPr id уникальны (id="1" больше не дублируется!)
    docpr_ids = [el.get("id") for el in hdr_el.xpath(".//*[local-name()='docPr']")]
    assert len(docpr_ids) == len(set(docpr_ids)) == 2
