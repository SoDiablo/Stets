"""[P3-Hi4] #133 - changing-room fault degree: Küçük keeps the room open, Büyük closes it.

The "postpone the sport area's reservations when no other room is open" part uses P3-Hi3 (#132)
and is not in this file yet.
"""

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName
from app.modules.facilities.facilities import service as facilities
from app.modules.facilities.facilities.models import (
    AreaType,
    Facility,
    FacilityStatus,
    FacilityStatusHistory,
)
from app.modules.facilities.faults.models import FaultReport
from tests.clients import ApiClient
from tests.factories import make_equipment, make_facility, make_member

URL = "/api/v1/faults"


@pytest.fixture
def pool(db_session: Session):
    return make_facility(db_session, name="Havuz", area_type=AreaType.YUZME_HAVUZU)


def room(session: Session, parent, name: str = "Soyunma A", **extra):
    return make_facility(
        session,
        name=name,
        area_type=AreaType.SOYUNMA_ODASI,
        parent_facility_id=parent.facility_id,
        **extra,
    )


def report(client: ApiClient, facility_id: int, degree: str | None = None):
    body = {"facility_id": facility_id, "description": "Duş çalışmıyor", "severity": "ORTA"}
    if degree is not None:
        body["room_fault_degree"] = degree
    return client.post(URL, json=body)


def history(session: Session, facility_id: int) -> list[FacilityStatusHistory]:
    return list(
        session.scalars(
            select(FacilityStatusHistory).where(FacilityStatusHistory.facility_id == facility_id)
        )
    )


def test_small_fault_keeps_the_room_open(teknik_client: ApiClient, db_session: Session, pool):
    changing_room = room(db_session, pool)

    response = report(teknik_client, changing_room.facility_id, "KUCUK")

    assert response.status_code == 201, response.text
    assert response.json()["room_fault_degree"] == "KUCUK"
    db_session.refresh(changing_room)
    assert changing_room.status == FacilityStatus.ACIK
    assert history(db_session, changing_room.facility_id) == []


def test_big_fault_closes_the_room_with_history_and_audit(
    teknik_client: ApiClient, db_session: Session, pool
):
    changing_room = room(db_session, pool)

    response = report(teknik_client, changing_room.facility_id, "BUYUK")

    assert response.status_code == 201, response.text
    fault_id = response.json()["fault_id"]
    db_session.refresh(changing_room)
    assert changing_room.status == FacilityStatus.ARIZALI
    [entry] = history(db_session, changing_room.facility_id)
    assert (entry.old_status, entry.new_status) == (FacilityStatus.ACIK, FacilityStatus.ARIZALI)
    assert entry.reason == f"Büyük arıza bildirildi (arıza #{fault_id}); oda kullanıma kapatıldı."
    assert entry.changed_by == teknik_client.user.user_id
    actions = set(
        db_session.scalars(
            select(AuditLog.action).where(
                AuditLog.entity_id.in_([fault_id, changing_room.facility_id])
            )
        )
    )
    assert {"FAULT_REPORTED", "FACILITY_STATUS_CHANGED"} <= actions
    fault = db_session.get(FaultReport, fault_id)
    assert fault.room_fault_degree == "BUYUK"


def test_big_fault_on_an_already_closed_room_changes_no_status(
    teknik_client: ApiClient, db_session: Session, pool
):
    changing_room = room(db_session, pool, status=FacilityStatus.KAPALI)

    assert report(teknik_client, changing_room.facility_id, "BUYUK").status_code == 201

    db_session.refresh(changing_room)
    assert changing_room.status == FacilityStatus.KAPALI
    assert history(db_session, changing_room.facility_id) == []


def test_closed_room_reopens_only_after_the_fault_is_solved(
    teknik_client: ApiClient, db_session: Session, pool
):
    """BR-12 stays: the room cannot be opened while its fault is open."""
    changing_room = room(db_session, pool)
    report(teknik_client, changing_room.facility_id, "BUYUK")

    response = teknik_client.post(
        f"/api/v1/facilities/{changing_room.facility_id}/status",
        json={"status": "ACIK", "reason": "Onarıldı"},
    )

    assert response.status_code == 409
    assert response.json()["error"]["rule"] == "BR-12"


