"""Фасад универсальной корзины (реэкспорт из пакета app.services.trash)."""
from app.services.trash import (
    TRASH_RETENTION_DAYS,
    ENTITY_MODEL_MAP,
    EntityType,
    TrashConflictError,
    TrashNotFoundError,
    TrashValidationError,
    empty_trash,
    estimate_delete_impact,
    get_trash_counts,
    hard_delete_entity,
    list_trash_summary,
    purge_expired_trash,
    restore_entity,
    soft_delete_entities,
)

__all__ = [
    "TRASH_RETENTION_DAYS",
    "ENTITY_MODEL_MAP",
    "EntityType",
    "TrashConflictError",
    "TrashNotFoundError",
    "TrashValidationError",
    "estimate_delete_impact",
    "soft_delete_entities",
    "restore_entity",
    "get_trash_counts",
    "list_trash_summary",
    "hard_delete_entity",
    "empty_trash",
    "purge_expired_trash",
]
