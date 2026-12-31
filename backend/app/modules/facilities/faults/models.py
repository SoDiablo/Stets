"""Fault table: fault_reports. Owner: Hilana.

Columns and constraints are fixed by the shared database schema (created in the initial migration).
Hilana owns this file from Milestone 2 on; column changes follow the schema change procedure.
"""

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class FaultSeverity(enum.StrEnum):
    DUSUK = "DUSUK"
    ORTA = "ORTA"
    YUKSEK = "YUKSEK"


class FaultStatus(enum.StrEnum):
    ACIK = "ACIK"
    INCELEMEDE = "INCELEMEDE"
    ONARIMDA = "ONARIMDA"
    COZULDU = "COZULDU"
    HURDA = "HURDA"


class RoomFaultDegree(enum.StrEnum):
    """P3-F0: changing-room faults. KUCUK keeps the room open, BUYUK closes it (P3-Hi4)."""

    KUCUK = "KUCUK"
    BUYUK = "BUYUK"


class FaultReport(Base):
    __tablename__ = "fault_reports"
    __table_args__ = (
        # Exactly one target: equipment or facility.
        sa.CheckConstraint(
            "(facility_id IS NULL) <> (equipment_id IS NULL)", name="exactly_one_target"
        ),
        # affected_qty is required (> 0) for equipment faults.
        sa.CheckConstraint(
            "equipment_id IS NULL OR (affected_qty IS NOT NULL AND affected_qty > 0)",
            name="affected_qty_for_equipment",
        ),
        sa.Index("ix_fault_reports_status", "status"),
        MYSQL_TABLE_OPTIONS,
    )

    fault_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    equipment_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("equipment.equipment_id"))
    facility_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("facilities.facility_id"))
    reported_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    description: Mapped[str] = mapped_column(sa.String(1000), nullable=False)
    severity: Mapped[FaultSeverity] = mapped_column(enum_type(FaultSeverity), nullable=False)
    affected_qty: Mapped[int | None] = mapped_column(sa.Integer)
    status: Mapped[FaultStatus] = mapped_column(
        enum_type(FaultStatus), nullable=False, server_default=FaultStatus.ACIK.value
    )
    reported_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    resolved_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    # D-08: scrap request and approval (by the Depo Sorumlusu since P3-L4, #128).
    scrap_requested_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    scrap_requested_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    scrap_approved_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    scrap_approved_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    resolution_note: Mapped[str | None] = mapped_column(sa.String(1000))
    # P3-F0: set only for changing-room faults (P3-Hi4).
    room_fault_degree: Mapped[RoomFaultDegree | None] = mapped_column(enum_type(RoomFaultDegree))


class ScrapRequestStatus(enum.StrEnum):
    BEKLIYOR = "BEKLIYOR"
    ONAYLANDI = "ONAYLANDI"
    REDDEDILDI = "REDDEDILDI"


class ScrapRequest(Base):
    __tablename__ = "scrap_requests"
    __table_args__ = (sa.Index("ix_scrap_requests_status", "status"), MYSQL_TABLE_OPTIONS)

    request_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    fault_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("fault_reports.fault_id"), nullable=False
    )
    equipment_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("equipment.equipment_id"), nullable=False
    )
    quantity: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    reason: Mapped[str] = mapped_column(sa.String(1000), nullable=False)
    requested_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    requested_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    status: Mapped[ScrapRequestStatus] = mapped_column(
        enum_type(ScrapRequestStatus),
        nullable=False,
        server_default=ScrapRequestStatus.BEKLIYOR.value,
    )
    decided_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    decided_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    decision_note: Mapped[str | None] = mapped_column(sa.String(1000))
