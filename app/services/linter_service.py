from __future__ import annotations

import re
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Document, Task, TaskDocument
from app.domain.ssot_diff import classify_drift_status, compute_drift_diff
from app.schemas.ssot_contract import DriftStatus, ResolutionReportDTO
from app.services.context_assembler import ContextAssembler

# Обязательные разделы для ключевых типов документов (ГОСТ 2.601/2.602, СТО 1073/1074/1075)
REQUIRED_SECTIONS_BY_TYPE: dict[str, list[str]] = {
    "passport": ["basic_info", "technical_data", "scope_of_delivery", "warranties"],
    "manual": [
        "introduction", "description_and_operation", "usage",
        "maintenance", "current_repair", "storage", "transportation", "disposal",
    ],
    "tk": ["tk_introduction", "tk_technical_requirements", "tk_warranties"],
    "ts": ["tk_introduction", "tk_technical_requirements", "tk_warranties"],
    "toir": ["toir_vd", "toir_op", "toir_ksc", "toir_ko", "toir_vr"],
    "kttd": ["kttd_vtd", "kttd_kti", "kttd_kttp", "kttd_vd", "kttd_vok", "kttd_vo", "kttd_vm"],
    "zik": ["zik_repair_data"],
    "zk": ["zk_repair_data"],
    "mk": ["mk_repair_data"],
    "vrk": ["repair_docs_data"],
    "ve": ["ve_data"],
    "rk": [
        "repair_introduction", "repair_organization", "repair_safety",
        "repair_requirements", "repair_process", "repair_assembly",
        "repair_testing", "repair_marking", "repair_packaging",
    ],
    "rs": [
        "repair_introduction", "repair_organization", "repair_safety",
        "repair_requirements", "repair_process", "repair_assembly",
        "repair_testing", "repair_marking", "repair_packaging",
    ],
}

_PLACEHOLDER_RE = re.compile(r"\b(TODO|TBD|FIXME|XXX)\b|\?{3,}", re.IGNORECASE)
_BAD_DESIGNATION_RE = re.compile(r'[\\/:*?"<>|]')


def _issue(level: str, code: str, message: str, path: str = "") -> dict[str, str]:
    return {"level": level, "code": code, "message": message, "path": path}


def _walk_checks(
    obj: Any,
    path: str,
    check_bilingual: bool,
    issues: list[dict[str, str]],
) -> None:
    if isinstance(obj, dict):
        if obj.get("has_data") is False:
            return
        if check_bilingual and ("rus" in obj or "eng" in obj) and set(obj.keys()).issubset({"rus", "eng"}):
            rus_val, eng_val = obj.get("rus"), obj.get("eng")
            rus_empty = not rus_val or rus_val == [] or rus_val == {}
            eng_empty = not eng_val or eng_val == [] or eng_val == {}
            if not rus_empty and eng_empty:
                issues.append(
                    _issue("warning", "MISSING_ENG", "Заполнен русский текст, но отсутствует английский перевод (eng).", path)
                )
            elif rus_empty and not eng_empty:
                issues.append(
                    _issue("warning", "MISSING_RUS", "Заполнен английский текст, но отсутствует русский вариант (rus).", path)
                )
            elif isinstance(rus_val, list) and isinstance(eng_val, list) and len(rus_val) != len(eng_val):
                issues.append(
                    _issue(
                        "warning",
                        "TABLE_ROW_MISMATCH",
                        f"Несовпадение числа строк/пунктов: РУС={len(rus_val)}, ENG={len(eng_val)}.",
                        path,
                    )
                )

        for k, v in obj.items():
            if k in ("metadata", "company", "unit", "revision_history", "has_data"):
                continue
            sub = f"{path}.{k}" if path else k
            _walk_checks(v, sub, check_bilingual, issues)

    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            _walk_checks(item, f"{path}[{idx}]", check_bilingual, issues)

    elif isinstance(obj, str):
        if _PLACEHOLDER_RE.search(obj):
            issues.append(_issue("error", "PLACEHOLDER_TEXT", f"Найдена незаполненная заглушка: «{obj[:80]}».", path))


