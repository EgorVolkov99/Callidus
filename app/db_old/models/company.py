from __future__ import annotations

from typing import TYPE_CHECKING
from sqlalchemy import String, Text, Boolean, Integer, ForeignKey
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.db.base import Base, TimestampMixin

if TYPE_CHECKING:
    from app.db.models.equipment import Equipment


class Organization(Base, TimestampMixin):
    """
    Единый справочник организаций:
    - выпускающие документацию (НИКИМТ, ТД-Групп и др.)
    - изготовители оборудования (C.S.F. Inox, WIKA, ЧЗЭМ...)
    - поставщики оборудования
    """
    __tablename__ = "organizations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    full_name_rus: Mapped[str] = mapped_column(String(500), nullable=False)
    full_name_eng: Mapped[str] = mapped_column(String(500), default="")
    short_name_rus: Mapped[str] = mapped_column(String(255), default="")
    short_name_eng: Mapped[str] = mapped_column(String(255), default="")
    org_code: Mapped[str] = mapped_column(String(64), default="")  # Код для ИИ / ЕСКД
    notes: Mapped[str] = mapped_column(Text, default="")

    is_issuer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_manufacturer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_supplier: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_default_issuer: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    signers: Mapped[list["Signer"]] = relationship(
        back_populates="organization", cascade="all, delete-orphan"
    )
    manufactured_equipment: Mapped[list["Equipment"]] = relationship(
        back_populates="manufacturer", foreign_keys="Equipment.manufacturer_id"
    )
    supplied_equipment: Mapped[list["Equipment"]] = relationship(
        back_populates="supplier", foreign_keys="Equipment.supplier_id"
    )


class Signer(Base, TimestampMixin):
    __tablename__ = "signers"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    organization_id: Mapped[int | None] = mapped_column(
        ForeignKey("organizations.id", name="fk_signers_organization_id", ondelete="SET NULL"),
        index=True,
        nullable=True,
    )
    last_name_rus: Mapped[str] = mapped_column(String(128), nullable=False)
    last_name_eng: Mapped[str] = mapped_column(String(128), default="")
    initials_rus: Mapped[str] = mapped_column(String(32), default="")
    initials_eng: Mapped[str] = mapped_column(String(32), default="")
    position_rus: Mapped[str] = mapped_column(String(255), default="")
    position_eng: Mapped[str] = mapped_column(String(255), default="")
    role: Mapped[str] = mapped_column(
        String(32), default="designer"
    )  # designer | inspector | approver | norm_control | metrologist
    signature_filename: Mapped[str | None] = mapped_column(String(255), nullable=True)
    is_default_for_role: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    organization: Mapped["Organization | None"] = relationship(back_populates="signers")