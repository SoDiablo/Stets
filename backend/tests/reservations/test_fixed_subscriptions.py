"""[P3-L1] #125 — opening a fixed-hour (SABIT_SAAT) subscription with all its reservations
(reservations/fixed_slots.py, POST /reservations/fixed-subscriptions[/preview])."""

from datetime import date, datetime, time, timedelta

import pytest
from sqlalchemy import func, select

from app.core.errors import BusinessRuleError, ConflictError, ValidationFailedError
from app.core.models import AuditLog, RoleName
from app.core.time import frozen_time
from app.modules.assignments.models import PersonType
from app.modules.facilities.facilities.models import AreaType
from app.modules.reservations import fixed_slots
from app.modules.reservations import service as reservations
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.models import Subscription, SubscriptionType
from tests.factories import make_facility, make_member, make_person, make_reservation, make_user

HOUR = timedelta(hours=1)
NOW = datetime(2027, 1, 4, 9, 30)  # Monday 12:30 in Istanbul
TUESDAYS = [date(2027, 1, 5) + timedelta(weeks=n) for n in range(4)]  # 5, 12, 19, 26 January
URL = "/api/v1/reservations/fixed-subscriptions"


@pytest.fixture(autouse=True)
def _clock():
    with frozen_time(NOW):
        yield


@pytest.fixture
def court(db_session):
    return make_facility(db_session, name="Tenis Kortu 1", area_type=AreaType.TENIS)


def body(member, court, **extra) -> dict:
    return {
        "member_user_id": member.user_id,
        "facility_id": court.facility_id,
        "starts_on": "2027-01-05",
        "ends_on": "2027-01-31",
        "fixed_weekday": 1,  # Tuesday
        "fixed_start_time": "21:00:00",
        **extra,
    }


def data(member, court, **extra) -> subscriptions.FixedSubscriptionCreate:
    return subscriptions.FixedSubscriptionCreate(**body(member, court, **extra))


def count(session, model) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def slot(day: date) -> tuple[datetime, datetime]:
    return fixed_slots.slot_utc(day, time(21))


# --- Service --------------------------------------------------------------------------------


def test_the_subscription_and_every_week_are_saved_together(db_session, court):
    member = make_member(db_session)
    staff = make_user(db_session, RoleName.TEKNIK_PERSONEL)

    subscription_id, ids = fixed_slots.create_fixed_subscription(
        db_session, staff, data(member, court)
    )

    subscription = db_session.get(Subscription, subscription_id)
    assert subscription.subscription_type == SubscriptionType.SABIT_SAAT
    assert (subscription.fixed_weekday, subscription.fixed_start_time) == (1, time(21))
    assert subscription.facility_id == court.facility_id
    rows = db_session.scalars(
        select(Reservation).where(Reservation.subscription_id == subscription_id)
    ).all()
    assert sorted(r.reservation_id for r in rows) == sorted(ids)
    assert sorted((r.starts_at, r.ends_at) for r in rows) == [slot(day) for day in TUESDAYS]
    assert {r.status for r in rows} == {ReservationStatus.AKTIF}
    assert {r.member_user_id for r in rows} == {member.user_id}
    assert {r.created_by for r in rows} == {staff.user_id}
    # The slot is kept for the subscriber: nobody else can have it.
    assert reservations.find_conflicts(db_session, court.facility_id, [slot(TUESDAYS[2])])
    audit = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "SUBSCRIPTION_CREATED", AuditLog.entity_id == subscription_id
        )
    )
    assert audit.user_id == staff.user_id


def test_a_taken_date_is_listed_and_nothing_is_created(db_session, court):
    make_reservation(
        db_session, court, starts_at=slot(TUESDAYS[1])[0], ends_at=slot(TUESDAYS[1])[1]
    )
    db_session.commit()  # the function owns its transaction and rolls back on refusal
    before = (count(db_session, Subscription), count(db_session, Reservation))

    with pytest.raises(ConflictError) as caught:
        fixed_slots.create_fixed_subscription(
            db_session, make_user(db_session), data(make_member(db_session), court)
        )

    assert "12.01.2027" in caught.value.message
    assert len(caught.value.details["taken_slots"]) == 1
    assert (count(db_session, Subscription), count(db_session, Reservation)) == before


