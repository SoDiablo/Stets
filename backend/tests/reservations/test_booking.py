"""P3-H1 (#121): bookable areas, the weekly table, booking one hour and the staff list."""

from datetime import datetime, time, timedelta

import pytest
from sqlalchemy import select

from app.core.models import AuditLog, RoleName
from app.core.time import frozen_time, to_iso_utc
from app.modules.facilities.facilities import service as facilities
from app.modules.facilities.facilities.models import AreaType, FacilityStatus
from app.modules.notifications.models import Notification
from app.modules.reservations.models import Reservation, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from tests.factories import make_facility, make_member, make_reservation

URL = "/api/v1/reservations"
NOW = datetime(2027, 1, 4, 9, 30)  # Monday 12:30 in Istanbul (UTC+3)
SLOT = datetime(2027, 1, 5, 15)  # Tuesday 18:00 local


@pytest.fixture(autouse=True)
def _clock():
    with frozen_time(NOW):
        yield


@pytest.fixture
def court(db_session):
    return make_facility(db_session, name="Tenis Kortu 1", area_type=AreaType.TENIS)


@pytest.fixture
def member(db_session):
    return make_member(db_session, full_name="Elif Üye")


@pytest.fixture
def member_client(client_as, member):
    return client_as(user=member)


def book(client, court, starts_at=SLOT, **extra):
    return client.post(
        URL,
        json={"facility_id": court.facility_id, "starts_at": to_iso_utc(starts_at), **extra},
    )


def saved(session):
    return session.scalars(select(Reservation)).all()


# --- Who books ------------------------------------------------------------------------------------


def test_member_books_for_themself(member_client, member, court, db_session):
    response = book(member_client, court)

    assert response.status_code == 201, response.text
    assert response.json() == {
        "reservation_id": response.json()["reservation_id"],
        "facility_name": "Tenis Kortu 1",
        "starts_at": "2027-01-05T15:00:00Z",
        "ends_at": "2027-01-05T16:00:00Z",
    }
    (row,) = saved(db_session)
    assert (row.member_user_id, row.created_by) == (member.user_id, member.user_id)
    assert row.status == ReservationStatus.AKTIF
    log = db_session.scalar(select(AuditLog).where(AuditLog.action == "RESERVATION_CREATED"))
    assert (log.entity_id, log.user_id) == (row.reservation_id, member.user_id)
    assert log.details["source"] == "member"
    assert db_session.scalars(select(Notification)).all() == []


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_staff_book_for_a_member_who_is_notified(client_as, role, member, court, db_session):
    staff = client_as(role)

    response = book(staff, court, member_user_id=member.user_id)

    assert response.status_code == 201, response.text
    (row,) = saved(db_session)
    assert (row.member_user_id, row.created_by) == (member.user_id, staff.user.user_id)
    (note,) = db_session.scalars(select(Notification)).all()
    assert (note.user_id, note.title) == (member.user_id, "Randevunuz oluşturuldu")
    assert (note.entity_type, note.entity_id) == ("reservation", row.reservation_id)
    assert "05.01.2027 18:00" in note.message


def test_depo_has_no_access(depo_client, member, court):
    assert book(depo_client, court, member_user_id=member.user_id).status_code == 403
    for path in ("", "/areas", f"/areas/{court.facility_id}/slots"):
        assert depo_client.get(URL + path).status_code == 403


def test_member_cannot_book_for_someone_else(member_client, court, db_session):
    other = make_member(db_session)

    assert book(member_client, court, member_user_id=other.user_id).status_code == 403
    assert saved(db_session) == []


def test_staff_must_name_an_active_member(teknik_client, court, db_session):
    passive = make_member(db_session, is_active=False)
    for extra in (
        {},
        {"member_user_id": 999_999},
        {"member_user_id": teknik_client.user.user_id},
        {"member_user_id": passive.user_id},
    ):
        response = book(teknik_client, court, **extra)
        assert response.status_code == 400
        assert "member_user_id" in response.json()["error"]["details"]["fields"]
    assert saved(db_session) == []