def test_every_role_that_reports_faults_can_report_a_big_room_fault(
    depo_client: ApiClient, db_session: Session, pool
):
    changing_room = room(db_session, pool)

    assert report(depo_client, changing_room.facility_id, "BUYUK").status_code == 201
    db_session.refresh(changing_room)
    assert changing_room.status == FacilityStatus.ARIZALI


def test_room_fault_needs_a_degree(teknik_client: ApiClient, db_session: Session, pool):
    changing_room = room(db_session, pool)

    response = report(teknik_client, changing_room.facility_id)

    assert response.status_code == 400
    assert response.json()["error"]["details"]["fields"]["room_fault_degree"] == (
        "Soyunma odası arızası için derece seçin: Küçük veya Büyük."
    )
    assert (
        db_session.scalars(
            select(FaultReport).where(FaultReport.facility_id == changing_room.facility_id)
        ).all()
        == []
    )


@pytest.mark.parametrize("area_type", [AreaType.YUZME_HAVUZU, AreaType.DUS, AreaType.ORTAK_ALAN])
def test_degree_is_only_for_changing_rooms(
    teknik_client: ApiClient, db_session: Session, pool, area_type
):
    other = (
        pool
        if area_type == AreaType.YUZME_HAVUZU
        else make_facility(db_session, area_type=area_type, parent_facility_id=pool.facility_id)
    )

    response = report(teknik_client, other.facility_id, "KUCUK")

    assert response.status_code == 400
    assert "room_fault_degree" in response.json()["error"]["details"]["fields"]
    assert report(teknik_client, other.facility_id).status_code == 201  # no degree: fine


def test_unknown_degree_is_rejected(teknik_client: ApiClient, db_session: Session, pool):
    assert report(teknik_client, room(db_session, pool).facility_id, "ORTA").status_code == 400


def test_degree_is_listed_with_the_fault(teknik_client: ApiClient, db_session: Session, pool):
    changing_room = room(db_session, pool)
    report(teknik_client, changing_room.facility_id, "KUCUK")

    items = teknik_client.get(URL, params={"facility_id": changing_room.facility_id}).json()[
        "items"
    ]

    assert [item["room_fault_degree"] for item in items] == ["KUCUK"]


# --- Alternative changing room ---------------------------------------------------------------


def test_alternative_rooms_are_open_rooms_of_the_same_sport_area(db_session: Session, pool):
    closed = room(db_session, pool, name="Soyunma A")
    open_room = room(db_session, pool, name="Soyunma B")
    room(db_session, pool, name="Soyunma C", status=FacilityStatus.ARIZALI)
    make_facility(db_session, area_type=AreaType.DUS, parent_facility_id=pool.facility_id)
    room(db_session, make_facility(db_session, area_type=AreaType.TENIS), name="Kort Soyunma")

    names = [r.name for r in facilities.alternative_changing_rooms(db_session, closed)]

    assert names == [open_room.name]


def test_no_alternative_room(db_session: Session, pool):
    only = room(db_session, pool)

    assert facilities.alternative_changing_rooms(db_session, only) == []


def test_room_without_sport_area_has_no_alternative(db_session: Session):
    orphan = make_facility(db_session, area_type=AreaType.SOYUNMA_ODASI)

    assert facilities.alternative_changing_rooms(db_session, orphan) == []


def test_manual_status_change_still_commits_with_history(
    teknik_client: ApiClient, db_session: Session
):
    """change_status now uses set_status; the manual flow is unchanged."""
    field = make_facility(db_session)

    response = teknik_client.post(
        f"/api/v1/facilities/{field.facility_id}/status",
        json={"status": "KAPALI", "reason": "Sezon sonu"},
    )

    assert response.status_code == 200
    assert db_session.get(Facility, field.facility_id).status == FacilityStatus.KAPALI
    assert len(history(db_session, field.facility_id)) == 1


