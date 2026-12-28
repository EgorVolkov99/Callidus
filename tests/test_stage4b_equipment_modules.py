from __future__ import annotations

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, event
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

import app.db.models  # noqa: F401
from app.api.dependencies import get_db
from app.api.routers import equipment as equipment_router
from app.db.base import Base
from app.db.models.company import Organization
from app.db.models.document import DocVersionStatus, Document, DocumentEquipment, DocumentVersion, DriftStatus
from app.db.models.equipment import Equipment, ProjectEquipment
from app.db.models.project import Project
from app.domain.equipment_importer import (
    extract_equipment_modules_from_json,
    merge_equipment_modules,
)
from app.domain.equipment_projector import project_equipment_modules_to_context
from app.domain.equipment_schema_catalog import (
    SHARED_MODULE_KEYS,
    build_empty_equipment_module,
    get_equipment_schema_catalog,
)
from app.services.context_assembler import ContextAssembler

SAMPLE_PASSPORT = {
    "passport_params": {
        "product_name_2_rus": "клапана запорного",
        "product_name_2_eng": "globe shut-off valve",
        "warranty_text_rus": "24 месяца со дня ввода",
        "warranty_text_eng": "24 months from commissioning",
    },
    "basic_info": {
        "rus": [
            {"name": "Документ на изготовление и поставку", "value": "ТДГУ.491.03.00.00.000 ТЗ рев. 9"},
            {"name": "Назначение", "value": "Перекрытие потока масла."},
        ],
        "eng": [{"name": "Purpose", "value": "Shut-off of oil flow."}],
    },
    "technical_data": {
        "rus": {"Основные рабочие параметры": {"Рабочая среда": "Масло моторное", "DN, мм": "15"}},
        "eng": {"Basic operating parameters": {"Working medium": "Lube oil", "DN, mm": "15"}},
    },
    "main_parts": {
        "materials": {
            "rus": {"Обозначение детали": ["Поз. 1"], "Наименование детали": ["Корпус"], "Количество деталей": ["1"], "Марка материала, стандарт или ТУ": ["ASTM A105N"]},
            "eng": {"Designation": ["Pos. 1"], "Part Name": ["Body"], "Qty": ["1"], "Material Grade, Standard": ["ASTM A105N"]},
        }
    },
    "approval_tests": {"rus": {"Вид испытаний": ["ВИК"]}, "eng": {"Type of test": ["VT"]}},
    "scope_of_delivery": {"units_set": {"rus": {}, "eng": {}}},
}

SAMPLE_MANUAL = {
    "manual_params": {"product_name_2_rus": "клапанов запорных", "product_name_2_eng": "globe valves"},
    "description_and_operation": {
        "unit": {
            "specifications": {
                "rus": {"Параметры": {"DN": "15"}},
                "eng": {"Params": {"DN": "15"}},
            },
            "tools": {
                "rus": {"text": None, "list": [{"tool": "Ключ ГОСТ 2839-80", "purpose": "подтяжки", "location": "Ящик", "specifications": "10–36 мм"}]},
                "eng": {"text": None, "list": [{"tool": "Wrench ГОСТ 2839-80", "purpose": "tightening", "location": "Box", "specifications": "10-36 mm"}]},
            },
        }
    },
    "maintenance": {
        "unit": {
            "general_instructions": {
                "rus": {"fuel_and_lubricants_list": ["Уайт-спирит ГОСТ 3134-78"]},
                "eng": {"fuel_and_lubricants_list": ["White spirit ГОСТ 3134-78"]},
            }
        }
    },
    "storage": {"rus": {"storage_conditions": "2(С)"}},
    "disposal": {"rus": {"safety_measures": "ok"}},
}

SAMPLE_ZIK = {
    "zik_repair_data": {
        "spare_parts": {
            "rus": [{"designation": "ТДГУ.005", "name": "Набивка ТРГ", "quantity": "1 компл.", "note": "При разборке"}],
            "eng": [{"designation": "ТДГУ.005", "name": "Packing set", "quantity": "1 set", "note": "At disassembly"}],
        },
        "tools": {"rus": [], "eng": []},
        "accessories": {"rus": [], "eng": []},
        "materials": {
            "rus": [{"designation": "ГОСТ 4643-75", "name": "Ветошь", "quantity": "0,5 кг", "note": "Очистка"}],
            "eng": [{"designation": "ГОСТ 4643-75", "name": "Rags", "quantity": "0.5 kg", "note": "Cleaning"}],
        },
    }
}