# --- When -----------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    "starts_at",
    [
        datetime(2027, 1, 5, 4),  # 07:00 local, opens at 08:00
        datetime(2027, 1, 5, 20),  # 23:00 local, closes at 23:00
        datetime(2027, 1, 5, 15, 30),  # not on the hour
        datetime(2027, 1, 4, 9),  # already started
        datetime(2027, 1, 19, 5),  # 15 days ahead
    ],
)
def test_hours_outside_the_rules_are_refused(member_client, court, db_session, starts_at):
    response = book(member_client, court, starts_at)

    assert response.status_code == 400
    assert "starts_at" in response.json()["error"]["details"]["fields"]
    assert saved(db_session) == []


@pytest.mark.parametrize(
    "starts_at",
    [
        datetime(2027, 1, 5, 5),  # first hour, 08:00 local
        datetime(2027, 1, 4, 10),  # the next hour today
        datetime(2027, 1, 18, 19),  # last hour (22:00) of the 14th day
    ],
)
def test_first_and_last_allowed_hours(member_client, court, starts_at):
    assert book(member_client, court, starts_at).status_code == 201


def test_working_hours_of_the_area_are_used(member_client, db_session):
    court = make_facility(
        db_session, area_type=AreaType.BASKETBOL, opens_at=time(9, 30), closes_at=time(11, 30)
    )

    assert book(member_client, court, datetime(2027, 1, 5, 6)).status_code == 400  # 09:00
    assert book(member_client, court, datetime(2027, 1, 5, 7)).status_code == 201  # 10:00
    assert book(member_client, court, datetime(2027, 1, 5, 8)).status_code == 400  # ends 12:00


# --- Where ----------------------------------------------------------------------------------------


@pytest.mark.parametrize("area_type", [t for t in AreaType if t not in ("HALI_SAHA", "TENIS")])
def test_only_courts_can_be_booked(member_client, db_session, area_type):
    parent = make_facility(db_session, area_type=AreaType.HALI_SAHA)
    support = area_type in facilities.SUPPORT_AREA_TYPES
    area = make_facility(
        db_session,
        area_type=area_type,
        parent_facility_id=parent.facility_id if support else None,
    )
    bookable = area_type in ("BASKETBOL", "VOLEYBOL")

    assert book(member_client, area).status_code == (201 if bookable else 409)
    listed = [a["facility_id"] for a in member_client.get(f"{URL}/areas").json()]
    assert (area.facility_id in listed) is bookable


@pytest.mark.parametrize("status", [s for s in FacilityStatus if s != "ACIK"])
def test_an_area_that_is_not_open_is_refused(member_client, db_session, status):
    area = make_facility(db_session, area_type=AreaType.TENIS, status=status)

    assert book(member_client, area).status_code == 409
    assert member_client.get(f"{URL}/areas/{area.facility_id}/slots").status_code == 409
    assert member_client.get(f"{URL}/areas").json() == []


def test_unknown_area_is_404(member_client):
    response = member_client.post(
        URL, json={"facility_id": 999_999, "starts_at": "2027-01-05T15:00:00Z"}
    )
    assert response.status_code == 404


def test_a_closed_hour_is_refused_and_shown_as_closed(
    member_client, court, db_session, monkeypatch
):
    closed = (SLOT - timedelta(minutes=30), SLOT + timedelta(minutes=30))
    monkeypatch.setattr(
        facilities, "is_closed", lambda _s, _f, start, end: start < closed[1] and end > closed[0]
    )

    response = book(member_client, court)

    assert response.status_code == 409
    assert "kapalı" in response.json()["error"]["message"]
    assert saved(db_session) == []
    table = member_client.get(f"{URL}/areas/{court.facility_id}/slots").json()
    assert states(table, "2027-01-05")["15:00"] == "KAPALI"
    assert states(table, "2027-01-05")["16:00"] == "BOS"


# --- Taken hours ----------------------------------------------------------------------------------


def test_a_taken_hour_is_refused_and_a_cancelled_one_is_free(member_client, court, db_session):
    first = make_reservation(db_session, court, starts_at=SLOT, ends_at=SLOT + timedelta(hours=1))

    response = book(member_client, court)

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["message"] == "Bu saat dolu."
    assert error["details"]["taken_slots"] == [
        {"starts_at": "2027-01-05T15:00:00Z", "ends_at": "2027-01-05T16:00:00Z"}
    ]
    first.status = ReservationStatus.IPTAL
    db_session.flush()
    assert book(member_client, court).status_code == 201


