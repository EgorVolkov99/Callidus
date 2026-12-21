from __future__ import annotations

from typing import TYPE_CHECKING, Any
from sqlalchemy import String, Text, Integer, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.equipment import ProjectEquipment
    from app.db.models.task import Task
    from app.db.models.document import Document
    from app.db.models.change import ChangeOrder, Remark
    from app.db.models.company import Organization


class Project(Base, TimestampMixin):
    __tablename__ = "projects"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    code: Mapped[str] = mapped_column(String(64), unique=True, index=True, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str] = mapped_column(Text, default="")

    # Дефолтные настройки генерации для проекта
    master_title: Mapped[str] = mapped_column(String(64), default="nikimt", nullable=False)
    language: Mapped[str] = mapped_column(String(32), default="rus-eng", nullable=False)
    render_backend: Mapped[str] = mapped_column(String(32), default="word", nullable=False)  # word | latex
    issuing_org_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_projects_issuing_org_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )

    # Объект (например, АЭС «АККУЮ»)
    plant_name_rus: Mapped[str] = mapped_column(String(255), default="")
    plant_name_eng: Mapped[str] = mapped_column(String(255), default="")

    # Маски автогенерации шифров и доп. реквизиты (подписанты проекта и т.д.)
    designation_masks: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    extra_config: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    # Связи
    systems: Mapped[list["ProjectSystem"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    equipment_items: Mapped[list["ProjectEquipment"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    tasks: Mapped[list["Task"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    assets: Mapped[list["ProjectAsset"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    change_orders: Mapped[list["ChangeOrder"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    remarks: Mapped[list["Remark"]] = relationship(
        back_populates="project", cascade="all, delete-orphan"
    )
    issuing_org: Mapped["Organization | None"] = relationship(
    )


class ProjectSystem(Base, TimestampMixin):
    """Технологическая система внутри проекта (единый источник правды для титулов)."""
    __tablename__ = "project_systems"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    parent_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_systems.id", name="fk_project_systems_parent_id", ondelete="CASCADE"),
        index=True,
        nullable=True,
    )
    code: Mapped[str] = mapped_column(String(64), nullable=False)  # например, 00KPG
    name_rus: Mapped[str] = mapped_column(String(500), nullable=False)
    name_eng: Mapped[str] = mapped_column(String(500), default="")
    building_rus: Mapped[str] = mapped_column(String(255), default="")
    building_eng: Mapped[str] = mapped_column(String(255), default="")

    project: Mapped["Project"] = relationship(back_populates="systems")
    equipment_items: Mapped[list["ProjectEquipment"]] = relationship(back_populates="system")
    parent: Mapped["ProjectSystem | None"] = relationship(
        remote_side=[id], back_populates="subsystems"
    )
    subsystems: Mapped[list["ProjectSystem"]] = relationship(
        back_populates="parent", cascade="all, delete-orphan"
    )


class ProjectAsset(Base, TimestampMixin):
    """Управляемые графические файлы проекта (схемы, эскизы, логотипы)."""
    __tablename__ = "project_assets"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    original_filename: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(500), nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), default="")
    asset_type: Mapped[str] = mapped_column(String(32), default="image")  # image | schema | logo

    project: Mapped["Project"] = relationship(back_populates="assets")
