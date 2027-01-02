"""P3-H3 (#123): equipment requests of a reservation, their limits and the Depo screen."""

from datetime import date, datetime, timedelta

import pytest
from sqlalchemy import select

from app.core.models import AuditLog, RoleName
from app.core.time import frozen_time, to_iso_utc
from app.modules.assignments.models import Assignment, AssignmentStatus, Person
from app.modules.facilities.facilities.models import AreaType
from app.modules.inventory.models import EquipmentStatus, MovementType, StockMovement
from app.modules.notifications.models import Notification
from app.modules.reservations import equipment, service, stats
from app.modules.reservations.models import ReservationEquipmentRequest
from app.modules.subscriptions import service as subscriptions
from tests.factories import (
    make_area_equipment_limit,
    make_assignment,
    make_equipment,
    make_facility,
    make_member,
    make_reservation_equipment_request,
    make_user,
)

URL = "/api/v1/reservations"
REQUESTS = f"{URL}/equipment-requests"
LIMITS = f"{URL}/equipment-limits"
NOW = datetime(2027, 1, 4, 9)
SLOT = datetime(2027, 1, 5, 15)
HOUR = timedelta(hours=1)
NOTE = "4 kişiyiz, 4 raket rica ederiz."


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
def client(client_as, member):
    return client_as(user=member)


@pytest.fixture
def racket(db_session):
    """5 in stock, at most 4 per tennis booking."""
    product = make_equipment(db_session, name="Raket", stock_qty=5, min_stock=0)
    make_area_equipment_limit(
        db_session, area_type=AreaType.TENIS, equipment_id=product.equipment_id, max_qty=4
    )
    return product


def book(client, court, *items, start=SLOT, **extra):
    return client.post(
        URL,
        json={
            "facility_id": court.facility_id,
            "starts_at": to_iso_utc(start),
            "equipment": [
                {"equipment_id": product.equipment_id, "quantity": qty} for product, qty in items
            ],
            **extra,
        },
    )


def requests(session):
    session.expire_all()
    return session.scalars(select(ReservationEquipmentRequest)).all()


def zimmets(session):
    session.expire_all()
    return session.scalars(select(Assignment).order_by(Assignment.assignment_id)).all()


def stock(session, product):
    session.refresh(product)
    return product.stock_qty


# --- Booking --------------------------------------------------------------------------------------


def test_equipment_in_stock_becomes_a_zimmet_at_once(client, member, court, racket, db_session):
    make_user(db_session, RoleName.DEPO_SORUMLUSU)

    response = book(client, court, (racket, 2))

    assert response.status_code == 201, response.text
    assert response.json()["equipment"] == [
        {"equipment_id": racket.equipment_id, "status": "ATANDI"}
    ]
    (zimmet,) = zimmets(db_session)
    (request,) = requests(db_session)
    assert (zimmet.person_id, zimmet.quantity, zimmet.status) == (member.person_id, 2, "ACIK")
    assert (zimmet.issue_date, zimmet.due_date) == (date(2027, 1, 4), date(2027, 1, 5))
    assert (request.status, request.assignment_id) == ("ATANDI", zimmet.assignment_id)
    assert stock(db_session, racket) == 3
    assert db_session.scalars(select(Notification)).all() == []  # nothing for Depo to do
    (mine,) = client.get("/api/v1/me/reservations").json()["upcoming"]
    assert mine["equipment"] == [
        {"equipment_name": "Raket", "requested_qty": 2, "approved_qty": None, "status": "ATANDI"}
    ]


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_staff_can_add_equipment_for_a_member(client_as, member, court, racket, db_session, role):
    response = book(client_as(role), court, (racket, 1), member_user_id=member.user_id)

    assert response.json()["equipment"][0]["status"] == "ATANDI"
    assert zimmets(db_session)[0].person_id == member.person_id


