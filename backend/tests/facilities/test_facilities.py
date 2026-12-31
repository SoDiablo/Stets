"""[F1] #17 - facility management: list, create, edit, status (M2-HIL-01).

Acceptance tests AT-FR-23 … AT-FR-26, AT-BR-12 and the facility part of AT-BR-17
(traceability matrix). Reopening rules for BR-12 follow team policy D-13.
"""

from datetime import UTC, datetime, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import AuditLog, RoleName
from app.core.time import frozen_time, today_local
from app.modules.facilities.facilities import service
from app.modules.facilities.facilities.models import (
    Facility,
    FacilityStatus,
    FacilityStatusHistory,
)
from app.modules.facilities.faults.models import FaultStatus
from tests.clients import ApiClient
from tests.factories import (
    STAFF_ROLES,
    make_facility,
    make_fault_report,
    make_maintenance_plan,
    make_maintenance_record,
)

URL = "/api/v1/facilities"
NEW_FIELD = {
    "name": "Ana Saha",
    "facility_type": "Futbol Sahası",
    "area_type": "HALI_SAHA",
    "surface_type": "Doğal Çim",
    "location": "Kuzey Blok",
    "capacity": 22,
}


def audit_rows(session: Session, action: str, facility_id: int) -> list[AuditLog]:
    return list(
        session.scalars(
            select(AuditLog).where(
                AuditLog.action == action,
                AuditLog.entity_type == "facility",
                AuditLog.entity_id == facility_id,
            )
        )
    )


def history_rows(session: Session, facility_id: int) -> list[FacilityStatusHistory]:
    return list(
        session.scalars(
            select(FacilityStatusHistory)
            .where(FacilityStatusHistory.facility_id == facility_id)
            .order_by(FacilityStatusHistory.history_id)
        )
    )


def change(client: ApiClient, facility_id: int, status: str, reason: str | None = "Gerekçe"):
    body = {"status": status} if reason is None else {"status": status, "reason": reason}
    return client.post(f"{URL}/{facility_id}/status", json=body)


# --- FR-23, BR-17: define and edit (Yönetici only) ---------------------------------------------


def test_at_fr_23_yonetici_creates_a_facility_with_all_fields(
    yonetici_client: ApiClient, db_session: Session
):
    response = yonetici_client.post(URL, json=NEW_FIELD)

    assert response.status_code == 201
    body = response.json()
    assert {key: body[key] for key in NEW_FIELD} == NEW_FIELD
    assert body["status"] == "ACIK"
    stored = db_session.get(Facility, body["facility_id"])
    assert stored is not None and stored.status == FacilityStatus.ACIK
    [entry] = audit_rows(db_session, "FACILITY_CREATED", body["facility_id"])
    assert entry.user_id == yonetici_client.user.user_id


def test_optional_fields_may_be_left_out_and_text_is_tidied(yonetici_client: ApiClient):
    response = yonetici_client.post(
        URL,
        json={
            "name": "  Spor   Salonu ",
            "facility_type": "Kapalı Salon",
            "area_type": "BASKETBOL",
            "location": "  ",
        },
    )

    assert response.status_code == 201
    body = response.json()
    assert body["name"] == "Spor Salonu"
    assert (body["surface_type"], body["location"], body["capacity"]) == (None, None, None)


@pytest.mark.parametrize("role", [RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL])
def test_at_br_17_only_yonetici_creates_or_edits_facilities(client_as, role: RoleName, db_session):
    other = client_as(role)
    facility = make_facility(db_session)

    assert other.post(URL, json=NEW_FIELD).status_code == 403
    assert other.patch(f"{URL}/{facility.facility_id}", json={"capacity": 5}).status_code == 403


def test_duplicate_name_is_a_conflict_ignoring_turkish_case(
    yonetici_client: ApiClient, db_session: Session
):
    make_facility(db_session, name="İç Saha")

    response = yonetici_client.post(URL, json={**NEW_FIELD, "name": "iç saha"})

    assert response.status_code == 409
    error = response.json()["error"]
    assert error["code"] == "CONFLICT"
    assert error["details"]["fields"]["name"] == "Bu adla kayıtlı bir saha zaten var."