# --- Credit ---------------------------------------------------------------------------------------


def test_one_hour_of_credit_is_used(member_client, member, court, db_session, monkeypatch):
    calls = []
    monkeypatch.setattr(
        subscriptions,
        "consume_credit",
        lambda _s, user, reservation: calls.append((user, reservation)) or True,
    )

    reservation_id = book(member_client, court).json()["reservation_id"]

    assert calls == [(member.user_id, reservation_id)]


def test_without_credit_nothing_is_saved(teknik_client, member, court, db_session, monkeypatch):
    monkeypatch.setattr(subscriptions, "consume_credit", lambda *_: False)

    response = book(teknik_client, court, member_user_id=member.user_id)

    assert response.status_code == 409
    assert "saat hakkı" in response.json()["error"]["message"]
    db_session.expire_all()
    assert saved(db_session) == []
    assert db_session.scalars(select(Notification)).all() == []
    assert (
        db_session.scalars(select(AuditLog).where(AuditLog.action == "RESERVATION_CREATED")).all()
        == []
    )


# --- Weekly table ---------------------------------------------------------------------------------


def states(table, day):
    (found,) = [d for d in table["days"] if d["day"] == day]
    return {slot["starts_at"][11:16]: slot["state"] for slot in found["slots"]}


def test_slot_table_shows_free_taken_and_past_hours(member_client, court, db_session):
    make_reservation(db_session, court, starts_at=SLOT, ends_at=SLOT + timedelta(hours=1))

    response = member_client.get(f"{URL}/areas/{court.facility_id}/slots")
    table = response.json()

    assert [d["day"] for d in table["days"]] == [f"2027-01-{n:02d}" for n in range(4, 11)]
    assert table["last_day"] == "2027-01-18"
    today, tuesday = states(table, "2027-01-04"), states(table, "2027-01-05")
    assert len(today) == len(tuesday) == 15  # 08:00–23:00
    assert (today["09:00"], today["10:00"]) == ("GECMIS", "BOS")
    assert (tuesday["15:00"], tuesday["16:00"]) == ("DOLU", "BOS")
    assert set(table["days"][0]["slots"][0]) == {"starts_at", "ends_at", "state"}


def test_slot_table_ends_with_the_booking_window(member_client, court):
    path = f"{URL}/areas/{court.facility_id}/slots"

    table = member_client.get(path, params={"start": "2027-01-16"}).json()

    assert [d["day"] for d in table["days"]] == ["2027-01-16", "2027-01-17", "2027-01-18"]
    for start in ("2027-01-03", "2027-01-19"):
        assert member_client.get(path, params={"start": start}).status_code == 400


# --- Lists ----------------------------------------------------------------------------------------


def test_staff_list_filters_by_local_day_area_and_status(teknik_client, court, member, db_session):
    late = datetime(2027, 1, 4, 20)  # 23:00 local on the 4th
    early = datetime(2027, 1, 4, 21)  # 00:00 local on the 5th
    for start in (early, late):
        make_reservation(
            db_session, court, member, starts_at=start, ends_at=start + timedelta(hours=1)
        )
    make_reservation(db_session, starts_at=early, ends_at=early + timedelta(hours=1))

    def ids(**params):
        return teknik_client.get(URL, params=params).json()

    assert ids()["total"] == 3
    (item,) = ids(day="2027-01-05", facility_id=court.facility_id)["items"]
    assert (item["facility_name"], item["member_name"]) == ("Tenis Kortu 1", "Elif Üye")
    assert (item["starts_at"], item["is_fixed_hour"]) == ("2027-01-04T21:00:00Z", False)
    assert ids(status="IPTAL")["total"] == 0


def test_members_see_only_their_own_reservations(member_client, member, court, db_session):
    make_reservation(db_session, court)
    book(member_client, court)

    assert member_client.get(URL).status_code == 403
    (own,) = member_client.get("/api/v1/me/reservations").json()["upcoming"]
    assert (own["facility_name"], own["starts_at"]) == ("Tenis Kortu 1", "2027-01-05T15:00:00Z")
