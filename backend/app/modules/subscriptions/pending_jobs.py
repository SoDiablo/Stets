"""Subscriptions — scheduled jobs of P3-L3 (#127): renewal notice and automatic closing.

Owner: Lina. KAPSAM decision 7: a notice 5 days before the end; 5 days of grace after the end
(`subscriptions.grace_days`); not renewed by then -> KAPANDI.

NOT REGISTERED YET. This file becomes `jobs.py` when it is registered: app/main.py
(JOB_REGISTRATIONS) and tests/core/test_module_registration.py (EXPECTED_JOB_MODULES and the
scheduler job ids) are shared files and wait for Kusai. Under the name `jobs.py` the
registration test would fail until then, because it finds every jobs.py on disk.

Both jobs run inside `core.scheduler.session_job` (one transaction, commit on success, rollback
on failure) and are idempotent: they may run daily and at every start, also twice at once.
Rows are locked with SELECT ... FOR UPDATE; under MySQL a locking read sees the latest committed
row, and every row is checked again after the lock, so a second run that waited does nothing.

Dates are Europe/Istanbul calendar dates (`today_local`). The grace end is computed in SQL here
(ADDDATE(ends_on, grace_days)) because the shared period helper (`subscriptions/periods.py`,
`grace_ends_on`) is still on the unmerged #125 branch; switch to it once #125 is merged.

The queries stay in this file on purpose: `subscriptions/repository.py` exists only on the #125
branch, and a second copy here would conflict with it.

LOCKING CONTRACT (for these jobs and the future `request_renewal`, #127):
1. Order: the member's `users` row first, then that member's subscription row(s), in
   subscription_id order. The #125 credit functions already lock `users` first
   (`_lock_member_credit`, pending Kusai's approval); every new writer must keep this order.
2. `request_renewal` must, in one transaction: lock the member row (FOR UPDATE, through the
   credit lock, since a package renewal writes hour movements), then lock the old subscription
   row FOR UPDATE, re-check under the lock that it is AKTIF, not renewed, and not past its grace
   period, then insert the new period with `renews_subscription_id` (UNIQUE: a second insert
   fails) AND set `renewal_requested_at` on the old row. The jobs see a renewal through that
   column on the locked row; a NOT EXISTS subquery in a locking read is a snapshot read in MySQL
   and could miss a renewal committed a moment earlier.
3. `close_expired` locks only subscription rows and never waits for a `users` row, so it cannot
   close a cycle with the order above. It closes only after the grace period, and a renewal is
   only accepted until the grace end, both re-checked under the row lock; whichever commits first
   wins at the midnight boundary (KAPANDI -> the renewal is refused).
"""

from datetime import date, timedelta

from apscheduler.schedulers.base import BaseScheduler
from sqlalchemy import exists, func, select
from sqlalchemy.orm import Session, aliased

from app.core import audit
from app.core.audit import AuditAction
from app.core.models import User
from app.core.scheduler import add_daily_job
from app.core.time import format_date, today_local, utc_now
from app.modules.notifications import service as notifications
from app.modules.subscriptions.models import Subscription, SubscriptionStatus, SubscriptionType

# KAPSAM decision 7: "Abonelik bitişine 5 gün kala yenileme bildirimi".
RENEWAL_NOTICE_DAYS = 5

TYPE_LABELS = {
    SubscriptionType.SINIRSIZ: "Sınırsız Aylık",
    SubscriptionType.PAKET: "Paket",
    SubscriptionType.SABIT_SAAT: "Sabit Saat",
}
NOTICE_TITLE = "Aboneliğinizi yenilemek ister misiniz?"  # wording of #127


class AuditUnavailableError(RuntimeError):
    """Closing is a critical operation and must be audited; the audit action does not exist."""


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
        grace_end = item.ends_on + timedelta(days=item.grace_days)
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


def _closing_audit_action() -> AuditAction | None:
    """BLOCKED on Kusai (core/audit.py is shared): there is no SUBSCRIPTION_CLOSED action yet."""
    return getattr(AuditAction, "SUBSCRIPTION_CLOSED", None)


def close_expired(session: Session) -> int:
    """Close AKTIF subscriptions whose grace period is over; return how many were closed.

    - The grace period ends on ends_on + grace_days (that day is still inside it); the
      subscription closes from the next day on.
    - SABIT_SAAT is left unchanged: closing it must release its reservations and reserved slots
      in the same transaction (#127), and that needs the reservations side (P3-H1, #121).
    - A renewed period closes like any other once its own grace period is over (PROVISIONAL, see
      the report: whether a renewed period should close at its end instead is open).
    - Every closing writes an audit entry with no user (the system). Without the audit action
      nothing is closed: AuditUnavailableError, before any row is touched.
    """
    action = _closing_audit_action()
    if action is None:
        raise AuditUnavailableError(
            "AuditAction.SUBSCRIPTION_CLOSED is missing; automatic closing must be audited."
        )
    today = today_local()
    candidates = session.scalars(
        select(Subscription)
        .where(
            Subscription.status == SubscriptionStatus.AKTIF,
            Subscription.subscription_type != SubscriptionType.SABIT_SAAT,
            func.adddate(Subscription.ends_on, Subscription.grace_days) < today,
        )
        .order_by(Subscription.subscription_id)
        .with_for_update()
        .execution_options(populate_existing=True)
    ).all()
    closed = 0
    now = utc_now()
    for item in candidates:
        if item.status != SubscriptionStatus.AKTIF:
            continue  # another run closed it while this one waited for the lock
        grace_end = item.ends_on + timedelta(days=item.grace_days)
        if grace_end >= today:
            continue
        item.status = SubscriptionStatus.KAPANDI
        item.closed_at = now
        audit.log(
            session,
            None,
            action,
            "subscription",
            item.subscription_id,
            details={
                "member_user_id": item.member_user_id,
                "subscription_type": item.subscription_type,
                "ends_on": item.ends_on,
                "grace_ends_on": grace_end,
                "reason": "Ek süre içinde yenilenmedi.",
            },
        )
        closed += 1
    session.flush()
    return closed


# --- Registration (used once this file is registered as jobs.py) ---------------------------------


def register_jobs(scheduler: BaseScheduler) -> None:
    """Only the notice for now. close_expired is added when AuditAction.SUBSCRIPTION_CLOSED
    exists (it refuses to run without it) and the fixed-hour release is agreed."""
    add_daily_job(
        scheduler,
        notify_expiring,
        job_id="subscriptions.notify_expiring",
        hour=0,
        minute=10,
    )
