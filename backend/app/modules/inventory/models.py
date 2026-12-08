"""Inventory tables: categories, equipment, stock_movements. Owner: Lina.

Columns and constraints are fixed by the shared database schema (created in the initial migration).
Lina owns this file from Milestone 2 on; column changes follow the schema change procedure.
"""

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class TrackType(enum.StrEnum):
    SAYIMLI = "SAYIMLI"
    SERINO = "SERINO"


class EquipmentStatus(enum.StrEnum):
    AKTIF = "AKTIF"
    PASIF = "PASIF"
    HURDA = "HURDA"


class MovementType(enum.StrEnum):
    GIRIS = "GIRIS"
    CIKIS = "CIKIS"
    ZIMMET = "ZIMMET"
    IADE = "IADE"
    DUZELTME = "DUZELTME"
    HURDA = "HURDA"
    ARIZA = "ARIZA"
    ONARIM = "ONARIM"


class MovementDirection(enum.StrEnum):
    ARTI = "ARTI"
    EKSI = "EKSI"


class Category(Base):
    __tablename__ = "categories"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    category_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    # utf8mb4_turkish_ci makes this unique index case-insensitive with Turkish rules.
    category_name: Mapped[str] = mapped_column(sa.String(80), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(sa.String(255))


class Equipment(Base):
    __tablename__ = "equipment"
    __table_args__ = (
        sa.CheckConstraint("stock_qty >= 0", name="stock_qty_non_negative"),  # BR-01
        sa.CheckConstraint("min_stock >= 0", name="min_stock_non_negative"),  # BR-02
        sa.CheckConstraint("faulty_qty >= 0", name="faulty_qty_non_negative"),
        # D-12: one row per serial-numbered unit; counted equipment has no serial number.
        sa.CheckConstraint(
            "(track_type = 'SAYIMLI' AND serial_no IS NULL)"
            " OR (track_type = 'SERINO' AND serial_no IS NOT NULL AND stock_qty <= 1)",
            name="track_type_serial_no",
        ),
        sa.Index("ix_equipment_category_id", "category_id"),
        sa.Index("ix_equipment_name", "name"),
        sa.Index("ix_equipment_status", "status"),
        MYSQL_TABLE_OPTIONS,
    )

    equipment_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    category_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("categories.category_id"), nullable=False
    )
    name: Mapped[str] = mapped_column(sa.String(120), nullable=False)
    track_type: Mapped[TrackType] = mapped_column(enum_type(TrackType), nullable=False)
    serial_no: Mapped[str | None] = mapped_column(sa.String(80), unique=True)  # BR-05
    unit: Mapped[str] = mapped_column(sa.String(20), nullable=False)
    stock_qty: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=sa.text("0"))
    min_stock: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    faulty_qty: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=sa.text("0"))
    status: Mapped[EquipmentStatus] = mapped_column(
        enum_type(EquipmentStatus), nullable=False, server_default=EquipmentStatus.AKTIF.value
    )


class StockMovement(Base):
    """Insert-only movement history (FR-08, BR-15)."""

    __tablename__ = "stock_movements"
    __table_args__ = (
        sa.CheckConstraint("quantity > 0", name="quantity_positive"),
        # D-04: direction is used only (and always) by DUZELTME.
        sa.CheckConstraint(
            "(movement_type = 'DUZELTME' AND direction IS NOT NULL)"
            " OR (movement_type <> 'DUZELTME' AND direction IS NULL)",
            name="direction_only_for_correction",
        ),
        sa.Index("ix_stock_movements_equipment_id_movement_date", "equipment_id", "movement_date"),
        MYSQL_TABLE_OPTIONS,
    )

    movement_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    equipment_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("equipment.equipment_id"), nullable=False
    )
    user_id: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    movement_type: Mapped[MovementType] = mapped_column(enum_type(MovementType), nullable=False)
    direction: Mapped[MovementDirection | None] = mapped_column(enum_type(MovementDirection))
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    movement_date: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    note: Mapped[str | None] = mapped_column(sa.String(500))
    # D-04: optional references for traceability.
    assignment_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("assignments.assignment_id")
    )
    fault_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("fault_reports.fault_id"))
