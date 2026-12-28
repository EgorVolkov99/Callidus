from __future__ import annotations

from enum import StrEnum
from sqlalchemy import String, Text, Integer, Boolean, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin


class JobStatus(StrEnum):
    QUEUED = "queued"
    PROCESSING = "processing"
    COMPLETED = "completed"
    FAILED = "failed"
    INTERRUPTED = "interrupted"
    CANCELLED = "cancelled"


class GenerationJob(Base, TimestampMixin):
    __tablename__ = "generation_jobs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    batch_uuid: Mapped[str] = mapped_column(String(36), unique=True, index=True, nullable=False)
    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="SET NULL"), nullable=True
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )

    status: Mapped[str] = mapped_column(String(32), default=JobStatus.QUEUED, nullable=False)
    need_docx: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    need_pdf: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    need_zip: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    master_title_override: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language_override: Mapped[str | None] = mapped_column(String(32), nullable=True)
    issuing_org_override_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_generation_jobs_issuing_org_id", ondelete="SET NULL"),
        nullable=True,
    )

    total_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    completed_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    error_items: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    archive_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    global_log: Mapped[str] = mapped_column(Text, default="В очереди...")

    items: Mapped[list["GenerationJobItem"]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )


class GenerationJobItem(Base, TimestampMixin):
    __tablename__ = "generation_job_items"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    job_id: Mapped[int] = mapped_column(
        ForeignKey("generation_jobs.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), nullable=True
    )
    version_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True
    )

    display_name: Mapped[str] = mapped_column(String(500), default="")
    status: Mapped[str] = mapped_column(String(32), default=JobStatus.QUEUED, nullable=False)
    stage: Mapped[str] = mapped_column(String(128), default="Ожидание...")
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_traceback: Mapped[str | None] = mapped_column(Text, nullable=True)

    job: Mapped["GenerationJob"] = relationship(back_populates="items")
