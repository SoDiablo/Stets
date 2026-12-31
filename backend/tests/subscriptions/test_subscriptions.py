"""[P3-L1] #125 — SINIRSIZ and PAKET subscriptions: creation primitives and read interfaces.

Fixed-hour (SABIT_SAAT) subscriptions are opened from the reservations side together with their
reservations; that part waits for the reservation interface of P3-H1 (#121).
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.errors import ValidationFailedError
from app.core.models import RoleName
from app.core.time import frozen_time, today_local
from app.modules.subscriptions import service
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    CreditPool,
    PaymentStatus,
    Subscription,
    SubscriptionStatus,
    SubscriptionType,
)
from app.modules.subscriptions.schemas import SubscriptionCreate
from tests.clients import ApiClient
from tests.factories import make_credit_movement, make_member, make_subscription, make_user

START = date(2027, 1, 4)
END = date(2027, 2, 3)


def body(member_user_id: int, subscription_type: str = "SINIRSIZ", **extra) -> SubscriptionCreate:
    return SubscriptionCreate(
        member_user_id=member_user_id,
        subscription_type=subscription_type,
        starts_on=extra.pop("starts_on", START),
        ends_on=extra.pop("ends_on", END),
        **extra,
    )


def movements(session: Session, member_user_id: int) -> list[CreditMovement]:
    return list(
        session.scalars(
            select(CreditMovement)
            .where(CreditMovement.member_user_id == member_user_id)
            .order_by(CreditMovement.movement_id)
        )
    )


def count(session: Session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


# --- Creation (SINIRSIZ, PAKET) -----------------------------------------------------------------


def test_unlimited_subscription_is_saved_as_given(db_session: Session):
    actor = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    member = make_member(db_session)

    subscription = service.create_subscription(db_session, actor, body(member.user_id))

    stored = db_session.get(Subscription, subscription.subscription_id)
    assert stored.subscription_type == SubscriptionType.SINIRSIZ
    assert (stored.member_user_id, stored.starts_on, stored.ends_on) == (
        member.user_id,
        START,
        END,
    )
    assert stored.created_by == actor.user_id
    assert stored.package_hours is None
    # Defaults of the table: payment pending (P3-L2), AKTIF, grace period 5 days (P3-L3).
    assert stored.payment_status == PaymentStatus.ODEME_BEKLENIYOR
    assert stored.status == SubscriptionStatus.AKTIF
    assert stored.grace_days == 5
    # An unlimited subscription has no hour credit.
    assert movements(db_session, member.user_id) == []


def test_package_subscription_gets_its_hours_in_the_same_transaction(db_session: Session):
    actor = make_user(db_session, RoleName.YONETICI)
    member = make_member(db_session)

    subscription = service.create_subscription(
        db_session, actor, body(member.user_id, "PAKET", package_hours=8)
    )

    assert subscription.package_hours == 8
    [grant] = movements(db_session, member.user_id)
    assert (grant.pool, grant.movement_type, grant.hours) == (
        CreditPool.PAKET,
        CreditMovementType.PAKET,
        8,
    )
    assert grant.subscription_id == subscription.subscription_id
    assert grant.reservation_id is None
    assert grant.created_by == actor.user_id


def test_a_rolled_back_caller_leaves_no_subscription_and_no_hours(db_session: Session):
    """add_subscription never commits: the caller's rollback removes both rows."""
    actor = make_user(db_session, RoleName.TEKNIK_PERSONEL)
    member = make_member(db_session)
    before = (count(db_session, Subscription), count(db_session, CreditMovement))

    nested = db_session.begin_nested()
    service.add_subscription(db_session, actor, body(member.user_id, "PAKET", package_hours=4))
    nested.rollback()

    assert (count(db_session, Subscription), count(db_session, CreditMovement)) == before


@pytest.mark.parametrize(
    ("member_factory", "message"),
    [
        (lambda s: make_user(s, RoleName.TEKNIK_PERSONEL), "Abonelik yalnızca üye hesabına"),
        (lambda s: make_user(s, RoleName.DEPO_SORUMLUSU), "Abonelik yalnızca üye hesabına"),
        (lambda s: make_member(s, is_active=False), "Pasif üye hesabına"),
    ],
)
def test_only_an_active_member_account_can_hold_a_subscription(
    db_session: Session, member_factory, message
):
    actor = make_user(db_session, RoleName.YONETICI)
    target = member_factory(db_session)
    before = count(db_session, Subscription)

    with pytest.raises(ValidationFailedError) as error:
        service.add_subscription(db_session, actor, body(target.user_id))

    assert error.value.details["fields"]["member_user_id"].startswith(message)
    assert count(db_session, Subscription) == before


def test_an_unknown_member_is_rejected(db_session: Session):
    actor = make_user(db_session, RoleName.YONETICI)

    with pytest.raises(ValidationFailedError) as error:
        service.add_subscription(db_session, actor, body(999_999))

    assert error.value.details["fields"] == {"member_user_id": "Üye hesabı bulunamadı."}


# --- Request validation -------------------------------------------------------------------------


def test_the_end_cannot_be_before_the_start():
    with pytest.raises(ValidationError, match="Bitiş tarihi başlangıç tarihinden önce olamaz"):
        body(1, starts_on=END, ends_on=START)


def test_a_one_day_period_is_allowed():
    assert body(1, starts_on=START, ends_on=START).ends_on == START


