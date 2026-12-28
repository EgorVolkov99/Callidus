from __future__ import annotations

from typing import TYPE_CHECKING, Any
from sqlalchemy import String, Text, Integer, ForeignKey, JSON
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin, SoftDeleteMixin

if TYPE_CHECKING:
    from app.db.models.project import Project, ProjectSystem
    from app.db.models.document import DocumentEquipment
    from app.db.models.task import TaskEquipment
    from app.db.models.company import Organization


class Equipment(Base, TimestampMixin, SoftDeleteMixin):
    """Глобальный справочник изделий (не привязан к конкретному проекту)."""
    __tablename__ = "equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name_rus: Mapped[str] = mapped_column(String(255), index=True, nullable=False)
    name_eng: Mapped[str] = mapped_column(String(255), default="")
    brand: Mapped[str] = mapped_column(String(255), index=True, default="")
    model: Mapped[str] = mapped_column(String(255), index=True, default="")
    okpd_code: Mapped[str] = mapped_column(String(64), default="")
    kd_designation: Mapped[str] = mapped_column(String(255), default="")
    manufacturer_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_equipment_manufacturer_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    supplier_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_equipment_supplier_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    image_path: Mapped[str | None] = mapped_column(String(500), nullable=True)
    notes: Mapped[str] = mapped_column(Text, default="")
    default_specs: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ssot_data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    project_usages: Mapped[list["ProjectEquipment"]] = relationship(
        back_populates="equipment", cascade="all, delete-orphan"
    )
    manufacturer: Mapped["Organization | None"] = relationship(
        back_populates="manufactured_equipment", foreign_keys=[manufacturer_id]
    )
    supplier: Mapped["Organization | None"] = relationship(
        back_populates="supplied_equipment", foreign_keys=[supplier_id]
    )


class ProjectEquipment(Base, TimestampMixin, SoftDeleteMixin):
    """Конкретная позиция изделия внутри проекта (на корневом уровне или в системе/подсистеме)."""
    __tablename__ = "project_equipment"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), index=True, nullable=False
    )
    equipment_id: Mapped[int] = mapped_column(
        ForeignKey("equipment.id", ondelete="RESTRICT"), index=True, nullable=False
    )
    system_id: Mapped[int | None] = mapped_column(
        ForeignKey("project_systems.id", ondelete="SET NULL"), index=True, nullable=True
    )

    kks_code: Mapped[str] = mapped_column(String(128), index=True, default="")
    serial_number: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    list_position: Mapped[str] = mapped_column(String(64), default="")
    safety_class: Mapped[str] = mapped_column(String(32), default="")
    seismic_category: Mapped[str] = mapped_column(String(32), default="")
    pnae_group: Mapped[str] = mapped_column(String(32), default="")
    climate_execution: Mapped[str] = mapped_column(String(128), default="")
    extra_params: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)
    ssot_overrides: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict, nullable=False)

    project: Mapped["Project"] = relationship(back_populates="equipment_items")
    equipment: Mapped["Equipment"] = relationship(back_populates="project_usages")
    system: Mapped["ProjectSystem | None"] = relationship(back_populates="equipment_items")

    document_links: Mapped[list["DocumentEquipment"]] = relationship(
        back_populates="project_equipment", cascade="all, delete-orphan"
    )
    task_links: Mapped[list["TaskEquipment"]] = relationship(
        back_populates="project_equipment", cascade="all, delete-orphan"
    )