@pytest.mark.parametrize(
    ("change_fields", "field"),
    [
        ({"capacity": 0}, "capacity"),
        ({"capacity": -3}, "capacity"),
        ({"name": "   "}, "name"),
        ({"facility_type": ""}, "facility_type"),
        ({"status": "BAKIMDA"}, "status"),  # the status changes only with a reason (FR-25)
    ],
)
def test_invalid_facility_is_rejected(yonetici_client: ApiClient, change_fields, field):
    response = yonetici_client.post(URL, json={**NEW_FIELD, **change_fields})

    assert response.status_code == 400
    assert field in response.json()["error"]["details"]["fields"]


# --- #51: a capacity that does not fit the INT column is a 400, not a 500 -----------------------

INT_MAX = 2_147_483_647  # facilities.capacity is a MySQL INT


@pytest.mark.parametrize("capacity", [99_999_999_999, INT_MAX + 1])
def test_too_large_capacity_is_400_on_create(
    capacity: int, yonetici_client: ApiClient, db_session: Session
):
    response = yonetici_client.post(URL, json={**NEW_FIELD, "capacity": capacity})

    assert response.status_code == 400, response.text
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    assert "capacity" in response.json()["error"]["details"]["fields"]
    assert db_session.scalar(select(Facility).where(Facility.name == NEW_FIELD["name"])) is None


def test_too_large_capacity_is_400_on_edit(yonetici_client: ApiClient, db_session: Session):
    facility = make_facility(db_session, capacity=22)

    response = yonetici_client.patch(
        f"{URL}/{facility.facility_id}", json={"capacity": 99_999_999_999}
    )

    assert response.status_code == 400, response.text
    assert "capacity" in response.json()["error"]["details"]["fields"]
    db_session.refresh(facility)
    assert facility.capacity == 22


def test_the_largest_storable_capacity_is_accepted(yonetici_client: ApiClient):
    response = yonetici_client.post(URL, json={**NEW_FIELD, "capacity": INT_MAX})

    assert response.status_code == 201, response.text
    assert response.json()["capacity"] == INT_MAX


def test_yonetici_edits_only_the_fields_sent(yonetici_client: ApiClient, db_session: Session):
    facility = make_facility(db_session, name="Yan Saha", capacity=14, location="Güney")

    response = yonetici_client.patch(
        f"{URL}/{facility.facility_id}", json={"capacity": 16, "location": None}
    )

    assert response.status_code == 200
    body = response.json()
    assert (body["name"], body["capacity"], body["location"]) == ("Yan Saha", 16, None)
    [entry] = audit_rows(db_session, "FACILITY_UPDATED", facility.facility_id)
    assert entry.details == {
        "capacity": {"old": 14, "new": 16},
        "location": {"old": "Güney", "new": None},
    }


def test_edit_cannot_take_another_facilitys_name_or_clear_the_name(
    yonetici_client: ApiClient, db_session: Session
):
    make_facility(db_session, name="Ana Saha")
    facility = make_facility(db_session, name="Yan Saha")
    url = f"{URL}/{facility.facility_id}"

    assert yonetici_client.patch(url, json={"name": "ANA SAHA"}).status_code == 409
    assert yonetici_client.patch(url, json={"name": None}).status_code == 400
    # Keeping its own name is not a conflict.
    assert yonetici_client.patch(url, json={"name": "Yan Saha"}).status_code == 200


