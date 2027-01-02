"""Member panel — service layer (P3-K2). Owner: Kusai.

Only combines what reservations, subscriptions and facilities report; the rules live there.
"""

from dataclasses import asdict
from datetime import timedelta

from sqlalchemy.orm import Session

from app.core.models import User
from app.core.pagination import Page, PageParams
from app.core.time import today_local, utc_now
from app.modules.facilities.facilities import service as facilities
from app.modules.member_panel.schemas import (
    CancelResult,
    MyReservation,
    MyReservations,
    MySubscription,
    MySubscriptions,
)
from app.modules.reservations import service as reservations
from app.modules.subscriptions import service as subscriptions

# shortcut: older reservations are not shown, add paging when a member asks for them.
PAST_LIMIT = 50


def list_reservations(session: Session, member: User) -> MyReservations:
    """Upcoming = AKTIF and not over yet, soonest first; everything else is past, newest first."""
    now = utc_now()
    upcoming, past = [], []
    for item in reservations.list_for_user(session, member.user_id):
        active = item.status == reservations.ReservationStatus.AKTIF and item.ends_at > now
        (upcoming if active else past).append(
            MyReservation(
                **asdict(item),
                can_cancel=active and item.starts_at > now,
                free_cancel_until=item.starts_at - reservations.FREE_CANCEL_BEFORE,
            )
        )
    return MyReservations(upcoming=upcoming, past=past[::-1][:PAST_LIMIT])


def cancel_reservation(session: Session, member: User, reservation_id: int) -> CancelResult:
    return CancelResult(credit_returned=reservations.cancel(session, member, reservation_id))


def list_subscriptions(session: Session, member: User) -> MySubscriptions:
    today = today_local()
    items = subscriptions.get_active_for_user(session, member.user_id)
    money = subscriptions.get_member_money(session, [item.subscription_id for item in items])
    return MySubscriptions(
        subscriptions=[
            MySubscription(
                **asdict(item),
                **dict(money[item.subscription_id]),
                facility_name=(
                    facilities.get_facility(session, item.facility_id).name
                    if item.facility_id is not None
                    else None
                ),
                days_left=(item.ends_on - today).days,
                grace_ends_on=item.ends_on + timedelta(days=item.grace_days),
                payment_status=subscriptions.get_payment_status(session, item.subscription_id),
                renewal_requested=item.renewal_requested_at is not None,
                has_started=item.starts_on <= today,
            )
            # What the member has now comes first, then the periods ahead.
            for item in sorted(items, key=lambda item: item.starts_on > today)
        ],
        makeup_hours=subscriptions.get_makeup_hours(session, member.user_id),
    )


def list_subscription_history(
    session: Session, member: User, params: PageParams, kind: subscriptions.HistoryKind | None
) -> Page[subscriptions.HistoryEvent]:
    return subscriptions.get_member_history(session, member.user_id, params, kind)