def test_a_package_needs_positive_hours():
    with pytest.raises(ValidationError, match="aylık saat hakkı zorunludur"):
        body(1, "PAKET")
    for hours in (0, -3):
        with pytest.raises(ValidationError):
            body(1, "PAKET", package_hours=hours)


def test_hours_belong_only_to_a_package():
    with pytest.raises(ValidationError, match="yalnızca paket abonelikte"):
        body(1, "SINIRSIZ", package_hours=8)


@pytest.mark.parametrize(
    "extra",
    [
        {"subscription_type": "SABIT_SAAT"},  # opened with its reservations (fixed_slots)
        {"subscription_type": "YILLIK"},
        {"facility_id": 3},  # area eligibility is not decided yet
        {"payment_status": "ODENDI"},  # payment is P3-L2 (#126)
    ],
)
def test_other_fields_and_types_are_refused(extra):
    data = {
        "member_user_id": 1,
        "subscription_type": "SINIRSIZ",
        "starts_on": START,
        "ends_on": END,
    }
    data.update(extra)
    with pytest.raises(ValidationError):
        SubscriptionCreate(**data)


# --- get_active_for_user / get_makeup_hours (read by the member panel, P3-K2) -------------------


def test_active_subscriptions_come_earliest_end_first_with_package_balance(db_session: Session):
    member = make_member(db_session)
    today = today_local()
    later = make_subscription(db_session, member, ends_on=today + timedelta(days=60))
    package = make_subscription(
        db_session,
        member,
        subscription_type=SubscriptionType.PAKET,
        package_hours=8,
        ends_on=today + timedelta(days=20),
    )
    make_credit_movement(
        db_session,
        member,
        pool=CreditPool.PAKET,
        subscription_id=package.subscription_id,
        movement_type=CreditMovementType.PAKET,
        hours=8,
    )
    make_credit_movement(
        db_session,
        member,
        pool=CreditPool.PAKET,
        subscription_id=package.subscription_id,
        movement_type=CreditMovementType.KULLANIM,
        hours=-3,
    )
    # Not shown: a closed subscription, and another member's subscription.
    make_subscription(db_session, member, status=SubscriptionStatus.KAPANDI)
    make_subscription(db_session, make_member(db_session))

    result = service.get_active_for_user(db_session, member.user_id)

    assert [item.subscription_id for item in result] == [
        package.subscription_id,
        later.subscription_id,
    ]
    assert (result[0].package_hours, result[0].remaining_hours) == (8, 5)
    assert (result[1].package_hours, result[1].remaining_hours) == (None, None)
    assert result[1].subscription_type == SubscriptionType.SINIRSIZ


def test_the_member_sees_upcoming_and_grace_subscriptions_but_not_lapsed_ones(
    db_session: Session,
):
    """Display rule (KAPSAM decision 7): a subscription that has not started and one in its 5-day
    grace period are listed; one past its grace period closes, so it is not listed even while its
    status is still AKTIF (regression: the status-only read listed it for ever)."""
    member = make_member(db_session)
    day = timedelta(days=1)
    today = date(2027, 3, 10)
    upcoming = make_subscription(
        db_session, member, starts_on=today + day, ends_on=today + day * 30
    )
    last_grace_day = make_subscription(
        db_session, member, starts_on=date(2027, 2, 1), ends_on=today - day * 5
    )
    make_subscription(db_session, member, starts_on=date(2027, 2, 1), ends_on=today - day * 6)

    with frozen_time(datetime(2027, 3, 10, 9, 0, tzinfo=UTC)):
        listed = service.get_active_for_user(db_session, member.user_id)

    assert [item.subscription_id for item in listed] == [
        last_grace_day.subscription_id,
        upcoming.subscription_id,
    ]


def test_a_member_without_subscriptions_gets_an_empty_list(db_session: Session):
    assert service.get_active_for_user(db_session, make_member(db_session).user_id) == []


def test_makeup_hours_are_the_balance_of_the_telafi_pool(db_session: Session):
    member = make_member(db_session)
    make_credit_movement(db_session, member, hours=2)
    make_credit_movement(db_session, member, movement_type=CreditMovementType.KULLANIM, hours=-1)
    make_credit_movement(db_session, make_member(db_session), hours=5)  # another member

    assert service.get_makeup_hours(db_session, member.user_id) == 1
    assert service.get_makeup_hours(db_session, make_member(db_session).user_id) == 0


def test_the_member_panel_shows_only_the_members_own_subscriptions(client_as, db_session):
    member = make_member(db_session)
    other = make_member(db_session)
    package = make_subscription(
        db_session, member, subscription_type=SubscriptionType.PAKET, package_hours=6
    )
    make_credit_movement(
        db_session,
        member,
        pool=CreditPool.PAKET,
        subscription_id=package.subscription_id,
        movement_type=CreditMovementType.PAKET,
        hours=6,
    )
    make_credit_movement(db_session, member, hours=1)  # one make-up hour
    make_subscription(db_session, other)

    response = client_as(user=member).get("/api/v1/me/subscriptions")

    assert response.status_code == 200, response.text
    data = response.json()
    assert [item["subscription_id"] for item in data["subscriptions"]] == [package.subscription_id]
    assert data["subscriptions"][0]["remaining_hours"] == 6
    assert data["makeup_hours"] == 1


def test_staff_cannot_read_the_member_panel(client_as):
    for role in (RoleName.YONETICI, RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL):
        api: ApiClient = client_as(role)
        assert api.get("/api/v1/me/subscriptions").status_code == 403
