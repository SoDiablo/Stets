"""Maintenance tables: maintenance_plans, maintenance_records. Owner: Hilana.

Columns and constraints are fixed by the shared database schema (created in the initial migration).
Hilana owns this file from Milestone 2 on; column changes follow the schema change procedure.
"""

import enum
from datetime import date

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class MaintenanceType(enum.StrEnum):
    # Grass fields (Proje 1/2).
    BICME = "BICME"
    HAVALANDIRMA = "HAVALANDIRMA"
    GUBRELEME = "GUBRELEME"
    SULAMA = "SULAMA"
    CIM_EKIMI = "CIM_EKIMI"
    ILACLAMA = "ILACLAMA"
    # P3-Hi2 (#131, migration 0005): the other area types.
    ZEMIN_TEMIZLIGI = "ZEMIN_TEMIZLIGI"
    CIZGI_ZEMIN_BOYAMA = "CIZGI_ZEMIN_BOYAMA"
    FILE_KONTROLU = "FILE_KONTROLU"
    POTA_KONTROLU = "POTA_KONTROLU"
    SU_ANALIZI = "SU_ANALIZI"
    FILTRE_TEMIZLIGI = "FILTRE_TEMIZLIGI"
    HIJYEN_DEZENFEKSIYON = "HIJYEN_DEZENFEKSIYON"
    CIHAZ_BAKIMI = "CIHAZ_BAKIMI"
    TESISAT_KONTROLU = "TESISAT_KONTROLU"


class MaintenancePlan(Base):
    __tablename__ = "maintenance_plans"
    __table_args__ = (
        sa.CheckConstraint("period_days BETWEEN 1 AND 365", name="period_days_range"),  # BR-11
        sa.Index("ix_maintenance_plans_next_date_is_active", "next_date", "is_active"),
        MYSQL_TABLE_OPTIONS,
    )

    plan_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("facilities.facility_id"), nullable=False
    )
    maintenance_type: Mapped[MaintenanceType] = mapped_column(
        enum_type(MaintenanceType), nullable=False
    )
    period_days: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    last_date: Mapped[date | None] = mapped_column(sa.Date)
    # next_date = last_date + period_days (BR-11), calculated by the service.
    next_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("1"))


class MaintenanceRecord(Base):
    """Performed maintenance or repair (never edited or deleted, BR-15)."""

    __tablename__ = "maintenance_records"
    __table_args__ = (
        # BR-13: exactly one target — a facility or an equipment unit.
        sa.CheckConstraint(
            "(facility_id IS NULL) <> (equipment_id IS NULL)", name="exactly_one_target"
        ),
        sa.CheckConstraint("duration_min > 0", name="duration_min_positive"),
        # maintenance_date <= today (BR-13) is enforced by the service; MySQL CHECK cannot use
        # CURDATE().
        sa.Index(
            "ix_maintenance_records_facility_id_maintenance_date",
            "facility_id",
            "maintenance_date",
        ),
        MYSQL_TABLE_OPTIONS,
    )

    record_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    plan_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("maintenance_plans.plan_id"))
    facility_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("facilities.facility_id"))
    equipment_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("equipment.equipment_id"))
    performed_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    # Plan types or a free type for repairs (FR-32), so varchar rather than an enum.
    maintenance_type: Mapped[str] = mapped_column(sa.String(60), nullable=False)
    maintenance_date: Mapped[date] = mapped_column(sa.Date, nullable=False)
    materials_used: Mapped[str | None] = mapped_column(sa.String(500))
    duration_min: Mapped[int | None] = mapped_column(sa.Integer)
    notes: Mapped[str | None] = mapped_column(sa.String(1000))
