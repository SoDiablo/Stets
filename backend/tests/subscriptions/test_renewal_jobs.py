"""[P3-L3] #127 — renewal notice and automatic closing (subscriptions/jobs.py).

These test the job functions directly (real MySQL, rolled-back session); the registration tests
at the end check what the scheduler runs. Fixed-hour closing uses the real reservations release
that app/main.py registers.
"""

from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction
from app.core.models import AuditLog, User
from app.core.scheduler import create_scheduler
from app.core.time import frozen_time
from app.modules.notifications.models import Notification
from app.modules.reservations import service as reservations
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions import jobs
from app.modules.subscriptions.models import Subscription, SubscriptionStatus, SubscriptionType
from tests.factories import make_facility, make_member, make_reservation, make_subscription

DAY = timedelta(days=1)
TODAY = date(2027, 3, 10)
NOON = datetime(2027, 3, 10, 9, 0, tzinfo=UTC)  # 12:00 in Istanbul


def subscription(session: Session, ends_on: date, **overrides) -> Subscription:
    starts_on = overrides.pop("starts_on", ends_on - DAY * 30)
    return make_subscription(session, starts_on=starts_on, ends_on=ends_on, **overrides)


def notices(session: Session, item: Subscription) -> list[Notification]:
    return list(
        session.scalars(
            select(Notification).where(
                Notification.entity_type == "subscription",
                Notification.entity_id == item.subscription_id,
            )
        )
    )


def closing_audits(session: Session, item: Subscription) -> list[AuditLog]:
    return list(
        session.scalars(
            select(AuditLog).where(
                AuditLog.action == AuditAction.SUBSCRIPTION_CLOSED,
                AuditLog.entity_type == "subscription",
                AuditLog.entity_id == item.subscription_id,
            )
        )
    )


def fixed_subscription(session: Session, ends_on: date, **overrides) -> Subscription:
    return subscription(
        session,
        ends_on,
        subscription_type=SubscriptionType.SABIT_SAAT,
        facility_id=make_facility(session).facility_id,
        fixed_weekday=1,
        fixed_start_time=time(21, 0),
        **overrides,
    )


def reservation_at(session: Session, item: Subscription, starts_at: datetime) -> Reservation:
    """A reservation of the fixed-hour subscription (naive UTC, like the column)."""
    return make_reservation(
        session,
        member=session.get(User, item.member_user_id),
        facility_id=item.facility_id,
        subscription_id=item.subscription_id,
        starts_at=starts_at,
        ends_at=starts_at + timedelta(hours=1),
    )


def notify(session: Session, at: datetime = NOON) -> int:
    with frozen_time(at):
        return jobs.notify_expiring(session)


def close(session: Session, at: datetime = NOON) -> int:
    with frozen_time(at):
        return jobs.close_expired(session)


# --- notify_expiring ------------------------------------------------------------------------------


def test_the_notice_goes_out_5_days_before_the_end(db_session: Session):
    member = make_member(db_session)
    item = subscription(db_session, TODAY + DAY * 5, member=member)

    assert notify(db_session) == 1

    [notice] = notices(db_session, item)
    assert notice.user_id == member.user_id
    assert notice.title == "Aboneliğinizi yenilemek ister misiniz?"
    assert "15.03.2027 tarihinde bitiyor" in notice.message
    assert "20.03.2027 tarihinde kapanır" in notice.message  # 5 grace days
    assert "Sınırsız Aylık" in notice.message
    db_session.refresh(item)
    assert item.renewal_notified_at is not None


def test_no_notice_6_days_before_the_end(db_session: Session):
    item = subscription(db_session, TODAY + DAY * 6)

    assert notify(db_session) == 0

    assert notices(db_session, item) == []
    db_session.refresh(item)
    assert item.renewal_notified_at is None


def test_the_notice_is_sent_only_once(db_session: Session):
    item = subscription(db_session, TODAY + DAY * 5)

    assert notify(db_session) == 1
    assert notify(db_session) == 0
    assert notify(db_session, NOON + DAY) == 0  # the next day as well

    assert len(notices(db_session, item)) == 1


