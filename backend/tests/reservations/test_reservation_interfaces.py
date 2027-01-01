"""P3-H1 (#121): the service functions that #125, #127, #129, #132 and the dashboard call."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.errors import ConflictError, ValidationFailedError
from app.core.models import AuditLog
from app.core.time import frozen_time
from app.modules.facilities.facilities import service as facilities
from app.modules.facilities.facilities.models import AreaType
from app.modules.reservations import service, stats
from app.modules.reservations.models import EquipmentRequestStatus, Reservation, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from app.modules.subscriptions.models import SubscriptionType
from tests.factories import (
    make_facility,
    make_member,
    make_reservation,
    make_reservation_equipment_request,
    make_subscription,
    make_user,
)

HOUR = timedelta(hours=1)
NOW = datetime(2027, 1, 4, 9, 30)  # Monday 12:30 in Istanbul
TUESDAY = datetime(2027, 1, 5, 18)  # 21:00 local
WEEKS = [(TUESDAY + timedelta(weeks=n), TUESDAY + timedelta(weeks=n) + HOUR) for n in range(4)]


@pytest.fixture(autouse=True)
def _clock():
    with frozen_time(NOW):
        yield


@pytest.fixture
def court(db_session):
    return make_facility(db_session, name="Halı Saha 1", area_type=AreaType.HALI_SAHA)


@pytest.fixture
def no_commit(db_session, monkeypatch):
    """The caller commits: a commit inside the function fails the test."""

    def refuse():
        raise AssertionError("the function must not commit")

    monkeypatch.setattr(db_session, "commit", refuse)


def reserve(session, court, start, **values):
    return make_reservation(session, court, starts_at=start, ends_at=start + HOUR, **values)


def audits(session, action):
    return session.scalars(select(AuditLog).where(AuditLog.action == action)).all()


def bulk(session, court, slots=WEEKS, **values):
    values = {
        "member_user_id": make_member(session).user_id,
        "created_by": make_user(session).user_id,
        "source": "fixed_slots",
        **values,
    }
    return service.create_reservations_bulk(
        session, facility_id=court.facility_id, slots=slots, **values
    )


# --- is_slot_free, find_conflicts -----------------------------------------------------------------


def test_conflicts_are_overlapping_active_reservations_of_the_same_area(db_session, court):
    reserve(db_session, court, TUESDAY)
    reserve(db_session, court, TUESDAY + HOUR, status=ReservationStatus.IPTAL)
    reserve(db_session, make_facility(db_session), TUESDAY + 2 * HOUR)
    slots = [(TUESDAY + n * HOUR, TUESDAY + (n + 1) * HOUR) for n in (2, 0, 1, -1)]

    assert service.find_conflicts(db_session, court.facility_id, slots) == [slots[1]]
    assert service.find_conflicts(db_session, court.facility_id, []) == []

    def free(start, end):
        return service.is_slot_free(db_session, court.facility_id, start, end)

    half = timedelta(minutes=30)
    assert not free(TUESDAY + half, TUESDAY + HOUR + half)
    assert free(TUESDAY + HOUR, TUESDAY + 2 * HOUR)
    assert free(TUESDAY - HOUR, TUESDAY)


# --- create_reservations_bulk ---------------------------------------------------------------------


def test_bulk_creates_every_slot_in_order_without_commit_or_credit(
    db_session, court, no_commit, monkeypatch
):
    monkeypatch.setattr(subscriptions, "consume_credit", lambda *_: pytest.fail("no credit here"))
    member = make_member(db_session)
    fixed = make_subscription(db_session, member)

    ids = bulk(
        db_session,
        court,
        list(reversed(WEEKS)),  # the last one is 22 days ahead: no booking window here
        member_user_id=member.user_id,
        subscription_id=fixed.subscription_id,
    )

    rows = [db_session.get(Reservation, i) for i in ids]
    assert [(r.starts_at, r.ends_at) for r in rows] == list(reversed(WEEKS))
    assert {(r.member_user_id, r.subscription_id) for r in rows} == {
        (member.user_id, fixed.subscription_id)
    }
    logs = audits(db_session, "RESERVATION_CREATED")
    assert [log.entity_id for log in logs] == ids
    assert {log.details["source"] for log in logs} == {"fixed_slots"}


def test_bulk_lists_every_taken_slot_and_creates_nothing(db_session, court):
    for start, _ in (WEEKS[1], WEEKS[3]):
        reserve(db_session, court, start)

    with pytest.raises(ConflictError) as caught:
        bulk(db_session, court)

    assert caught.value.details == {
        "taken_slots": [
            {"starts_at": "2027-01-12T18:00:00Z", "ends_at": "2027-01-12T19:00:00Z"},
            {"starts_at": "2027-01-26T18:00:00Z", "ends_at": "2027-01-26T19:00:00Z"},
        ]
    }
    assert len(db_session.scalars(select(Reservation)).all()) == 2


def test_bulk_follows_hours_closures_and_area_type(db_session, court, monkeypatch):
    early = datetime(2027, 1, 5, 4)  # 07:00 local
    with pytest.raises(ValidationFailedError):
        bulk(db_session, court, [*WEEKS, (early, early + HOUR)])
    with pytest.raises(ValidationFailedError):  # two hours is not a slot
        bulk(db_session, court, [(TUESDAY, TUESDAY + 2 * HOUR)])
    with pytest.raises(ValidationFailedError):
        bulk(
            db_session, court, [(TUESDAY - timedelta(weeks=1), TUESDAY - timedelta(weeks=1) + HOUR)]
        )
    with pytest.raises(ConflictError):
        bulk(db_session, make_facility(db_session, area_type=AreaType.FITNESS))
    with pytest.raises(ValueError, match="twice"):
        bulk(db_session, court, [WEEKS[0], WEEKS[0]])
    monkeypatch.setattr(facilities, "is_closed", lambda _s, _f, start, _e: start == WEEKS[2][0])
    with pytest.raises(ConflictError, match="kapalı"):
        bulk(db_session, court)
    assert db_session.scalars(select(Reservation)).all() == []


# --- release_reservations, postpone_reservations --------------------------------------------------


def test_release_cancels_only_active_reservations_that_have_not_started(
    db_session, court, no_commit
):
    fixed = make_subscription(db_session)
    own = {"subscription_id": fixed.subscription_id}
    started = reserve(db_session, court, datetime(2027, 1, 4, 9), **own)
    future = reserve(db_session, court, TUESDAY, **own)
    postponed = reserve(
        db_session, court, TUESDAY + HOUR, status=ReservationStatus.ERTELENDI, **own
    )
    other = reserve(db_session, court, TUESDAY + 2 * HOUR)
    request = make_reservation_equipment_request(db_session, future)

    count = service.release_reservations(
        db_session, subscription_id=fixed.subscription_id, reason="Abonelik kapandı"
    )

    assert count == 1
    db_session.refresh(request)
    assert (future.status, future.status_reason) == (ReservationStatus.IPTAL, "Abonelik kapandı")
    assert future.status_changed_at == NOW
    assert request.status == EquipmentRequestStatus.IPTAL
    assert started.status == other.status == ReservationStatus.AKTIF
    assert postponed.status == ReservationStatus.ERTELENDI
    (log,) = audits(db_session, "RESERVATION_CANCELLED")
    assert (log.entity_id, log.details["reason"]) == (future.reservation_id, "Abonelik kapandı")

    ids = [other.reservation_id, future.reservation_id]
    assert service.release_reservations(db_session, reservation_ids=ids, reason="Test") == 1
    assert service.release_reservations(db_session, reservation_ids=[], reason="Test") == 0


@pytest.mark.parametrize("which", [{}, {"subscription_id": 1, "reservation_ids": [1]}])
def test_release_needs_exactly_one_filter(db_session, which):
    with pytest.raises(ValueError, match="exactly one"):
        service.release_reservations(db_session, reason="Test", **which)


def test_postpone_changes_the_active_reservations_in_the_range(db_session, court, no_commit):
    member = make_member(db_session)
    second = reserve(db_session, court, TUESDAY + HOUR, member=member)
    first = reserve(db_session, court, TUESDAY, member=member)
    before = reserve(db_session, court, TUESDAY - HOUR)
    after = reserve(db_session, court, TUESDAY + 2 * HOUR)
    cancelled = reserve(db_session, court, TUESDAY, status=ReservationStatus.IPTAL)
    elsewhere = reserve(db_session, make_facility(db_session), TUESDAY)
    request = make_reservation_equipment_request(
        db_session, first, status=EquipmentRequestStatus.REDDEDILDI
    )

    def postpone():
        return service.postpone_reservations(
            db_session,
            facility_id=court.facility_id,
            starts_at=TUESDAY,
            ends_at=TUESDAY + 2 * HOUR,
            reason="Zemin onarımı",
        )

    assert postpone() == [
        (first.reservation_id, member.user_id),
        (second.reservation_id, member.user_id),
    ]
    assert (first.status, first.status_reason) == (ReservationStatus.ERTELENDI, "Zemin onarımı")
    assert (first.starts_at, first.ends_at) == (TUESDAY, TUESDAY + HOUR)
    db_session.refresh(request)
    assert request.status == EquipmentRequestStatus.REDDEDILDI  # already decided
    assert before.status == after.status == elsewhere.status == ReservationStatus.AKTIF
    assert cancelled.status == ReservationStatus.IPTAL
    assert len(audits(db_session, "RESERVATION_POSTPONED")) == 2
    assert postpone() == []


# --- Reads ----------------------------------------------------------------------------------------


def test_list_for_user_has_every_status_earliest_first(db_session, court):
    member = make_member(db_session)
    later = reserve(db_session, court, TUESDAY, member=member)
    earlier = reserve(
        db_session,
        court,
        TUESDAY - HOUR,
        member=member,
        status=ReservationStatus.IPTAL,
        status_reason="Plan değişti",
    )
    reserve(db_session, court, TUESDAY + HOUR)

    found = service.list_for_user(db_session, member.user_id)

    assert [item.reservation_id for item in found] == [
        earlier.reservation_id,
        later.reservation_id,
    ]
    assert (found[0].status_reason, found[0].facility_name) == ("Plan değişti", "Halı Saha 1")


def test_count_today_uses_the_istanbul_day(db_session, court):
    assert stats.count_today(db_session) == 0
    midnight = datetime(2027, 1, 3, 21)  # 00:00 local on the 4th
    reserve(db_session, court, midnight)
    reserve(db_session, court, midnight + 23 * HOUR, status=ReservationStatus.TAMAMLANDI)
    reserve(db_session, court, midnight - HOUR)
    reserve(db_session, court, midnight + 24 * HOUR)
    for status in (ReservationStatus.IPTAL, ReservationStatus.ERTELENDI):
        reserve(db_session, court, midnight + HOUR, status=status)

    assert stats.count_today(db_session) == 2


def test_report_filters_by_local_days_area_and_status(db_session, court):
    member = make_member(db_session, full_name="Elif Üye")
    midnight = datetime(2027, 1, 4, 21)  # 00:00 local on the 5th
    first = reserve(db_session, court, midnight, member=member)
    last = reserve(db_session, court, midnight + 23 * HOUR, status=ReservationStatus.GELMEDI)
    reserve(db_session, court, midnight - HOUR)
    reserve(db_session, court, midnight + 24 * HOUR)
    other = reserve(db_session, make_facility(db_session), midnight + HOUR)

    def report(**filters):
        rows = service.list_for_report(db_session, service.ReservationReportFilters(**filters))
        return [row.reservation_id for row in rows]

    day = {"date_from": date(2027, 1, 5), "date_to": date(2027, 1, 5)}
    ids = [first.reservation_id, other.reservation_id, last.reservation_id]
    assert report(**day) == ids
    assert report(**day, facility_id=court.facility_id) == [ids[0], ids[2]]
    assert report(**day, status=ReservationStatus.GELMEDI) == [ids[2]]
    assert len(report()) == 5
    row = service.list_for_report(db_session, service.ReservationReportFilters(**day))[0]
    assert (row.member_name, row.facility_name) == ("Elif Üye", "Halı Saha 1")


def test_a_fixed_hour_reservation_closes_the_hour_for_others(db_session, court):
    member = make_member(db_session)
    fixed = make_subscription(
        db_session,
        member,
        subscription_type=SubscriptionType.SABIT_SAAT,
        facility_id=court.facility_id,
        fixed_weekday=1,
        fixed_start_time=datetime(2027, 1, 5, 21).time(),
    )
    bulk(
        db_session,
        court,
        member_user_id=member.user_id,
        subscription_id=fixed.subscription_id,
    )

    assert not service.is_slot_free(db_session, court.facility_id, *WEEKS[2])
