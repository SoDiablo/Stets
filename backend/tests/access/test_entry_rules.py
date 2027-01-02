"""P3-H4 (#124): who may enter and leave, the no-show job and the "inside" count."""

import threading
from datetime import UTC, date, datetime, timedelta

import pytest
from sqlalchemy import Engine, text
from sqlalchemy.orm import sessionmaker

from app.core.models import AuditLog, RoleName
from app.core.time import frozen_time, to_iso_utc
from app.modules.access import entry_rules, jobs, service, stats
from app.modules.access.models import AccessDirection, AccessMethod, AccessPass, AccessResult
from app.modules.access.schemas import PassCreate
from app.modules.assignments.jobs import mark_overdue
from app.modules.facilities.facilities.models import AreaType, FacilityStatus
from app.modules.notifications.models import Notification
from app.modules.reservations.models import EquipmentRequestStatus, ReservationStatus
from app.modules.subscriptions import service as subscriptions
from tests.factories import (
    make_access_log,
    make_access_point,
    make_area_equipment_limit,
    make_equipment,
    make_facility,
    make_facility_closure,
    make_member,
    make_reservation,
    make_reservation_equipment_request,
    make_subscription,
)

START = datetime(2027, 1, 5, 15)
HOUR = timedelta(hours=1)
MINUTE = timedelta(minutes=1)
QR = AccessMethod.QR_OKUT


@pytest.fixture
def court(db_session):
    return make_facility(db_session, name="Kort 1", area_type=AreaType.TENIS, qr_enabled=True)


@pytest.fixture
def gym(db_session):
    return make_facility(db_session, name="Fitness", area_type=AreaType.FITNESS, qr_enabled=True)


@pytest.fixture
def member(db_session):
    return make_member(db_session)


@pytest.fixture
def booked(db_session, court, member):
    return make_reservation(db_session, court, member, starts_at=START, ends_at=START + HOUR)


@pytest.fixture
def scan(db_session, member):
    """Scan at a moment: scan("in", area, at)."""

    def run(direction: str, area, at: datetime, who=member):
        check = service.check_in if direction == "in" else service.check_out
        with frozen_time(at):
            return check(db_session, who.user_id, area.facility_id, QR)

    return run


@pytest.fixture
def subscribe(db_session, member, monkeypatch):
    """get_active_for_user is a stub until P3-L1: serve the row the way it will."""

    def run(**values):
        row = make_subscription(db_session, member, **values)
        item = subscriptions.SubscriptionSummary(
            subscription_id=row.subscription_id,
            subscription_type=row.subscription_type,
            facility_id=row.facility_id,
            starts_on=row.starts_on,
            ends_on=row.ends_on,
            grace_days=5,
        )
        monkeypatch.setattr(subscriptions, "get_active_for_user", lambda *_: [item])
        return row

    return run


# --- Entry with a reservation -----------------------------------------------------------------


@pytest.mark.parametrize(
    ("at", "accepted"),
    [
        (START - 31 * MINUTE, False),
        (START - 30 * MINUTE, True),
        (START + 59 * MINUTE, True),
        (START + HOUR, False),
    ],
)
def test_entry_opens_30_minutes_early_and_closes_at_the_end(scan, court, booked, at, accepted):
    decision = scan("in", court, at)

    assert decision.accepted is accepted
    assert decision.reservation_id == (booked.reservation_id if accepted else None)


def test_refusal_reasons(scan, db_session, court, gym, booked):
    early = scan("in", court, START - HOUR)
    assert early.reason == "Randevunuz için giriş 05.01.2027 17:30 itibarıyla açılır."
    other_court = make_facility(db_session, area_type=AreaType.TENIS)
    assert scan("in", other_court, START).reason == entry_rules.NO_RESERVATION
    assert scan("in", court, START, make_member(db_session)).reason == entry_rules.NO_RESERVATION
    assert scan("in", gym, START).reason == entry_rules.NO_SUBSCRIPTION
    booked.status = ReservationStatus.IPTAL
    db_session.flush()
    assert scan("in", court, START).reason == entry_rules.NO_RESERVATION


