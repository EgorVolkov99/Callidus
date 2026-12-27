from __future__ import annotations

from datetime import date
from enum import StrEnum
from typing import TYPE_CHECKING
from sqlalchemy import String, Text, Integer, Date, ForeignKey, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, SoftDeleteMixin

if TYPE_CHECKING:
    from app.db.models.project import Project
    from app.db.models.equipment import ProjectEquipment
    from app.db.models.document import Document, DocumentVersion
    from app.db.models.change import ChangeOrder, Remark
    from app.db.models.company import Organization


class TaskStatus(StrEnum):
    OPEN = "open"
    IN_PROGRESS = "in_progress"
    IN_REVIEW = "in_review"
    DONE = "done"
    ARCHIVED = "archived"


class TaskType(StrEnum):
    INITIAL_RELEASE = "initial_release"
    REMARK_FIX = "remark_fix"
    REVISION = "revision"


class Task(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "tasks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")
    task_type: Mapped[str] = mapped_column(String(32), default=TaskType.INITIAL_RELEASE, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=TaskStatus.OPEN, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)

    # Переопределение параметров оформления на уровне задачи
    master_title_override: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language_override: Mapped[str | None] = mapped_column(String(32), nullable=True)
    issuing_org_override_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_tasks_issuing_org_override_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )

    project: Mapped["Project"] = relationship(back_populates="tasks")
    issuing_org_override: Mapped["Organization | None"] = relationship()
    equipment_links: Mapped[list["TaskEquipment"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )
    document_links: Mapped[list["TaskDocument"]] = relationship(
        back_populates="task", cascade="all, delete-orphan"
    )
    change_orders: Mapped[list["ChangeOrder"]] = relationship(back_populates="task")
    remarks: Mapped[list["Remark"]] = relationship(back_populates="task")


class TaskEquipment(Base):
    """Оборудование проекта, включённое в рамки данной задачи (строки Матрицы комплектности)."""
    __tablename__ = "task_equipment"
    __table_args__ = (
        UniqueConstraint("task_id", "project_equipment_id", name="uq_task_proj_eq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_equipment_id: Mapped[int] = mapped_column(
        ForeignKey("project_equipment.id", ondelete="CASCADE"), index=True, nullable=False
    )

    task: Mapped["Task"] = relationship(back_populates="equipment_links")
    project_equipment: Mapped["ProjectEquipment"] = relationship(back_populates="task_links")


class TaskDocument(Base, TimestampMixin):
    """Документы, разрабатываемые или изменяемые в рамках задачи (ячейки Матрицы)."""
    __tablename__ = "task_documents"
    __table_args__ = (
        UniqueConstraint("task_id", "document_id", name="uq_task_doc"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    task_id: Mapped[int] = mapped_column(
        ForeignKey("tasks.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    target_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True
    )
    status: Mapped[str] = mapped_column(String(32), default="todo", nullable=False)

    task: Mapped["Task"] = relationship(back_populates="document_links")
    document: Mapped["Document"] = relationship(back_populates="task_links")
    target_version: Mapped["DocumentVersion | None"] = relationship()