@pytest.mark.parametrize(
    "overrides",
    [
        {"status": SubscriptionStatus.KAPANDI},
        {"renewal_notified_at": datetime(2027, 3, 9, 8, 0)},
        {"renewal_requested_at": datetime(2027, 3, 9, 8, 0)},
    ],
    ids=["closed", "already-notified", "renewal-requested"],
)
def test_no_notice_for_closed_notified_or_renewed(db_session: Session, overrides):
    item = subscription(db_session, TODAY + DAY * 5, **overrides)

    assert notify(db_session) == 0
    assert notices(db_session, item) == []


def test_no_notice_when_a_newer_period_renews_it(db_session: Session):
    member = make_member(db_session)
    old = subscription(db_session, TODAY + DAY * 5, member=member)
    subscription(
        db_session,
        TODAY + DAY * 36,
        member=member,
        starts_on=TODAY + DAY * 6,
        renews_subscription_id=old.subscription_id,
    )

    assert notify(db_session) == 0
    assert notices(db_session, old) == []


def test_provisional_a_missed_notice_day_is_caught_up_until_the_end(db_session: Session):
    """PROVISIONAL (_notice_window): 2 days before the end, never notified -> notified now;
    already in the grace period -> no notice."""
    late = subscription(db_session, TODAY + DAY * 2)
    last_day = subscription(db_session, TODAY)
    in_grace = subscription(db_session, TODAY - DAY)

    assert notify(db_session) == 2

    assert len(notices(db_session, late)) == 1
    assert len(notices(db_session, last_day)) == 1
    assert notices(db_session, in_grace) == []


def test_the_notice_day_follows_istanbul_midnight(db_session: Session):
    item = subscription(db_session, date(2027, 3, 15))
    just_before = datetime(2027, 3, 9, 20, 59, tzinfo=UTC)  # 9 March 23:59 in Istanbul
    midnight = datetime(2027, 3, 9, 21, 0, tzinfo=UTC)  # 10 March 00:00 in Istanbul

    assert notify(db_session, just_before) == 0
    assert notify(db_session, midnight) == 1
    assert len(notices(db_session, item)) == 1


def test_fixed_hour_and_package_subscriptions_get_the_notice_too(db_session: Session):
    package = subscription(
        db_session, TODAY + DAY * 5, subscription_type=SubscriptionType.PAKET, package_hours=8
    )
    fixed = subscription(
        db_session,
        TODAY + DAY * 5,
        subscription_type=SubscriptionType.SABIT_SAAT,
        facility_id=make_facility(db_session).facility_id,
        fixed_weekday=1,
        fixed_start_time=time(21, 0),
    )

    assert notify(db_session) == 2

    assert "Paket aboneliğiniz" in notices(db_session, package)[0].message
    assert "Sabit Saat aboneliğiniz" in notices(db_session, fixed)[0].message


# --- close_expired --------------------------------------------------------------------------------


def test_the_last_grace_day_is_still_open(db_session: Session):
    item = subscription(db_session, TODAY - DAY * 5)  # grace ends today

    assert close(db_session) == 0

    db_session.refresh(item)
    assert item.status == SubscriptionStatus.AKTIF


def test_it_closes_the_day_after_the_grace_period(db_session: Session):
    item = subscription(
        db_session, TODAY - DAY * 6, member=make_member(db_session, full_name="Ece Ak")
    )

    assert close(db_session) == 1

    db_session.refresh(item)
    assert item.status == SubscriptionStatus.KAPANDI
    assert item.closed_at == datetime(2027, 3, 10, 9, 0)  # naive UTC, like every DATETIME
    [entry] = closing_audits(db_session, item)
    assert entry.user_id is None  # the system
    assert entry.details == {
        "member": "Ece Ak",
        "grace_ends_on": "2027-03-09",
        "reason": "Ek süre içinde yenilenmedi.",
    }
    [notice] = notices(db_session, item)
    assert notice.title == "Aboneliğiniz kapandı"
    assert notice.user_id == item.member_user_id


@pytest.mark.parametrize(
    ("grace_days", "ended_days_ago", "closes"),
    [(0, 1, True), (0, 0, False), (10, 10, False), (10, 11, True)],
)
def test_the_grace_period_comes_from_the_subscription(
    db_session: Session, grace_days, ended_days_ago, closes
):
    item = subscription(db_session, TODAY - DAY * ended_days_ago, grace_days=grace_days)

    close(db_session)

    db_session.refresh(item)
    expected = SubscriptionStatus.KAPANDI if closes else SubscriptionStatus.AKTIF
    assert item.status == expected


