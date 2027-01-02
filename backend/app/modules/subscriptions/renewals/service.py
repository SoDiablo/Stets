"""Renewal requests of subscriptions (P3-L3, #127). Owner: Lina.

Staff (Yönetici, Teknik Personel) renew for the member with "Yenile" on Abonelik Ayrıntısı
(#180): the same function and the same rules, only the actor is somebody else.

Confirmed (#127, KAPSAM decision 7): the member asks for the renewal from the member panel; the
new period starts as "Ödeme bekleniyor"; after the 5-day grace period a subscription that was not
renewed closes, and using it again needs a new subscription.

The new period (#175, `pricing.next_period`): the same plan from the day after the old end, one
month for a monthly plan, at the plan's price of today or the price staff set for the next period.
That price is used once: the new period starts without one. Unused hours are not carried over.

PROVISIONAL, waiting for the team (SORULAR – #127):
- `RENEWAL_OPENS_DAYS`: a renewal can be asked for from the notice day (5 days before the end)
  until the last grace day, the same window Aboneliğim shows.

Fixed-hour (SABIT_SAAT): the new period's reservations are booked in the same transaction, all or
nothing, exactly like a new fixed-hour subscription. This module may not import reservations, so
app/main.py registers `reservations.fixed_slots.book_period` with `register_fixed_period_booking`.

Concurrency (LOCKING CONTRACT in `subscriptions/jobs.py`): the member row first, then the old
subscription row, both FOR UPDATE (fixed-hour: the area row before both, as in a booking); every
condition is checked again under the locks. A second request (or one running at the same moment)
finds `renewal_requested_at` set and gets 409; `renews_subscription_id` is UNIQUE as a last guard.
The daily closing job locks only the subscription row, so it cannot deadlock with this; whichever
commits first at midnight wins.
"""

from collections.abc import Callable
from datetime import date, timedelta
from typing import Protocol

from sqlalchemy.orm import Session

from app.core import audit
from app.core.audit import AuditAction
from app.core.errors import ConflictError, NotFoundError
from app.core.models import RoleName, User
from app.core.money import format_money
from app.core.time import format_date, today_local, utc_now
from app.modules.notifications import service as notifications
from app.modules.subscriptions import repository
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.models import Subscription, SubscriptionStatus, SubscriptionType
from app.modules.subscriptions.payments import service as payments
from app.modules.subscriptions.periods import grace_ends_on
from app.modules.subscriptions.pricing import next_period
from app.modules.subscriptions.schemas import FixedSubscriptionCreate, SubscriptionCreate

RENEWAL_OPENS_DAYS = 5  # PROVISIONAL: from the renewal notice day on

NOT_FOUND = "Abonelik bulunamadı."
ALREADY_REQUESTED = "Bu abonelik için yenileme zaten alındı."
CLOSED = "Kapanmış abonelik yenilenemez; yeniden kullanmak için yeni abonelik kaydı gerekir."
TOO_EARLY = "Yenileme {day} tarihinde açılır (bitişe {days} gün kala)."
ASK_STAFF = "Danışmadaki personel size yardımcı olabilir."
TOO_LATE = "Ek süre {day} tarihinde bitti; yeniden kullanmak için yeni abonelik kaydı gerekir."


class FixedPeriodBooking(Protocol):
    """`reservations.fixed_slots.book_period`: lock the area, run `open_period`, book its weeks;
    inside the caller's transaction (no commit)."""

    def __call__(
        self,
        session: Session,
        actor: User,
        facility_id: int,
        open_period: Callable[[], Subscription],
    ) -> tuple[Subscription, list[int]]: ...


_book_fixed_period: FixedPeriodBooking | None = None


def register_fixed_period_booking(handler: FixedPeriodBooking) -> None:
    """Called once by app/main.py."""
    global _book_fixed_period
    _book_fixed_period = handler


def _refusal(session: Session, old: Subscription, today: date) -> ConflictError | None:
    """Why this (locked) subscription cannot be renewed today, or None."""
    if old.renewal_requested_at is not None or repository.renewal_of(session, old.subscription_id):
        return ConflictError(ALREADY_REQUESTED)
    if old.status == SubscriptionStatus.KAPANDI:
        return ConflictError(CLOSED)
    last_day = grace_ends_on(old.ends_on, old.grace_days)
    if today > last_day:
        return ConflictError(TOO_LATE.format(day=format_date(last_day)))
    opens_on = old.ends_on - timedelta(days=RENEWAL_OPENS_DAYS)
    if today < opens_on:
        return ConflictError(TOO_EARLY.format(day=format_date(opens_on), days=RENEWAL_OPENS_DAYS))
    return None