def lint_document(db: Session, document_id: int, version_id: int | None = None) -> dict[str, Any]:
    """Прогоняет Pre-flight Линтер (включая SSOT-аудит и проверку дрифта) и сохраняет отчёт в DocumentVersion."""
    doc = db.scalar(
        select(Document)
        .where(Document.id == document_id)
        .options(selectinload(Document.versions), selectinload(Document.equipment_links))
    )
    if not doc:
        raise ValueError(f"Документ id={document_id} не найден.")

    active_vers = [v for v in doc.versions if v.deleted_at is None]
    ver = (
        next((v for v in active_vers if v.id == version_id), None)
        if version_id
        else next(
            (v for v in active_vers if v.id == doc.current_version_id),
            active_vers[-1] if active_vers else None,
        )
    )
    if not ver:
        raise ValueError(f"У документа id={document_id} отсутствует версия.")

    issues: list[dict[str, str]] = []

    # 0. Проверка обязательного шаблона и языка (цепочка Doc -> Task -> Project)
    assembler = ContextAssembler(db)
    eff = assembler.resolve_settings(document_id)
    if not eff.master_title:
        issues.append(_issue(
            "error",
            "MISSING_TEMPLATE",
            "Не задан шаблон оформления документа (ни в проекте, ни в задаче, ни в самом документе).",
            "metadata.master_title",
        ))
    if not eff.language:
        issues.append(_issue(
            "error",
            "MISSING_LANGUAGE",
            "Не задан язык документа (ни в проекте, ни в задаче, ни в самом документе).",
            "metadata.language",
        ))

    # 1. Сборка контекста через SSOT-резолвер + Pydantic-валидация схемы документа (один проход БД)
    resolved_raw: dict[str, Any] = {}
    ssot_report: ResolutionReportDTO | None = None
    spec: Any = None
    try:
        ssot_report, spec, _ = assembler.build_resolution_report(document_id, ver.id, strict_template=False)
        resolved_raw = ssot_report.resolved_context
    except Exception as e:
        issues.append(_issue("error", "SCHEMA_OR_ASSEMBLY", f"Ошибка сборки контекста: {e}", "root"))

    if ssot_report is not None and spec is not None:
        try:
            assembler.validate_and_adapt(resolved_raw, spec)
        except Exception as e:
            issues.append(_issue("error", "SCHEMA_OR_ASSEMBLY", f"Ошибка валидации контекста: {e}", "root"))

        for rep_issue in ssot_report.issues:
            issues.append(rep_issue.model_dump())

        baseline = ver.resolved_snapshot_json if isinstance(ver.resolved_snapshot_json, dict) else None
        diff_items = compute_drift_diff(
            baseline,
            ssot_report.resolved_context,
            doc_type=doc.doc_type,
            sources_used=ssot_report.sources_used,
        )
        drift_status = classify_drift_status(
            diff_items,
            has_baseline=bool(baseline),
            current_hash=ssot_report.context_hash,
            rendered_hash=ver.rendered_context_hash or "",
        )
        if drift_status == DriftStatus.DRIFTED:
            issues.append(_issue(
                "warning",
                "SSOT_DRIFT_DETECTED",
                f"Обнаружен дрифт относительно последней сборки ({len(diff_items)} изм.). Проверьте diff перед выпуском.",
                "ssot",
            ))

    meta = resolved_raw.get("metadata") or {}
    comp = resolved_raw.get("company") or {}
    unit = resolved_raw.get("unit") or {}
    lang = str(meta.get("language") or "rus-eng")

    # 2. Проверка реквизитов документа
    designation = str(meta.get("document_designation") or doc.designation or "").strip()
    if not designation:
        issues.append(_issue("error", "NO_DESIGNATION", "Не задано обозначение (шифр) документа.", "metadata.document_designation"))
    elif _BAD_DESIGNATION_RE.search(designation):
        issues.append(_issue(
            "warning",
            "BAD_DESIGNATION_CHARS",
            "В шифре документа есть символы, запрещённые в именах файлов Windows.",
            "metadata.document_designation",
        ))

    # 3. Проверка выпускающей организации и подписантов
    if not comp.get("company_full_name_rus"):
        issues.append(_issue(
            "error",
            "NO_ISSUING_ORG",
            "Не задана выпускающая организация (проверьте Справочники или проект).",
            "company.company_full_name_rus",
        ))
    for role_key, role_lbl in (
        ("designer_rus", "Разработал"),
        ("inspector_rus", "Проверил"),
        ("approver_rus", "Утвердил"),
    ):
        if not comp.get(role_key):
            issues.append(_issue("warning", "NO_SIGNER", f"Не назначен подписант для роли «{role_lbl}».", f"company.{role_key}"))

    # 4. Проверка привязки оборудования и KKS
    kks_list = unit.get("kks_code") or []
    if not doc.equipment_links:
        issues.append(_issue("warning", "NO_EQUIPMENT", "К документу не привязано ни одной позиции оборудования проекта.", "unit"))
    if not kks_list and not meta.get("document_kks"):
        issues.append(_issue("warning", "NO_KKS", "Не указан код KKS оборудования или документа.", "unit.kks_code"))
    if doc.doc_type == "passport" and len(kks_list) > 1:
        issues.append(_issue(
            "warning",
            "PASSPORT_MULTI_KKS",
            f"Паспорт (ПС) привязан к {len(kks_list)} KKS. Обычно ПС выпускается индивидуально на 1 KKS.",
            "unit.kks_code",
        ))
    if doc.equipment_links and not unit.get("product_name_rus"):
        issues.append(_issue("error", "NO_PRODUCT_NAME", "У привязанного изделия не заполнено наименование (РУС).", "unit.product_name_rus"))

    # 5. Проверка обязательных разделов по типу документа (ГОСТ / СТО)
    content = ver.user_content_json or {}
    if not content:
        issues.append(_issue("error", "EMPTY_CONTENT", "Контент разделов документа полностью пуст.", "user_content_json"))
    else:
        for req_sec in REQUIRED_SECTIONS_BY_TYPE.get(doc.doc_type, []):
            val = content.get(req_sec)
            if not val or (isinstance(val, dict) and val.get("has_data") is False):
                issues.append(_issue("warning", "MISSING_SECTION", f"Отсутствует или пуст рекомендуемый раздел «{req_sec}».", req_sec))

        _walk_checks(content, "", check_bilingual=(lang == "rus-eng"), issues=issues)

    # 6. Флаг устаревшей сборки
    if doc.needs_rebuild:
        issues.append(_issue(
            "info",
            "NEEDS_REBUILD",
            "Данные изменялись после последней генерации — требуется пересборка DOCX/PDF.",
            "document",
        ))

    errors_count = sum(1 for x in issues if x["level"] == "error")
    warnings_count = sum(1 for x in issues if x["level"] == "warning")
    passed = errors_count == 0

    ver.linter_report_json = issues
    ver.linter_passed = passed
    db.commit()

    return {
        "document_id": doc.id,
        "version_id": ver.id,
        "version_num": ver.version_num,
        "designation": doc.designation,
        "doc_type": doc.doc_type,
        "passed": passed,
        "errors_count": errors_count,
        "warnings_count": warnings_count,
        "issues": issues,
    }


def lint_task(db: Session, task_id: int) -> dict[str, Any]:
    """Прогоняет Pre-flight Линтер по всем активным документам задачи."""
    task = db.scalar(
        select(Task)
        .where(Task.id == task_id)
        .options(selectinload(Task.document_links).selectinload(TaskDocument.document))
    )
    if not task:
        raise ValueError(f"Задача id={task_id} не найдена.")

    results: list[dict[str, Any]] = []
    for td in task.document_links:
        doc = td.document
        if doc.deleted_at is not None:
            continue
        results.append(lint_document(db, doc.id, doc.current_version_id or td.target_version_id))

    total_errors = sum(r["errors_count"] for r in results)
    total_warnings = sum(r["warnings_count"] for r in results)
    return {
        "task_id": task.id,
        "task_title": task.title,
        "total_documents": len(results),
        "passed_documents": sum(1 for r in results if r["passed"]),
        "total_errors": total_errors,
        "total_warnings": total_warnings,
        "all_passed": total_errors == 0,
        "results": results,
    }
