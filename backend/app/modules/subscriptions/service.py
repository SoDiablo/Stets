"""Subscriptions and hour credits — service layer. Owner: Lina (P3-L1–L3).

Other modules import only this file. The credit functions run inside the caller's transaction (no
commit).
"""

from dataclasses import dataclass
from datetime import date, datetime, time

from sqlalchemy.orm import Session

from app.modules.subscriptions.models import CreditMovementType as CreditMovementType  # re-export
from app.modules.subscriptions.models import PaymentStatus as PaymentStatus
from app.modules.subscriptions.models import SubscriptionType as SubscriptionType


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


def get_payment_status(session: Session, subscription_id: int) -> PaymentStatus:
    """Payment state of one subscription."""
    # STUB: P3-L2 (#126)
    return PaymentStatus.ODEME_BEKLENIYOR
