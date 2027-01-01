"""[P3-L1] #125 — hour credits: consume_credit and grant_credit (contracts published in P3-F0).

Callers: reservations (P3-H1 consume, P3-H2 IADE on free cancellation) and postponement
(P3-Hi3, TELAFI). Both functions run in the caller's transaction and never commit.
"""

from datetime import UTC, date, datetime, time, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import User
from app.core.time import frozen_time, today_local
from app.modules.subscriptions import service
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    CreditPool,
    Subscription,
    SubscriptionStatus,
    SubscriptionType,
)
from tests.factories import (
    make_credit_movement,
    make_facility,
    make_member,
    make_reservation,
    make_subscription,
)

KULLANIM = CreditMovementType.KULLANIM
IADE = CreditMovementType.IADE
TELAFI = CreditMovementType.TELAFI


def package(session: Session, member: User, hours: int, **overrides) -> Subscription:
    """A PAKET subscription with its granted hours (as add_subscription writes it)."""
    subscription = make_subscription(
        session,
        member,
        subscription_type=SubscriptionType.PAKET,
        package_hours=hours,
        **overrides,
    )
    make_credit_movement(
        session,
        member,
        pool=CreditPool.PAKET,
        subscription_id=subscription.subscription_id,
        movement_type=CreditMovementType.PAKET,
        hours=hours,
    )
    return subscription


def makeup(session: Session, member: User, hours: int = 1) -> None:
    make_credit_movement(session, member, hours=hours)


def movements_of(session: Session, member: User) -> list[tuple]:
    rows = session.scalars(
        select(CreditMovement)
        .where(CreditMovement.member_user_id == member.user_id)
        .order_by(CreditMovement.movement_id)
    )
    return [(m.pool, m.movement_type, m.hours, m.subscription_id, m.reservation_id) for m in rows]


def package_left(session: Session, subscription: Subscription) -> int:
    return service.get_active_for_user(session, subscription.member_user_id)[0].remaining_hours


# --- consume_credit -------------------------------------------------------------------------------


