from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.document import DocVersionStatus, Document, DocumentVersion, DriftStatus
from app.db.models.equipment import ProjectEquipment


@dataclass
class BackfillReport:
    dry_run: bool
    versions_checked: int = 0
    versions_marked_drifted: int = 0
    immutable_versions_skipped: int = 0
    duplicate_kks_by_project: dict[int, list[str]] = field(default_factory=dict)


def run_stage1_backfill(session: Session, *, dry_run: bool = True) -> BackfillReport:
    report = BackfillReport(dry_run=dry_run)

    # 1. Аудит дублей KKS внутри проектов
    kks_counts: dict[tuple[int, str], int] = defaultdict(int)
    pe_rows = session.scalars(
        select(ProjectEquipment).where(ProjectEquipment.deleted_at.is_(None))
    ).all()
    for pe in pe_rows:
        code = (pe.kks_code or "").strip()
        if code:
            kks_counts[(pe.project_id, code)] += 1
    for (proj_id, code), cnt in sorted(kks_counts.items()):
        if cnt > 1:
            report.duplicate_kks_by_project.setdefault(proj_id, []).append(f"{code} (x{cnt})")

    # 2. Перенос legacy needs_rebuild -> drift_status только для изменяемых версий
    stmt = (
        select(DocumentVersion, Document)
        .join(Document, DocumentVersion.document_id == Document.id)
        .where(DocumentVersion.deleted_at.is_(None), Document.deleted_at.is_(None))
    )
    for ver, doc in session.execute(stmt).all():
        report.versions_checked += 1
        try:
            status_enum = DocVersionStatus(ver.status)
        except ValueError:
            status_enum = DocVersionStatus.DRAFT

        if status_enum.is_immutable:
            report.immutable_versions_skipped += 1
            continue

        if doc.needs_rebuild and ver.drift_status == DriftStatus.SYNCED:
            report.versions_marked_drifted += 1
            if not dry_run:
                ver.drift_status = DriftStatus.DRIFTED
                reasons = list(ver.drift_reasons_json or [])
                if not any(r.get("reason") == "legacy_needs_rebuild" for r in reasons):
                    reasons.append({"reason": "legacy_needs_rebuild", "source": f"document:{doc.id}"})
                ver.drift_reasons_json = reasons

    if not dry_run:
        session.commit()

    return report
