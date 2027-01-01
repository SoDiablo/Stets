"""[P3-L1] #125 — list_for_report, the data of Hussam's Abonelikler report (P3-L5, #129)."""

from datetime import UTC, date, datetime, timedelta

from sqlalchemy.orm import Session

from app.core.time import frozen_time
from app.modules.subscriptions import service
from app.modules.subscriptions.models import (
    CreditMovementType,
    CreditPool,
    PaymentStatus,
    SubscriptionStatus,
    SubscriptionType,
)
from tests.factories import make_credit_movement, make_member, make_subscription

DAY = timedelta(days=1)
TODAY = date(2027, 3, 10)
NOON = datetime(2027, 3, 10, 9, 0, tzinfo=UTC)
State = service.SubscriptionState
Filters = service.SubscriptionReportFilters


def rows(session: Session, **filters) -> list[service.SubscriptionReportRow]:
    with frozen_time(NOON):
        return service.list_for_report(session, Filters(**filters))


def ids(found) -> list[int]:
    return [row.subscription_id for row in found]


def test_states_order_and_fields(db_session: Session):
    member = make_member(db_session, full_name="Elif Şahin")
    upcoming = make_subscription(
        db_session, member, starts_on=TODAY + DAY, ends_on=TODAY + DAY * 40
    )
    current = make_subscription(db_session, member, starts_on=TODAY - DAY, ends_on=TODAY + DAY * 20)
    grace = make_subscription(db_session, member, starts_on=date(2027, 2, 1), ends_on=TODAY - DAY)
    lapsed = make_subscription(
        db_session, member, starts_on=date(2027, 2, 1), ends_on=TODAY - DAY * 6
    )
    closed = make_subscription(
        db_session, member, status=SubscriptionStatus.KAPANDI, ends_on=TODAY + DAY * 30
    )
    package = make_subscription(
        db_session,
        member,
        subscription_type=SubscriptionType.PAKET,
        package_hours=8,
        ends_on=TODAY + DAY * 20,
        payment_status=PaymentStatus.ODENDI,
    )
    for movement_type, hours in ((CreditMovementType.PAKET, 8), (CreditMovementType.KULLANIM, -3)):
        make_credit_movement(
            db_session,
            member,
            pool=CreditPool.PAKET,
            subscription_id=package.subscription_id,
            movement_type=movement_type,
            hours=hours,
        )

    found = [row for row in rows(db_session) if row.member_name == "Elif Şahin"]

    # Earliest ends_on first, then the lowest id.
    assert ids(found) == [
        lapsed.subscription_id,
        grace.subscription_id,
        current.subscription_id,
        package.subscription_id,
        closed.subscription_id,
        upcoming.subscription_id,
    ]
    state = {row.subscription_id: row.state for row in found}
    assert state == {
        lapsed.subscription_id: State.KAPANDI,  # past the grace period, job has not run
        grace.subscription_id: State.EK_SURE,
        current.subscription_id: State.AKTIF,
        package.subscription_id: State.AKTIF,
        closed.subscription_id: State.KAPANDI,
        upcoming.subscription_id: State.AKTIF,  # not started yet
    }
    by_id = {row.subscription_id: row for row in found}
    assert by_id[package.subscription_id].remaining_hours == 5
    assert by_id[package.subscription_id].payment_status == PaymentStatus.ODENDI
    assert by_id[current.subscription_id].remaining_hours is None


def test_filters_are_combined(db_session: Session):
    member = make_member(db_session)
    package = make_subscription(
        db_session,
        member,
        subscription_type=SubscriptionType.PAKET,
        package_hours=4,
        starts_on=date(2027, 2, 1),
        ends_on=TODAY - DAY,
    )
    unlimited = make_subscription(
        db_session,
        member,
        starts_on=TODAY,
        ends_on=TODAY + DAY * 30,
        payment_status=PaymentStatus.ODENDI,
    )
    mine = {package.subscription_id, unlimited.subscription_id}

    def matching(**filters) -> list[int]:
        return [i for i in ids(rows(db_session, **filters)) if i in mine]

    assert matching(subscription_type=SubscriptionType.PAKET) == [package.subscription_id]
    assert matching(state=State.EK_SURE) == [package.subscription_id]
    assert matching(payment_status=PaymentStatus.ODENDI) == [unlimited.subscription_id]
    assert matching(state=State.AKTIF, subscription_type=SubscriptionType.PAKET) == []
    # ends_from / ends_to: both included, on ends_on itself (not the grace end).
    assert matching(ends_from=TODAY - DAY, ends_to=TODAY - DAY) == [package.subscription_id]
    assert matching(ends_from=TODAY) == [unlimited.subscription_id]
    assert matching(ends_to=TODAY + DAY * 30) == [
        package.subscription_id,
        unlimited.subscription_id,
    ]