def test_without_enough_stock_the_request_waits_for_depo(client, court, racket, db_session):
    racket.stock_qty = 1
    db_session.flush()
    depo = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    make_user(db_session, RoleName.DEPO_SORUMLUSU, is_active=False)
    assert stats.count_pending_equipment_requests(db_session) == 0

    response = book(client, court, (racket, 2))

    assert (response.status_code, response.json()["equipment"][0]["status"]) == (201, "BEKLIYOR")
    assert (zimmets(db_session), stock(db_session, racket)) == ([], 1)
    assert stats.count_pending_equipment_requests(db_session) == 1
    (note,) = db_session.scalars(select(Notification)).all()
    assert (note.user_id, note.title) == (depo.user_id, "Yeni ekipman talebi")


def test_a_request_over_the_limit_or_not_offered_is_refused(client, court, racket, db_session):
    other = make_equipment(db_session)
    gone = make_equipment(db_session, status=EquipmentStatus.PASIF)
    make_area_equipment_limit(
        db_session, area_type=AreaType.TENIS, equipment_id=gone.equipment_id, max_qty=4
    )

    over = book(client, court, (racket, 5))
    assert over.status_code == 400
    assert over.json()["error"]["details"]["fields"] == {
        "equipment": "Raket: en fazla 4 adet istenebilir."
    }
    for product in (other, gone):
        assert book(client, court, (product, 1)).status_code == 400
    assert book(client, court, (racket, 1), (racket, 1)).status_code == 400
    assert book(client, court, equipment_note=NOTE).status_code == 400


def test_a_booking_without_credit_takes_no_equipment(
    client, court, racket, db_session, monkeypatch
):
    monkeypatch.setattr(subscriptions, "consume_credit", lambda *_: False)

    assert book(client, court, (racket, 2)).status_code == 409
    assert (requests(db_session), zimmets(db_session)) == ([], [])
    assert stock(db_session, racket) == 5


def test_br09_an_exception_used_by_the_booking_gives_no_zimmet(
    client, yonetici_client, depo_client, member, court, racket, db_session
):
    make_assignment(
        db_session,
        person=db_session.get(Person, member.person_id),
        status=AssignmentStatus.GECIKMIS,
    )
    yonetici_client.post(
        f"/api/v1/persons/{member.person_id}/assignment-exceptions",
        json={"reason": "Turnuva için onaylandı"},
    )

    response = book(client, court, (racket, 1))

    assert response.json()["equipment"][0]["status"] == "BEKLIYOR"
    (request,) = requests(db_session)
    refused = depo_client.post(f"{REQUESTS}/{request.request_id}/approve", json={"quantity": 1})
    assert (refused.status_code, refused.json()["error"]["rule"]) == (409, "BR-09")


# --- Cancelling and postponing --------------------------------------------------------------------


def test_cancelling_returns_the_equipment_to_stock(client, court, racket, db_session):
    reservation_id = book(client, court, (racket, 2)).json()["reservation_id"]

    assert client.post(f"/api/v1/me/reservations/{reservation_id}/cancel").status_code == 200

    (zimmet,) = zimmets(db_session)
    assert (zimmet.status, zimmet.returned_qty, zimmet.return_condition) == ("KAPANDI", 2, "SAGLAM")
    assert requests(db_session)[0].status == "IPTAL"
    assert stock(db_session, racket) == 5
    kinds = db_session.scalars(
        select(StockMovement.movement_type).order_by(StockMovement.movement_id)
    ).all()
    assert kinds == [MovementType.ZIMMET, MovementType.IADE]


@pytest.mark.parametrize(("now", "left"), [(NOW, 5), (SLOT + HOUR / 2, 3)])
def test_postponing_returns_only_what_was_not_handed_out(
    client, court, racket, db_session, now, left
):
    book(client, court, (racket, 2))

    with frozen_time(now):
        service.postpone_reservations(
            db_session,
            facility_id=court.facility_id,
            starts_at=SLOT,
            ends_at=SLOT + HOUR,
            reason="Yoğun yağış",
        )

    assert stock(db_session, racket) == left
    assert requests(db_session)[0].status == "IPTAL"


def test_equipment_already_returned_is_not_returned_twice(
    client, depo_client, court, racket, db_session
):
    reservation_id = book(client, court, (racket, 2)).json()["reservation_id"]
    (zimmet,) = zimmets(db_session)
    depo_client.post(
        f"/api/v1/assignments/{zimmet.assignment_id}/returns",
        json={"quantity": 2, "return_condition": "SAGLAM"},
    )

    assert client.post(f"/api/v1/me/reservations/{reservation_id}/cancel").status_code == 200
    assert stock(db_session, racket) == 5


