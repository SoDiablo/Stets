"""Subscription tables: subscriptions, credit_movements (P3-F0, filled by P3-L1–L3).

Owner: Lina. Credit balances are the sum of `credit_movements.hours`; nothing is ever deleted.
"""

import enum
from datetime import date, datetime, time

import sqlalchemy as sa
from sqlalchemy.orm import Mapped, mapped_column

from app.core.database import MYSQL_TABLE_OPTIONS, Base, IdType, enum_type, restrict_fk


class SubscriptionType(enum.StrEnum):
    SINIRSIZ = "SINIRSIZ"  # unlimited entry to an open area while valid
    PAKET = "PAKET"  # monthly hour credit, 1 hour per reservation
    SABIT_SAAT = "SABIT_SAAT"  # weekly day + hour + area, reservations created at once


class PaymentStatus(enum.StrEnum):
    ODEME_BEKLENIYOR = "ODEME_BEKLENIYOR"
    ODENDI = "ODENDI"


class SubscriptionStatus(enum.StrEnum):
    AKTIF = "AKTIF"
    KAPANDI = "KAPANDI"  # not renewed within the grace period (P3-L3)


class CreditMovementType(enum.StrEnum):
    KULLANIM = "KULLANIM"  # a reservation used credit (hours < 0)
    IADE = "IADE"  # free cancellation gave it back (hours > 0)
    TELAFI = "TELAFI"  # +1 hour make-up right after a closure (hours > 0)
    PAKET = "PAKET"  # package hours granted for a period (hours > 0)


class CreditPool(enum.StrEnum):
    PAKET = "PAKET"  # bound to one package subscription
    TELAFI = "TELAFI"  # make-up hours on the member's account


class Subscription(Base):
    __tablename__ = "subscriptions"
    __table_args__ = (
        sa.CheckConstraint("ends_on >= starts_on", name="period_order"),
        sa.CheckConstraint("grace_days >= 0", name="grace_days_not_negative"),
        sa.CheckConstraint(
            "subscription_type <> 'PAKET' OR (package_hours IS NOT NULL AND package_hours > 0)",
            name="package_hours_for_package",
        ),
        sa.CheckConstraint(
            "subscription_type <> 'SABIT_SAAT' OR (facility_id IS NOT NULL"
            " AND fixed_weekday IS NOT NULL AND fixed_start_time IS NOT NULL)",
            name="fixed_slot_for_fixed_hour",
        ),
        sa.CheckConstraint("fixed_weekday BETWEEN 0 AND 6", name="fixed_weekday_range"),
        sa.Index("ix_subscriptions_member_user_id_status", "member_user_id", "status"),
        sa.Index("ix_subscriptions_status_ends_on", "status", "ends_on"),
        MYSQL_TABLE_OPTIONS,
    )

    subscription_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    member_user_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("users.user_id"), nullable=False
    )
    subscription_type: Mapped[SubscriptionType] = mapped_column(
        enum_type(SubscriptionType), nullable=False
    )
    # The area for SABIT_SAAT (and optionally SINIRSIZ, e.g. the fitness hall).
    facility_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("facilities.facility_id"))
    starts_on: Mapped[date] = mapped_column(sa.Date, nullable=False)
    ends_on: Mapped[date] = mapped_column(sa.Date, nullable=False)
    grace_days: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=sa.text("5"))
    package_hours: Mapped[int | None] = mapped_column(sa.Integer)
    fixed_weekday: Mapped[int | None] = mapped_column(sa.SmallInteger)  # 0 = Monday
    fixed_start_time: Mapped[time | None] = mapped_column(sa.Time)  # local time, 1-hour slot
    payment_status: Mapped[PaymentStatus] = mapped_column(
        enum_type(PaymentStatus),
        nullable=False,
        server_default=PaymentStatus.ODEME_BEKLENIYOR.value,
    )
    paid_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    paid_marked_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    status: Mapped[SubscriptionStatus] = mapped_column(
        enum_type(SubscriptionStatus), nullable=False, server_default=SubscriptionStatus.AKTIF.value
    )
    renewal_requested_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    renewal_notified_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    # The previous period this one renews (P3-L3).
    renews_subscription_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("subscriptions.subscription_id"), unique=True
    )
    closed_at: Mapped[datetime | None] = mapped_column(sa.DateTime)
    created_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )


class CreditMovement(Base):
    """Insert-only hour-credit ledger (P3-L1). A pool's balance is the sum of `hours`."""

    __tablename__ = "credit_movements"
    __table_args__ = (
        sa.CheckConstraint("hours <> 0", name="hours_not_zero"),
        sa.CheckConstraint(
            "(movement_type = 'KULLANIM' AND hours < 0)"
            " OR (movement_type <> 'KULLANIM' AND hours > 0)",
            name="hours_sign_matches_type",
        ),
        sa.CheckConstraint(
            "(pool = 'PAKET') = (subscription_id IS NOT NULL)", name="package_pool_has_subscription"
        ),
        sa.Index("ix_credit_movements_member_user_id_pool", "member_user_id", "pool"),
        MYSQL_TABLE_OPTIONS,
    )

    movement_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    member_user_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("users.user_id"), nullable=False
    )
    pool: Mapped[CreditPool] = mapped_column(enum_type(CreditPool), nullable=False)
    subscription_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("subscriptions.subscription_id")
    )
    reservation_id: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("reservations.reservation_id")
    )
    movement_type: Mapped[CreditMovementType] = mapped_column(
        enum_type(CreditMovementType), nullable=False
    )
    hours: Mapped[int] = mapped_column(sa.Integer, nullable=False)
    note: Mapped[str | None] = mapped_column(sa.String(500))
    # None = the system (scheduler, automatic postponement).
    created_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