def test_closed_ones_are_left_alone_and_a_second_run_does_nothing(db_session: Session):
    earlier = datetime(2027, 3, 1, 8, 0)
    already = subscription(
        db_session, TODAY - DAY * 30, status=SubscriptionStatus.KAPANDI, closed_at=earlier
    )
    item = subscription(db_session, TODAY - DAY * 6)

    assert close(db_session) == 1
    assert close(db_session) == 0

    db_session.refresh(already)
    assert already.closed_at == earlier
    assert closing_audits(db_session, already) == []
    assert len(closing_audits(db_session, item)) == 1


def test_current_and_upcoming_subscriptions_stay_open(db_session: Session):
    current = subscription(db_session, TODAY + DAY * 3)
    upcoming = subscription(db_session, TODAY + DAY * 40, starts_on=TODAY + DAY * 10)

    assert close(db_session) == 0

    for item in (current, upcoming):
        db_session.refresh(item)
        assert item.status == SubscriptionStatus.AKTIF


def test_closing_a_fixed_hour_subscription_frees_its_reserved_hours(db_session: Session):
    """The reservations still ahead (e.g. one postponed past the end) are cancelled in the same
    transaction, so the hour is free again; past ones and other members' stay as they are."""
    fixed = fixed_subscription(db_session, TODAY - DAY * 30)
    past = reservation_at(db_session, fixed, datetime(2027, 2, 2, 18, 0))
    ahead = reservation_at(db_session, fixed, datetime(2027, 3, 16, 18, 0))
    other = make_reservation(
        db_session,
        facility_id=fixed.facility_id,
        starts_at=datetime(2027, 3, 23, 18, 0),
        ends_at=datetime(2027, 3, 23, 19, 0),
    )

    assert close(db_session) == 1

    for row in (fixed, past, ahead, other):
        db_session.refresh(row)
    assert fixed.status == SubscriptionStatus.KAPANDI
    assert (ahead.status, ahead.status_reason) == (
        ReservationStatus.IPTAL,
        "Sabit saat aboneliği kapandı.",
    )
    assert (past.status, other.status) == (ReservationStatus.AKTIF, ReservationStatus.AKTIF)
    [entry] = closing_audits(db_session, fixed)
    assert entry.details["released_reservations"] == 1
    cancelled = db_session.scalars(
        select(AuditLog).where(
            AuditLog.action == AuditAction.RESERVATION_CANCELLED,
            AuditLog.entity_id == ahead.reservation_id,
        )
    ).one()
    assert cancelled.user_id is None  # the system, as the reservations side writes it


def test_the_running_app_registers_the_real_reservations_release():
    from app import main  # noqa: F401 - importing the app registers the hook

    assert jobs._release_fixed_slots is reservations.release_reservations


def test_a_fixed_hour_subscription_with_nothing_ahead_closes_with_zero_released(
    db_session: Session,
):
    fixed = fixed_subscription(db_session, TODAY - DAY * 30)

    assert close(db_session) == 1

    [entry] = closing_audits(db_session, fixed)
    assert entry.details["released_reservations"] == 0


def test_without_a_release_fixed_hour_subscriptions_stay_open(db_session: Session, monkeypatch):
    """They must never close while their hours stay blocked; the others still close."""
    monkeypatch.setattr(jobs, "_release_fixed_slots", None)
    fixed = fixed_subscription(db_session, TODAY - DAY * 30)
    unlimited = subscription(db_session, TODAY - DAY * 30)

    assert close(db_session) == 1

    db_session.refresh(fixed)
    db_session.refresh(unlimited)
    assert (fixed.status, unlimited.status) == (
        SubscriptionStatus.AKTIF,
        SubscriptionStatus.KAPANDI,
    )