def test_a_package_hour_is_used_for_a_reservation(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    assert movements_of(db_session, member)[-1] == (
        CreditPool.PAKET,
        KULLANIM,
        -1,
        subscription.subscription_id,
        reservation.reservation_id,
    )
    assert package_left(db_session, subscription) == 1


def test_make_up_hours_are_used_before_the_package(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 3)
    makeup(db_session, member, 1)
    first, second = (make_reservation(db_session, member=member) for _ in range(2))

    assert service.consume_credit(db_session, member.user_id, first.reservation_id) is True
    assert service.consume_credit(db_session, member.user_id, second.reservation_id) is True

    used = [row for row in movements_of(db_session, member) if row[1] == KULLANIM]
    assert used == [
        (CreditPool.TELAFI, KULLANIM, -1, None, first.reservation_id),
        (CreditPool.PAKET, KULLANIM, -1, subscription.subscription_id, second.reservation_id),
    ]
    assert service.get_makeup_hours(db_session, member.user_id) == 0
    assert package_left(db_session, subscription) == 2


def test_with_no_hours_left_the_reservation_must_be_refused(db_session: Session):
    """#125 acceptance: 'Paket hakkı sıfırken randevu alınamaz.'"""
    member = make_member(db_session)
    subscription = package(db_session, member, 1)
    first, second = (make_reservation(db_session, member=member) for _ in range(2))
    assert service.consume_credit(db_session, member.user_id, first.reservation_id) is True
    before = movements_of(db_session, member)

    assert service.consume_credit(db_session, member.user_id, second.reservation_id) is False

    assert movements_of(db_session, member) == before
    assert package_left(db_session, subscription) == 0


def test_a_member_without_a_package_needs_no_credit(db_session: Session):
    """Contract: members without a package (unlimited, fixed-hour) get True."""
    member = make_member(db_session)
    make_subscription(db_session, member)  # SINIRSIZ
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True
    assert movements_of(db_session, member) == []


def test_a_closed_package_is_not_used(db_session: Session):
    member = make_member(db_session)
    package(db_session, member, 5, status=SubscriptionStatus.KAPANDI)
    reservation = make_reservation(db_session, member=member)

    # No AKTIF package: like a member without a package.
    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True
    assert [row for row in movements_of(db_session, member) if row[1] == KULLANIM] == []


def test_an_empty_package_and_hours_in_another_one(db_session: Session):
    member = make_member(db_session)
    empty = package(db_session, member, 1)
    spent = make_reservation(db_session, member=member)
    assert service.consume_credit(db_session, member.user_id, spent.reservation_id) is True
    full = package(db_session, member, 4)
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    assert movements_of(db_session, member)[-1][3] == full.subscription_id
    assert empty.subscription_id != full.subscription_id


def test_paying_twice_for_the_same_reservation_uses_one_hour(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 3)
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True
    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    assert [row for row in movements_of(db_session, member) if row[1] == KULLANIM] == [
        (CreditPool.PAKET, KULLANIM, -1, subscription.subscription_id, reservation.reservation_id)
    ]


def test_a_rolled_back_caller_keeps_the_hour(db_session: Session):
    """consume_credit never commits: when the reservation is not saved, the hour stays."""
    member = make_member(db_session)
    subscription = package(db_session, member, 1)
    reservation = make_reservation(db_session, member=member)

    nested = db_session.begin_nested()
    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True
    nested.rollback()

    assert package_left(db_session, subscription) == 1


def test_another_members_hours_are_never_used(db_session: Session):
    member = make_member(db_session)
    other = make_member(db_session)
    other_package = package(db_session, other, 5)
    makeup(db_session, other, 2)
    package(db_session, member, 1)
    spent = make_reservation(db_session, member=member)
    assert service.consume_credit(db_session, member.user_id, spent.reservation_id) is True
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is False
    assert package_left(db_session, other_package) == 5
    assert service.get_makeup_hours(db_session, other.user_id) == 2


# --- Approved rules (#125): which subscription pays ---------------------------------------------

DAY = timedelta(days=1)
TODAY = date(2027, 3, 10)
NOON_TODAY = datetime(2027, 3, 10, 9, 0, tzinfo=UTC)  # 12:00 in Istanbul


def test_b_with_two_packages_the_one_ending_first_pays(db_session: Session):
    member = make_member(db_session)
    today = today_local()
    later = package(db_session, member, 3, ends_on=today + timedelta(days=60))
    sooner = package(db_session, member, 3, ends_on=today + timedelta(days=10))
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    assert movements_of(db_session, member)[-1][3] == sooner.subscription_id
    assert sooner.subscription_id != later.subscription_id


def test_a_package_hours_can_be_used_in_the_grace_period(db_session: Session):
    """(a) Ended 2 days ago, 5 grace days: the package still pays."""
    member = make_member(db_session)
    grace = package(db_session, member, 2, starts_on=date(2027, 2, 1), ends_on=TODAY - DAY * 2)
    reservation = make_reservation(db_session, member=member)

    with frozen_time(NOON_TODAY):
        assert service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    assert movements_of(db_session, member)[-1][3] == grace.subscription_id


# --- Validity dates (KAPSAM decision 7; regression for the status-only check) --------------------


def test_a_package_that_has_not_started_cannot_pay(db_session: Session):
    """Regression: a future package used to pay because its status is AKTIF."""
    member = make_member(db_session)
    package(db_session, member, 8, starts_on=TODAY + DAY, ends_on=TODAY + DAY * 30)
    reservation = make_reservation(db_session, member=member)

    with frozen_time(NOON_TODAY):
        assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is (
            False
        )

    assert [row for row in movements_of(db_session, member) if row[1] == KULLANIM] == []


def test_a_package_pays_from_its_first_day(db_session: Session):
    member = make_member(db_session)
    package(db_session, member, 8, starts_on=TODAY, ends_on=TODAY + DAY * 30)
    reservation = make_reservation(db_session, member=member)

    with frozen_time(NOON_TODAY):
        assert service.consume_credit(db_session, member.user_id, reservation.reservation_id)


def test_a_package_past_its_grace_period_counts_as_closed(db_session: Session):
    """Regression: ended + 5 grace days are over -> it closes (decision 7), even while the daily
    closing job (P3-L3) has not set KAPANDI. Its hours are not used; like a KAPANDI package the
    member then has no package (contract: True; whether such a member may book is decided by
    the reservation side)."""
    member = make_member(db_session)
    package(db_session, member, 8, starts_on=date(2027, 2, 1), ends_on=TODAY - DAY * 6)
    reservation = make_reservation(db_session, member=member)

    with frozen_time(NOON_TODAY):
        assert service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    assert [row for row in movements_of(db_session, member) if row[1] == KULLANIM] == []


def test_the_last_grace_day_is_included(db_session: Session):
    member = make_member(db_session)
    last_day = package(db_session, member, 8, starts_on=date(2027, 2, 1), ends_on=TODAY - DAY * 5)
    reservation = make_reservation(db_session, member=member)

    with frozen_time(NOON_TODAY):
        assert service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    assert movements_of(db_session, member)[-1][3] == last_day.subscription_id


def test_a_future_package_does_not_pay_while_a_current_one_is_empty(db_session: Session):
    member = make_member(db_session)
    current = package(db_session, member, 1, starts_on=date(2027, 3, 1), ends_on=TODAY + DAY * 20)
    package(db_session, member, 8, starts_on=TODAY + DAY * 21, ends_on=TODAY + DAY * 50)
    first, second = (make_reservation(db_session, member=member) for _ in range(2))

    with frozen_time(NOON_TODAY):
        assert service.consume_credit(db_session, member.user_id, first.reservation_id)
        assert service.consume_credit(db_session, member.user_id, second.reservation_id) is False

    used = [row for row in movements_of(db_session, member) if row[1] == KULLANIM]
    assert [row[3] for row in used] == [current.subscription_id]


def test_c_an_empty_package_next_to_unlimited_does_not_refuse(db_session: Session):
    """(c) A usable SINIRSIZ books without credit, even next to an empty package."""
    member = make_member(db_session)
    make_subscription(db_session, member)  # SINIRSIZ, current
    package(db_session, member, 1)
    first, second = (make_reservation(db_session, member=member) for _ in range(2))

    assert service.consume_credit(db_session, member.user_id, first.reservation_id) is True
    assert service.consume_credit(db_session, member.user_id, second.reservation_id) is True

    assert [row for row in movements_of(db_session, member) if row[1] == KULLANIM] == []


def test_c_an_empty_package_alone_refuses(db_session: Session):
    member = make_member(db_session)
    package(db_session, member, 1)
    first, second = (make_reservation(db_session, member=member) for _ in range(2))
    assert service.consume_credit(db_session, member.user_id, first.reservation_id) is True

    assert service.consume_credit(db_session, member.user_id, second.reservation_id) is False


def test_unlimited_uses_no_make_up_hour_either(db_session: Session):
    member = make_member(db_session)
    make_subscription(db_session, member)  # SINIRSIZ
    package(db_session, member, 3)
    makeup(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    assert [row for row in movements_of(db_session, member) if row[1] == KULLANIM] == []
    assert service.get_makeup_hours(db_session, member.user_id) == 2


def test_an_unlimited_that_has_not_started_does_not_replace_the_package(db_session: Session):
    member = make_member(db_session)
    make_subscription(db_session, member, starts_on=TODAY + DAY, ends_on=TODAY + DAY * 30)
    package(db_session, member, 2, starts_on=date(2027, 3, 1), ends_on=TODAY + DAY * 20)
    reservation = make_reservation(db_session, member=member)

    with frozen_time(NOON_TODAY):
        assert service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    assert movements_of(db_session, member)[-1][:2] == (CreditPool.PAKET, KULLANIM)


def test_fixed_hour_alone_books_other_hours_without_credit(db_session: Session):
    member = make_member(db_session)
    make_subscription(
        db_session,
        member,
        subscription_type=SubscriptionType.SABIT_SAAT,
        facility_id=make_facility(db_session).facility_id,
        fixed_weekday=1,
        fixed_start_time=time(21, 0),
    )
    makeup(db_session, member, 1)
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    assert [row for row in movements_of(db_session, member) if row[1] == KULLANIM] == []


def test_no_subscription_uses_no_make_up_hour(db_session: Session):
    member = make_member(db_session)
    makeup(db_session, member, 1)
    reservation = make_reservation(db_session, member=member)

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    assert service.get_makeup_hours(db_session, member.user_id) == 1


# --- used_credit_for_reservation (reservations.cancel, P3-H2) ------------------------------------


def test_used_credit_tells_the_pool_the_reservation_holds(db_session: Session):
    member = make_member(db_session)
    package(db_session, member, 2)
    makeup(db_session, member, 1)
    by_makeup, by_package, unpaid = (make_reservation(db_session, member=member) for _ in range(3))
    service.consume_credit(db_session, member.user_id, by_makeup.reservation_id)
    service.consume_credit(db_session, member.user_id, by_package.reservation_id)

    assert service.used_credit_for_reservation(db_session, by_makeup.reservation_id) == TELAFI
    assert (
        service.used_credit_for_reservation(db_session, by_package.reservation_id)
        == CreditMovementType.PAKET
    )
    assert service.used_credit_for_reservation(db_session, unpaid.reservation_id) is None


def test_a_refunded_reservation_holds_no_hour(db_session: Session):
    member = make_member(db_session)
    package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)
    service.grant_credit(
        db_session, member.user_id, IADE, reservation_id=reservation.reservation_id
    )

    assert service.used_credit_for_reservation(db_session, reservation.reservation_id) is None


def test_a_make_up_right_for_a_reservation_is_not_read_as_a_refund(db_session: Session):
    member = make_member(db_session)
    package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)
    service.grant_credit(
        db_session, member.user_id, TELAFI, reservation_id=reservation.reservation_id
    )

    assert (
        service.used_credit_for_reservation(db_session, reservation.reservation_id)
        == CreditMovementType.PAKET
    )