SAMPLE_MK = {
    "mk_repair_data": {
        "materials": {
            "rus": [{"designation": "ГОСТ 3134-78", "name": "Уайт-спирит", "rate": "0,5 л", "note": "Промывка"}],
            "eng": [{"designation": "ГОСТ 3134-78", "name": "White spirit", "rate": "0.5 L", "note": "Washing"}],
        }
    }
}


def test_schema_catalog_contains_strictly_six_cross_document_modules():
    cat = get_equipment_schema_catalog()
    assert tuple(cat["module_keys"]) == SHARED_MODULE_KEYS
    assert len(cat["modules"]) == 6
    for key in SHARED_MODULE_KEYS:
        empty = build_empty_equipment_module(key)
        assert isinstance(empty, dict) and empty


def test_importer_extracts_only_shared_modules_and_skips_single_doc_sections():
    ex_ps = extract_equipment_modules_from_json(SAMPLE_PASSPORT)
    assert ex_ps.detected_format == "passport"
    assert set(ex_ps.modules.keys()) == {"identity", "technical_data", "materials"}
    assert "approval_tests" in ex_ps.skipped_single_doc_sections
    assert "scope_of_delivery" in ex_ps.skipped_single_doc_sections

    ex_re = extract_equipment_modules_from_json(SAMPLE_MANUAL)
    assert ex_re.detected_format == "manual"
    assert set(ex_re.modules.keys()) == {"identity", "technical_data", "tools", "repair_materials"}
    assert "storage" in ex_re.skipped_single_doc_sections
    assert "disposal" in ex_re.skipped_single_doc_sections

    ex_zik = extract_equipment_modules_from_json(SAMPLE_ZIK)
    assert ex_zik.detected_format == "zik"
    assert set(ex_zik.modules.keys()) == {"spare_parts", "repair_materials"}
    assert ex_zik.modules["repair_materials"]["rus"][0]["rate"] == "0,5 кг"

    ex_mk = extract_equipment_modules_from_json(SAMPLE_MK)
    assert ex_mk.detected_format == "mk"
    assert set(ex_mk.modules.keys()) == {"repair_materials"}

    # Проверка fill_empty vs replace
    merged1, app1, skip1 = merge_equipment_modules({}, ex_ps.modules, mode="fill_empty")
    assert set(app1) == {"identity", "technical_data", "materials"} and skip1 == []

    merged2, app2, skip2 = merge_equipment_modules(merged1, ex_re.modules, mode="fill_empty")
    assert set(app2) == {"tools", "repair_materials"}
    assert set(skip2) == {"identity", "technical_data"}

    merged3, app3, _ = merge_equipment_modules(merged2, ex_mk.modules, mode="replace")
    assert app3 == ["repair_materials"]
    assert merged3["repair_materials"]["rus"][0]["name"] == "Уайт-спирит"


def test_projector_non_destructively_fills_empty_sections_across_doc_types():
    unit_ssot = {
        "product_name_rus": "Клапан запорный",
        "product_name_eng": "Globe valve",
        "warranty_text_rus": "_____ лет",
        "warranty_text_eng": "_____ years",
        "identity": extract_equipment_modules_from_json(SAMPLE_PASSPORT).modules["identity"],
        "technical_data": SAMPLE_PASSPORT["technical_data"],
        "materials": SAMPLE_PASSPORT["main_parts"]["materials"],
        "spare_parts": SAMPLE_ZIK["zik_repair_data"]["spare_parts"],
        "repair_materials": SAMPLE_MK["mk_repair_data"]["materials"],
        "tools": extract_equipment_modules_from_json(SAMPLE_MANUAL).modules["tools"],
    }

    # 1. Паспорт с пустыми разделами -> получает technical_data, materials и identity
    ctx_ps = {"unit": dict(unit_ssot), "technical_data": {}, "main_parts": {}}
    proj_ps = project_equipment_modules_to_context(doc_type="passport", resolved_context=ctx_ps, sources_used={"unit": "equipment:1"})
    assert "technical_data" in proj_ps and "main_parts.materials" in proj_ps
    assert ctx_ps["unit"]["tz_code"] == "ТДГУ.491.03.00.00.000 ТЗ рев. 9"

    # 2. Если в паспорте уже заполнено technical_data -> НЕ перезаписывается
    custom_td = {"rus": {"Свои": {"A": "1"}}, "eng": {"Custom": {"A": "1"}}}
    ctx_ps2 = {"unit": dict(unit_ssot), "technical_data": custom_td}
    project_equipment_modules_to_context(doc_type="passport", resolved_context=ctx_ps2, sources_used={"unit": "equipment:1"})
    assert ctx_ps2["technical_data"] == custom_td

    # 3. ЗИК -> получает spare_parts, materials (с маппингом rate -> quantity) и tools
    ctx_zik = {"unit": dict(unit_ssot), "zik_repair_data": {"spare_parts": {"rus": [], "eng": []}, "materials": {"rus": [], "eng": []}, "tools": {"rus": [], "eng": []}}}
    project_equipment_modules_to_context(doc_type="zik", resolved_context=ctx_zik, sources_used={"unit": "equipment:1"})
    assert ctx_zik["zik_repair_data"]["spare_parts"]["rus"][0]["designation"] == "ТДГУ.005"
    assert ctx_zik["zik_repair_data"]["materials"]["rus"][0]["quantity"] == "0,5 л"
    assert len(ctx_zik["zik_repair_data"]["tools"]["rus"]) == 1

    # 4. МК -> получает repair_materials
    ctx_mk = {"unit": dict(unit_ssot), "mk_repair_data": {"materials": {"rus": [], "eng": []}}}
    project_equipment_modules_to_context(doc_type="mk", resolved_context=ctx_mk, sources_used={"unit": "equipment:1"})
    assert ctx_mk["mk_repair_data"]["materials"]["rus"][0]["rate"] == "0,5 л"


