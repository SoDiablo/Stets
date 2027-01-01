"""Subscriptions and hour credits — service layer. Owner: Lina (P3-L1–L3).

Other modules import only this file. The credit functions run inside the caller's transaction (no
commit).
"""

import enum
from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.modules.subscriptions.models import CreditMovementType as CreditMovementType  # re-export
from app.modules.subscriptions.models import PaymentStatus as PaymentStatus
from app.modules.subscriptions.models import SubscriptionType as SubscriptionType
from app.modules.subscriptions.payments import service as payments


def consume_credit(session: Session, member_user_id: int, reservation_id: int) -> bool:
    """Use 1 hour for a reservation: make-up (TELAFI) hours first, then the active package.

    Returns False when the member has no credit left (the reservation must be refused). Members
    without a package (unlimited, fixed-hour) need no credit and get True.
    """
    # STUB: P3-L1 (#125)
    return True


def used_credit_for_reservation(session: Session, reservation_id: int) -> CreditMovementType | None:
    """Which hour this reservation used and still holds: TELAFI or PAKET; None if none.

    `reservations.cancel` gives back exactly that hour (P3-H2).
    """
    # STUB: P3-L1 (#125)
    return None


def grant_credit(
    session: Session,
    member_user_id: int,
    movement_type: CreditMovementType,
    *,
    hours: int = 1,
    reservation_id: int | None = None,
    note: str | None = None,
) -> None:
    """Give hours back (IADE, free cancellation) or add a make-up right (TELAFI, P3-Hi3)."""
    # STUB: P3-L1 (#125)
    return None


@dataclass(frozen=True)
class SubscriptionSummary:
    """One subscription as other modules see it. Dates are local calendar dates."""

    subscription_id: int
    subscription_type: SubscriptionType
    facility_id: int | None  # the area of SABIT_SAAT, optional for SINIRSIZ
    starts_on: date
    ends_on: date
    grace_days: int  # usable this many days after ends_on, then it closes (P3-L3)
    package_hours: int | None = None  # PAKET only: hours of the period
    remaining_hours: int | None = None  # PAKET only: balance of its credit movements
    fixed_weekday: int | None = None  # SABIT_SAAT only, 0 = Monday
    fixed_start_time: time | None = None  # SABIT_SAAT only, local time
    renewal_requested_at: datetime | None = None  # UTC


def get_active_for_user(session: Session, member_user_id: int) -> list[SubscriptionSummary]:
    """The member's AKTIF subscriptions (the grace period included), earliest `ends_on` first.

    A list: a member can hold, for example, an unlimited and a fixed-hour subscription.
    """
    # STUB: P3-L1 (#125)
    return []


def get_makeup_hours(session: Session, member_user_id: int) -> int:
    """Unused make-up hours on the member's account (balance of the TELAFI pool)."""
    # STUB: P3-L1 (#125)
    return 0


class SubscriptionState(enum.StrEnum):
    """Where a subscription stands today (Europe/Istanbul), for the Abonelikler report (P3-L5)."""

    AKTIF = "AKTIF"  # not ended; also one that has not started yet
    EK_SURE = "EK_SURE"  # ends_on is past, the grace period is not
    KAPANDI = "KAPANDI"  # status KAPANDI, or past the grace period (even before the job closes it)


@dataclass(frozen=True)
class SubscriptionReportFilters:
    """Filters of the Abonelikler report (P3-L5); None = no filter."""

    subscription_type: SubscriptionType | None = None
    state: SubscriptionState | None = None
    payment_status: PaymentStatus | None = None
    ends_from: date | None = None  # ends_on on or after this day
    ends_to: date | None = None  # ends_on on or before this day


@dataclass(frozen=True)
class SubscriptionReportRow:
    """One line of the Abonelikler report. Dates are local calendar dates."""

    subscription_id: int
    member_name: str
    subscription_type: SubscriptionType
    facility_id: int | None  # the report looks up the name; this module may not read facilities
    starts_on: date
    ends_on: date
    remaining_hours: int | None  # PAKET only: balance of its credit movements
    state: SubscriptionState
    payment_status: PaymentStatus


def list_for_report(
    session: Session, filters: SubscriptionReportFilters
) -> list[SubscriptionReportRow]:
    """Every subscription that matches, earliest `ends_on` first, then the lowest id. Read-only.

    No paging: the report pages the rows itself. Filters are combined with AND; `ends_from` and
    `ends_to` are both included and compare `ends_on` itself, without the grace days.
    """
    # STUB: P3-L1 (#125)
    return []


def get_payment_status(session: Session, subscription_id: int) -> PaymentStatus:
    """Payment state of one subscription (P3-L2). Read-only; an unknown id raises NotFoundError."""
    return payments.get_payment_status(session, subscription_id)