def add_renewal(session: Session, actor: User, subscription_id: int) -> Subscription:
    """Open the next period of a subscription, inside the caller's transaction (no commit); returns
    the new subscription. The actor is the member (own subscription only) or staff. The new
    period is defined like any other
    (`subscriptions.add_subscription`: active member check, package hours as one PAKET movement,
    SUBSCRIPTION_CREATED audit, payment ODEME_BEKLENIYOR), then linked to the old one. A
    fixed-hour period is opened together with its reservations."""
    # Only the area and the type are read before the locks; neither ever changes.
    old = repository.get_subscription(session, subscription_id)
    is_member = actor.role.role_name == RoleName.UYE
    if old is None or (is_member and old.member_user_id != actor.user_id):
        raise NotFoundError(NOT_FOUND)  # another member's subscription is not revealed
    if old.subscription_type != SubscriptionType.SABIT_SAAT:
        return _open_next_period(session, actor, subscription_id)
    if _book_fixed_period is None:
        raise RuntimeError("no fixed-period booking registered (app/main.py)")
    try:
        new, _reservation_ids = _book_fixed_period(
            session,
            actor,
            old.facility_id,
            lambda: _open_next_period(session, actor, subscription_id),
        )
    except ConflictError as error:
        if is_member and error.details and "taken_slots" in error.details:
            raise ConflictError(f"{error.message} {ASK_STAFF}", details=error.details) from error
        raise
    return new


def _open_next_period(session: Session, actor: User, subscription_id: int) -> Subscription:
    """The rows of the renewal under the locks: the new period, the link, the audit entry."""
    # The member of a subscription never changes, so it can be read before the locks.
    member_id = repository.get_subscription(session, subscription_id).member_user_id
    member = repository.get_user(session, member_id, for_update=True)  # member row first
    old = repository.get_subscription(session, subscription_id, for_update=True)
    refusal = _refusal(session, old, today_local())
    if refusal is not None:
        raise refusal
    plan = repository.get_plan(session, old.plan_id) if old.plan_id is not None else None
    period = next_period(old, plan)
    chosen = {"confirm_overlap": True}  # it starts after the old one ends
    if plan is not None:
        chosen |= {
            "plan_id": plan.plan_id,
            "discount_percent": period.discount_percent,
            "custom_price": period.custom_price,
        }
    if old.subscription_type == SubscriptionType.SABIT_SAAT:
        new = subscriptions.add_fixed_subscription(
            session,
            actor,
            FixedSubscriptionCreate(
                member_user_id=member.user_id,
                facility_id=old.facility_id,
                starts_on=period.starts_on,
                ends_on=period.ends_on,
                fixed_weekday=old.fixed_weekday,
                fixed_start_time=old.fixed_start_time,
                **chosen,
            ),
            renewal=True,
        )
    else:
        new = subscriptions.add_subscription(
            session,
            actor,
            SubscriptionCreate(
                member_user_id=member.user_id,
                subscription_type=old.subscription_type,
                starts_on=period.starts_on,
                ends_on=period.ends_on,
                package_hours=period.package_hours,
                **chosen,
            ),
            renewal=True,
        )
    if plan is None and period.price is not None:  # an old subscription with a price of its own
        new.custom_price = new.price = period.price
        payments.sync_status(new, new.price * 0, actor)
    new.renews_subscription_id = old.subscription_id
    old.renewal_requested_at = utc_now()
    session.flush()
    audit.log(
        session,
        actor.user_id,
        AuditAction.SUBSCRIPTION_RENEWAL_REQUESTED,
        "subscription",
        old.subscription_id,
        details={
            "member": member.full_name,
            "new_subscription_id": new.subscription_id,
            "starts_on": new.starts_on,
            "ends_on": new.ends_on,
            "price": new.price,
        },
    )
    due = f" Ödenecek tutar: {format_money(new.price)}." if new.price else ""
    notifications.notify_user(
        session,
        member.user_id,
        "Yeni döneminiz hazırlandı",
        f"{format_date(new.starts_on)} – {format_date(new.ends_on)} dönemi hazır.{due}",
        entity_type="subscription",
        entity_id=new.subscription_id,
    )
    return new


def request_renewal(session: Session, actor: User, subscription_id: int) -> Subscription:
    """`add_renewal` in its own transaction (one commit). On any error nothing is committed; the
    request's session is closed and the database rolls everything back."""
    new = add_renewal(session, actor, subscription_id)
    session.commit()
    return new