# --- Depo -----------------------------------------------------------------------------------------


def waiting_request(session, client, court, racket, qty=2):
    racket.stock_qty = 0
    session.flush()
    book(client, court, (racket, qty))
    racket.stock_qty = 5
    session.flush()
    return requests(session)[0]


def decide(client, request, action, **body):
    return client.post(f"{REQUESTS}/{request.request_id}/{action}", json=body)


def test_depo_approves_another_quantity(client, depo_client, member, court, racket, db_session):
    request = waiting_request(db_session, client, court, racket)
    (row,) = depo_client.get(REQUESTS).json()["items"]
    assert (row["member_name"], row["max_qty"], row["available_qty"]) == ("Elif Üye", 4, 5)
    assert row["can_approve"] and row["can_reject"]

    assert decide(depo_client, request, "approve", quantity=5).status_code == 400  # the limit
    assert decide(depo_client, request, "approve", quantity=3).status_code == 204

    db_session.refresh(request)
    assert (request.status, request.approved_qty) == ("ATANDI", 3)
    assert request.decided_by == depo_client.user.user_id
    assert (zimmets(db_session)[0].quantity, stock(db_session, racket)) == (3, 2)
    note = db_session.scalar(select(Notification).where(Notification.user_id == member.user_id))
    assert note.title == "Ekipman talebiniz onaylandı"
    assert db_session.scalar(
        select(AuditLog).where(AuditLog.action == "EQUIPMENT_REQUEST_ASSIGNED")
    )
    assert depo_client.get(REQUESTS).json()["total"] == 0
    assert depo_client.get(REQUESTS, params={"open_only": False}).json()["total"] == 1


def test_yonetici_rejects_but_does_not_approve(client, yonetici_client, court, racket, db_session):
    request = waiting_request(db_session, client, court, racket)
    (row,) = yonetici_client.get(REQUESTS).json()["items"]
    assert (row["can_approve"], row["can_reject"]) == (False, True)

    refused = decide(yonetici_client, request, "approve", quantity=1)
    assert refused.status_code == 403
    assert refused.json()["error"]["message"] == equipment.APPROVE_DEPO_ONLY
    assert zimmets(db_session) == []

    assert decide(yonetici_client, request, "reject", reason="Turnuva var").status_code == 204
    db_session.refresh(request)
    assert request.status == "REDDEDILDI"


def test_br04_depo_cannot_approve_more_than_the_stock(
    client, depo_client, court, racket, db_session
):
    request = waiting_request(db_session, client, court, racket)
    racket.stock_qty = 1
    db_session.flush()

    refused = decide(depo_client, request, "approve", quantity=2)

    assert (refused.status_code, refused.json()["error"]["rule"]) == (409, "BR-04")


def test_depo_changes_an_assigned_request_with_a_note(
    client, depo_client, court, racket, db_session
):
    book(client, court, (racket, 2), equipment_note=NOTE)
    (request,) = requests(db_session)
    assert depo_client.get(REQUESTS).json()["total"] == 0  # a note is no pending request
    (row,) = depo_client.get(REQUESTS, params={"open_only": False}).json()["items"]
    assert (row["note"], row["status"], row["available_qty"]) == (NOTE, "ATANDI", 5)

    assert decide(depo_client, request, "approve", quantity=4).status_code == 204

    old, new = zimmets(db_session)
    assert (old.status, new.status, new.quantity) == ("KAPANDI", "ACIK", 4)
    assert stock(db_session, racket) == 1


def test_keeping_the_quantity_only_marks_the_note_as_seen(
    client, depo_client, court, racket, db_session
):
    book(client, court, (racket, 2), equipment_note=NOTE)

    assert decide(depo_client, requests(db_session)[0], "approve", quantity=2).status_code == 204

    assert (len(zimmets(db_session)), stock(db_session, racket)) == (1, 3)
    assert requests(db_session)[0].decided_at is not None