@pytest.fixture()
def eq_api_client():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)

    @event.listens_for(engine, "connect")
    def _fk_pragma(dbapi_conn, _conn_record):
        cur = dbapi_conn.cursor()
        cur.execute("PRAGMA foreign_keys=ON")
        cur.close()

    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    app = FastAPI()
    app.include_router(equipment_router.router, prefix="/api/equipment")

    def _get_db():
        db = TestingSession()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = _get_db

    with TestingSession() as db:
        org = Organization(full_name_rus="ООО «ТД Групп»", is_issuer=True, is_default_issuer=True)
        proj = Project(code="AKK", name="АЭС Аккую", master_title="base", language="rus-eng")
        eq = Equipment(name_rus="Клапан запорный", kd_designation="ТДГУ.491.03")
        db.add_all([org, proj, eq])
        db.flush()
        pe = ProjectEquipment(project_id=proj.id, equipment_id=eq.id, kks_code="00XJV35AA401")
        doc = Document(project_id=proj.id, doc_type="mk", designation="ТДГУ.491.03 МК")
        db.add_all([pe, doc])
        db.flush()
        db.add(DocumentEquipment(document_id=doc.id, project_equipment_id=pe.id, sort_order=0))
        ver = DocumentVersion(
            document_id=doc.id,
            version_num=1,
            status=DocVersionStatus.DRAFT,
            user_content_json={"mk_repair_data": {"materials": {"rus": [], "eng": []}}},
        )
        db.add(ver)
        db.flush()
        doc.current_version_id = ver.id
        db.commit()
        ids = {"eq_id": eq.id, "doc_id": doc.id, "ver_id": ver.id}

    with TestClient(app) as client:
        yield client, TestingSession, ids
    engine.dispose()


def test_equipment_schema_import_api_and_context_projection(eq_api_client):
    client, session_cls, ids = eq_api_client

    r_schema = client.get("/api/equipment/schema")
    assert r_schema.status_code == 200
    assert len(r_schema.json()["modules"]) == 6

    r_prompt = client.get(f"/api/equipment/{ids['eq_id']}/notebook-prompt")
    assert r_prompt.status_code == 200
    assert "repair_materials" in r_prompt.json()["prompt_text"]

    r_prev = client.post(f"/api/equipment/{ids['eq_id']}/import-preview", json={"payload": SAMPLE_MK})
    assert r_prev.status_code == 200
    assert r_prev.json()["detected_format"] == "mk"
    assert r_prev.json()["modules"][0]["key"] == "repair_materials"

    r_apply = client.post(
        f"/api/equipment/{ids['eq_id']}/import-apply",
        json={"payload": SAMPLE_MK, "selected_modules": ["repair_materials"], "mode": "fill_empty"},
    )
    assert r_apply.status_code == 200
    assert r_apply.json()["applied_modules"] == ["repair_materials"]
    assert r_apply.json()["affected_documents"] == 1

    with session_cls() as db:
        ver = db.get(DocumentVersion, ids["ver_id"])
        assert ver.drift_status == DriftStatus.DRIFTED
        rep, _, _ = ContextAssembler(db).build_resolution_report(ids["doc_id"], ids["ver_id"])
        assert rep.resolved_context["mk_repair_data"]["materials"]["rus"][0]["name"] == "Уайт-спирит"
