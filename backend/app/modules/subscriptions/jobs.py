"""Subscriptions — scheduled jobs of P3-L3 (#127): renewal notice and automatic closing.

Owner: Lina. KAPSAM decision 7: a notice 5 days before the end; 5 days of grace after the end
(`subscriptions.grace_days`); not renewed by then -> KAPANDI.

Registered in app/main.py (JOB_REGISTRATIONS). Fixed-hour (SABIT_SAAT) subscriptions release
their reservations when they close; this module may not import reservations, so app/main.py
registers the reservations side (`reservations.service.release_reservations`) with
`register_fixed_slot_release`, the same way facilities gets its changing-room handler (P3-Hi4).

Both jobs run inside `core.scheduler.session_job` (one transaction, commit on success, rollback
on failure) and are idempotent: they may run daily and at every start, also twice at once.
Rows are locked with SELECT ... FOR UPDATE; under MySQL a locking read sees the latest committed
row, and every row is checked again after the lock, so a second run that waited does nothing.

Dates are Europe/Istanbul calendar dates (`today_local`). Grace end and period come from the
shared helpers of P3-L1 (`subscriptions/periods.py`: `grace_ends_on`, `period_on`); the candidate
query repeats `grace_ends_on` in SQL (ADDDATE(ends_on, grace_days)) because a filter cannot call
Python, and every locked row is checked again with `period_on`.

LOCKING CONTRACT (for these jobs and `renewals.request_renewal`, #127):
1. Order: the member's `users` row first, then that member's subscription row(s), in
   subscription_id order. The P3-L1 credit functions lock `users` first (`_lock_member_credit`);
   every new writer must keep this order. A fixed-hour renewal locks the area row before both,
   as every booking does.
2. `request_renewal` must, in one transaction: lock the member row (FOR UPDATE, through the
   credit lock, since a package renewal writes hour movements), then lock the old subscription
   row FOR UPDATE, re-check under the lock that it is AKTIF, not renewed, and not past its grace
   period, then insert the new period with `renews_subscription_id` (UNIQUE: a second insert
   fails) AND set `renewal_requested_at` on the old row. The jobs see a renewal through that
   column on the locked row; a NOT EXISTS subquery in a locking read is a snapshot read in MySQL
   and could miss a renewal committed a moment earlier.
3. `close_expired` takes the same order, member row first (FOR SHARE: the closing notification
   needs it), so it cannot close a cycle with the renewal or the credit functions. It closes only
   after the grace period, and a renewal is only accepted until the grace end, both re-checked
   under the row lock; whichever commits first wins at the midnight boundary (KAPANDI -> the
   renewal is refused).
4. For a fixed-hour subscription `close_expired` then locks its reservations (subscription ->
   reservations). By then its period and grace period are over, so normally no reservation of it
   is left in the future; only a reservation postponed past the end can be released.
"""

import logging
from datetime import date, timedelta
from typing import Protocol

from apscheduler.schedulers.base import BaseScheduler
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, aliased, sessionmaker

from app.core import audit
from app.core.audit import AuditAction
from app.core.models import User
from app.core.money import format_money
from app.core.scheduler import add_daily_job
from app.core.time import format_date, today_local, utc_now
from app.modules.notifications import service as notifications
from app.modules.subscriptions import repository
from app.modules.subscriptions.models import (
    PaymentStatus,
    Subscription,
    SubscriptionStatus,
    SubscriptionType,
)
from app.modules.subscriptions.payments.service import paid_total
from app.modules.subscriptions.periods import SubscriptionPeriod, grace_ends_on, period_on
from app.modules.subscriptions.pricing import PAYMENT_LATE_AFTER_DAYS

# KAPSAM decision 7: "Abonelik bitişine 5 gün kala yenileme bildirimi".
RENEWAL_NOTICE_DAYS = 5

