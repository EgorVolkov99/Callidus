from __future__ import annotations
from datetime import datetime
from sqlalchemy import DateTime

from enum import StrEnum
from typing import TYPE_CHECKING, Any
from sqlalchemy import (
    String,
    Integer,
    Boolean,
    ForeignKey,
    JSON,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.project import Project
    from app.db.models.equipment import ProjectEquipment
    from app.db.models.task import TaskDocument
    from app.db.models.change import ChangeOrder, RevisionEntry, RemarkDocument
    from app.db.models.company import Organization


class DocVersionStatus(StrEnum):
    DRAFT = "draft"              # В разработке
    IN_REVIEW = "in_review"      # На согласовании
    APPROVED = "approved"        # Утвержден (immutable)
    SUPERSEDED = "superseded"    # Заменен новой версией
    ANNULLED = "annulled"        # Аннулирован


class Document(Base, TimestampMixin):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )

    doc_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)  # passport, manual, tk, toir, kttd...
    designation: Mapped[str] = mapped_column(String(255), index=True, default="")
    document_kks: Mapped[str] = mapped_column(String(255), default="")
    inv_num: Mapped[str | None] = mapped_column(String(64), nullable=True)  # Инв. № по ГОСТ 2.501
    title_rus: Mapped[str] = mapped_column(String(500), default="")
    title_eng: Mapped[str] = mapped_column(String(500), default="")

    # Переопределение настроек проекта (если None — наследуются от Project)
    master_title_override: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language_override: Mapped[str | None] = mapped_column(String(32), nullable=True)
    issuing_org_override_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_documents_issuing_org_override_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    deleted_at: Mapped[datetime | None] = mapped_column(
        DateTime(timezone=True), index=True, nullable=True
    )

    is_group: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_rebuild: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    # Указатель на актуальную версию (use_alter=True разрывает циклический FK в SQLite/Alembic)
    current_version_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_versions.id", use_alter=True, name="fk_document_current_version", ondelete="SET NULL"),
        nullable=True,
    )

    project: Mapped["Project"] = relationship(back_populates="documents")
    versions: Mapped[list["DocumentVersion"]] = relationship(
        back_populates="document",
        foreign_keys="DocumentVersion.document_id",
        order_by="DocumentVersion.version_num",
        cascade="all, delete-orphan",
    )
    current_version: Mapped["DocumentVersion | None"] = relationship(
        foreign_keys=[current_version_id],
        post_update=True,
    )
    equipment_links: Mapped[list["DocumentEquipment"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    task_links: Mapped[list["TaskDocument"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    outgoing_links: Mapped[list["DocumentLink"]] = relationship(
        back_populates="source_document",
        foreign_keys="DocumentLink.source_doc_id",
        cascade="all, delete-orphan",
    )
    incoming_links: Mapped[list["DocumentLink"]] = relationship(
        back_populates="target_document",
        foreign_keys="DocumentLink.target_doc_id",
        cascade="all, delete-orphan",
    )
    revisions: Mapped[list["RevisionEntry"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    remark_links: Mapped[list["RemarkDocument"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )
    issuing_org_override: Mapped["Organization | None"] = relationship()


class DocumentEquipment(Base):
    """M:N связь документа с позициями оборудования проекта."""
    __tablename__ = "document_equipment"
    __table_args__ = (
        UniqueConstraint("document_id", "project_equipment_id", name="uq_doc_proj_eq"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    project_equipment_id: Mapped[int] = mapped_column(
        ForeignKey("project_equipment.id", ondelete="CASCADE"), index=True, nullable=False
    )
    sort_order: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="equipment_links")
    project_equipment: Mapped["ProjectEquipment"] = relationship(back_populates="document_links")


class DocumentLink(Base):
    """Явная связь между документами (например, ПС ссылается на групповое РЭ)."""
    __tablename__ = "document_links"
    __table_args__ = (
        UniqueConstraint("source_doc_id", "target_doc_id", "link_type", name="uq_doc_link"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_doc_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    target_doc_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    link_type: Mapped[str] = mapped_column(String(64), default="references")  # references_manual | belongs_to_set

    source_document: Mapped["Document"] = relationship(
        back_populates="outgoing_links", foreign_keys=[source_doc_id]
    )
    target_document: Mapped["Document"] = relationship(
        back_populates="incoming_links", foreign_keys=[target_doc_id]
    )


class DocumentVersion(Base, TimestampMixin):
    """Иммутабельный снимок версии документа (ГОСТ 2.051)."""
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_num", name="uq_doc_version_num"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_num: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    revision_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False)  # Официальный № изм. (0 = первичный)
    status: Mapped[str] = mapped_column(String(32), default=DocVersionStatus.DRAFT, nullable=False)

    # Контент документа (только разделы) и полный склеенный снапшот на момент сборки
    user_content_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    resolved_snapshot_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Артефакты и целостность (для УЛ по ГОСТ 2.051)
    template_bundle_hash: Mapped[str] = mapped_column(String(64), default="")
    docx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    docx_sha256: Mapped[str] = mapped_column(String(64), default="")
    pdf_sha256: Mapped[str] = mapped_column(String(64), default="")
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # Результаты Pre-flight Линтера
    linter_report_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    linter_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    change_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("change_orders.id", ondelete="SET NULL"), nullable=True
    )

    document: Mapped["Document"] = relationship(
        back_populates="versions", foreign_keys=[document_id]
    )
    change_order: Mapped["ChangeOrder | None"] = relationship(back_populates="versions")