# --- Alternative rooms shown to the reporter (Kusai, #133 follow-up) -------------------------


def alternatives(response) -> list[str]:
    assert response.status_code == 201, response.text
    return [room["name"] for room in response.json()["alternative_rooms"]]


def test_big_fault_shows_the_open_rooms_of_the_same_sport_area(
    teknik_client: ApiClient, db_session: Session, pool
):
    faulty = room(db_session, pool, name="Soyunma A")
    room(db_session, pool, name="Soyunma C")
    room(db_session, pool, name="Soyunma B")
    room(db_session, pool, name="Soyunma D (kapalı)", status=FacilityStatus.KAPALI)
    room(db_session, pool, name="Soyunma E (arızalı)", status=FacilityStatus.ARIZALI)
    room(db_session, pool, name="Soyunma F (bakımda)", status=FacilityStatus.BAKIMDA)
    make_facility(db_session, area_type=AreaType.DUS, parent_facility_id=pool.facility_id)
    room(db_session, make_facility(db_session, area_type=AreaType.TENIS), name="Kort Soyunma")

    response = report(teknik_client, faulty.facility_id, "BUYUK")

    # Open, same sport area, not the faulty room, changing rooms only, by name.
    assert alternatives(response) == ["Soyunma B", "Soyunma C"]
    assert response.json()["alternative_rooms"][0]["facility_id"] > 0


def test_big_fault_with_one_alternative(teknik_client: ApiClient, db_session: Session, pool):
    faulty = room(db_session, pool, name="Soyunma A")
    room(db_session, pool, name="Soyunma B")

    assert alternatives(report(teknik_client, faulty.facility_id, "BUYUK")) == ["Soyunma B"]


def test_big_fault_without_alternatives(teknik_client: ApiClient, db_session: Session, pool):
    faulty = room(db_session, pool)

    assert alternatives(report(teknik_client, faulty.facility_id, "BUYUK")) == []


def test_small_fault_shows_no_alternatives(teknik_client: ApiClient, db_session: Session, pool):
    faulty = room(db_session, pool, name="Soyunma A")
    room(db_session, pool, name="Soyunma B")

    assert alternatives(report(teknik_client, faulty.facility_id, "KUCUK")) == []


def test_other_faults_show_no_alternatives(teknik_client: ApiClient, db_session: Session, pool):
    room(db_session, pool, name="Soyunma B")
    shower = make_facility(db_session, area_type=AreaType.DUS, parent_facility_id=pool.facility_id)

    assert alternatives(report(teknik_client, pool.facility_id)) == []
    assert alternatives(report(teknik_client, shower.facility_id)) == []
    unit = make_equipment(db_session, stock_qty=5)
    equipment_fault = teknik_client.post(
        URL,
        json={
            "equipment_id": unit.equipment_id,
            "affected_qty": 1,
            "description": "Kırık",
            "severity": "ORTA",
        },
    )
    assert alternatives(equipment_fault) == []


def test_alternatives_only_in_the_create_answer(
    teknik_client: ApiClient, db_session: Session, pool
):
    faulty = room(db_session, pool, name="Soyunma A")
    room(db_session, pool, name="Soyunma B")
    fault_id = report(teknik_client, faulty.facility_id, "BUYUK").json()["fault_id"]

    detail = teknik_client.get(f"{URL}/{fault_id}").json()

    assert detail["alternative_rooms"] == []


def test_every_staff_role_sees_alternatives_and_members_cannot_report(
    client_as, db_session: Session, pool
):
    depo = client_as(RoleName.DEPO_SORUMLUSU)
    faulty = room(db_session, pool, name="Soyunma A")
    room(db_session, pool, name="Soyunma B")

    assert alternatives(report(depo, faulty.facility_id, "BUYUK")) == ["Soyunma B"]
    member = client_as(user=make_member(db_session))
    assert report(member, faulty.facility_id, "BUYUK").status_code == 403