def test_no_second_entry_without_an_exit(scan, db_session, court, member, booked):
    other = make_facility(db_session, area_type=AreaType.TENIS)
    make_reservation(db_session, other, member, starts_at=START, ends_at=START + HOUR)
    assert scan("in", court, START).accepted

    for area in (court, other):
        refused = scan("in", area, START + MINUTE)
        assert refused.reason == "Zaten içeride görünüyorsunuz: Kort 1. Önce çıkış yapın."
    assert "Kort 1" in scan("out", other, START + MINUTE).reason
    assert scan("out", court, START + 2 * MINUTE).accepted
    assert scan("in", court, START + 3 * MINUTE).accepted


def test_exit_needs_an_entry_and_a_refused_entry_is_not_one(scan, court, booked):
    assert scan("out", court, START).reason == entry_rules.NOT_INSIDE
    assert not scan("in", court, START - HOUR).accepted
    assert scan("out", court, START).reason == entry_rules.NOT_INSIDE


def test_the_member_can_leave_after_the_reservation_ended(scan, court, booked):
    scan("in", court, START)

    assert scan("out", court, START + 3 * HOUR).accepted


def test_the_gate_shows_the_reason_to_the_member(client_as, db_session, court, member):
    make_access_point(db_session, court, code="K-1")

    body = client_as(user=member).post("/api/v1/access/scan", json={"code": "K-1"}).json()

    assert (body["accepted"], body["reason"]) == (False, entry_rules.NO_RESERVATION)


# --- Entry with an unlimited subscription -----------------------------------------------------


def test_unlimited_member_enters_again_after_leaving(scan, subscribe, gym):
    row = subscribe(starts_on=date(2027, 1, 1), ends_on=date(2027, 1, 31))

    for hour in range(2):
        at = START + hour * HOUR
        assert scan("in", gym, at).subscription_id == row.subscription_id
        assert not scan("in", gym, at + MINUTE).accepted
        assert scan("out", gym, at + 2 * MINUTE).accepted


@pytest.mark.parametrize(
    ("starts_on", "ends_on", "accepted"),
    [
        (date(2027, 1, 6), date(2027, 2, 5), False),  # starts tomorrow
        (date(2027, 1, 5), date(2027, 2, 4), True),
        (date(2026, 12, 1), date(2026, 12, 31), True),  # 5th day of the grace period
        (date(2026, 12, 1), date(2026, 12, 30), False),
    ],
)
def test_the_subscription_must_be_valid_today(scan, subscribe, gym, starts_on, ends_on, accepted):
    subscribe(starts_on=starts_on, ends_on=ends_on)

    assert scan("in", gym, START).accepted is accepted


def test_the_subscription_covers_its_area_type_only(scan, subscribe, db_session, court, gym):
    pool = make_facility(db_session, area_type=AreaType.YUZME_HAVUZU)
    period = {"starts_on": date(2027, 1, 1), "ends_on": date(2027, 1, 31)}
    subscribe(**period, facility_id=pool.facility_id)
    assert scan("in", gym, START).reason == entry_rules.NO_SUBSCRIPTION

    subscribe(**period)
    assert scan("in", court, START).reason == entry_rules.NO_RESERVATION  # courts are booked
    subscribe(**period, subscription_type="PAKET", package_hours=8)
    assert scan("in", gym, START).reason == entry_rules.NO_SUBSCRIPTION
    assert scan("in", pool, START).reason == entry_rules.NO_SUBSCRIPTION


# --- Closed area, exits without a scan --------------------------------------------------------


def test_a_closed_area_refuses_entry_but_not_exit(scan, db_session, court, member, booked):
    make_facility_closure(
        db_session, court, starts_at=START + 10 * MINUTE, ends_at=START + 20 * MINUTE
    )
    assert scan("in", court, START).accepted
    assert scan("out", court, START + 10 * MINUTE).accepted
    assert scan("in", court, START + 15 * MINUTE).reason == entry_rules.AREA_CLOSED
    assert scan("in", court, START + 20 * MINUTE).accepted


@pytest.mark.parametrize(
    "status", [FacilityStatus.ARIZALI, FacilityStatus.BAKIMDA, FacilityStatus.KAPALI]
)
def test_an_area_that_is_not_open_refuses_entry_but_not_exit(
    scan, db_session, court, booked, status
):
    assert scan("in", court, START).accepted
    court.status = status
    db_session.flush()

    assert scan("out", court, START + MINUTE).accepted
    assert scan("in", court, START + 2 * MINUTE).reason == entry_rules.AREA_NOT_OPEN


