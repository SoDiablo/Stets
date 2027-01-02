"""[P3-L3] #127 — renewals by the member and by staff (real MySQL, rolled-back session).

Dates are relative to today (Europe/Istanbul). Without a plan the next
period starts the day after the end, with the same length and package hours; with a plan see
test_plan_renewals.py.
"""

from datetime import time, timedelta

import pytest
from sqlalchemy import select

from app.core.audit import AuditAction
from app.core.models import AuditLog, RoleName
from app.core.time import format_date, frozen_time, today_local, utc_now
from app.modules.facilities.facilities.models import AreaType, Facility
from app.modules.notifications.models import Notification
from app.modules.reservations.fixed_slots import slot_utc
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions import stats
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    PaymentStatus,
    Subscription,
    SubscriptionStatus,
    SubscriptionType,
)
from tests.factories import (
    make_facility,
    make_member,
    make_reservation,
    make_subscription,
    make_user,
)

DAY = timedelta(days=1)


def url(subscription_id: int) -> str:
    return f"/api/v1/subscriptions/{subscription_id}/renewal"


def ending_in(db_session, days: int, member=None, **overrides) -> Subscription:
    today = today_local()
    return make_subscription(
        db_session,
        member,
        starts_on=today + DAY * (days - 29),
        ends_on=today + DAY * days,
        **overrides,
    )


def audits(db_session, action: AuditAction, entity_id: int) -> list[AuditLog]:
    return list(
        db_session.scalars(
            select(AuditLog).where(AuditLog.action == action, AuditLog.entity_id == entity_id)
        )
    )


def error(response) -> str:
    return response.json()["error"]["message"]


def test_a_member_renews_their_own_subscription(client_as, db_session):
    member = make_member(db_session, full_name="Yenileme Deneme")
    old = ending_in(db_session, 3, member)
    pending_before = stats.count_payment_pending(db_session)

    response = client_as(user=member).post(url(old.subscription_id))

    assert response.status_code == 201
    # the dashboard's "Ödeme Bekleyen Abonelikler" (P3-L2) counts the new period
    assert stats.count_payment_pending(db_session) == pending_before + 1
    body = response.json()
    assert body["renews_subscription_id"] == old.subscription_id
    assert body["subscription_type"] == "SINIRSIZ"
    assert body["payment_status"] == "ODEME_BEKLENIYOR"
    # PROVISIONAL rule: the day after the old end, same length (30 days here)
    assert body["starts_on"] == (old.ends_on + DAY).isoformat()
    assert body["ends_on"] == (old.ends_on + DAY + (old.ends_on - old.starts_on)).isoformat()
    db_session.expire_all()
    new = db_session.get(Subscription, body["subscription_id"])
    assert (new.member_user_id, new.created_by, new.status) == (
        member.user_id,
        member.user_id,
        SubscriptionStatus.AKTIF,
    )
    assert new.payment_status == PaymentStatus.ODEME_BEKLENIYOR
    assert db_session.get(Subscription, old.subscription_id).renewal_requested_at is not None
    [requested] = audits(
        db_session, AuditAction.SUBSCRIPTION_RENEWAL_REQUESTED, old.subscription_id
    )
    assert requested.user_id == member.user_id
    assert requested.details["member"] == "Yenileme Deneme"
    assert requested.details["new_subscription_id"] == new.subscription_id
    assert len(audits(db_session, AuditAction.SUBSCRIPTION_CREATED, new.subscription_id)) == 1


def test_a_package_renewal_gets_its_hours_as_one_movement(client_as, db_session):
    member = make_member(db_session)
    old = ending_in(
        db_session, 2, member, subscription_type=SubscriptionType.PAKET, package_hours=6
    )

    body = client_as(user=member).post(url(old.subscription_id)).json()

    assert body["package_hours"] == 6
    movements = list(
        db_session.scalars(
            select(CreditMovement).where(CreditMovement.subscription_id == body["subscription_id"])
        )
    )
    assert [(m.movement_type, m.hours) for m in movements] == [(CreditMovementType.PAKET, 6)]


def test_the_renewal_is_open_from_the_notice_day_until_the_last_grace_day(client_as, db_session):
    member = make_member(db_session)
    client = client_as(user=member)
    on_notice_day = ending_in(db_session, 5, member)
    last_grace_day = ending_in(db_session, -5, member)  # grace_days = 5

    assert client.post(url(on_notice_day.subscription_id)).status_code == 201
    assert client.post(url(last_grace_day.subscription_id)).status_code == 201


