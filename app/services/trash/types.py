from __future__ import annotations

from datetime import datetime, timedelta, timezone
from enum import StrEnum
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models import (
    Document,
    DocumentEquipment,
    DocumentVersion,
    Equipment,
    Project,
    ProjectEquipment,
    ProjectSystem,
    Task,
)

TRASH_RETENTION_DAYS = 30


class EntityType(StrEnum):
    PROJECT = "project"
    SYSTEM = "system"
    EQUIPMENT = "equipment"
    PROJECT_EQUIPMENT = "project_equipment"
    TASK = "task"
    DOCUMENT = "document"
    VERSION = "version"


ENTITY_MODEL_MAP = {
    EntityType.PROJECT: Project,
    EntityType.SYSTEM: ProjectSystem,
    EntityType.EQUIPMENT: Equipment,
    EntityType.PROJECT_EQUIPMENT: ProjectEquipment,
    EntityType.TASK: Task,
    EntityType.DOCUMENT: Document,
    EntityType.VERSION: DocumentVersion,
}

# Порядок безопасного окончательного удаления снизу вверх
PURGE_ORDER: tuple[EntityType, ...] = (
    EntityType.VERSION,
    EntityType.DOCUMENT,
    EntityType.TASK,
    EntityType.PROJECT_EQUIPMENT,
    EntityType.SYSTEM,
    EntityType.EQUIPMENT,
    EntityType.PROJECT,
)


class TrashNotFoundError(ValueError):
    """Сущность не найдена."""


class TrashConflictError(ValueError):
    """Окончательное удаление невозможно из-за активных ссылок."""


class TrashValidationError(ValueError):
    """Некорректный тип сущности или нарушение бизнес-ограничений."""


def parse_entity_type(raw: str) -> EntityType:
    try:
        return EntityType(raw)
    except ValueError as exc:
        allowed = ", ".join(e.value for e in EntityType)
        raise TrashValidationError(
            f"Неизвестный тип сущности '{raw}'. Допустимые: {allowed}."
        ) from exc


def collect_descendant_system_ids(
    db: Session, root_ids: list[int], *, active_only: bool = True
) -> list[int]:
    """Рекурсивно находит ID всех дочерних подсистем для переданных систем."""
    if not root_ids:
        return []
    visited: set[int] = set(root_ids)
    frontier: list[int] = list(root_ids)
    descendants: list[int] = []

    while frontier:
        stmt = select(ProjectSystem.id).where(ProjectSystem.parent_id.in_(frontier))
        if active_only:
            stmt = stmt.where(ProjectSystem.deleted_at.is_(None))
        children = [cid for cid in db.scalars(stmt).all() if cid not in visited]
        if not children:
            break
        visited.update(children)
        descendants.extend(children)
        frontier = children

    return descendants


def active_doc_ids_for_pe(db: Session, pe_ids: list[int]) -> list[int]:
    if not pe_ids:
        return []
    return list(
        db.scalars(
            select(Document.id)
            .join(DocumentEquipment, DocumentEquipment.document_id == Document.id)
            .where(
                Document.deleted_at.is_(None),
                DocumentEquipment.project_equipment_id.in_(pe_ids),
            )
            .distinct()
        ).all()
    )


def compute_days_left(deleted_at: datetime | None, now: datetime) -> int:
    if not deleted_at:
        return TRASH_RETENTION_DAYS
    dt = deleted_at if deleted_at.tzinfo is not None else deleted_at.replace(tzinfo=timezone.utc)
    expires_at = dt + timedelta(days=TRASH_RETENTION_DAYS)
    return max(0, (expires_at - now).days)
