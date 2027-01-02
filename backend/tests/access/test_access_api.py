"""QR entry/exit (P3-K4): gate codes, QR Okut, QR Oluştur, gate reader, staff access QR."""

from datetime import datetime, timedelta

import pytest
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName
from app.core.security import decode_session_token
from app.core.time import frozen_time, utc_now
from app.modules.access import entry_rules, member_qr, service
from app.modules.access.models import (
    AccessDirection,
    AccessLog,
    AccessMethod,
    AccessPass,
    AccessPoint,
    AccessResult,
)
from app.modules.reservations import service as reservations
from tests.clients import ApiClient, new_client
from tests.factories import (
    make_access_pass,
    make_access_point,
    make_facility,
    make_member,
    make_reservation,
    make_user,
)

URL = "/api/v1/access"
NOW = datetime(2027, 1, 5, 15)


@pytest.fixture(autouse=True)
def _rules_accept(monkeypatch):
    """This file tests the codes; who may enter is tested in test_entry_rules.py."""
    accept = entry_rules.AccessDecision(True)
    monkeypatch.setattr(entry_rules, "entry_decision", lambda *_: accept)
    monkeypatch.setattr(entry_rules, "exit_decision", lambda *_: accept)


@pytest.fixture
def court(db_session: Session):
    return make_facility(db_session, name="Tenis Kortu 1", qr_enabled=True)


@pytest.fixture
def member(db_session: Session):
    return make_member(db_session, full_name="Elif Şahin")


def member_code(member) -> str:
    return member_qr.create(member.user_id, member.session_version)


def read(client: ApiClient, facility, code: str, direction: str = "GIRIS") -> dict:
    response = client.post(
        f"{URL}/reader/scan",
        json={"facility_id": facility.facility_id, "direction": direction, "code": code},
    )
    assert response.status_code == 200, response.text
    return response.json()


def logs(session: Session) -> list[AccessLog]:
    return session.query(AccessLog).order_by(AccessLog.log_id).all()


def audit_rows(session: Session, action: str) -> list[AuditLog]:
    return session.query(AuditLog).filter(AuditLog.action == action).all()


# --- Roles ------------------------------------------------------------------------------------


def staff_calls(facility_id: int, user_id: int) -> list[tuple[str, str, dict | None]]:
    area = f"{URL}/areas/{facility_id}"
    scan = {"facility_id": facility_id, "direction": "GIRIS", "code": "x"}
    start = utc_now()
    return [
        ("GET", f"{URL}/areas", None),
        ("POST", f"{area}/points", {"direction": "GIRIS"}),
        ("GET", f"{area}/points/pdf", None),
        ("POST", f"{URL}/reader/scan", scan),
        ("GET", f"{URL}/members/{user_id}/reservations", None),
        ("GET", f"{URL}/inside", None),
        (
            "POST",
            f"{URL}/passes",
            {
                "member_user_id": user_id,
                "valid_from": f"{start.isoformat()}Z",
                "valid_until": f"{(start + timedelta(hours=1)).isoformat()}Z",
            },
        ),
    ]


@pytest.mark.parametrize("role", list(RoleName))
def test_only_yonetici_and_teknik_run_the_gates(client_as, db_session, court, member, role):
    client = client_as(user=make_user(db_session, role))
    allowed = role in (RoleName.YONETICI, RoleName.TEKNIK_PERSONEL)

    for method, url, body in staff_calls(court.facility_id, member.user_id):
        status = client.request(method, url, json=body).status_code
        assert (status in (200, 201)) if allowed else (status == 403), (method, url, status)

    pass_id = make_access_pass(db_session, member).pass_id
    pdf = client.get(f"{URL}/passes/{pass_id}/pdf")
    assert pdf.status_code == (200 if allowed else 403)


@pytest.mark.parametrize("role", [r for r in RoleName if r != RoleName.UYE])
def test_only_members_use_the_member_pages(client_as, db_session, role):
    client = client_as(user=make_user(db_session, role))

    assert client.get(f"{URL}/my-qr").status_code == 403
    assert client.post(f"{URL}/scan", json={"code": "x"}).status_code == 403


# --- Gate codes -------------------------------------------------------------------------------