def test_too_early_and_too_late_are_refused_in_turkish(client_as, db_session):
    member = make_member(db_session)
    client = client_as(user=member)
    early = ending_in(db_session, 6, member)
    late = ending_in(db_session, -6, member)  # grace over, the closing job has not run yet

    too_early = client.post(url(early.subscription_id))
    too_late = client.post(url(late.subscription_id))

    assert too_early.status_code == 409
    assert error(too_early).startswith("Yenileme ")
    assert "bitişe 5 gün kala" in error(too_early)
    assert too_late.status_code == 409
    assert "yeni abonelik kaydı gerekir" in error(too_late)


def test_a_second_request_is_refused_and_creates_nothing(client_as, db_session):
    member = make_member(db_session)
    old = ending_in(db_session, 3, member)
    client = client_as(user=member)
    assert client.post(url(old.subscription_id)).status_code == 201

    again = client.post(url(old.subscription_id))

    assert again.status_code == 409
    assert error(again) == "Bu abonelik için yenileme zaten alındı."
    renewals = db_session.scalars(
        select(Subscription).where(Subscription.renews_subscription_id == old.subscription_id)
    ).all()
    assert len(renewals) == 1


def test_a_period_already_renewed_by_a_newer_one_is_refused(client_as, db_session):
    """Staff may already have opened the next period (renews_subscription_id set)."""
    member = make_member(db_session)
    old = ending_in(db_session, 3, member)
    ending_in(db_session, 33, member, renews_subscription_id=old.subscription_id)

    response = client_as(user=member).post(url(old.subscription_id))

    assert response.status_code == 409


def test_a_closed_subscription_is_refused(client_as, db_session):
    member = make_member(db_session)
    closed = ending_in(db_session, 3, member, status=SubscriptionStatus.KAPANDI)

    refused = client_as(user=member).post(url(closed.subscription_id))

    assert refused.status_code == 409
    assert "Kapanmış abonelik yenilenemez" in error(refused)


# --- Fixed hour: the next period comes with its reservations (decision 9) -------------------------


def fixed_ending_in(db_session, days: int, member) -> Subscription:
    """A 28-day fixed-hour period on the weekday of its last day."""
    ends_on = today_local() + DAY * days
    return make_subscription(
        db_session,
        member,
        starts_on=ends_on - DAY * 27,
        ends_on=ends_on,
        subscription_type=SubscriptionType.SABIT_SAAT,
        facility_id=make_facility(db_session, area_type=AreaType.TENIS).facility_id,
        fixed_weekday=ends_on.weekday(),
        fixed_start_time=time(21, 0),
    )


def booked(db_session, subscription_id: int) -> list[Reservation]:
    return list(
        db_session.scalars(
            select(Reservation)
            .where(Reservation.subscription_id == subscription_id)
            .order_by(Reservation.starts_at)
        )
    )


def test_renewing_a_fixed_hour_subscription_books_the_whole_next_period(client_as, db_session):
    member = make_member(db_session)
    old = fixed_ending_in(db_session, 3, member)

    response = client_as(user=member).post(url(old.subscription_id))

    assert response.status_code == 201, response.text
    new = db_session.get(Subscription, response.json()["subscription_id"])
    assert (new.facility_id, new.fixed_weekday, new.fixed_start_time) == (
        old.facility_id,
        old.fixed_weekday,
        old.fixed_start_time,
    )
    rows = booked(db_session, new.subscription_id)
    assert [(row.starts_at, row.ends_at) for row in rows] == [
        slot_utc(old.ends_on + DAY * 7 * week, time(21)) for week in (1, 2, 3, 4)
    ]
    assert {(row.member_user_id, row.status) for row in rows} == {
        (member.user_id, ReservationStatus.AKTIF)
    }


def test_a_taken_week_refuses_the_whole_fixed_hour_renewal(client_as, db_session):
    member = make_member(db_session)
    old = fixed_ending_in(db_session, 3, member)
    taken_day = old.ends_on + DAY * 14
    starts_at, ends_at = slot_utc(taken_day, time(21))
    make_reservation(
        db_session,
        db_session.get(Facility, old.facility_id),
        starts_at=starts_at,
        ends_at=ends_at,
    )

    response = client_as(user=member).post(url(old.subscription_id))

    assert response.status_code == 409
    assert format_date(taken_day) in error(response)
    assert error(response).endswith("Danışmadaki personel size yardımcı olabilir.")
    # That nothing is saved: test_renewal_request_concurrency.py (real transactions).