# --- grant_credit: IADE ---------------------------------------------------------------------------


def test_a_refund_goes_back_to_the_package_it_came_from(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    service.grant_credit(
        db_session,
        member.user_id,
        IADE,
        reservation_id=reservation.reservation_id,
        note="Ücretsiz iptal",
    )

    assert movements_of(db_session, member)[-1] == (
        CreditPool.PAKET,
        IADE,
        1,
        subscription.subscription_id,
        reservation.reservation_id,
    )
    assert package_left(db_session, subscription) == 2
    assert service.get_makeup_hours(db_session, member.user_id) == 0


def test_a_refund_of_a_make_up_hour_goes_back_to_the_make_up_pool(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 2)
    makeup(db_session, member, 1)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    service.grant_credit(
        db_session, member.user_id, IADE, reservation_id=reservation.reservation_id
    )

    assert movements_of(db_session, member)[-1] == (
        CreditPool.TELAFI,
        IADE,
        1,
        None,
        reservation.reservation_id,
    )
    assert service.get_makeup_hours(db_session, member.user_id) == 1
    assert package_left(db_session, subscription) == 2


def test_a_reservation_is_refunded_only_once(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    for _ in range(2):
        service.grant_credit(
            db_session, member.user_id, IADE, reservation_id=reservation.reservation_id
        )

    assert [row for row in movements_of(db_session, member) if row[1] == IADE] == [
        (CreditPool.PAKET, IADE, 1, subscription.subscription_id, reservation.reservation_id)
    ]
    assert package_left(db_session, subscription) == 2


def test_refunding_a_reservation_that_used_nothing_changes_nothing(db_session: Session):
    member = make_member(db_session)
    make_subscription(db_session, member)  # SINIRSIZ: the reservation used no credit
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    service.grant_credit(
        db_session, member.user_id, IADE, reservation_id=reservation.reservation_id
    )

    assert movements_of(db_session, member) == []


def test_a_refunded_reservation_can_pay_again(db_session: Session):
    """After a refund the reservation has no used hour any more, so paying again uses one."""
    member = make_member(db_session)
    subscription = package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)
    service.grant_credit(
        db_session, member.user_id, IADE, reservation_id=reservation.reservation_id
    )

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True
    assert package_left(db_session, subscription) == 1


def test_a_refund_of_another_amount_than_used_is_a_wrong_call(db_session: Session):
    member = make_member(db_session)
    package(db_session, member, 3)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    with pytest.raises(ValueError, match="used 1"):
        service.grant_credit(
            db_session, member.user_id, IADE, hours=2, reservation_id=reservation.reservation_id
        )


def test_a_refund_needs_the_reservation(db_session: Session):
    with pytest.raises(ValueError, match="reservation_id"):
        service.grant_credit(db_session, make_member(db_session).user_id, IADE)


def test_a_rolled_back_refund_leaves_the_hour_used(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 1)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    nested = db_session.begin_nested()
    service.grant_credit(
        db_session, member.user_id, IADE, reservation_id=reservation.reservation_id
    )
    nested.rollback()

    assert package_left(db_session, subscription) == 0


def test_a_make_up_right_for_the_same_reservation_is_not_a_refund(db_session: Session):
    """A postponement (P3-Hi3) grants TELAFI linked to the postponed reservation. That is a new
    right: the reservation still counts as paid, so it is not charged again, and a later refund
    still gives the used hour back to its own pool."""
    member = make_member(db_session)
    makeup(db_session, member, 1)
    subscription = package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)  # TELAFI −1
    service.grant_credit(
        db_session, member.user_id, TELAFI, reservation_id=reservation.reservation_id
    )  # make-up right +1 for the same reservation

    # Still paid: no second charge.
    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True
    assert package_left(db_session, subscription) == 2
    assert service.get_makeup_hours(db_session, member.user_id) == 1

    # The refund gives back the used TELAFI hour (the make-up right stays).
    service.grant_credit(
        db_session, member.user_id, IADE, reservation_id=reservation.reservation_id
    )
    assert service.get_makeup_hours(db_session, member.user_id) == 2
    assert [row for row in movements_of(db_session, member) if row[1] == IADE] == [
        (CreditPool.TELAFI, IADE, 1, None, reservation.reservation_id)
    ]