def test_when_the_release_fails_the_subscription_stays_open(db_session: Session, monkeypatch):
    """Closing and releasing are one unit: a failing release rolls the closing back too (the
    scheduler's session_job rolls back the whole run; a savepoint stands in for it here)."""
    fixed = fixed_subscription(db_session, TODAY - DAY * 30)
    ahead = reservation_at(db_session, fixed, datetime(2027, 3, 16, 18, 0))

    def broken_release(*_args, **_kwargs):
        raise RuntimeError("release failed")

    monkeypatch.setattr(jobs, "_release_fixed_slots", broken_release)
    with pytest.raises(RuntimeError, match="release failed"), db_session.begin_nested():
        close(db_session)

    db_session.refresh(fixed)
    db_session.refresh(ahead)
    assert (fixed.status, fixed.closed_at) == (SubscriptionStatus.AKTIF, None)
    assert ahead.status == ReservationStatus.AKTIF
    assert closing_audits(db_session, fixed) == []


def test_a_renewed_period_closes_after_its_own_grace_period(db_session: Session):
    """The old period of a renewal closes like any other after its grace period. Its audit entry
    names the new period, and the member gets no "kapandı" notification."""
    member = make_member(db_session)
    requested = datetime(2027, 2, 20, 8, 0)
    in_grace = subscription(
        db_session, TODAY - DAY * 2, member=member, renewal_requested_at=requested
    )
    over = fixed_subscription(
        db_session, TODAY - DAY * 6, member=member, renewal_requested_at=requested
    )
    new = subscription(
        db_session,
        TODAY + DAY * 24,
        member=member,
        renews_subscription_id=over.subscription_id,
    )

    assert close(db_session) == 1

    db_session.refresh(in_grace)
    db_session.refresh(over)
    assert (in_grace.status, over.status) == (SubscriptionStatus.AKTIF, SubscriptionStatus.KAPANDI)
    [entry] = closing_audits(db_session, over)
    assert entry.details["reason"] == (
        f"Dönem sona erdi; yenilendi (Abonelik #{new.subscription_id})."
    )
    assert "released_reservations" not in entry.details
    assert notices(db_session, over) == []


def test_closing_follows_istanbul_midnight(db_session: Session):
    item = subscription(db_session, date(2027, 3, 4))  # grace ends 9 March
    just_before = datetime(2027, 3, 9, 20, 59, tzinfo=UTC)  # 9 March 23:59 in Istanbul
    midnight = datetime(2027, 3, 9, 21, 0, tzinfo=UTC)  # 10 March 00:00 in Istanbul

    assert close(db_session, just_before) == 0
    assert close(db_session, midnight) == 1
    db_session.refresh(item)
    assert item.status == SubscriptionStatus.KAPANDI


def test_notice_and_closing_never_act_on_the_same_day(db_session: Session):
    """Over a whole lifecycle the notice comes once (5 days before the end) and the closing
    once (the day after the grace period); no day has both, so the two jobs never compete for
    the same subscription row."""
    item = subscription(db_session, date(2027, 3, 15))
    acted: dict[date, tuple[int, int]] = {}
    for offset in range(-10, 12):
        day = date(2027, 3, 15) + DAY * offset
        at = datetime.combine(day, time(9, 0), tzinfo=UTC)
        acted[day] = (notify(db_session, at), close(db_session, at))

    assert {day for day, (sent, _) in acted.items() if sent} == {date(2027, 3, 10)}
    assert {day for day, (_, closed) in acted.items() if closed} == {date(2027, 3, 21)}
    db_session.refresh(item)
    assert item.status == SubscriptionStatus.KAPANDI


# --- Registration -------------------------------------------------------------------------------


def test_registering_adds_the_closing_and_the_notice_daily_and_at_start():
    scheduler = create_scheduler()

    jobs.register_jobs(scheduler)

    assert {job.id for job in scheduler.get_jobs()} == {
        "subscriptions.close_expired",
        "subscriptions.close_expired.startup",
        "subscriptions.notify_expiring",
        "subscriptions.notify_expiring.startup",
        "subscriptions.notify_late_payments",
        "subscriptions.notify_late_payments.startup",
    }


def test_the_running_app_schedules_both_jobs():
    from app import main

    assert jobs.register_jobs in main.JOB_REGISTRATIONS
    scheduler = create_scheduler()
    for register in main.JOB_REGISTRATIONS:
        register(scheduler)
    assert {"subscriptions.close_expired", "subscriptions.notify_expiring"} <= {
        job.id for job in scheduler.get_jobs()
    }