def test_closing_the_old_fixed_hour_period_keeps_the_renewed_reservations(client_as, db_session):
    from app.modules.subscriptions import jobs

    member = make_member(db_session)
    old = fixed_ending_in(db_session, 0, member)
    new_id = client_as(user=member).post(url(old.subscription_id)).json()["subscription_id"]

    with frozen_time(utc_now() + DAY * 6):  # past the old period's grace, before its 1st week
        jobs.close_expired(db_session)

    db_session.expire_all()
    assert db_session.get(Subscription, old.subscription_id).status == SubscriptionStatus.KAPANDI
    assert db_session.get(Subscription, new_id).status == SubscriptionStatus.AKTIF
    assert {row.status for row in booked(db_session, new_id)} == {ReservationStatus.AKTIF}


def test_another_members_subscription_is_not_revealed(client_as, db_session):
    other = ending_in(db_session, 3, make_member(db_session))

    response = client_as(user=make_member(db_session)).post(url(other.subscription_id))

    assert response.status_code == 404
    assert error(response) == "Abonelik bulunamadı."
    assert client_as(user=make_member(db_session)).post(url(999_999_999)).status_code == 404


def test_depo_cannot_renew(client_as, db_session):
    old = ending_in(db_session, 3, make_member(db_session))

    assert client_as(RoleName.DEPO_SORUMLUSU).post(url(old.subscription_id)).status_code == 403


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_staff_renew_for_the_member_with_the_same_rules(client_as, db_session, role):
    member = make_member(db_session, full_name="Yenileme Deneme")
    staff = make_user(db_session, role)
    client = client_as(user=staff)
    old = fixed_ending_in(db_session, 3, member)
    early = ending_in(db_session, 6, member)

    response = client.post(url(old.subscription_id))

    assert response.status_code == 201, response.text
    new = db_session.get(Subscription, response.json()["subscription_id"])
    assert (new.member_user_id, new.created_by) == (member.user_id, staff.user_id)
    assert new.starts_on == old.ends_on + DAY
    rows = booked(db_session, new.subscription_id)
    assert len(rows) == 4
    assert {row.member_user_id for row in rows} == {member.user_id}
    [entry] = audits(db_session, AuditAction.SUBSCRIPTION_RENEWAL_REQUESTED, old.subscription_id)
    assert (entry.user_id, entry.details["member"]) == (staff.user_id, "Yenileme Deneme")
    told = db_session.scalars(
        select(Notification.title).where(Notification.user_id == member.user_id)
    ).all()
    assert "Yeni döneminiz hazırlandı" in told
    # the member cannot renew it a second time, and staff wait for the same day
    again = client_as(user=member).post(url(old.subscription_id))
    assert (again.status_code, "zaten alındı" in error(again)) == (409, True)
    assert "bitişe 5 gün kala" in error(client.post(url(early.subscription_id)))
    assert client.post(url(999_999_999)).status_code == 404


def test_a_taken_week_refuses_the_renewal_of_staff_too(client_as, db_session):
    old = fixed_ending_in(db_session, 3, make_member(db_session))
    taken_day = old.ends_on + DAY * 14
    starts_at, ends_at = slot_utc(taken_day, time(21))
    facility = db_session.get(Facility, old.facility_id)
    make_reservation(db_session, facility, starts_at=starts_at, ends_at=ends_at)

    response = client_as(RoleName.TEKNIK_PERSONEL).post(url(old.subscription_id))

    assert response.status_code == 409
    assert format_date(taken_day) in error(response)
    assert "Danışmadaki" not in error(response)


def test_anonymous_gets_401(client, db_session):
    old = ending_in(db_session, 3, make_member(db_session))

    assert client.post(url(old.subscription_id)).status_code == 401


def test_aboneligim_shows_the_request_and_the_new_period_waits_for_payment(client_as, db_session):
    member = make_member(db_session)
    old = ending_in(db_session, 3, member)
    client = client_as(user=member)
    new_id = client.post(url(old.subscription_id)).json()["subscription_id"]

    listed = {
        item["subscription_id"]: item
        for item in client.get("/api/v1/me/subscriptions").json()["subscriptions"]
    }

    assert listed[old.subscription_id]["renewal_requested"] is True
    assert listed[new_id]["payment_status"] == "ODEME_BEKLENIYOR"
    assert listed[new_id]["renewal_requested"] is False


def test_the_notice_job_skips_a_renewed_subscription(client_as, db_session):
    from app.modules.subscriptions import jobs

    member = make_member(db_session)
    old = ending_in(db_session, 5, member)  # today is its notice day
    client_as(user=member).post(url(old.subscription_id))

    jobs.notify_expiring(db_session)

    db_session.expire_all()
    assert db_session.get(Subscription, old.subscription_id).renewal_notified_at is None