TYPE_LABELS = {
    SubscriptionType.SINIRSIZ: "Sınırsız Aylık",
    SubscriptionType.PAKET: "Paket",
    SubscriptionType.SABIT_SAAT: "Sabit Saat",
}
NOTICE_TITLE = "Aboneliğinizi yenilemek ister misiniz?"  # wording of #127
CLOSED_TITLE = "Aboneliğiniz kapandı"
CLOSE_REASON = "Ek süre içinde yenilenmedi."
RENEWED_REASON = "Dönem sona erdi; yenilendi (Abonelik #{new_id})."
# status_reason of a released reservation; the member sees it on "Randevularım".
RELEASE_REASON = "Sabit saat aboneliği kapandı."

logger = logging.getLogger(__name__)


class FixedSlotRelease(Protocol):
    """`reservations.service.release_reservations`: cancel the subscription's reservations that
    have not started, inside the caller's transaction (no commit); how many were cancelled."""

    def __call__(self, session: Session, *, subscription_id: int, reason: str) -> int: ...


_release_fixed_slots: FixedSlotRelease | None = None


def register_fixed_slot_release(handler: FixedSlotRelease | None) -> None:
    """Called once by app/main.py; None removes it. Without it fixed-hour subscriptions stay open
    (they must never close while their reserved hours stay blocked)."""
    global _release_fixed_slots
    _release_fixed_slots = handler


# --- Renewal notice ------------------------------------------------------------------------------


def _notice_window(today: date) -> tuple[date, date]:
    """Which end dates get the notice today.

    Confirmed: the notice goes out 5 days before `ends_on` (today == ends_on - 5).
    PROVISIONAL (not decided yet): the window starts at today, so a subscription whose notice day
    was missed (the job did not run, or the subscription was created less than 5 days before its
    end) gets it on the next run, up to its last day. After `ends_on` (in the grace period) no
    notice is sent. If the team decides "exactly on day 5 only", the start becomes today + 5.
    """
    return today, today + timedelta(days=RENEWAL_NOTICE_DAYS)


def _renewed():
    """A subscription counts as renewed when the member asked (renewal_requested_at) or a newer
    period points to it (renews_subscription_id). Renewal records are not created yet (#127,
    later step); the check is here so the jobs stay right once they are."""
    newer = aliased(Subscription)
    return (Subscription.renewal_requested_at.is_not(None)) | exists().where(
        newer.renews_subscription_id == Subscription.subscription_id
    )


def _notice_due(first: date, last: date):
    return (
        Subscription.status == SubscriptionStatus.AKTIF,
        Subscription.renewal_notified_at.is_(None),
        Subscription.ends_on.between(first, last),
        ~_renewed(),
    )