def exits(session) -> list[tuple]:
    rows = session.query(AuditLog).filter(AuditLog.action == "ACCESS_ENTRY_CLOSED").all()
    return [(row.user_id, row.details["reason"]) for row in rows]


@pytest.mark.parametrize("role", list(RoleName))
def test_staff_close_the_open_entry(client_as, db_session, court, member, role):
    make_access_log(db_session, member, facility_id=court.facility_id)
    client = client_as(role)
    url = f"/api/v1/access/members/{member.user_id}/exit"

    first = client.post(url)

    if role not in (RoleName.YONETICI, RoleName.TEKNIK_PERSONEL):
        assert (first.status_code, stats.count_inside(db_session)) == (403, 1)
        return
    assert first.status_code == 204
    assert exits(db_session) == [(client.user.user_id, "Personel çıkışı")]
    assert client.get("/api/v1/access/inside").json() == []
    assert client.post(url).status_code == 409
    assert client.post(f"/api/v1/access/members/{client.user.user_id}/exit").status_code == 404


def test_who_is_inside(teknik_client, db_session, court, member):
    make_access_log(db_session, member, facility_id=court.facility_id, created_at=START)

    assert teknik_client.get("/api/v1/access/inside").json() == [
        {
            "user_id": member.user_id,
            "full_name": member.full_name,
            "facility_name": "Kort 1",
            "entered_at": "2027-01-05T15:00:00Z",
        }
    ]


def test_entries_open_at_the_end_of_the_day_are_closed_once(scan, db_session, court, booked):
    late = make_member(db_session)
    midnight = datetime(2027, 1, 5, 21)  # 00:00 on 6 January in Istanbul
    scan("in", court, START)
    make_access_log(db_session, late, facility_id=court.facility_id, created_at=midnight)

    with frozen_time(midnight - MINUTE):
        assert jobs.close_open_entries(db_session) == 0
    with frozen_time(midnight + MINUTE):
        assert jobs.close_open_entries(db_session) == 1
        assert jobs.close_open_entries(db_session) == 0

    assert exits(db_session) == [(None, "Otomatik çıkış")]
    assert stats.count_inside(db_session) == 1  # the one who entered after midnight


# --- Entry notification and "Giriş geçmişim" ---------------------------------------------------


def notices(session) -> list[tuple]:
    rows = session.query(Notification).order_by(Notification.notification_id).all()
    return [(row.user_id, row.title) for row in rows]


def test_only_an_accepted_entry_notifies_the_member_once(scan, db_session, court, member, booked):
    scan("in", court, START - HOUR)  # refused: too early
    assert notices(db_session) == []

    scan("in", court, START + 2 * MINUTE)
    scan("in", court, START + 3 * MINUTE)  # refused: already inside
    scan("out", court, START + 20 * MINUTE)
    scan("out", court, START + 21 * MINUTE)  # refused: not inside
    assert notices(db_session) == [(member.user_id, "Giriş yapıldı: Kort 1 – 18:02")]

    scan("in", court, START + 30 * MINUTE)
    with frozen_time(START + timedelta(hours=12)):
        assert jobs.close_open_entries(db_session) == 1
    assert len(notices(db_session)) == 2


def test_an_access_qr_entry_notifies_the_member_not_the_staff(
    teknik_client, db_session, court, member
):
    now = service.utc_now().replace(microsecond=0)
    make_reservation(db_session, court, member, starts_at=now, ends_at=now + HOUR)
    made = service.create_pass(
        db_session,
        teknik_client.user,
        PassCreate(
            member_user_id=member.user_id,
            valid_from=now.replace(tzinfo=UTC),
            valid_until=(now + HOUR).replace(tzinfo=UTC),
        ),
    )
    code = db_session.get(AccessPass, made.pass_id).code
    body = {"facility_id": court.facility_id, "direction": "GIRIS", "code": code}

    assert teknik_client.post("/api/v1/access/reader/scan", json=body).json()["accepted"]

    [(user_id, title)] = notices(db_session)
    assert (user_id, title[:22]) == (member.user_id, "Giriş yapıldı: Kort 1 ")


def history(client, at: datetime) -> list[tuple]:
    with frozen_time(at):
        response = client.get("/api/v1/access/my-history")
    assert response.status_code == 200
    return [
        (row["facility_name"], row["entered_at"], row["entry_method"], row["exit_method"])
        for row in response.json()
    ]