def test_areas_list_only_qr_enabled_areas_with_their_codes(teknik_client, db_session, court):
    make_facility(db_session, name="Halı Saha")
    entry = make_access_point(db_session, court)
    make_access_point(db_session, court, is_active=False)

    body = teknik_client.get(f"{URL}/areas").json()

    assert [(area["name"], area["exit"]) for area in body] == [("Tenis Kortu 1", None)]
    assert body[0]["entry"]["point_id"] == entry.point_id
    assert entry.code not in str(body)


def test_creating_a_code_is_audited_without_the_code(teknik_client, db_session, court):
    created = teknik_client.post(
        f"{URL}/areas/{court.facility_id}/points", json={"direction": "CIKIS"}
    )

    assert created.status_code == 201
    [row] = audit_rows(db_session, "ACCESS_POINT_CREATED")
    assert row.user_id == teknik_client.user.user_id
    assert row.entity_id == created.json()["point_id"]
    assert row.details == {"facility_id": court.facility_id, "direction": "CIKIS"}


def test_a_new_code_replaces_only_the_same_gate(
    teknik_client, client_as, db_session, court, member
):
    old = make_access_point(db_session, court, code="K-eski")
    exit_point = make_access_point(db_session, court, direction=AccessDirection.CIKIS)
    other = make_access_point(db_session, make_facility(db_session, qr_enabled=True))
    phone = client_as(user=member)

    created = teknik_client.post(
        f"{URL}/areas/{court.facility_id}/points", json={"direction": "GIRIS"}
    ).json()

    refused = phone.post(f"{URL}/scan", json={"code": "K-eski"}).json()
    assert (refused["accepted"], refused["reason"]) == (False, service.OLD_GATE_CODE)
    for point, active in ((old, False), (exit_point, True), (other, True)):
        db_session.refresh(point)
        assert point.is_active is active
    new = db_session.get(AccessPoint, created["point_id"])
    assert phone.post(f"{URL}/scan", json={"code": new.code}).json()["accepted"] is True
    assert [log.result for log in logs(db_session)] == [AccessResult.RED, AccessResult.KABUL]


def test_no_codes_where_qr_is_off(teknik_client, db_session):
    hall = make_facility(db_session)

    for method, url, body in staff_calls(hall.facility_id, 1)[1:4]:
        response = teknik_client.request(method, url, json=body)
        assert response.status_code == 409
        assert response.json()["error"]["message"] == service.QR_DISABLED
    assert (
        teknik_client.post(f"{URL}/areas/999999/points", json={"direction": "GIRIS"}).status_code
        == 404
    )


def test_gate_codes_print_as_pdf(teknik_client, db_session, court):
    url = f"{URL}/areas/{court.facility_id}/points/pdf"
    assert teknik_client.get(url).status_code == 409  # nothing to print yet
    make_access_point(db_session, court)

    response = teknik_client.get(url)

    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")


# --- QR Okut ----------------------------------------------------------------------------------


@pytest.mark.parametrize("direction", list(AccessDirection))
def test_member_scans_the_gate(client_as, db_session, court, member, direction):
    point = make_access_point(db_session, court, direction=direction, code="K-1")

    body = client_as(user=member).post(f"{URL}/scan", json={"code": "K-1"}).json()

    assert body == {
        "accepted": True,
        "reason": None,
        "direction": direction,
        "facility_name": "Tenis Kortu 1",
        "member_name": "Elif Şahin",
        # Photo and phone are for the staff at the gate reader only (#189).
        "member_user_id": None,
        "member_phone": None,
    }
    [log] = logs(db_session)
    assert (log.member_user_id, log.facility_id, log.point_id) == (
        member.user_id,
        court.facility_id,
        point.point_id,
    )
    assert (log.direction, log.method, log.result) == (
        direction,
        AccessMethod.QR_OKUT,
        AccessResult.KABUL,
    )


def test_other_codes_are_not_gates(client_as, db_session, court, member):
    make_access_pass(db_session, member, code="E-1")
    phone = client_as(user=member)

    for code in ("https://example.com", "K-yok", "E-1", member_code(member)):
        body = phone.post(f"{URL}/scan", json={"code": code}).json()
        assert (body["accepted"], body["reason"]) == (False, service.NOT_A_GATE_CODE)
    assert logs(db_session) == []