def notify_expiring(session: Session) -> int:
    """Send the renewal notice once per subscription; return how many were sent.

    Lock order (see LOCKING CONTRACT below): for each candidate, first the member's `users` row
    (FOR SHARE), then the subscription row (FOR UPDATE). Inserting the notification needs a shared
    lock on that `users` row anyway (foreign key), so taking it first keeps the order
    users -> subscriptions that the credit functions (#125) use and avoids a deadlock with them.
    The locking re-read applies every condition again to the latest committed row, so a run that
    waited, or a renewal committed meanwhile (it sets renewal_requested_at), gets nothing.
    """
    first, last = _notice_window(today_local())
    candidates = session.execute(
        select(Subscription.subscription_id, Subscription.member_user_id)
        .where(*_notice_due(first, last))
        .order_by(Subscription.subscription_id)
    ).all()
    sent = 0
    for subscription_id, member_user_id in candidates:
        session.execute(
            select(User.user_id).where(User.user_id == member_user_id).with_for_update(read=True)
        )
        item = session.scalars(
            select(Subscription)
            .where(Subscription.subscription_id == subscription_id, *_notice_due(first, last))
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one_or_none()
        if item is None:
            continue  # another run notified it, or it was renewed, while this one waited
        grace_end = grace_ends_on(item.ends_on, item.grace_days)
        notifications.notify_user(
            session,
            item.member_user_id,
            NOTICE_TITLE,
            f"{TYPE_LABELS[item.subscription_type]} aboneliğiniz {format_date(item.ends_on)} "
            f"tarihinde bitiyor. Yenilenmezse ek sürenin sonunda, "
            f"{format_date(grace_end)} tarihinde kapanır.",
            entity_type="subscription",
            entity_id=item.subscription_id,
        )
        item.renewal_notified_at = utc_now()
        sent += 1
    session.flush()
    return sent


# --- Automatic closing ---------------------------------------------------------------------------


def close_expired(session: Session) -> int:
    """Close AKTIF subscriptions whose grace period is over; return how many were closed.

    - The grace period ends on ends_on + grace_days (that day is still inside it); the
      subscription closes from the next day on.
    - SABIT_SAAT also releases its reservations that have not started (the reserved hours become
      free), in the same transaction: either both happen or neither. Without a registered release
      (see `register_fixed_slot_release`) fixed-hour subscriptions are left open.
    - A renewed period closes like any other once its own grace period is over; the audit entry
      names the new period. Only a member who did not renew is told (one notification).
    - Every closing writes SUBSCRIPTION_CLOSED with no user (the system), like the reservations
      side does for the reservations it releases.
    """
    release = _release_fixed_slots
    today = today_local()
    due = [
        Subscription.status == SubscriptionStatus.AKTIF,
        func.adddate(Subscription.ends_on, Subscription.grace_days) < today,  # = grace_ends_on
    ]
    if release is None:
        due.append(Subscription.subscription_type != SubscriptionType.SABIT_SAAT)
        logger.warning("No fixed-slot release registered; fixed-hour subscriptions stay open.")
    candidates = session.execute(
        select(Subscription.subscription_id, Subscription.member_user_id)
        .where(*due)
        .order_by(Subscription.subscription_id)
    ).all()
    closed = 0
    for subscription_id, member_user_id in candidates:
        session.execute(
            select(User.user_id).where(User.user_id == member_user_id).with_for_update(read=True)
        )
        item = session.scalars(
            select(Subscription)
            .where(Subscription.subscription_id == subscription_id, *due)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one_or_none()
        if item is None:
            continue  # another run closed it while this one waited for the lock
        if (
            period_on(item.starts_on, item.ends_on, item.grace_days, today)
            != SubscriptionPeriod.BITTI
        ):
            continue
        close(session, item)
        closed += 1
    session.flush()
    return closed


def close(
    session: Session,
    item: Subscription,
    *,
    early_reason: str | None = None,
    actor_user_id: int | None = None,
) -> None:
    """Close one locked subscription now (the member's row is locked before it) and release its
    fixed-hour reservations that have not started. Shared by the daily job (no user) and the early
    closing by Yönetici (`early_reason`, #175). The member is told, unless it was renewed."""
    item.status = SubscriptionStatus.KAPANDI
    item.closed_at = utc_now()
    session.flush()
    grace_end = grace_ends_on(item.ends_on, item.grace_days)
    new_id = _renewed_by(session, item) if early_reason is None else None
    details: dict[str, object] = {
        "member": _member_name(session, item.member_user_id),
        "grace_ends_on": grace_end,
        "reason": early_reason
        or (RENEWED_REASON.format(new_id=new_id) if new_id else CLOSE_REASON),
    }
    if item.subscription_type == SubscriptionType.SABIT_SAAT:
        if _release_fixed_slots is None:
            raise RuntimeError("no fixed-slot release registered (app/main.py)")
        released = _release_fixed_slots(
            session, subscription_id=item.subscription_id, reason=RELEASE_REASON
        )
        if new_id is None:
            details["released_reservations"] = released
    if new_id is None:
        why = (
            f"{format_date(grace_end)} tarihine kadar yenilenmediği için kapandı"
            if early_reason is None
            else "tesis tarafından sonlandırıldı"
        )
        notifications.notify_user(
            session,
            item.member_user_id,
            CLOSED_TITLE,
            f"{TYPE_LABELS[item.subscription_type]} aboneliğiniz {why}. "
            "Yeni abonelik için danışmaya başvurun.",
            entity_type="subscription",
            entity_id=item.subscription_id,
        )
    audit.log(
        session,
        actor_user_id,
        AuditAction.SUBSCRIPTION_CLOSED,
        "subscription",
        item.subscription_id,
        details=details,
    )


def _renewed_by(session: Session, item: Subscription) -> int | None:
    """The new period of a renewed subscription; None when it was not renewed. A locking read, so
    a renewal committed a moment ago is seen."""
    if item.renewal_requested_at is None:
        return None
    return session.scalar(
        select(Subscription.subscription_id)
        .where(Subscription.renews_subscription_id == item.subscription_id)
        .with_for_update(read=True)
    )


def _member_name(session: Session, member_user_id: int) -> str | None:
    return session.scalar(select(User.full_name).where(User.user_id == member_user_id))


# --- Late payments (#175) ------------------------------------------------------------------------


def notify_late_payments(session: Session) -> int:
    """Tell the member once that the payment is late; return how many were told. The audit entry
    is the record that it was sent. Same lock order as `notify_expiring`; what decides is read
    again under the lock, so a payment or another run in between is seen."""
    late = (
        Subscription.status == SubscriptionStatus.AKTIF,
        Subscription.payment_status == PaymentStatus.ODEME_BEKLENIYOR,
        Subscription.price.is_not(None),
        Subscription.starts_on < today_local() - timedelta(days=PAYMENT_LATE_AFTER_DAYS),
    )
    candidates = session.execute(
        select(Subscription.subscription_id, Subscription.member_user_id)
        .where(*late)
        .order_by(Subscription.subscription_id)
    ).all()
    sent = 0
    for subscription_id, member_user_id in candidates:
        session.execute(
            select(User.user_id).where(User.user_id == member_user_id).with_for_update(read=True)
        )
        item = session.scalars(
            select(Subscription)
            .where(Subscription.subscription_id == subscription_id, *late)
            .with_for_update()
            .execution_options(populate_existing=True)
        ).one_or_none()
        action = AuditAction.SUBSCRIPTION_PAYMENT_LATE
        if item is None or repository.has_audit(session, subscription_id, action):
            continue
        remaining = item.price - paid_total(session, subscription_id)
        notifications.notify_user(
            session,
            member_user_id,
            "Aboneliğinizin ödemesi gecikti",
            f"Aboneliğinizin ödemesi gecikti, kalan {format_money(remaining)}.",
            entity_type="subscription",
            entity_id=subscription_id,
        )
        audit.log(
            session,
            None,
            action,
            "subscription",
            subscription_id,
            details={
                "member": _member_name(session, member_user_id),
                "remaining": remaining,
            },
        )
        sent += 1
    session.flush()
    return sent


# --- Registration --------------------------------------------------------------------------------


def register_jobs(
    scheduler: BaseScheduler, *, session_factory: sessionmaker[Session] | None = None
) -> None:
    """Daily, shortly after Istanbul midnight (the dates are local calendar dates), and once at
    start-up, so a day missed while the server was down is caught up on the next start. Both jobs
    are idempotent. `session_factory` is for tests (default: the application database)."""
    add_daily_job(
        scheduler,
        close_expired,
        job_id="subscriptions.close_expired",
        hour=0,
        minute=5,
        session_factory=session_factory,
    )
    add_daily_job(
        scheduler,
        notify_expiring,
        job_id="subscriptions.notify_expiring",
        hour=0,
        minute=10,
        session_factory=session_factory,
    )
    add_daily_job(
        scheduler,
        notify_late_payments,
        job_id="subscriptions.notify_late_payments",
        hour=0,
        minute=15,
        session_factory=session_factory,
    )
