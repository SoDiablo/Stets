"""Facility tables: facilities, facility_status_history. Owner: Hilana.

Columns and constraints are fixed by the shared database schema (created in the initial migration).
Hilana owns this file from Milestone 2 on; column changes follow the schema change procedure.
"""

import enum
from datetime import datetime, time

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class FacilityStatus(enum.StrEnum):
    ACIK = "ACIK"
    BAKIMDA = "BAKIMDA"
    ARIZALI = "ARIZALI"
    KAPALI = "KAPALI"


class AreaType(enum.StrEnum):
    """P3-F0. One type per area; a multi-sport hall is modelled as separate areas."""

    # Sport areas (reservable)
    HALI_SAHA = "HALI_SAHA"
    BASKETBOL = "BASKETBOL"
    TENIS = "TENIS"
    VOLEYBOL = "VOLEYBOL"
    YUZME_HAVUZU = "YUZME_HAVUZU"
    FITNESS = "FITNESS"
    # Support areas (linked to a sport area through parent_facility_id)
    SOYUNMA_ODASI = "SOYUNMA_ODASI"
    DUS = "DUS"
    ORTAK_ALAN = "ORTAK_ALAN"


SUPPORT_AREA_TYPES = frozenset({AreaType.SOYUNMA_ODASI, AreaType.DUS, AreaType.ORTAK_ALAN})


class Facility(Base):
    __tablename__ = "facilities"
    __table_args__ = (
        sa.CheckConstraint("capacity > 0", name="capacity_positive"),
        sa.CheckConstraint("closes_at > opens_at", name="hours_order"),
        MYSQL_TABLE_OPTIONS,
    )

    facility_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(sa.String(120), unique=True, nullable=False)
    facility_type: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    surface_type: Mapped[str | None] = mapped_column(sa.String(60))
    location: Mapped[str | None] = mapped_column(sa.String(190))
    capacity: Mapped[int | None] = mapped_column(sa.Integer)
    status: Mapped[FacilityStatus] = mapped_column(
        enum_type(FacilityStatus), nullable=False, server_default=FacilityStatus.ACIK.value
    )
    # --- P3-F0 ---
    # shortcut: the default only keeps the Proje 2 create flow working; P3-Hi1 makes the field
    # required in the API.
    area_type: Mapped[AreaType] = mapped_column(
        enum_type(AreaType), nullable=False, server_default=AreaType.HALI_SAHA.value
    )
    # Support area (changing room, shower, common area) -> the sport area it serves (P3-Hi1).
    parent_facility_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("facilities.facility_id")
    )
    # QR / turnstile entry is used only where this is on (P3-K4).
    qr_enabled: Mapped[bool] = mapped_column(
        sa.Boolean, nullable=False, server_default=sa.text("0")
    )
    # Working hours in local time (Europe/Istanbul); default 08:00-23:00 (P3-H1).
    opens_at: Mapped[time] = mapped_column(
        sa.Time, nullable=False, server_default=sa.text("'08:00:00'")
    )
    closes_at: Mapped[time] = mapped_column(
        sa.Time, nullable=False, server_default=sa.text("'23:00:00'")
    )


class FacilityClosure(Base):
    """P3-F0. A closed time range for an area (fault or maintenance); never deleted, only made
    passive. Reservations inside it are postponed (P3-Hi3)."""

    __tablename__ = "facility_closures"
    __table_args__ = (
        sa.CheckConstraint("ends_at > starts_at", name="range_order"),
        sa.Index("ix_facility_closures_facility_id_starts_at", "facility_id", "starts_at"),
        MYSQL_TABLE_OPTIONS,
    )

    closure_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("facilities.facility_id"), nullable=False
    )
    starts_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    ends_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    reason: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    fault_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("fault_reports.fault_id"))
    plan_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("maintenance_plans.plan_id"))
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("1"))
    created_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )


class FacilityStatusHistory(Base):
    """Insert-only history of status changes with a mandatory reason (FR-25, D-05)."""

    __tablename__ = "facility_status_history"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    history_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("facilities.facility_id"), nullable=False
    )
    old_status: Mapped[FacilityStatus | None] = mapped_column(enum_type(FacilityStatus))
    new_status: Mapped[FacilityStatus] = mapped_column(enum_type(FacilityStatus), nullable=False)
    reason: Mapped[str] = mapped_column(sa.String(500), nullable=False)
    changed_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    changed_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