def test_a_paid_package_reservation_with_a_make_up_right_is_not_charged_again(db_session: Session):
    member = make_member(db_session)
    subscription = package(db_session, member, 3)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)  # PAKET −1
    service.grant_credit(
        db_session, member.user_id, TELAFI, reservation_id=reservation.reservation_id
    )

    assert service.consume_credit(db_session, member.user_id, reservation.reservation_id) is True

    used = [row for row in movements_of(db_session, member) if row[1] == KULLANIM]
    assert len(used) == 1
    assert package_left(db_session, subscription) == 2


def test_a_refund_never_touches_another_members_reservation_usage(db_session: Session):
    """Usage is looked up per member: refunding with the wrong member changes nothing."""
    member = make_member(db_session)
    other = make_member(db_session)
    subscription = package(db_session, member, 2)
    reservation = make_reservation(db_session, member=member)
    service.consume_credit(db_session, member.user_id, reservation.reservation_id)

    service.grant_credit(db_session, other.user_id, IADE, reservation_id=reservation.reservation_id)

    assert movements_of(db_session, other) == []
    assert package_left(db_session, subscription) == 1


# --- grant_credit: TELAFI -------------------------------------------------------------------------


def test_a_make_up_right_adds_hours_to_the_account(db_session: Session):
    """KAPSAM decision 3: the make-up right is +1 hour credit on the user's account."""
    member = make_member(db_session)
    postponed = make_reservation(db_session, member=member)

    service.grant_credit(
        db_session,
        member.user_id,
        TELAFI,
        reservation_id=postponed.reservation_id,
        note="Kapanış nedeniyle ertelendi",
    )

    assert movements_of(db_session, member) == [
        (CreditPool.TELAFI, TELAFI, 1, None, postponed.reservation_id)
    ]
    assert service.get_makeup_hours(db_session, member.user_id) == 1


def test_a_make_up_right_without_a_reservation_and_with_more_hours(db_session: Session):
    member = make_member(db_session)

    service.grant_credit(db_session, member.user_id, TELAFI, hours=2)

    assert service.get_makeup_hours(db_session, member.user_id) == 2


@pytest.mark.parametrize("movement_type", [CreditMovementType.KULLANIM, CreditMovementType.PAKET])
def test_only_refunds_and_make_up_rights_are_granted(db_session: Session, movement_type):
    with pytest.raises(ValueError, match="IADE or TELAFI"):
        service.grant_credit(db_session, make_member(db_session).user_id, movement_type)


@pytest.mark.parametrize("hours", [0, -1])
def test_granted_hours_must_be_positive(db_session: Session, hours):
    with pytest.raises(ValueError, match="greater than 0"):
        service.grant_credit(db_session, make_member(db_session).user_id, TELAFI, hours=hours)