def test_a_gate_stops_working_when_qr_is_switched_off(client_as, db_session, court, member):
    make_access_point(db_session, court, code="K-1")
    court.qr_enabled = False
    db_session.flush()

    body = client_as(user=member).post(f"{URL}/scan", json={"code": "K-1"}).json()

    assert (body["accepted"], body["reason"]) == (False, service.QR_DISABLED)


def test_the_entry_rules_decide_and_are_logged(
    client_as, teknik_client, db_session, court, member, monkeypatch
):
    """P3-H4 only fills entry_rules.py: every method follows its decision."""
    refusal = entry_rules.AccessDecision(False, "Zaten içeride görünüyorsunuz.")
    monkeypatch.setattr(entry_rules, "entry_decision", lambda *_: refusal)
    make_access_point(db_session, court, code="K-1")
    staff_pass = make_access_pass(
        db_session, member, code="E-1", valid_from=utc_now().replace(microsecond=0)
    )

    results = [
        client_as(user=member).post(f"{URL}/scan", json={"code": "K-1"}).json(),
        read(teknik_client, court, member_code(member)),
        read(teknik_client, court, "E-1"),
    ]

    assert {(r["accepted"], r["reason"]) for r in results} == {(False, refusal.reason)}
    assert [log.method for log in logs(db_session)] == list(AccessMethod)
    assert {(log.result, log.refusal_reason) for log in logs(db_session)} == {
        (AccessResult.RED, refusal.reason)
    }
    db_session.refresh(staff_pass)
    assert staff_pass.used_count == 0  # a refused entry costs no use


# --- QR Oluştur and the gate reader -----------------------------------------------------------


def test_member_qr_is_an_image_and_does_not_extend_the_session(client_as, member):
    response = client_as(user=member).get(f"{URL}/my-qr")

    assert response.json()["expires_in"] == 30
    assert response.json()["svg"].startswith("<svg ")
    assert "set-cookie" not in response.headers


def test_reader_accepts_the_members_qr(teknik_client, db_session, court, member):
    body = read(teknik_client, court, member_code(member), "CIKIS")

    assert body["accepted"] is True
    assert (body["member_name"], body["facility_name"]) == ("Elif Şahin", "Tenis Kortu 1")
    [log] = logs(db_session)
    assert (log.method, log.direction) == (AccessMethod.QR_OLUSTUR, AccessDirection.CIKIS)
    assert log.reader_user_id == teknik_client.user.user_id


@pytest.mark.parametrize(("age", "accepted"), [(29, True), (30, False), (600, False)])
def test_member_qr_lives_30_seconds(teknik_client, court, member, age: int, accepted: bool):
    with frozen_time(NOW):
        code = member_code(member)
    with frozen_time(NOW + timedelta(seconds=age)):
        body = read(new_client(teknik_client.user), court, code)

    assert body["accepted"] is accepted
    assert body["reason"] == (None if accepted else service.QR_EXPIRED)


def test_the_reader_tells_staff_who_to_compare(teknik_client, db_session, court, member):
    """Accepted and refused alike (#189); nothing for a code that names no member."""
    member.phone = "0532 111 22 12"
    db_session.flush()
    with frozen_time(NOW - timedelta(days=30)):
        old = member_code(member)

    for code, accepted in ((member_code(member), True), (old, False)):
        body = read(teknik_client, court, code)
        assert body["accepted"] is accepted
        assert body["member_user_id"] == member.user_id
        assert body["member_phone"] == "0532 *** ** 12"
    body = read(teknik_client, court, "K-1")
    assert (body["member_user_id"], body["member_phone"]) == (None, None)


def test_a_qr_cannot_be_changed_to_another_member(teknik_client, db_session, court, member):
    other = make_member(db_session)
    _, _, version, expires_at, signature = member_code(member).split(".")
    forged = [
        f"U.{other.user_id}.{version}.{expires_at}.{signature}",
        f"U.{member.user_id}.{version}.{int(expires_at) + 600}.{signature}",
        f"U.{member.user_id}.{version}.{expires_at}.",
        "U.ş.ğ",
        "U.",
    ]

    for code in forged:
        body = read(teknik_client, court, code)
        assert (body["accepted"], body["reason"]) == (False, service.UNKNOWN_CODE)
    assert logs(db_session) == []


