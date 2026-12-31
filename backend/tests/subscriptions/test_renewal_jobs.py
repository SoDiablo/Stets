"""[P3-L3] #127 — renewal notice and automatic closing (subscriptions/pending_jobs.py).

These test the job functions directly (real MySQL, rolled-back session). The jobs are NOT
registered with the scheduler yet (app/main.py is shared, waits for Kusai); see
test_registering_adds_only_the_notice for what registration will add.
"""

from collections.abc import Iterator
from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit import AuditAction
from app.core.models import AuditLog
from app.core.scheduler import create_scheduler
from app.core.time import frozen_time
from app.modules.notifications.models import Notification
from app.modules.subscriptions import pending_jobs
from app.modules.subscriptions.models import Subscription, SubscriptionStatus, SubscriptionType
from tests.factories import make_facility, make_member, make_subscription

DAY = timedelta(days=1)
TODAY = date(2027, 3, 10)
NOON = datetime(2027, 3, 10, 9, 0, tzinfo=UTC)  # 12:00 in Istanbul
# Stand-in for the missing SUBSCRIPTION_CLOSED, only to test the closing logic.
STAND_IN_ACTION = AuditAction.USER_STATUS_CHANGED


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
                AuditLog.entity_type == "subscription",
                AuditLog.entity_id == item.subscription_id,
            )
        )
    )


def notify(session: Session, at: datetime = NOON) -> int:
    with frozen_time(at):
        return pending_jobs.notify_expiring(session)


def close(session: Session, at: datetime = NOON) -> int:
    with frozen_time(at):
        return pending_jobs.close_expired(session)


@pytest.fixture
def audit_available(monkeypatch) -> Iterator[None]:
    monkeypatch.setattr(pending_jobs, "_closing_audit_action", lambda: STAND_IN_ACTION)
    yield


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


def test_without_the_audit_action_nothing_is_closed(db_session: Session):
    """Closing is critical and must be audited; SUBSCRIPTION_CLOSED does not exist yet."""
    assert not hasattr(AuditAction, "SUBSCRIPTION_CLOSED")
    item = subscription(db_session, TODAY - DAY * 6)

    with pytest.raises(pending_jobs.AuditUnavailableError):
        close(db_session)

    db_session.refresh(item)
    assert (item.status, item.closed_at) == (SubscriptionStatus.AKTIF, None)


def test_the_last_grace_day_is_still_open(db_session: Session, audit_available):
    item = subscription(db_session, TODAY - DAY * 5)  # grace ends today

    assert close(db_session) == 0

    db_session.refresh(item)
    assert item.status == SubscriptionStatus.AKTIF


def test_it_closes_the_day_after_the_grace_period(db_session: Session, audit_available):
    item = subscription(db_session, TODAY - DAY * 6)

    assert close(db_session) == 1

    db_session.refresh(item)
    assert item.status == SubscriptionStatus.KAPANDI
    assert item.closed_at == datetime(2027, 3, 10, 9, 0)  # naive UTC, like every DATETIME
    [entry] = closing_audits(db_session, item)
    assert entry.user_id is None  # the system
    assert entry.details["grace_ends_on"] == "2027-03-09"
    assert entry.details["reason"] == "Ek süre içinde yenilenmedi."


@pytest.mark.parametrize(
    ("grace_days", "ended_days_ago", "closes"),
    [(0, 1, True), (0, 0, False), (10, 10, False), (10, 11, True)],
)
def test_the_grace_period_comes_from_the_subscription(
    db_session: Session, audit_available, grace_days, ended_days_ago, closes
):
    item = subscription(db_session, TODAY - DAY * ended_days_ago, grace_days=grace_days)

    close(db_session)

    db_session.refresh(item)
    expected = SubscriptionStatus.KAPANDI if closes else SubscriptionStatus.AKTIF
    assert item.status == expected


def test_closed_ones_are_left_alone_and_a_second_run_does_nothing(
    db_session: Session, audit_available
):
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


def test_current_and_upcoming_subscriptions_stay_open(db_session: Session, audit_available):
    current = subscription(db_session, TODAY + DAY * 3)
    upcoming = subscription(db_session, TODAY + DAY * 40, starts_on=TODAY + DAY * 10)

    assert close(db_session) == 0

    for item in (current, upcoming):
        db_session.refresh(item)
        assert item.status == SubscriptionStatus.AKTIF


def test_fixed_hour_subscriptions_wait_for_the_reservation_release(
    db_session: Session, audit_available
):
    """Closing SABIT_SAAT must release its reservations in the same transaction (#127); that
    needs the reservations side (P3-H1), so it stays AKTIF for now."""
    fixed = subscription(
        db_session,
        TODAY - DAY * 30,
        subscription_type=SubscriptionType.SABIT_SAAT,
        facility_id=make_facility(db_session).facility_id,
        fixed_weekday=1,
        fixed_start_time=time(21, 0),
    )

    assert close(db_session) == 0

    db_session.refresh(fixed)
    assert (fixed.status, fixed.closed_at) == (SubscriptionStatus.AKTIF, None)


def test_provisional_a_renewed_period_closes_after_its_own_grace_period(
    db_session: Session, audit_available
):
    """PROVISIONAL: the old period of a renewal is not left AKTIF for ever; it closes like any
    other after its grace period (whether it should close at its end instead is open)."""
    member = make_member(db_session)
    requested = datetime(2027, 2, 20, 8, 0)
    in_grace = subscription(
        db_session, TODAY - DAY * 2, member=member, renewal_requested_at=requested
    )
    over = subscription(db_session, TODAY - DAY * 6, member=member, renewal_requested_at=requested)

    assert close(db_session) == 1

    db_session.refresh(in_grace)
    db_session.refresh(over)
    assert (in_grace.status, over.status) == (SubscriptionStatus.AKTIF, SubscriptionStatus.KAPANDI)


def test_closing_follows_istanbul_midnight(db_session: Session, audit_available):
    item = subscription(db_session, date(2027, 3, 4))  # grace ends 9 March
    just_before = datetime(2027, 3, 9, 20, 59, tzinfo=UTC)  # 9 March 23:59 in Istanbul
    midnight = datetime(2027, 3, 9, 21, 0, tzinfo=UTC)  # 10 March 00:00 in Istanbul

    assert close(db_session, just_before) == 0
    assert close(db_session, midnight) == 1
    db_session.refresh(item)
    assert item.status == SubscriptionStatus.KAPANDI


def test_notice_and_closing_never_act_on_the_same_day(db_session: Session, audit_available):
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


def test_production_code_never_uses_a_stand_in_audit_action():
    """The stand-in exists only in tests: the module asks for SUBSCRIPTION_CLOSED by name."""
    assert pending_jobs._closing_audit_action() is None  # the real action does not exist yet


# --- Registration (prepared, not wired into app/main.py) ------------------------------------------


def test_registering_adds_only_the_notice():
    scheduler = create_scheduler()

    pending_jobs.register_jobs(scheduler)

    assert {job.id for job in scheduler.get_jobs()} == {
        "subscriptions.notify_expiring",
        "subscriptions.notify_expiring.startup",
    }


def test_nothing_of_this_module_reaches_the_running_app():
    """Neither job can run by accident: the file is not a discovered jobs.py and app/main.py
    does not register it (that waits for Kusai)."""
    from app import main

    assert pending_jobs.register_jobs not in main.JOB_REGISTRATIONS
    scheduler = create_scheduler()
    for register in main.JOB_REGISTRATIONS:
        register(scheduler)
    assert not any(job.id.startswith("subscriptions.") for job in scheduler.get_jobs())
