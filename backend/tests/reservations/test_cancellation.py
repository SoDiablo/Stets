"""P3-H2 (#122): cancelling a reservation, and who may book (phone, BR-09)."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.errors import BusinessRuleError, ConflictError
from app.core.models import AuditLog, RoleName
from app.core.time import frozen_time, to_iso_utc
from app.modules.assignments.models import AssignmentStatus, Person
from app.modules.facilities.facilities.models import AreaType
from app.modules.notifications.models import Notification
from app.modules.reservations import service
from app.modules.reservations.models import EquipmentRequestStatus, Reservation, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from tests.factories import (
    make_assignment,
    make_equipment,
    make_facility,
    make_member,
    make_person,
    make_reservation,
    make_reservation_equipment_request,
    make_user,
)

URL = "/api/v1/reservations"
NOW = datetime(2027, 1, 4, 9)
HOUR = timedelta(hours=1)
SLOT = datetime(2027, 1, 5, 15)
SECOND = timedelta(seconds=1)


@pytest.fixture(autouse=True)
def _clock():
    with frozen_time(NOW):
        yield


@pytest.fixture
def court(db_session):
    return make_facility(db_session, name="Tenis Kortu 1", area_type=AreaType.TENIS)


@pytest.fixture
def member(db_session):
    return make_member(db_session)


@pytest.fixture
def refunds(monkeypatch):
    calls = []

    def grant(_session, member_user_id, movement_type, *, reservation_id):
        calls.append((member_user_id, movement_type, reservation_id))

    monkeypatch.setattr(subscriptions, "grant_credit", grant)
    return calls


def hold(monkeypatch, *types):
    """Every member holds these active subscriptions."""
    held = [
        subscriptions.SubscriptionSummary(
            subscription_id=n,
            subscription_type=kind,
            facility_id=None,
            starts_on=date(2027, 1, 1),
            ends_on=date(2027, 1, 31),
            grace_days=5,
        )
        for n, kind in enumerate(types, start=1)
    ]
    monkeypatch.setattr(subscriptions, "get_active_for_user", lambda *_: held)


@pytest.fixture
def package(monkeypatch):
    hold(monkeypatch, subscriptions.SubscriptionType.SINIRSIZ, subscriptions.SubscriptionType.PAKET)


def reserve(session, court, member, start=SLOT, **values):
    return make_reservation(session, court, member, starts_at=start, ends_at=start + HOUR, **values)


def member_cancel(client, reservation):
    return client.post(f"/api/v1/me/reservations/{reservation.reservation_id}/cancel")


def staff_cancel(client, reservation):
    return client.post(f"{URL}/{reservation.reservation_id}/cancel")


# --- Cancelling -----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("before_start", "returned"),
    [(6 * HOUR + SECOND, True), (6 * HOUR, False), (6 * HOUR - SECOND, False)],
)
def test_the_hour_goes_back_only_more_than_six_hours_before(
    client_as, member, court, db_session, refunds, package, before_start, returned
):
    row = reserve(db_session, court, member, NOW + before_start)
    request = make_reservation_equipment_request(db_session, row)

    response = member_cancel(client_as(user=member), row)

    assert (response.status_code, response.json()) == (200, {"credit_returned": returned})
    assert refunds == ([(member.user_id, "IADE", row.reservation_id)] if returned else [])
    db_session.refresh(row)
    db_session.refresh(request)
    assert (row.status, row.status_changed_by) == (ReservationStatus.IPTAL, member.user_id)
    assert request.status == EquipmentRequestStatus.IPTAL
    log = db_session.scalar(select(AuditLog).where(AuditLog.action == "RESERVATION_CANCELLED"))
    assert (log.user_id, log.entity_id) == (member.user_id, row.reservation_id)
    assert db_session.scalars(select(Notification)).all() == []
    assert service.is_slot_free(db_session, court.facility_id, row.starts_at, row.ends_at)


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_staff_cancel_until_the_start_and_always_give_the_hour_back(
    client_as, member, court, db_session, refunds, package, role
):
    staff = client_as(role)
    row = reserve(db_session, court, member, NOW + SECOND)

    response = staff_cancel(staff, row)

    assert (response.status_code, response.json()) == (200, {"credit_returned": True})
    assert refunds == [(member.user_id, "IADE", row.reservation_id)]
    log = db_session.scalar(select(AuditLog).where(AuditLog.action == "RESERVATION_CANCELLED"))
    assert log.user_id == staff.user.user_id
    (note,) = db_session.scalars(select(Notification)).all()
    assert (note.user_id, note.title) == (member.user_id, "Randevunuz iptal edildi")


@pytest.mark.parametrize("held", [(), ("SINIRSIZ",), ("SABIT_SAAT",)])
def test_without_a_package_no_hour_goes_back(
    client_as, teknik_client, member, court, db_session, refunds, monkeypatch, held
):
    hold(monkeypatch, *(subscriptions.SubscriptionType(kind) for kind in held))
    own = member_cancel(client_as(user=member), reserve(db_session, court, member))
    by_staff = staff_cancel(teknik_client, reserve(db_session, court, member, SLOT + HOUR))

    for response in (own, by_staff):
        assert (response.status_code, response.json()) == (200, {"credit_returned": False})
    assert refunds == []


def test_who_may_cancel(client_as, depo_client, member, court, db_session, refunds):
    row = reserve(db_session, court, member)

    assert member_cancel(client_as(user=make_member(db_session)), row).status_code == 404
    assert staff_cancel(depo_client, row).status_code == 403
    assert staff_cancel(client_as(user=member), row).status_code == 403
    assert client_as(RoleName.YONETICI).post(f"{URL}/999999/cancel").status_code == 404
    assert row.status == ReservationStatus.AKTIF
    assert refunds == []


@pytest.mark.parametrize(
    ("start", "status"),
    [
        (NOW, ReservationStatus.AKTIF),
        (SLOT, ReservationStatus.IPTAL),
        (SLOT, ReservationStatus.ERTELENDI),
    ],
)
def test_started_or_closed_reservations_cannot_be_cancelled(
    client_as, teknik_client, member, court, db_session, refunds, start, status
):
    row = reserve(db_session, court, member, start, status=status)

    assert member_cancel(client_as(user=member), row).status_code == 409
    assert staff_cancel(teknik_client, row).status_code == 409
    assert row.status == status
    assert refunds == []


def test_a_failed_refund_keeps_the_reservation(
    client_as, member, court, db_session, package, monkeypatch
):
    row = reserve(db_session, court, member)
    db_session.commit()

    def fail(*_args, **_kwargs):
        raise ConflictError("Hak iade edilemedi.")

    monkeypatch.setattr(subscriptions, "grant_credit", fail)

    assert member_cancel(client_as(user=member), row).status_code == 409
    db_session.rollback()
    db_session.refresh(row)
    assert row.status == ReservationStatus.AKTIF


# --- Who may book ---------------------------------------------------------------------------------


def book(client, court, start=SLOT, **extra):
    return client.post(
        URL, json={"facility_id": court.facility_id, "starts_at": to_iso_utc(start), **extra}
    )


def overdue(session, member, **values):
    return make_assignment(
        session,
        person=session.get(Person, member.person_id),
        status=AssignmentStatus.GECIKMIS,
        **values,
    )


def grant(client, member):
    response = client.post(
        f"/api/v1/persons/{member.person_id}/assignment-exceptions",
        json={"reason": "Turnuva için onaylandı"},
    )
    assert response.status_code == 200, response.text


def saved(session):
    return session.scalars(select(Reservation)).all()


def test_no_reservation_without_a_phone(client_as, teknik_client, court, db_session):
    member = make_member(db_session, make_person(db_session, phone=None))

    for response in (
        book(client_as(user=member), court),
        book(teknik_client, court, member_user_id=member.user_id),
    ):
        assert response.status_code == 409
        assert response.json()["error"]["message"] == (
            "Telefon numarası kayıtlı olmayan kişiye randevu yapılamaz."
        )
    assert saved(db_session) == []


def test_br09_overdue_member_books_once_with_an_exception(
    client_as, yonetici_client, member, court, db_session
):
    client = client_as(user=member)
    overdue(db_session, member)

    refused = book(client, court)
    assert (refused.status_code, refused.json()["error"]["rule"]) == (409, "BR-09")

    grant(yonetici_client, member)
    assert book(client, court).status_code == 201
    again = book(client, court, SLOT + HOUR)
    assert (again.status_code, again.json()["error"]["rule"]) == (409, "BR-09")

    grant(yonetici_client, member)  # a used exception does not block a new one (#144)
    assert book(client, court, SLOT + HOUR).status_code == 201
    assert len(saved(db_session)) == 2


def test_br09_one_exception_is_for_a_zimmet_or_a_booking(
    client_as, yonetici_client, member, court, db_session
):
    client = client_as(user=member)
    source = overdue(db_session, member)
    zimmet = {
        "person_id": member.person_id,
        "equipment_id": make_equipment(db_session, stock_qty=5).equipment_id,
        "quantity": 1,
    }

    grant(yonetici_client, member)
    assert yonetici_client.post("/api/v1/assignments", json=zimmet).status_code == 201
    assert book(client, court).status_code == 409

    grant(yonetici_client, member)
    assert book(client, court).status_code == 201
    assert yonetici_client.post("/api/v1/assignments", json=zimmet).status_code == 409
    assert source.exception_consumed_at is not None


def test_br09_a_failed_booking_does_not_use_up_the_exception(
    client_as, yonetici_client, member, court, db_session, monkeypatch
):
    source = overdue(db_session, member)
    grant(yonetici_client, member)
    monkeypatch.setattr(subscriptions, "consume_credit", lambda *_: False)

    assert book(client_as(user=member), court).status_code == 409

    db_session.refresh(source)
    assert source.exception_consumed_at is None
    monkeypatch.undo()


def test_br09_applies_to_a_fixed_hour_series_as_one_action(
    yonetici_client, member, court, db_session
):
    overdue(db_session, member)
    values = {
        "member_user_id": member.user_id,
        "facility_id": court.facility_id,
        "slots": [(SLOT + timedelta(weeks=n), SLOT + timedelta(weeks=n) + HOUR) for n in range(3)],
        "created_by": make_user(db_session).user_id,
        "source": "fixed_slots",
    }
    with pytest.raises(BusinessRuleError, match="Gecikmiş"):
        service.create_reservations_bulk(db_session, **values)

    grant(yonetici_client, member)
    assert len(service.create_reservations_bulk(db_session, **values)) == 3
