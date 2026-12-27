from __future__ import annotations

from datetime import date, datetime
from enum import StrEnum
from typing import TYPE_CHECKING, Any
from sqlalchemy import String, Text, Integer, Date, DateTime, ForeignKey, JSON, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.project import Project
    from app.db.models.task import Task
    from app.db.models.document import Document, DocumentVersion


class ChangeOrderType(StrEnum):
    JOURNAL = "journal"  # Журнал изменений (до литеры О1)
    II = "ii"            # Извещение об изменении (ГОСТ 2.503)
    PI = "pi"            # Предварительное извещение


class RemarkStatus(StrEnum):
    NEW = "new"
    IN_PROGRESS = "in_progress"
    FIXED = "fixed"
    QUESTION = "question"   # Спорный вопрос заказчику
    REJECTED = "rejected"


class ChangeOrder(Base, TimestampMixin):
    __tablename__ = "change_orders"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )

    order_type: Mapped[str] = mapped_column(String(32), default=ChangeOrderType.II, nullable=False)
    designation: Mapped[str] = mapped_column(String(128), index=True, nullable=False)  # Шифр ИИ или № журнала
    reason_code: Mapped[str] = mapped_column(String(8), default="7")                   # Код причины 1–16 (ГОСТ 2.503)
    reason_text: Mapped[str] = mapped_column(String(500), default="Устранение ошибок")
    stock_instruction: Mapped[str] = mapped_column(String(255), default="Не отражается")  # Графа 12 ИИ
    impl_instruction: Mapped[str] = mapped_column(String(255), default="-")               # Графа 13 ИИ
    deadline: Mapped[date | None] = mapped_column(Date, nullable=True)
    status: Mapped[str] = mapped_column(String(32), default="draft", nullable=False)      # draft | issued | cancelled

    # Сгенерированные сопроводительные документы
    ii_docx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ii_pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ul_docx_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    ul_pdf_path: Mapped[str | None] = mapped_column(String(500), nullable=True)

    project: Mapped["Project"] = relationship(back_populates="change_orders")
    task: Mapped["Task | None"] = relationship(back_populates="change_orders")
    versions: Mapped[list["DocumentVersion"]] = relationship(back_populates="change_order")
    revision_entries: Mapped[list["RevisionEntry"]] = relationship(
        back_populates="change_order", cascade="all, delete-orphan"
    )
    remarks: Mapped[list["Remark"]] = relationship(back_populates="change_order")


class RevisionEntry(Base, TimestampMixin):
    """Запись для Листа регистрации изменений (Форма 2 ГОСТ 2.503) и графы 18 ИИ."""
    __tablename__ = "revision_entries"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )
    version_id: Mapped[int | None] = mapped_column(
        ForeignKey("document_versions.id", ondelete="SET NULL"), nullable=True
    )
    change_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("change_orders.id", ondelete="CASCADE"), nullable=True
    )

    rev_label: Mapped[str] = mapped_column(String(16), nullable=False)   # "1", "2" или "1Ж"
    sheets_changed: Mapped[str] = mapped_column(String(128), default="-")
    sheets_replaced: Mapped[str] = mapped_column(String(128), default="Все")
    sheets_new: Mapped[str] = mapped_column(String(128), default="-")
    sheets_annulled: Mapped[str] = mapped_column(String(128), default="-")
    total_sheets: Mapped[int | None] = mapped_column(Integer, nullable=True)
    doc_number: Mapped[str] = mapped_column(String(128), default="")     # Шифр ИИ
    incoming_doc: Mapped[str] = mapped_column(String(128), default="-")
    signer_name: Mapped[str] = mapped_column(String(128), default="")
    rev_date: Mapped[str] = mapped_column(String(32), default="")        # ДД.ММ.ГГГГ

    # Массив атомарных правок [{"label": "...", "old": "...", "new": "..."}] для графы 18 ИИ
    diff_summary_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)

    document: Mapped["Document"] = relationship(back_populates="revisions")
    change_order: Mapped["ChangeOrder | None"] = relationship(back_populates="revision_entries")


class Remark(Base, TimestampMixin):
    """Строка из входящего Реестра замечаний заказчика."""
    __tablename__ = "remarks"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    task_id: Mapped[int | None] = mapped_column(
        ForeignKey("tasks.id", ondelete="SET NULL"), nullable=True
    )
    change_order_id: Mapped[int | None] = mapped_column(
        ForeignKey("change_orders.id", ondelete="SET NULL"), nullable=True
    )

    source_filename: Mapped[str] = mapped_column(String(255), default="")
    row_index: Mapped[int] = mapped_column(Integer, default=0)
    raw_doc_ref: Mapped[str] = mapped_column(Text, default="")    # Колонка "Документ(ы)" из файла заказчика
    remark_text: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(32), default=RemarkStatus.NEW, nullable=False)
    response_text: Mapped[str] = mapped_column(Text, default="")  # Ответ для выгрузки ответного .docx

    project: Mapped["Project"] = relationship(back_populates="remarks")
    task: Mapped["Task | None"] = relationship(back_populates="remarks")
    change_order: Mapped["ChangeOrder | None"] = relationship(back_populates="remarks")
    document_links: Mapped[list["RemarkDocument"]] = relationship(
        back_populates="remark", cascade="all, delete-orphan"
    )


class RemarkDocument(Base):
    """M:N связь замечания с затронутыми документами."""
    __tablename__ = "remark_documents"
    __table_args__ = (
        UniqueConstraint("remark_id", "document_id", name="uq_remark_doc"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    remark_id: Mapped[int] = mapped_column(
        ForeignKey("remarks.id", ondelete="CASCADE"), index=True, nullable=False
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True, nullable=False
    )

    remark: Mapped["Remark"] = relationship(back_populates="document_links")
    document: Mapped["Document"] = relationship(back_populates="remark_links")


class BulkPatchLog(Base, TimestampMixin):
    """Журнал массовых замен по JSON для безопасного отката (Undo)."""
    __tablename__ = "bulk_patch_logs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    query_meta_json: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    affected_versions_json: Mapped[list[dict[str, Any]]] = mapped_column(JSON, default=list, nullable=False)
    reverted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