def test_a_qr_of_an_ended_session_or_passive_member_is_refused(
    teknik_client, db_session, court, member
):
    code = member_code(member)
    member.session_version += 1  # logged in on another phone
    db_session.flush()
    assert read(teknik_client, court, code)["reason"] == service.QR_SESSION_ENDED

    code = member_code(member)
    member.is_active = False
    db_session.flush()
    assert read(teknik_client, court, code)["reason"] == service.MEMBER_INACTIVE
    assert [log.result for log in logs(db_session)] == [AccessResult.RED] * 2


def test_a_member_qr_is_not_a_session(member):
    assert decode_session_token(member_code(member)) is None


def test_reader_explains_foreign_codes(teknik_client, db_session, court):
    point = make_access_point(db_session, court, code="K-1")

    assert read(teknik_client, court, point.code)["reason"] == service.GATE_CODE_AT_READER
    for code in ("https://example.com", "E-yok"):
        assert read(teknik_client, court, code)["reason"] == service.UNKNOWN_CODE


# --- Staff access QR --------------------------------------------------------------------------


def pass_body(member, **overrides) -> dict:
    start = utc_now().replace(microsecond=0)
    return {
        "member_user_id": member.user_id,
        "valid_from": f"{start.isoformat()}Z",
        "valid_until": f"{(start + timedelta(hours=2)).isoformat()}Z",
        **overrides,
    }


def test_staff_creates_and_the_gate_uses_a_pass(teknik_client, db_session, court, member):
    created = teknik_client.post(f"{URL}/passes", json=pass_body(member))

    assert created.status_code == 201, created.text
    body = created.json()
    assert (body["member_name"], body["max_uses"]) == ("Elif Şahin", 1)
    row = db_session.get(AccessPass, body["pass_id"])
    assert row.created_by == teknik_client.user.user_id
    [audit_row] = audit_rows(db_session, "ACCESS_PASS_CREATED")
    assert row.code not in str(audit_row.details)

    assert read(teknik_client, court, row.code)["accepted"] is True
    assert read(teknik_client, court, row.code, "CIKIS")["accepted"] is True
    third = read(teknik_client, court, row.code)  # only the entry was a use

    assert (third["accepted"], third["reason"]) == (False, service.STAFF_QR_USED_UP)
    db_session.refresh(row)
    assert row.used_count == 1
    used = audit_rows(db_session, "ACCESS_PASS_USED")
    assert [entry.details["used_count"] for entry in used] == [1, 1]
    assert [log.pass_id for log in logs(db_session)] == [row.pass_id] * 3


@pytest.mark.parametrize(
    ("overrides", "reason"),
    [
        ({"valid_from": timedelta(minutes=5)}, service.STAFF_QR_NOT_YET),
        ({"valid_from": timedelta(hours=-3), "valid_until": timedelta()}, service.STAFF_QR_EXPIRED),
        ({"valid_from": timedelta(), "is_active": False}, service.STAFF_QR_INACTIVE),
        ({"valid_from": timedelta(), "used_count": 2}, service.STAFF_QR_USED_UP),
    ],
)
def test_refused_passes(teknik_client, db_session, court, member, overrides, reason):
    now = utc_now().replace(microsecond=0)
    values = {k: now + v if isinstance(v, timedelta) else v for k, v in overrides.items()}
    make_access_pass(db_session, member, code="E-1", **values)

    body = read(teknik_client, court, "E-1")

    assert (body["accepted"], body["reason"]) == (False, reason)
    assert logs(db_session)[0].refusal_reason == reason


def test_an_expired_pass_blocks_the_entry_but_not_the_exit(
    teknik_client, db_session, court, member
):
    now = utc_now().replace(microsecond=0)
    make_access_pass(
        db_session, member, code="E-1", valid_from=now - timedelta(hours=3), valid_until=now
    )

    assert read(teknik_client, court, "E-1")["reason"] == service.STAFF_QR_EXPIRED
    assert read(teknik_client, court, "E-1", "CIKIS")["accepted"] is True


