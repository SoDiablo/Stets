"""Subscription tables: subscriptions, credit_movements (P3-F0, filled by P3-L1–L3) and the
plans, payments and notes of #175.

Owner: Lina. Credit balances are the sum of `credit_movements.hours`; nothing is ever deleted.
"""

import enum
from datetime import date, datetime, time
from decimal import Decimal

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


class DurationKind(enum.StrEnum):
    AYLIK = "AYLIK"  # one month, the end is calculated (periods.month_end)
    SECILEN_TARIH = "SECILEN_TARIH"  # staff choose the end


class AvailabilityKind(enum.StrEnum):
    SURESIZ = "SURESIZ"  # always offered
    BIR_AY = "BIR_AY"  # one month from a start day
    TARIH_ARALIGI = "TARIH_ARALIGI"  # between two dates


class PaymentMethod(enum.StrEnum):
    NAKIT = "NAKIT"
    KART = "KART"
    HAVALE = "HAVALE"


class CreditMovementType(enum.StrEnum):
    KULLANIM = "KULLANIM"  # a reservation used credit (hours < 0)
    IADE = "IADE"  # free cancellation gave it back (hours > 0)
    TELAFI = "TELAFI"  # +1 hour make-up right after a closure (hours > 0)
    PAKET = "PAKET"  # package hours granted for a period (hours > 0)


class CreditPool(enum.StrEnum):
    PAKET = "PAKET"  # bound to one package subscription
    TELAFI = "TELAFI"  # make-up hours on the member's account


MONEY = sa.Numeric(10, 2)  # TL


class SubscriptionPlan(Base):
    """A card staff choose when they define a subscription. Never deleted: it becomes Pasif."""

    __tablename__ = "subscription_plans"
    __table_args__ = (
        sa.CheckConstraint("price > 0", name="price_positive"),
        sa.CheckConstraint(
            "(subscription_type = 'PAKET') = (package_hours IS NOT NULL)"
            " AND COALESCE(package_hours, 1) > 0",
            name="package_hours_for_package",
        ),
        sa.CheckConstraint(
            "(availability_kind = 'SURESIZ' AND available_from IS NULL"
            " AND available_until IS NULL)"
            " OR (availability_kind <> 'SURESIZ' AND available_from IS NOT NULL"
            " AND available_until IS NOT NULL AND available_until >= available_from)",
            name="offer_period",
        ),
        MYSQL_TABLE_OPTIONS,
    )

    plan_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    name: Mapped[str] = mapped_column(sa.String(100), nullable=False, unique=True)
    subscription_type: Mapped[SubscriptionType] = mapped_column(
        enum_type(SubscriptionType), nullable=False
    )
    duration_kind: Mapped[DurationKind] = mapped_column(enum_type(DurationKind), nullable=False)
    package_hours: Mapped[int | None] = mapped_column(sa.Integer)
    price: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    description: Mapped[str | None] = mapped_column(sa.String(500))
    is_active: Mapped[bool] = mapped_column(sa.Boolean, nullable=False, server_default=sa.text("1"))
    sort_order: Mapped[int] = mapped_column(sa.Integer, nullable=False, server_default=sa.text("0"))
    availability_kind: Mapped[AvailabilityKind] = mapped_column(
        enum_type(AvailabilityKind), nullable=False, server_default=AvailabilityKind.SURESIZ.value
    )
    available_from: Mapped[date | None] = mapped_column(sa.Date)
    available_until: Mapped[date | None] = mapped_column(sa.Date)
    # None = a default plan of migration 0006.
    created_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    updated_by: Mapped[int | None] = mapped_column(IdType, restrict_fk("users.user_id"))
    updated_at: Mapped[datetime | None] = mapped_column(sa.DateTime)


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
        sa.CheckConstraint("discount_percent BETWEEN 0 AND 100", name="discount_percent_range"),
        sa.CheckConstraint(
            "renewal_discount_percent BETWEEN 0 AND 100", name="renewal_discount_percent_range"
        ),
        sa.CheckConstraint(
            "discount_percent IS NULL OR custom_price IS NULL", name="one_price_rule"
        ),
        sa.CheckConstraint(
            "renewal_discount_percent IS NULL OR renewal_price IS NULL",
            name="one_renewal_price_rule",
        ),
        sa.CheckConstraint(
            "COALESCE(list_price, 0) >= 0 AND COALESCE(custom_price, 0) >= 0"
            " AND COALESCE(price, 0) >= 0 AND COALESCE(renewal_price, 0) >= 0",
            name="prices_not_negative",
        ),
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
    # Plan and price (#175); all empty for a subscription defined without a plan.
    plan_id: Mapped[int | None] = mapped_column(IdType, restrict_fk("subscription_plans.plan_id"))
    list_price: Mapped[Decimal | None] = mapped_column(MONEY)  # the plan price on that day
    discount_percent: Mapped[Decimal | None] = mapped_column(sa.Numeric(5, 2))
    custom_price: Mapped[Decimal | None] = mapped_column(MONEY)  # instead of a discount
    price: Mapped[Decimal | None] = mapped_column(MONEY)  # what the member pays for this period
    # For the next period only; empty = the plan's price at that moment, without a discount.
    renewal_price: Mapped[Decimal | None] = mapped_column(MONEY)
    renewal_discount_percent: Mapped[Decimal | None] = mapped_column(sa.Numeric(5, 2))


class SubscriptionPayment(Base):
    """Insert-only. A mistake is corrected with a negative row linked to the payment."""

    __tablename__ = "subscription_payments"
    __table_args__ = (
        sa.CheckConstraint(
            "(correction_of IS NULL AND amount > 0) OR (correction_of IS NOT NULL AND amount < 0)",
            name="amount_sign",
        ),
        sa.Index("ix_subscription_payments_paid_at", "paid_at"),
        MYSQL_TABLE_OPTIONS,
    )

    payment_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("subscriptions.subscription_id"), nullable=False
    )
    amount: Mapped[Decimal] = mapped_column(MONEY, nullable=False)
    method: Mapped[PaymentMethod] = mapped_column(enum_type(PaymentMethod), nullable=False)
    note: Mapped[str | None] = mapped_column(sa.String(500))  # the reason of a correction
    paid_at: Mapped[datetime] = mapped_column(sa.DateTime, nullable=False)
    recorded_by: Mapped[int] = mapped_column(IdType, restrict_fk("users.user_id"), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        sa.DateTime, nullable=False, server_default=sa.func.current_timestamp()
    )
    correction_of: Mapped[int | None] = mapped_column(
        IdType, restrict_fk("subscription_payments.payment_id")
    )


class SubscriptionNote(Base):
    """Staff notes, insert-only; never shown to the member."""

    __tablename__ = "subscription_notes"
    __table_args__ = (MYSQL_TABLE_OPTIONS,)

    note_id: Mapped[int] = mapped_column(IdType, primary_key=True, autoincrement=True)
    subscription_id: Mapped[int] = mapped_column(
        IdType, restrict_fk("subscriptions.subscription_id"), nullable=False
    )
    note: Mapped[str] = mapped_column(sa.String(500), nullable=False)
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
