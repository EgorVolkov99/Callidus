from __future__ import annotations

from app.db.models import Document, DocumentVersion, DocVersionStatus, Project
from app.domain.doc_schema_catalog import build_empty_json
from app.services.preview_service import validate_and_build_draft_preview, validate_and_build_preview


def test_preview_contains_bilingual_labels_json_paths_and_schema(db_session):
    proj = Project(code="PV5", name="Тест превью", master_title="base", language="rus-eng")
    db_session.add(proj)
    db_session.flush()

    doc = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.491.03 ТК")
    db_session.add(doc)
    db_session.flush()

    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
        user_content_json={
            "tk_introduction": {
                "sphere_of_action": {"rus": "Область действия", "eng": "Sphere of action text"},
            }
        },
    )
    db_session.add(ver)
    db_session.flush()
    doc.current_version_id = ver.id
    db_session.commit()

    res = validate_and_build_preview(db_session, doc.id, ver.id)
    assert res["valid"] is True
    pv = res["preview"]
    assert pv["schema"]["code"] == "tk"
    sec = next(s for s in pv["sections"] if s["key"] == "tk_introduction")
    assert sec["editable"] is True
    assert sec["title_rus"].startswith("1.")
    assert sec["title_eng"].startswith("1.")

    blk = sec["blocks"][0]
    assert blk["kind"] == "text_bilingual"
    assert blk["rus_path"] == ["tk_introduction", "sphere_of_action", "rus"]
    assert blk["eng_path"] == ["tk_introduction", "sphere_of_action", "eng"]
    assert blk["label_rus"] == "Область распространения"
    assert blk["label_eng"] == "Sphere of action"


def test_draft_preview_reflects_unsaved_edits_and_does_not_mutate_db(db_session):
    proj = Project(code="PV5D", name="Тест черновика", master_title="base", language="rus-eng")
    db_session.add(proj)
    db_session.flush()

    doc = Document(project_id=proj.id, doc_type="tk", designation="ТДГУ.491.04 ТК")
    db_session.add(doc)
    db_session.flush()

    orig_json = build_empty_json("tk")
    ver = DocumentVersion(
        document_id=doc.id,
        version_num=1,
        status=DocVersionStatus.DRAFT,
        user_content_json=orig_json,
    )
    db_session.add(ver)
    db_session.flush()
    doc.current_version_id = ver.id
    db_session.commit()

    draft = {
        "tk_introduction": {
            "sphere_of_action": {"rus": "Новый черновик РУС", "eng": "New draft ENG"},
        },
        "tk_warranties": {
            "warranty_period": {"rus": "24 месяца", "eng": "24 months"},
        },
    }
    res = validate_and_build_draft_preview(db_session, doc.id, draft, ver.id)
    assert res["valid"] is True
    sec_keys = [s["key"] for s in res["preview"]["sections"]]
    assert "tk_introduction" in sec_keys
    assert "tk_warranties" in sec_keys
    # Проверяем, что БД не была изменена
    db_session.refresh(ver)
    assert ver.user_content_json["tk_introduction"]["sphere_of_action"]["rus"] == ""
