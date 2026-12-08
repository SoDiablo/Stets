"""Facility tables: facilities, facility_status_history. Owner: Hilana.

Columns and constraints are fixed by the shared database schema (created in the initial migration).
Hilana owns this file from Milestone 2 on; column changes follow the schema change procedure.
"""

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class FacilityStatus(enum.StrEnum):
    ACIK = "ACIK"
    BAKIMDA = "BAKIMDA"
    ARIZALI = "ARIZALI"
    KAPALI = "KAPALI"


class Facility(Base):
    __tablename__ = "facilities"
    __table_args__ = (
        sa.CheckConstraint("capacity > 0", name="capacity_positive"),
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
