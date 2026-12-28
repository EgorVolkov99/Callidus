from __future__ import annotations

from enum import StrEnum
from typing import TYPE_CHECKING, Any
from sqlalchemy import (
    String,
    Text,
    Integer,
    Boolean,
    ForeignKey,
    JSON,
    UniqueConstraint,
    CheckConstraint,
)

from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, SoftDeleteMixin

if TYPE_CHECKING:
    from app.db.models.project import Project
    from app.db.models.equipment import ProjectEquipment
    from app.db.models.task import TaskDocument
    from app.db.models.change import ChangeOrder, RevisionEntry, RemarkDocument
    from app.db.models.company import Organization


class DocVersionStatus(StrEnum):
    DRAFT = "draft"
    IN_REVIEW = "in_review"
    APPROVED = "approved"
    SUPERSEDED = "superseded"
    ANNULLED = "annulled"

    @property
    def is_immutable(self) -> bool:
        return self in {
            DocVersionStatus.APPROVED,
            DocVersionStatus.SUPERSEDED,
            DocVersionStatus.ANNULLED,
        }


class EquipmentLinkRole(StrEnum):
    PRIMARY = "primary"
    ANALOG = "analog"
    COMPONENT = "component"


class DocumentLinkType(StrEnum):
    REFERENCES = "references"
    DERIVED_FROM = "derived_from"
    SUPPLEMENTS = "supplements"


class LinkSyncPolicy(StrEnum):
    STRICT = "strict"
    SOFT = "soft"
    MANUAL = "manual"


class DriftStatus(StrEnum):
    SYNCED = "synced"
    SOFT_DRIFT = "soft_drift"
    DRIFTED = "drifted"



class Document(Base, TimestampMixin, SoftDeleteMixin):
    __tablename__ = "documents"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )

    doc_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    designation: Mapped[str] = mapped_column(String(255), index=True, default="")
    document_kks: Mapped[str] = mapped_column(String(255), default="")
    inv_num: Mapped[str | None] = mapped_column(String(64), nullable=True)
    title_rus: Mapped[str] = mapped_column(String(500), default="")
    title_eng: Mapped[str] = mapped_column(String(500), default="")

    master_title_override: Mapped[str | None] = mapped_column(String(64), nullable=True)
    language_override: Mapped[str | None] = mapped_column(String(32), nullable=True)
    issuing_org_override_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_documents_issuing_org_override_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )

    # Ручное переопределение отображения систем на титульном листе (если систем много)
    system_display_override_rus: Mapped[str | None] = mapped_column(String(500), nullable=True)
    system_display_override_eng: Mapped[str | None] = mapped_column(String(500), nullable=True)

    is_group: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    needs_rebuild: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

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
    role: Mapped[str] = mapped_column(
        String(32), default=EquipmentLinkRole.PRIMARY, nullable=False
    )

    document: Mapped["Document"] = relationship(back_populates="equipment_links")
    project_equipment: Mapped["ProjectEquipment"] = relationship(back_populates="document_links")


class DocumentLink(Base):
    """Явная связь между документами (например, ПС ссылается на групповое РЭ)."""
    __tablename__ = "document_links"
    __table_args__ = (
        UniqueConstraint("source_doc_id", "target_doc_id", "link_type", name="uq_doc_link"),
        CheckConstraint("source_doc_id != target_doc_id", name="ck_doc_link_no_self_loop"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    source_doc_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    target_doc_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    link_type: Mapped[str] = mapped_column(String(64), default="references")
    sync_policy: Mapped[str] = mapped_column(
        String(32), default=LinkSyncPolicy.SOFT, nullable=False
    )

    source_document: Mapped["Document"] = relationship(
        back_populates="outgoing_links", foreign_keys=[source_doc_id]
    )
    target_document: Mapped["Document"] = relationship(
        back_populates="incoming_links", foreign_keys=[target_doc_id]
    )


class DocumentVersion(Base, TimestampMixin, SoftDeleteMixin):
    """Снимок версии документа (ГОСТ 2.051)."""
    __tablename__ = "document_versions"
    __table_args__ = (
        UniqueConstraint("document_id", "version_num", name="uq_doc_version_num"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_num: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    revision_num: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=DocVersionStatus.DRAFT, nullable=False)

    user_content_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    signing_dates: Mapped[dict[str, str]] = mapped_column(JSON, default=dict, nullable=False)
    resolved_snapshot_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    # Хэш контекста на момент последней сборки DOCX/PDF (инвалидация PDF на DRAFT)
    rendered_context_hash: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    drift_status: Mapped[str] = mapped_column(
        String(32), default=DriftStatus.SYNCED, index=True, nullable=False
    )
    drift_reasons_json: Mapped[list[dict[str, Any]]] = mapped_column(
        JSON, default=list, nullable=False
    )
    rendered_builder_backend: Mapped[str] = mapped_column(
        String(32), default="docxtpl", nullable=False
    )
    rendered_builder_version: Mapped[str] = mapped_column(
        String(32), default="1.0.0", nullable=False
    )
    ssot_sources_json: Mapped[dict[str, Any]] = mapped_column(
        JSON, default=dict, nullable=False
    )
    template_bundle_hash: Mapped[str] = mapped_column(String(64), default="")
    docx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    docx_sha256: Mapped[str] = mapped_column(String(64), default="")
    pdf_sha256: Mapped[str] = mapped_column(String(64), default="")
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)

    linter_report_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    linter_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    change_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("change_orders.id", ondelete="SET NULL"), nullable=True
    )

    document: Mapped["Document"] = relationship(
        back_populates="versions", foreign_keys=[document_id]
    )
    change_order: Mapped["ChangeOrder | None"] = relationship(back_populates="versions")

    overrides: Mapped[list["DocumentVersionOverride"]] = relationship(
        back_populates="version", cascade="all, delete-orphan"
    )


class DocumentVersionOverride(Base, TimestampMixin):
    """Аудируемое локальное переопределение наследуемого поля в конкретной версии."""
    __tablename__ = "document_version_overrides"
    __table_args__ = (
        UniqueConstraint("version_id", "field_path", name="uq_doc_ver_override_path"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    version_id: Mapped[int] = mapped_column(
        ForeignKey("document_versions.id", ondelete="CASCADE"), index=True, nullable=False
    )
    field_path: Mapped[str] = mapped_column(String(255), nullable=False)
    value_json: Mapped[Any] = mapped_column(JSON, nullable=True)
    reason: Mapped[str] = mapped_column(Text, default="", nullable=False)
    author: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    approved_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    version: Mapped["DocumentVersion"] = relationship(back_populates="overrides")