def test_history_shows_only_the_members_own_last_48_hours(client_as, db_session, court, gym):
    at = service.utc_now().replace(microsecond=0)
    client = client_as(RoleName.UYE)

    def log(who, hours_ago: float, direction="GIRIS", area=court, **values):
        return make_access_log(
            db_session,
            who,
            facility_id=area.facility_id,
            direction=direction,
            created_at=at - timedelta(hours=hours_ago),
            **values,
        )

    assert history(client, at) == []
    log(client.user, 60)
    log(client.user, 59, "CIKIS")
    log(client.user, 49)  # before the window, its exit is inside it
    log(client.user, 47, "CIKIS", method="QR_OLUSTUR")
    log(client.user, 3, result="RED")
    log(client.user, 2, area=gym, method="ERISIM_QR")
    log(make_member(db_session), 1)

    assert history(client, at) == [
        ("Fitness", to_iso_utc(at - 2 * HOUR), "ERISIM_QR", None),
        ("Kort 1", to_iso_utc(at - 49 * HOUR), "QR_OKUT", "QR_OLUSTUR"),
    ]
    assert history(client_as(user=make_member(db_session)), at) == []


@pytest.mark.parametrize("by_staff", [True, False])
def test_history_names_an_exit_without_a_scan(client_as, db_session, court, by_staff: bool):
    member = client_as(RoleName.UYE)
    teknik = client_as(RoleName.TEKNIK_PERSONEL)
    now = service.utc_now().replace(microsecond=0)
    make_access_log(
        db_session,
        member.user,
        facility_id=court.facility_id,
        method="QR_OLUSTUR",
        reader_user_id=teknik.user.user_id,
        created_at=now - HOUR,
    )
    if by_staff:
        service.staff_exit(db_session, teknik.user, member.user.user_id)
    else:
        assert service.close_entries_before(db_session, now) == 1

    [(*_, exit_method)] = history(member, now + MINUTE)
    assert exit_method == ("PERSONEL" if by_staff else "OTOMATIK")


# --- The job ----------------------------------------------------------------------------------


def finish(session, at: datetime) -> int:
    with frozen_time(at):
        return jobs.finish_reservations(session)


def test_the_job_marks_completed_and_no_show_once(scan, db_session, court, member, booked):
    absent = make_reservation(
        db_session, court, member, starts_at=START + 2 * HOUR, ends_at=START + 3 * HOUR
    )
    cancelled = make_reservation(
        db_session, court, member, starts_at=START, ends_at=START + HOUR, status="IPTAL"
    )
    scan("in", court, START + 59 * MINUTE)
    scan("out", court, START + HOUR)

    assert finish(db_session, START + HOUR - MINUTE) == 0  # not over yet
    assert finish(db_session, START + HOUR) == 1
    assert finish(db_session, START + 3 * HOUR) == 1
    assert finish(db_session, START + 3 * HOUR) == 0

    assert booked.status == ReservationStatus.TAMAMLANDI
    assert absent.status == ReservationStatus.GELMEDI
    assert cancelled.status == ReservationStatus.IPTAL


def test_a_refused_scan_is_not_attendance(scan, db_session, court, booked):
    scan("in", court, START - HOUR)
    finish(db_session, START + HOUR)

    assert booked.status == ReservationStatus.GELMEDI


@pytest.mark.parametrize(
    ("left_at", "second"),
    [
        (START + 90 * MINUTE, ReservationStatus.TAMAMLANDI),
        (START + 50 * MINUTE, ReservationStatus.GELMEDI),
    ],
)
def test_two_bookings_in_a_row_need_one_entry(
    scan, db_session, court, member, booked, left_at, second
):
    following = make_reservation(
        db_session, court, member, starts_at=START + HOUR, ends_at=START + 2 * HOUR
    )
    scan("in", court, START)
    scan("out", court, left_at)
    finish(db_session, START + 2 * HOUR)

    assert (booked.status, following.status) == (ReservationStatus.TAMAMLANDI, second)


@pytest.mark.parametrize(
    "area", [{"area_type": AreaType.TENIS}, {"area_type": AreaType.FITNESS, "qr_enabled": True}]
)
def test_no_show_only_where_a_gate_records_entries(db_session, member, area):
    row = make_reservation(
        db_session,
        make_facility(db_session, **area),
        member,
        starts_at=START,
        ends_at=START + HOUR,
    )
    finish(db_session, START + HOUR)

    assert row.status == ReservationStatus.TAMAMLANDI