def test_an_inactive_pass_refuses_the_exit_too(teknik_client, db_session, court, member):
    make_access_pass(db_session, member, code="E-1", is_active=False)

    assert read(teknik_client, court, "E-1", "CIKIS")["reason"] == service.STAFF_QR_INACTIVE


@pytest.mark.parametrize(
    "overrides",
    [
        {"max_uses": 0},
        {"max_uses": 11},
        {"valid_from": None},
        {"valid_until": "2020-01-01T00:00:00Z", "valid_from": "2019-12-31T23:00:00Z"},
        {"valid_until": "2099-01-01T00:00:00Z"},  # longer than 24 hours
        {"valid_from": "2027-01-05T10:00:00", "valid_until": "2027-01-05T11:00:00"},  # no zone
        {"reservation_id": 1},  # a reservation sets its own range
        {"member_user_id": 0},
    ],
)
def test_invalid_pass_input(teknik_client, db_session, member, overrides):
    response = teknik_client.post(f"{URL}/passes", json=pass_body(member, **overrides))

    assert response.status_code == 400, response.text
    assert db_session.query(AccessPass).count() == 0


def test_passes_are_only_for_active_members(teknik_client, db_session, member):
    staff = make_user(db_session, RoleName.DEPO_SORUMLUSU)
    assert teknik_client.post(f"{URL}/passes", json=pass_body(staff)).status_code == 404
    member.is_active = False
    db_session.flush()
    assert teknik_client.post(f"{URL}/passes", json=pass_body(member)).status_code == 409


# --- Passes bound to a reservation (reservations.list_for_user is a stub until P3-H1) ---------


@pytest.fixture
def booked(db_session, court, member, monkeypatch):
    """One reservation starting now, served the way P3-H1 will serve it."""
    start = utc_now().replace(microsecond=0)
    row = make_reservation(
        db_session, court, member, starts_at=start, ends_at=start + timedelta(hours=1)
    )

    def list_for_user(_session, member_user_id):
        if member_user_id != member.user_id:
            return []
        return [
            reservations.ReservationSummary(
                reservation_id=row.reservation_id,
                facility_id=row.facility_id,
                facility_name=court.name,
                starts_at=row.starts_at,
                ends_at=row.ends_at,
                status=row.status,
            )
        ]

    monkeypatch.setattr(reservations, "list_for_user", list_for_user)
    return row


def test_pass_for_a_reservation(teknik_client, db_session, court, member, booked):
    options = teknik_client.get(f"{URL}/members/{member.user_id}/reservations").json()
    assert [(o["reservation_id"], o["facility_name"]) for o in options] == [
        (booked.reservation_id, "Tenis Kortu 1")
    ]

    created = teknik_client.post(
        f"{URL}/passes",
        json={
            "member_user_id": member.user_id,
            "reservation_id": booked.reservation_id,
            "max_uses": 2,
        },
    )

    assert created.status_code == 201, created.text
    row = db_session.get(AccessPass, created.json()["pass_id"])
    assert (row.valid_from, row.valid_until) == (
        booked.starts_at - timedelta(minutes=30),
        booked.ends_at,
    )
    other_area = make_facility(db_session, qr_enabled=True)
    assert read(teknik_client, other_area, row.code)["reason"] == (
        service.STAFF_QR_OTHER_RESERVATION
    )
    assert read(teknik_client, court, row.code)["accepted"] is True

    booked.status = reservations.ReservationStatus.IPTAL
    assert read(teknik_client, court, row.code)["reason"] == service.STAFF_QR_OTHER_RESERVATION
    assert read(teknik_client, court, row.code, "CIKIS")["accepted"] is True  # never kept inside


def test_a_reservation_of_another_member_is_not_accepted(teknik_client, db_session, booked):
    response = teknik_client.post(
        f"{URL}/passes",
        json={
            "member_user_id": make_member(db_session).user_id,
            "reservation_id": booked.reservation_id,
        },
    )

    assert response.status_code == 404
    assert db_session.query(AccessPass).count() == 0