@pytest.mark.parametrize("assigned", [True, False])
def test_depo_rejects_with_a_reason(
    client, depo_client, member, court, racket, db_session, assigned
):
    if assigned:
        book(client, court, (racket, 2), equipment_note=NOTE)
        request = requests(db_session)[0]
    else:
        request = waiting_request(db_session, client, court, racket)

    assert decide(depo_client, request, "reject", reason="   ").status_code == 400
    assert decide(depo_client, request, "reject", reason="Raketler bakımda").status_code == 204

    assert requests(db_session)[0].status == "REDDEDILDI"
    assert stock(db_session, racket) == 5
    note = db_session.scalar(select(Notification).where(Notification.user_id == member.user_id))
    assert "Raketler bakımda" in note.message
    log = db_session.scalar(select(AuditLog).where(AuditLog.action == "EQUIPMENT_REQUEST_REJECTED"))
    assert log.details["reason"] == "Raketler bakımda"
    assert decide(depo_client, request, "approve", quantity=1).status_code == 409


def test_after_the_start_an_assigned_request_is_final(client, client_as, court, racket, db_session):
    book(client, court, (racket, 2), equipment_note=NOTE)
    (request,) = requests(db_session)

    with frozen_time(SLOT + HOUR / 2):
        depo_client = client_as(RoleName.DEPO_SORUMLUSU)
        assert decide(depo_client, request, "approve", quantity=1).status_code == 409
        assert decide(depo_client, request, "reject", reason="Geç kaldı").status_code == 409


def test_a_waiting_request_of_a_finished_reservation_can_only_be_rejected(
    client, client_as, court, racket, db_session
):
    request = waiting_request(db_session, client, court, racket)

    with frozen_time(SLOT + HOUR):
        depo_client = client_as(RoleName.DEPO_SORUMLUSU)
        assert decide(depo_client, request, "approve", quantity=1).status_code == 409
        assert decide(depo_client, request, "reject", reason="Süresi geçti").status_code == 204


# --- Limits and roles -----------------------------------------------------------------------------


def test_limits_are_added_and_changed(depo_client, client, court, db_session):
    product = make_equipment(db_session, name="Tenis Topu")
    body = {"area_type": "TENIS", "equipment_id": product.equipment_id}

    assert depo_client.post(LIMITS, json={**body, "max_qty": 3}).status_code == 200
    changed = depo_client.post(LIMITS, json={**body, "max_qty": 6})

    assert changed.json() == {**body, "equipment_name": "Tenis Topu", "unit": "adet", "max_qty": 6}
    assert depo_client.get(LIMITS).json() == [changed.json()]
    logs = db_session.scalars(
        select(AuditLog.details)
        .where(AuditLog.action == "EQUIPMENT_LIMIT_CHANGED")
        .order_by(AuditLog.audit_id)
    ).all()
    assert [log["max_qty"] for log in logs] == [{"old": None, "new": 3}, {"old": 3, "new": 6}]
    assert client.get(f"{URL}/areas/{court.facility_id}/equipment").json() == [
        {"equipment_id": product.equipment_id, "name": "Tenis Topu", "unit": "adet", "max_qty": 6}
    ]


def test_wrong_limits_are_refused(depo_client, db_session):
    serial = make_equipment(db_session, serial=True)
    passive = make_equipment(db_session, status=EquipmentStatus.PASIF)
    normal = make_equipment(db_session)

    for area_type, product, qty in (
        ("TENIS", serial, 2),
        ("TENIS", passive, 1),
        ("TENIS", normal, 0),
        ("FITNESS", normal, 1),
    ):
        response = depo_client.post(
            LIMITS,
            json={"area_type": area_type, "equipment_id": product.equipment_id, "max_qty": qty},
        )
        assert response.status_code == 400, response.text


def test_only_depo_and_yonetici_see_requests_and_limits(
    client_as, teknik_client, yonetici_client, db_session
):
    request = make_reservation_equipment_request(db_session)

    for path in (REQUESTS, LIMITS):
        assert teknik_client.get(path).status_code == 403
        assert yonetici_client.get(path).status_code == 200
    assert decide(teknik_client, request, "approve", quantity=1).status_code == 403
    assert decide(teknik_client, request, "reject", reason="Olmaz böyle").status_code == 403