def test_edit_does_not_change_the_status(yonetici_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    response = yonetici_client.patch(f"{URL}/{facility.facility_id}", json={"status": "KAPALI"})

    assert response.status_code == 400
    assert db_session.get(Facility, facility.facility_id).status == FacilityStatus.ACIK


def test_unknown_facility_is_404(yonetici_client: ApiClient):
    assert yonetici_client.get(f"{URL}/999999").status_code == 404
    assert yonetici_client.patch(f"{URL}/999999", json={"capacity": 3}).status_code == 404
    assert change(yonetici_client, 999999, "KAPALI").status_code == 404
    assert yonetici_client.get(f"{URL}/999999/status-history").status_code == 404


def test_facility_endpoints_need_a_session(client: ApiClient):
    assert client.get(URL).status_code == 401
    assert client.post(URL, json=NEW_FIELD).status_code == 401


# --- FR-24, FR-26: list, statuses, availability -----------------------------------------------


@pytest.mark.parametrize("role_client", STAFF_ROLES, indirect=True)
def test_at_fr_24_every_staff_role_sees_the_four_statuses(
    role_client: ApiClient, db_session: Session
):
    created = {
        status: make_facility(db_session, name=f"Durum {status.value}", status=status)
        for status in FacilityStatus
    }

    response = role_client.get(URL, params={"q": "Durum", "page_size": 100})

    assert response.status_code == 200
    statuses = {item["name"]: item["status"] for item in response.json()["items"]}
    assert statuses == {facility.name: status.value for status, facility in created.items()}


def test_at_fr_26_available_list_has_only_open_facilities(
    teknik_client: ApiClient, db_session: Session
):
    open_one = make_facility(db_session, name="Uygun Saha")
    for status in (FacilityStatus.BAKIMDA, FacilityStatus.ARIZALI, FacilityStatus.KAPALI):
        make_facility(db_session, name=f"Uygun Değil {status.value}", status=status)

    response = teknik_client.get(URL, params={"available_only": "true", "page_size": 100})

    names = [item["name"] for item in response.json()["items"]]
    assert open_one.name in names
    assert not [name for name in names if name.startswith("Uygun Değil")]
    assert {item["status"] for item in response.json()["items"]} == {"ACIK"}


def test_list_available_service_function(db_session: Session):
    open_one = make_facility(db_session, name="Servis Açık")
    make_facility(db_session, name="Servis Bakımda", status=FacilityStatus.BAKIMDA)

    names = [facility.name for facility in service.list_available(db_session)]

    assert open_one.name in names
    assert "Servis Bakımda" not in names


def test_list_filters_by_status_and_type_and_searches_turkish_case(
    depo_client: ApiClient, db_session: Session
):
    make_facility(db_session, name="Işıklı Kort", facility_type="Tenis Kortu")
    make_facility(db_session, name="Işıklı Salon", facility_type="Kapalı Salon")
    make_facility(
        db_session, name="Işıklı Kapalı Kort", facility_type="Tenis Kortu", status="KAPALI"
    )

    search = depo_client.get(URL, params={"q": "ışıklı"}).json()
    by_type = depo_client.get(URL, params={"q": "ışıklı", "facility_type": "Tenis Kortu"}).json()
    by_status = depo_client.get(URL, params={"q": "IŞIKLI", "status": "KAPALI"}).json()

    assert search["total"] == 3
    assert sorted(item["name"] for item in by_type["items"]) == [
        "Işıklı Kapalı Kort",
        "Işıklı Kort",
    ]
    assert [item["name"] for item in by_status["items"]] == ["Işıklı Kapalı Kort"]


def test_list_is_paginated_and_sorted(yonetici_client: ApiClient, db_session: Session):
    for name, capacity in (("Sıra B", 10), ("Sıra A", 30), ("Sıra C", 20)):
        make_facility(db_session, name=name, capacity=capacity)

    by_name = yonetici_client.get(URL, params={"q": "Sıra", "page_size": 2}).json()
    by_capacity = yonetici_client.get(URL, params={"q": "Sıra", "sort": "-capacity"}).json()

    assert (by_name["total"], by_name["page_size"]) == (3, 2)
    assert [item["name"] for item in by_name["items"]] == ["Sıra A", "Sıra B"]
    assert [item["capacity"] for item in by_capacity["items"]] == [30, 20, 10]
    assert yonetici_client.get(URL, params={"sort": "location"}).status_code == 400


def test_detail_has_maintenance_dates_and_open_fault_count(
    depo_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)
    today = today_local()
    make_maintenance_record(db_session, facility, maintenance_date=today - timedelta(days=9))
    make_maintenance_record(db_session, facility, maintenance_date=today - timedelta(days=2))
    make_maintenance_plan(db_session, facility, next_date=today + timedelta(days=5))
    make_maintenance_plan(db_session, facility, next_date=today + timedelta(days=3))
    make_maintenance_plan(
        db_session, facility, next_date=today + timedelta(days=1), is_active=False
    )
    make_fault_report(db_session, facility_id=facility.facility_id)
    make_fault_report(db_session, facility_id=facility.facility_id, status=FaultStatus.ONARIMDA)
    make_fault_report(db_session, facility_id=facility.facility_id, status=FaultStatus.COZULDU)

    body = depo_client.get(f"{URL}/{facility.facility_id}").json()

    assert body["name"] == facility.name
    assert body["last_maintenance_date"] == (today - timedelta(days=2)).isoformat()
    assert body["next_maintenance_date"] == (today + timedelta(days=3)).isoformat()
    assert body["open_fault_count"] == 2


def test_detail_of_a_new_facility_has_no_dates(depo_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    body = depo_client.get(f"{URL}/{facility.facility_id}").json()

    assert (body["last_maintenance_date"], body["next_maintenance_date"]) == (None, None)
    assert body["open_fault_count"] == 0


# --- FR-25: status change with reason and history ----------------------------------------------


@pytest.mark.parametrize("role", [RoleName.YONETICI, RoleName.TEKNIK_PERSONEL])
def test_at_fr_25_status_change_writes_history_and_audit(
    client_as, role: RoleName, db_session: Session
):
    changer = client_as(role)
    facility = make_facility(db_session)
    moment = datetime(2026, 11, 3, 9, 15, tzinfo=UTC)

    with frozen_time(moment):
        response = change(changer, facility.facility_id, "KAPALI", "  Kış dönemi  ")

    assert response.status_code == 200
    assert response.json()["status"] == "KAPALI"
    [entry] = history_rows(db_session, facility.facility_id)
    assert (entry.old_status, entry.new_status) == (FacilityStatus.ACIK, FacilityStatus.KAPALI)
    assert entry.reason == "Kış dönemi"
    assert entry.changed_by == changer.user.user_id
    assert entry.changed_at == moment.replace(tzinfo=None)
    [audit] = audit_rows(db_session, "FACILITY_STATUS_CHANGED", facility.facility_id)
    assert audit.details == {"old": "ACIK", "new": "KAPALI", "reason": "Kış dönemi"}


@pytest.mark.parametrize("reason", [None, "", "   "])
def test_at_fr_25_status_change_without_reason_is_400(
    teknik_client: ApiClient, db_session: Session, reason
):
    facility = make_facility(db_session)

    response = change(teknik_client, facility.facility_id, "BAKIMDA", reason)

    assert response.status_code == 400
    assert "reason" in response.json()["error"]["details"]["fields"]
    assert db_session.get(Facility, facility.facility_id).status == FacilityStatus.ACIK
    assert history_rows(db_session, facility.facility_id) == []


def test_at_fr_25_depo_sorumlusu_cannot_change_status(depo_client: ApiClient, db_session):
    facility = make_facility(db_session)

    assert change(depo_client, facility.facility_id, "KAPALI").status_code == 403


def test_status_change_to_the_same_status_or_an_unknown_one_is_400(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)

    same = change(teknik_client, facility.facility_id, "ACIK")
    unknown = change(teknik_client, facility.facility_id, "SILINDI")

    assert same.status_code == 400
    assert same.json()["error"]["details"]["fields"] == {"status": "Saha zaten bu durumda."}
    assert unknown.status_code == 400
    assert history_rows(db_session, facility.facility_id) == []


def test_status_history_lists_every_change_newest_first(
    teknik_client: ApiClient, depo_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)
    for minute, (status, reason) in enumerate(
        (("KAPALI", "Kış dönemi"), ("ACIK", "Sezon açıldı"), ("ARIZALI", "Kale direği kırık"))
    ):
        with frozen_time(datetime(2026, 11, 3, 9, minute, tzinfo=UTC)):
            assert change(teknik_client, facility.facility_id, status, reason).status_code == 200

    response = depo_client.get(f"{URL}/{facility.facility_id}/status-history")

    assert response.status_code == 200
    body = response.json()
    assert body["total"] == 3
    assert [(row["old_status"], row["new_status"]) for row in body["items"]] == [
        ("ACIK", "ARIZALI"),
        ("KAPALI", "ACIK"),
        ("ACIK", "KAPALI"),
    ]
    newest = body["items"][0]
    assert newest["reason"] == "Kale direği kırık"
    assert newest["changed_by"] == teknik_client.user.user_id
    assert newest["changed_by_name"] == teknik_client.user.full_name
    assert newest["changed_at"] == "2026-11-03T09:02:00Z"


# --- BR-12 (D-13): reopening a facility --------------------------------------------------------


def test_at_br_12_faulty_facility_with_open_fault_cannot_be_opened(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)
    faulty = change(teknik_client, facility.facility_id, "ARIZALI", "Kale direği kırık")
    assert faulty.status_code == 200
    fault = make_fault_report(db_session, facility_id=facility.facility_id)

    for open_status in (FaultStatus.ACIK, FaultStatus.INCELEMEDE, FaultStatus.ONARIMDA):
        fault.status = open_status
        db_session.flush()
        blocked = change(teknik_client, facility.facility_id, "ACIK", "Onarıldı")
        assert blocked.status_code == 409
        assert blocked.json()["error"]["rule"] == "BR-12"

    fault.status = FaultStatus.COZULDU
    db_session.flush()
    reopened = change(teknik_client, facility.facility_id, "ACIK", "Onarıldı")

    assert reopened.status_code == 200
    assert reopened.json()["status"] == "ACIK"
    assert [row.new_status for row in history_rows(db_session, facility.facility_id)] == [
        FacilityStatus.ARIZALI,
        FacilityStatus.ACIK,
    ]


def test_br_12_a_scrapped_fault_no_longer_blocks(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session, status=FacilityStatus.ARIZALI)
    make_fault_report(db_session, facility_id=facility.facility_id, status=FaultStatus.HURDA)

    assert change(teknik_client, facility.facility_id, "ACIK", "Onarıldı").status_code == 200


def test_br_12_faults_of_other_facilities_do_not_block(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session, status=FacilityStatus.ARIZALI)
    make_fault_report(db_session, facility_id=make_facility(db_session).facility_id)

    assert change(teknik_client, facility.facility_id, "ACIK", "Onarıldı").status_code == 200


def test_at_br_12_facility_in_maintenance_opens_only_after_a_record(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)
    today = today_local()
    make_maintenance_record(db_session, facility, maintenance_date=today - timedelta(days=1))
    assert change(teknik_client, facility.facility_id, "BAKIMDA", "Çim ekimi").status_code == 200

    blocked = change(teknik_client, facility.facility_id, "ACIK", "Bakım bitti")
    assert blocked.status_code == 409
    assert blocked.json()["error"]["rule"] == "BR-12"
    assert blocked.json()["error"]["details"] == {"maintenance_since": today.isoformat()}

    make_maintenance_record(db_session, facility, maintenance_date=today)
    assert change(teknik_client, facility.facility_id, "ACIK", "Bakım bitti").status_code == 200


def test_br_12_other_facilitys_maintenance_does_not_open_it(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)
    assert change(teknik_client, facility.facility_id, "BAKIMDA", "Çim ekimi").status_code == 200
    make_maintenance_record(db_session, make_facility(db_session))

    assert change(teknik_client, facility.facility_id, "ACIK", "Bakım bitti").status_code == 409


def test_br_12_only_guards_the_way_to_acik(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session, status=FacilityStatus.ARIZALI)
    make_fault_report(db_session, facility_id=facility.facility_id)

    # Closing or moving to maintenance is allowed with an open fault.
    assert change(teknik_client, facility.facility_id, "KAPALI", "Sezon sonu").status_code == 200


def test_rejected_reopening_leaves_no_trace(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session, status=FacilityStatus.ARIZALI)
    make_fault_report(db_session, facility_id=facility.facility_id)

    assert change(teknik_client, facility.facility_id, "ACIK", "Onarıldı").status_code == 409

    assert db_session.get(Facility, facility.facility_id).status == FacilityStatus.ARIZALI
    assert history_rows(db_session, facility.facility_id) == []
    assert audit_rows(db_session, "FACILITY_STATUS_CHANGED", facility.facility_id) == []


# --- BR-12 on every change to ACIK, whatever the current status (#50) --------------------------


def statuses(session: Session, facility_id: int) -> list[FacilityStatus]:
    return [row.new_status for row in history_rows(session, facility_id)]


def test_br_12_maintenance_bypass_via_kapali_is_blocked(
    teknik_client: ApiClient, db_session: Session
):
    """#50: BAKIMDA → KAPALI → ACIK without a maintenance record is refused."""
    facility = make_facility(db_session)
    today = today_local()
    # A record from before the maintenance started does not count.
    make_maintenance_record(db_session, facility, maintenance_date=today - timedelta(days=1))
    assert change(teknik_client, facility.facility_id, "BAKIMDA", "Çim ekimi").status_code == 200
    assert change(teknik_client, facility.facility_id, "KAPALI", "Kış dönemi").status_code == 200

    blocked = change(teknik_client, facility.facility_id, "ACIK", "Sezon açılışı")

    assert blocked.status_code == 409
    assert blocked.json()["error"]["rule"] == "BR-12"
    assert blocked.json()["error"]["details"] == {"maintenance_since": today.isoformat()}
    assert db_session.get(Facility, facility.facility_id).status == FacilityStatus.KAPALI
    assert statuses(db_session, facility.facility_id) == [
        FacilityStatus.BAKIMDA,
        FacilityStatus.KAPALI,
    ]


def test_br_12_kapali_reopens_after_the_maintenance_record(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)
    assert change(teknik_client, facility.facility_id, "BAKIMDA", "Çim ekimi").status_code == 200
    assert change(teknik_client, facility.facility_id, "KAPALI", "Kış dönemi").status_code == 200
    make_maintenance_record(db_session, facility, maintenance_date=today_local())

    reopened = change(teknik_client, facility.facility_id, "ACIK", "Sezon açılışı")

    assert reopened.status_code == 200, reopened.text
    assert reopened.json()["status"] == "ACIK"


def test_br_12_fault_bypass_via_kapali_is_blocked(teknik_client: ApiClient, db_session: Session):
    """#50: ARIZALI with an open fault → KAPALI → ACIK is refused."""
    facility = make_facility(db_session)
    assert change(teknik_client, facility.facility_id, "ARIZALI", "Direk kırık").status_code == 200
    make_fault_report(db_session, facility_id=facility.facility_id)
    assert change(teknik_client, facility.facility_id, "KAPALI", "Kış dönemi").status_code == 200

    blocked = change(teknik_client, facility.facility_id, "ACIK", "Sezon açılışı")

    assert blocked.status_code == 409
    assert blocked.json()["error"]["rule"] == "BR-12"
    assert blocked.json()["error"]["details"] == {"open_faults": 1}
    assert db_session.get(Facility, facility.facility_id).status == FacilityStatus.KAPALI


def test_br_12_kapali_reopens_after_the_fault_is_resolved(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)
    assert change(teknik_client, facility.facility_id, "ARIZALI", "Direk kırık").status_code == 200
    fault = make_fault_report(db_session, facility_id=facility.facility_id)
    assert change(teknik_client, facility.facility_id, "KAPALI", "Kış dönemi").status_code == 200

    fault.status = FaultStatus.COZULDU
    db_session.flush()
    reopened = change(teknik_client, facility.facility_id, "ACIK", "Sezon açılışı")

    assert reopened.status_code == 200, reopened.text


def test_br_12_an_open_fault_blocks_reopening_from_bakimda(
    teknik_client: ApiClient, db_session: Session
):
    """The fault rule now applies whatever the current status, e.g. BAKIMDA with a record."""
    facility = make_facility(db_session)
    assert change(teknik_client, facility.facility_id, "BAKIMDA", "Çim ekimi").status_code == 200
    make_maintenance_record(db_session, facility, maintenance_date=today_local())
    make_fault_report(db_session, facility_id=facility.facility_id)

    blocked = change(teknik_client, facility.facility_id, "ACIK", "Bakım bitti")

    assert blocked.status_code == 409
    assert blocked.json()["error"]["details"] == {"open_faults": 1}


def test_br_12_a_facility_never_in_maintenance_reopens_normally(
    teknik_client: ApiClient, db_session: Session
):
    """Ordinary closing (e.g. winter) is not blocked: never BAKIMDA, no open fault."""
    facility = make_facility(db_session)
    make_fault_report(  # a resolved fault does not count
        db_session, facility_id=facility.facility_id, status=FaultStatus.COZULDU
    )
    assert change(teknik_client, facility.facility_id, "KAPALI", "Kış dönemi").status_code == 200

    reopened = change(teknik_client, facility.facility_id, "ACIK", "Sezon açılışı")

    assert reopened.status_code == 200, reopened.text
    assert statuses(db_session, facility.facility_id) == [
        FacilityStatus.KAPALI,
        FacilityStatus.ACIK,
    ]


def test_br_12_an_earlier_maintenance_cycle_does_not_block(
    teknik_client: ApiClient, db_session: Session
):
    """Only the last entry into BAKIMDA counts: a finished cycle never blocks later reopening."""
    facility = make_facility(db_session)
    assert change(teknik_client, facility.facility_id, "BAKIMDA", "Çim ekimi").status_code == 200
    make_maintenance_record(db_session, facility, maintenance_date=today_local())
    assert change(teknik_client, facility.facility_id, "ACIK", "Bakım bitti").status_code == 200
    assert change(teknik_client, facility.facility_id, "KAPALI", "Kış dönemi").status_code == 200

    reopened = change(teknik_client, facility.facility_id, "ACIK", "Sezon açılışı")

    assert reopened.status_code == 200, reopened.text