def test_a_refused_booking_rolls_the_subscription_back(db_session, court, monkeypatch):
    """No phone / BR-09 and the other booking rules come from create_reservations_bulk; its
    message goes out as it is, and no subscription is left without its reservations."""

    def refuse(*_args, **_kwargs):
        raise BusinessRuleError("BR-09", "Gecikmiş zimmeti olan üyeye randevu verilemez.")

    monkeypatch.setattr(reservations, "create_reservations_bulk", refuse)
    before = count(db_session, Subscription)

    with pytest.raises(BusinessRuleError) as caught:
        fixed_slots.create_fixed_subscription(
            db_session, make_user(db_session), data(make_member(db_session), court)
        )

    assert caught.value.message == "Gecikmiş zimmeti olan üyeye randevu verilemez."
    assert count(db_session, Subscription) == before


def test_a_member_without_a_phone_is_refused_by_the_booking_rules(db_session, court):
    """The real check of create_reservations_bulk (not repeated here): nothing is saved."""
    member = make_member(
        db_session, make_person(db_session, person_type=PersonType.UYE, phone=None)
    )
    before = (count(db_session, Subscription), count(db_session, Reservation))

    with pytest.raises((BusinessRuleError, ValidationFailedError, ConflictError)):
        fixed_slots.create_fixed_subscription(
            db_session, make_user(db_session), data(member, court)
        )

    assert (count(db_session, Subscription), count(db_session, Reservation)) == before


def test_only_the_weeks_still_ahead_are_booked(db_session, court):
    """The period may start earlier: past weeks are not booked (they cannot be)."""
    with frozen_time(datetime(2027, 1, 12, 19, 0)):  # Tuesday 12 January 22:00 local
        _, ids = fixed_slots.create_fixed_subscription(
            db_session, make_user(db_session), data(make_member(db_session), court)
        )
    assert len(ids) == 2  # 19 and 26 January


def test_a_period_with_no_week_ahead_is_refused(db_session, court):
    with pytest.raises(ValidationFailedError):
        fixed_slots.create_fixed_subscription(
            db_session,
            make_user(db_session),
            data(make_member(db_session), court, starts_on="2027-01-06", ends_on="2027-01-11"),
        )


def test_the_preview_names_what_stops_each_week(db_session, court):
    make_reservation(
        db_session, court, starts_at=slot(TUESDAYS[1])[0], ends_at=slot(TUESDAYS[1])[1]
    )
    before = count(db_session, Subscription)

    checks = fixed_slots.preview(db_session, data(make_member(db_session), court))

    assert [c.day for c in checks] == TUESDAYS
    assert [c.problem for c in checks] == [None, fixed_slots.TAKEN, None, None]
    assert count(db_session, Subscription) == before


def test_the_preview_marks_hours_outside_the_working_hours(db_session, court):
    checks = fixed_slots.preview(
        db_session, data(make_member(db_session), court, fixed_start_time="06:00:00")
    )
    assert {c.problem for c in checks} == {fixed_slots.OUTSIDE_HOURS}


# --- API -----------------------------------------------------------------------------------------


def test_staff_open_it_through_the_api(client_as, db_session, court):
    member = make_member(db_session)
    api = client_as(RoleName.TEKNIK_PERSONEL)

    preview_body = {k: v for k, v in body(member, court).items() if k != "member_user_id"}
    preview = api.post(f"{URL}/preview", json=preview_body)
    created = api.post(URL, json=body(member, court))

    assert preview.status_code == 200, preview.text
    assert [item["problem"] for item in preview.json()] == [None] * 4
    assert created.status_code == 201, created.text
    assert created.json()["reservation_count"] == 4


def test_a_taken_date_is_a_409_with_the_dates(client_as, db_session, court):
    make_reservation(
        db_session, court, starts_at=slot(TUESDAYS[0])[0], ends_at=slot(TUESDAYS[0])[1]
    )

    response = client_as(RoleName.YONETICI).post(URL, json=body(make_member(db_session), court))

    assert response.status_code == 409
    assert "05.01.2027" in response.json()["error"]["message"]


@pytest.mark.parametrize("field,value", [("fixed_start_time", "21:30:00"), ("fixed_weekday", 7)])
def test_invalid_input_is_a_400(client_as, db_session, court, field, value):
    response = client_as(RoleName.YONETICI).post(
        URL, json=body(make_member(db_session), court, **{field: value})
    )
    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]


def test_depo_and_members_are_refused(client_as, db_session, court):
    member = make_member(db_session)
    for api in (client_as(RoleName.DEPO_SORUMLUSU), client_as(user=member)):
        assert api.post(URL, json=body(member, court)).status_code == 403
        assert api.post(f"{URL}/preview", json={}).status_code == 403
    assert count(db_session, Subscription) == 0
