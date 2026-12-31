"""Reservation tables: reservations, reservation_equipment_requests, area_equipment_limits.

P3-F0, filled by P3-H1–H4. Owner: Hussam. Nothing is deleted; a reservation changes status.
"""

import enum
from datetime import datetime

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk
from app.modules.facilities.facilities.service import AreaType


class ReservationStatus(enum.StrEnum):
    AKTIF = "AKTIF"
    IPTAL = "IPTAL"
    ERTELENDI = "ERTELENDI"
    TAMAMLANDI = "TAMAMLANDI"
    GELMEDI = "GELMEDI"


class EquipmentRequestStatus(enum.StrEnum):
    BEKLIYOR = "BEKLIYOR"  # not enough stock, waiting for Depo
    ATANDI = "ATANDI"  # assigned (automatically or by Depo)
    REDDEDILDI = "REDDEDILDI"
    IPTAL = "IPTAL"  # the reservation was cancelled or postponed


class Reservation(Base):
    __tablename__ = "reservations"
    __table_args__ = (
        sa.CheckConstraint("ends_at > starts_at", name="range_order"),
        # One AKTIF reservation per area and start time (P3-H1). The generated column is NULL for
        # every other status, and MySQL allows any number of NULLs in a unique index.
        sa.UniqueConstraint("facility_id", "active_starts_at"),
        sa.Index("ix_reservations_member_user_id_starts_at", "member_user_id", "starts_at"),
        sa.Index("ix_reservations_status_ends_at", "status", "ends_at"),
        MYSQL_TABLE_OPTIONS,
    )

    reservation_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    facility_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("facilities.facility_id"), nullable=False
    )
    member_user_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("users.user_id"), nullable=False
    )
    # The member, or the Yönetici / Teknik Personel who booked for them.
    created_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    # Set for the reservations of a fixed-hour subscription (P3-L1).
    subscription_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("subscriptions.subscription_id")
    )
    starts_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)  # UTC
    ends_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)  # UTC
    status: Mapped[ReservationStatus] = mapped_column(
        enum_type(ReservationStatus), nullable=False, server_default=ReservationStatus.AKTIF.value
    )
    active_starts_at: Mapped[datetime | None] = mapped_column(
        sa.DateTime, sa.Computed("IF(status = 'AKTIF', starts_at, NULL)", persisted=True)
    )
    status_reason: Mapped[str | None] = mapped_column(sa.String(500))
    status_changed_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    status_changed_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )


class ReservationEquipmentRequest(Base):
    """Optional equipment pre-request of a reservation (P3-H3)."""

    __tablename__ = "reservation_equipment_requests"
    __table_args__ = (
        sa.CheckConstraint("requested_qty > 0", name="requested_qty_positive"),
        sa.CheckConstraint(
            "approved_qty IS NULL OR approved_qty > 0", name="approved_qty_positive"
        ),
        sa.Index("ix_reservation_equipment_requests_status", "status"),
        MYSQL_TABLE_OPTIONS,
    )

    request_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    reservation_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("reservations.reservation_id"), nullable=False
    )
    equipment_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("equipment.equipment_id"), nullable=False
    )
    requested_qty: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    # Set when Depo changes the quantity.
    approved_qty: Mapped[int | None] = mapped_column(sa.Integer)
    note: Mapped[str | None] = mapped_column(sa.String(500))  # the member's note to Depo
    status: Mapped[EquipmentRequestStatus] = mapped_column(
        enum_type(EquipmentRequestStatus),
        nullable=False,
        server_default=EquipmentRequestStatus.BEKLIYOR.value,
    )
    assignment_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("assignments.assignment_id")
    )
    decided_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    decided_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )


class AreaEquipmentLimit(Base):
    """Most units of one product a reservation on an area type may request (P3-H3)."""

    __tablename__ = "area_equipment_limits"
    __table_args__ = (
        sa.UniqueConstraint("area_type", "equipment_id"),
        sa.CheckConstraint("max_qty > 0", name="max_qty_positive"),
        MYSQL_TABLE_OPTIONS,
    )

    limit_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    area_type: Mapped[AreaType] = mapped_column(enum_type(AreaType), nullable=False)
    equipment_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("equipment.equipment_id"), nullable=False
    )
    max_qty: Mapped[int] = mapped_column(sa.Integer, nullable=False)