def test_the_job_closes_only_requests_still_waiting_for_depo(db_session, booked):
    waiting = make_reservation_equipment_request(db_session, booked)
    given = make_reservation_equipment_request(db_session, booked, status="ATANDI")
    finish(db_session, START + HOUR)
    for request in (waiting, given):
        db_session.refresh(request)

    assert waiting.status == EquipmentRequestStatus.IPTAL
    assert given.status == EquipmentRequestStatus.ATANDI


def test_an_unreturned_rental_blocks_the_next_booking(client_as, db_session, court, member):
    racket = make_equipment(db_session, stock_qty=5, min_stock=0)
    make_area_equipment_limit(
        db_session, area_type=AreaType.TENIS, equipment_id=racket.equipment_id
    )

    def book(starts_at: datetime, **extra):
        body = {"facility_id": court.facility_id, "starts_at": to_iso_utc(starts_at), **extra}
        return client_as(user=member).post("/api/v1/reservations", json=body)

    with frozen_time(START - 2 * HOUR):
        rented = book(START, equipment=[{"equipment_id": racket.equipment_id, "quantity": 1}])
        assert rented.status_code == 201, rented.text
        assert rented.json()["equipment"][0]["status"] == "ATANDI"
    with frozen_time(START + timedelta(days=1)):
        assert mark_overdue(db_session) == 1
        refused = book(START + timedelta(days=2))

    assert refused.status_code == 409
    assert refused.json()["error"]["rule"] == "BR-09"


# --- Inside now -------------------------------------------------------------------------------


def test_count_inside_uses_the_last_accepted_scan(db_session, court):
    assert stats.count_inside(db_session) == 0
    enters, leaves, refused = (make_member(db_session) for _ in range(3))

    def log(who, minute: int, **values):
        make_access_log(
            db_session,
            who,
            facility_id=court.facility_id,
            created_at=START + minute * MINUTE,
            **values,
        )

    log(enters, 0)
    log(enters, 5, direction=AccessDirection.CIKIS, result=AccessResult.RED)
    log(leaves, 9, direction=AccessDirection.CIKIS)
    log(leaves, 0)  # written later, happened earlier
    log(refused, 0, result=AccessResult.RED)

    assert stats.count_inside(db_session) == 1


# --- Two gates at once, on real connections ---------------------------------------------------


@pytest.mark.parametrize("same_member", [True, False])
def test_simultaneous_entries(migrated_engine: Engine, same_member: bool):
    """One member is let in once; two members' first entries do not block each other."""
    make_session = sessionmaker(bind=migrated_engine, autoflush=False, expire_on_commit=False)
    now = service.utc_now().replace(microsecond=0)
    with make_session() as session:
        area = make_facility(session, area_type=AreaType.TENIS, qr_enabled=True)
        members = [make_member(session) for _ in range(2)]
        for number, who in enumerate(members):
            starts_at = now - number * MINUTE
            make_reservation(session, area, who, starts_at=starts_at, ends_at=now + HOUR)
        session.commit()
        ids = [who.user_id for who in members]
        persons = [who.person_id for who in members]
        area_id = area.facility_id
    barrier = threading.Barrier(2)
    results: list = []

    def enter(user_id: int) -> None:
        try:
            with make_session() as session:
                session.execute(text("SELECT COUNT(*) FROM access_logs"))  # snapshot, as login does
                barrier.wait(20)
                decision = service.check_in(session, user_id, area_id, QR)
                session.commit()
                results.append(decision.accepted)
        except Exception as error:
            results.append(error)

    threads = [
        threading.Thread(target=enter, args=(ids[0] if same_member else user_id,))
        for user_id in ids
    ]
    try:
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join(20)
        assert sorted(results, key=str) == ([False, True] if same_member else [True, True])
    finally:
        with migrated_engine.begin() as connection:
            for statement, values in (
                ("DELETE FROM notifications WHERE user_id IN :ids", ids),
                ("DELETE FROM access_logs WHERE facility_id IN :ids", [area_id]),
                ("DELETE FROM reservations WHERE facility_id IN :ids", [area_id]),
                ("DELETE FROM facilities WHERE facility_id IN :ids", [area_id]),
                ("DELETE FROM users WHERE user_id IN :ids", ids),
                ("DELETE FROM persons WHERE person_id IN :ids", persons),
            ):
                connection.execute(text(statement), {"ids": tuple(values)})
