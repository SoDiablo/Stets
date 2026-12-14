"""[F3] #19 - maintenance records and history (M2-HIL-03), and facilities.stats().

Acceptance tests AT-FR-29, AT-FR-31, AT-FR-32, AT-BR-13 and AT-BR-15 for records (traceability
matrix), plus the dashboard counts from issue #19 compared with direct SQL counts.

Equipment records (FR-32) read the unit through Lina's real inventory.get_equipment
(integration-map §2); only serial-numbered (SERINO) units are accepted.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import AlertStatus, AlertType, AuditLog
from app.core.time import today_local
from app.modules.facilities.faults.models import FaultReport, FaultStatus
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceRecord
from app.modules.facilities.stats import stats
from app.modules.inventory.models import TrackType
from tests.clients import ApiClient
from tests.factories import (
    make_alert,
    make_equipment,
    make_facility,
    make_fault_report,
    make_maintenance_plan,
    make_maintenance_record,
)

URL = "/api/v1/maintenance-records"


def record_body(**fields) -> dict:
    body = {
        "maintenance_type": "BICME",
        "maintenance_date": today_local().isoformat(),
        "materials_used": "Benzin 2 L",
        "duration_min": 90,
        "notes": "Kale önleri dahil biçildi.",
    }
    body.update(fields)
    return {key: value for key, value in body.items() if value is not None}


def field_errors(response) -> dict[str, str]:
    assert response.status_code == 400, response.text
    return response.json()["error"]["details"]["fields"]


# --- FR-29: record with all fields; plan dates; alerts ------------------------------------------


def test_at_fr_29_record_is_stored_with_all_fields(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)

    response = teknik_client.post(URL, json=record_body(facility_id=field.facility_id))

    assert response.status_code == 201, response.text
    record = response.json()["record"]
    assert response.json()["plan"] is None
    assert record["facility_name"] == field.name
    assert record["performed_by"] == teknik_client.user.user_id
    assert record["performed_by_name"] == teknik_client.user.full_name
    stored = db_session.get(MaintenanceRecord, record["record_id"])
    assert stored is not None
    assert (stored.maintenance_type, stored.maintenance_date) == ("BICME", today_local())
    assert (stored.materials_used, stored.duration_min) == ("Benzin 2 L", 90)
    assert stored.notes == "Kale önleri dahil biçildi."


def test_at_fr_29_plan_dates_move_forward(teknik_client: ApiClient, db_session: Session):
    """SRS §8.3: last date = record date, next date = last date + period; the response says it."""
    field = make_facility(db_session)
    plan = make_maintenance_plan(
        db_session, field, period_days=21, last_date=date(2026, 10, 4), next_date=date(2026, 10, 25)
    )

    response = teknik_client.post(
        URL,
        json=record_body(
            plan_id=plan.plan_id,
            facility_id=field.facility_id,
            maintenance_type="GUBRELEME",
            maintenance_date="2026-10-25",
        ),
    )

    assert response.status_code == 201, response.text
    assert response.json()["plan"]["last_date"] == "2026-10-25"
    assert response.json()["plan"]["next_date"] == "2026-11-15"  # AT-FR-28 example
    db_session.refresh(plan)
    assert (plan.last_date, plan.next_date) == (date(2026, 10, 25), date(2026, 11, 15))


def test_at_fr_29_open_maintenance_alerts_of_the_plan_are_resolved(
    teknik_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    plan = make_maintenance_plan(db_session, field, next_date=today_local() - timedelta(days=1))
    other = make_maintenance_plan(db_session, field, next_date=today_local() - timedelta(days=1))
    overdue = make_alert(db_session, AlertType.BAKIM_GECIKTI, plan_id=plan.plan_id)
    upcoming = make_alert(
        db_session, AlertType.BAKIM_YAKLASIYOR, plan_id=plan.plan_id, status=AlertStatus.OKUNDU
    )
    untouched = make_alert(db_session, AlertType.BAKIM_GECIKTI, plan_id=other.plan_id)

    teknik_client.post(URL, json=record_body(plan_id=plan.plan_id, facility_id=field.facility_id))

    for alert in (overdue, upcoming, untouched):
        db_session.refresh(alert)
    assert overdue.status == AlertStatus.COZULDU
    assert upcoming.status == AlertStatus.COZULDU
    assert untouched.status == AlertStatus.ACIK


def test_a_back_dated_record_does_not_move_the_plan_back(
    teknik_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    plan = make_maintenance_plan(
        db_session, field, period_days=7, last_date=date(2026, 12, 10), next_date=date(2026, 12, 17)
    )

    response = teknik_client.post(
        URL,
        json=record_body(
            plan_id=plan.plan_id, facility_id=field.facility_id, maintenance_date="2026-12-01"
        ),
    )

    assert response.status_code == 201, response.text
    assert response.json()["plan"]["next_date"] == "2026-12-17"


def test_recording_is_audited(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    plan = make_maintenance_plan(db_session, field, period_days=7, last_date=None)

    record = teknik_client.post(
        URL, json=record_body(plan_id=plan.plan_id, facility_id=field.facility_id)
    ).json()["record"]

    entry = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "MAINTENANCE_RECORDED", AuditLog.entity_id == record["record_id"]
        )
    )
    assert entry is not None and entry.entity_type == "maintenance_record"
    assert entry.details["plan_id"] == plan.plan_id
    assert entry.details["next_date"] == (today_local() + timedelta(days=7)).isoformat()


def test_plan_of_another_facility_is_400(teknik_client: ApiClient, db_session: Session):
    plan = make_maintenance_plan(db_session)
    other_field = make_facility(db_session)

    response = teknik_client.post(
        URL, json=record_body(plan_id=plan.plan_id, facility_id=other_field.facility_id)
    )

    assert "bu sahaya ait değil" in field_errors(response)["plan_id"]


def test_unknown_plan_or_facility_is_404(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)

    no_plan = teknik_client.post(
        URL, json=record_body(plan_id=999_999, facility_id=field.facility_id)
    )
    no_field = teknik_client.post(URL, json=record_body(facility_id=999_999))

    assert no_plan.status_code == 404
    assert no_field.status_code == 404


@pytest.mark.parametrize("role_fixture", ["yonetici_client", "depo_client"])
def test_only_teknik_personel_records_maintenance(
    role_fixture: str, request: pytest.FixtureRequest, db_session: Session
):
    api: ApiClient = request.getfixturevalue(role_fixture)
    field = make_facility(db_session)

    assert api.post(URL, json=record_body(facility_id=field.facility_id)).status_code == 403


@pytest.mark.parametrize(
    ("field_name", "value"), [("duration_min", 0), ("duration_min", -5), ("maintenance_type", " ")]
)
def test_invalid_fields_are_400(
    field_name: str, value, teknik_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)

    response = teknik_client.post(
        URL, json=record_body(facility_id=field.facility_id, **{field_name: value})
    )

    assert field_name in field_errors(response)


# --- BR-13: date and exactly one target --------------------------------------------------------


def test_at_br_13_future_date_is_400(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    tomorrow = (today_local() + timedelta(days=1)).isoformat()

    response = teknik_client.post(
        URL, json=record_body(facility_id=field.facility_id, maintenance_date=tomorrow)
    )

    assert field_errors(response)["maintenance_date"] == "Bakım tarihi gelecekte olamaz."
    assert db_session.scalar(select(func.count()).select_from(MaintenanceRecord)) == 0


def test_at_br_13_today_is_allowed(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)

    response = teknik_client.post(URL, json=record_body(facility_id=field.facility_id))

    assert response.status_code == 201


def test_at_br_13_no_target_is_400(teknik_client: ApiClient):
    errors = field_errors(teknik_client.post(URL, json=record_body()))

    assert "facility_id" in errors and "equipment_id" in errors


def test_at_br_13_both_targets_is_400(teknik_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    unit = make_equipment(db_session, serial=True)

    response = teknik_client.post(
        URL, json=record_body(facility_id=field.facility_id, equipment_id=unit.equipment_id)
    )

    assert "bir sahaya veya bir ekipmana" in field_errors(response)["facility_id"]


# --- FR-32: other facilities and serial-numbered equipment ---------------------------------------


def test_at_fr_32_record_on_a_serial_numbered_unit(teknik_client: ApiClient, db_session: Session):
    unit = make_equipment(db_session, serial=True, name="Çim Biçme Motoru")

    response = teknik_client.post(
        URL,
        json=record_body(
            equipment_id=unit.equipment_id, maintenance_type="Onarım", materials_used="Bıçak seti"
        ),
    )
    history = teknik_client.get(URL, params={"equipment_id": unit.equipment_id})

    assert response.status_code == 201, response.text
    record = response.json()["record"]
    assert (record["equipment_name"], record["serial_no"]) == ("Çim Biçme Motoru", unit.serial_no)
    assert record["facility_id"] is None
    assert [item["record_id"] for item in history.json()["items"]] == [record["record_id"]]
    assert history.json()["items"][0]["maintenance_type"] == "Onarım"


def test_unknown_equipment_is_404(teknik_client: ApiClient):
    response = teknik_client.post(URL, json=record_body(equipment_id=999_999))

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"


def test_at_fr_32_counted_product_is_400(teknik_client: ApiClient, db_session: Session):
    """FR-32: only serial-numbered units get maintenance records; a SAYIMLI product is refused."""
    counted = make_equipment(db_session, stock_qty=5)
    assert counted.track_type == TrackType.SAYIMLI

    response = teknik_client.post(
        URL, json=record_body(equipment_id=counted.equipment_id, maintenance_type="Onarım")
    )

    assert "seri numaralı" in field_errors(response)["equipment_id"]
    saved = select(func.count()).select_from(MaintenanceRecord)
    assert (
        db_session.scalar(saved.where(MaintenanceRecord.equipment_id == counted.equipment_id)) == 0
    )
    audited = (
        select(func.count()).select_from(AuditLog).where(AuditLog.action == "MAINTENANCE_RECORDED")
    )
    assert db_session.scalar(audited) == 0


def test_at_fr_32_record_on_a_non_field_facility(teknik_client: ApiClient, db_session: Session):
    hall = make_facility(db_session, name="Spor Salonu", facility_type="Kapalı Salon")

    response = teknik_client.post(
        URL, json=record_body(facility_id=hall.facility_id, maintenance_type="Zemin cilası")
    )
    history = teknik_client.get(URL, params={"facility_id": hall.facility_id})

    assert response.status_code == 201, response.text
    assert [item["facility_name"] for item in history.json()["items"]] == ["Spor Salonu"]


def test_a_plan_cannot_be_used_for_an_equipment_record(
    teknik_client: ApiClient, db_session: Session
):
    plan = make_maintenance_plan(db_session)
    unit = make_equipment(db_session, serial=True)

    response = teknik_client.post(
        URL, json=record_body(plan_id=plan.plan_id, equipment_id=unit.equipment_id)
    )

    assert "plan_id" in field_errors(response)


# --- BR-15: never edited or deleted ---------------------------------------------------------------


def test_at_br_15_records_cannot_be_changed_or_deleted(
    teknik_client: ApiClient, db_session: Session
):
    record = make_maintenance_record(db_session)

    assert teknik_client.delete(f"{URL}/{record.record_id}").status_code in (404, 405)
    assert teknik_client.patch(f"{URL}/{record.record_id}", json={}).status_code in (404, 405)
    assert teknik_client.delete(URL).status_code == 405
    assert teknik_client.patch(URL, json={}).status_code == 405


# --- FR-31: history with filters -----------------------------------------------------------------


def ids(response) -> list[int]:
    assert response.status_code == 200, response.text
    return [item["record_id"] for item in response.json()["items"]]


def test_at_fr_31_history_filters_by_date_range_and_type(
    yonetici_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    other = make_facility(db_session)

    def at(day: date, kind: str, facility=field):
        return make_maintenance_record(
            db_session, facility, maintenance_date=day, maintenance_type=kind
        ).record_id

    oct_mow = at(date(2026, 10, 5), "BICME")
    nov_feed = at(date(2026, 11, 2), "GUBRELEME")
    nov_mow = at(date(2026, 11, 20), "BICME")
    dec_mow = at(date(2026, 12, 3), "BICME")
    at(date(2026, 11, 10), "BICME", other)

    everything = yonetici_client.get(URL, params={"facility_id": field.facility_id})
    november = yonetici_client.get(
        URL,
        params={
            "facility_id": field.facility_id,
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
        },
    )
    mowing = yonetici_client.get(
        URL, params={"facility_id": field.facility_id, "maintenance_type": "BICME"}
    )
    november_mowing = yonetici_client.get(
        URL,
        params={
            "facility_id": field.facility_id,
            "maintenance_type": "BICME",
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
        },
    )

    assert ids(everything) == [dec_mow, nov_mow, nov_feed, oct_mow]  # newest first
    assert ids(november) == [nov_mow, nov_feed]
    assert ids(mowing) == [dec_mow, nov_mow, oct_mow]
    assert ids(november_mowing) == [nov_mow]


def test_range_edges_are_inclusive(yonetici_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    first = make_maintenance_record(db_session, field, maintenance_date=date(2026, 11, 1))
    last = make_maintenance_record(db_session, field, maintenance_date=date(2026, 11, 30))

    response = yonetici_client.get(
        URL,
        params={
            "facility_id": field.facility_id,
            "date_from": "2026-11-01",
            "date_to": "2026-11-30",
        },
    )

    assert set(ids(response)) == {first.record_id, last.record_id}


def test_reversed_range_is_400(yonetici_client: ApiClient):
    response = yonetici_client.get(URL, params={"date_from": "2026-12-01", "date_to": "2026-11-01"})

    assert "date_from" in field_errors(response)


def test_history_shows_the_performer(yonetici_client: ApiClient, db_session: Session):
    field = make_facility(db_session)
    record = make_maintenance_record(db_session, field)

    item = yonetici_client.get(URL, params={"facility_id": field.facility_id}).json()["items"][0]

    assert item["record_id"] == record.record_id
    assert item["performed_by"] == record.performed_by
    assert item["performed_by_name"]


def test_depo_sorumlusu_reads_a_facility_history_but_not_all_records(
    depo_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    make_maintenance_record(db_session, field)

    assert depo_client.get(URL, params={"facility_id": field.facility_id}).status_code == 200
    assert depo_client.get(URL).status_code == 403


def test_facility_detail_shows_the_last_maintenance_date(
    teknik_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    teknik_client.post(
        URL, json=record_body(facility_id=field.facility_id, maintenance_date="2026-12-01")
    )

    detail = teknik_client.get(f"/api/v1/facilities/{field.facility_id}").json()

    assert detail["last_maintenance_date"] == "2026-12-01"


def test_a_record_lets_a_facility_in_maintenance_reopen(
    teknik_client: ApiClient, db_session: Session
):
    """BR-12 / D-13 together with F1: BAKIMDA → ACIK needs a record after entering BAKIMDA."""
    field = make_facility(db_session)
    status_url = f"/api/v1/facilities/{field.facility_id}/status"
    teknik_client.post(status_url, json={"status": "BAKIMDA", "reason": "Planlı biçme"})

    blocked = teknik_client.post(status_url, json={"status": "ACIK", "reason": "Bitti"})
    teknik_client.post(URL, json=record_body(facility_id=field.facility_id))
    reopened = teknik_client.post(status_url, json={"status": "ACIK", "reason": "Bitti"})

    assert blocked.status_code == 409 and blocked.json()["error"]["rule"] == "BR-12"
    assert reopened.status_code == 200, reopened.text


# --- stats(): dashboard counts (issue #19) -------------------------------------------------------


def sql_counts(session: Session) -> dict[str, int]:
    """Independent counts, written directly in SQL terms (not through the module's code)."""
    today = today_local()

    def count(*conditions, model=MaintenancePlan) -> int:
        return session.scalar(select(func.count()).select_from(model).where(*conditions)) or 0

    return {
        "open_faults": count(FaultReport.status.not_in(("COZULDU", "HURDA")), model=FaultReport),
        "upcoming_maintenance": count(
            MaintenancePlan.is_active.is_(True),
            MaintenancePlan.next_date.between(today, today + timedelta(days=3)),
        ),
        "overdue_maintenance": count(
            MaintenancePlan.is_active.is_(True), MaintenancePlan.next_date < today
        ),
    }


def test_stats_equal_direct_sql_counts(db_session: Session):
    today = today_local()
    for offset in (-10, -1, 0, 1, 3, 4, 30):
        make_maintenance_plan(db_session, next_date=today + timedelta(days=offset))
    make_maintenance_plan(db_session, next_date=today, is_active=False)
    make_maintenance_plan(db_session, next_date=today - timedelta(days=2), is_active=False)
    for status in FaultStatus:
        make_fault_report(db_session, status=status)
    make_fault_report(db_session, facility_id=make_facility(db_session).facility_id)

    result = stats(db_session)

    assert result == sql_counts(db_session)
    assert set(result) == {"open_faults", "upcoming_maintenance", "overdue_maintenance"}


def test_stats_window_edges(db_session: Session):
    before = stats(db_session)
    today = today_local()
    make_maintenance_plan(db_session, next_date=today)  # upcoming
    make_maintenance_plan(db_session, next_date=today + timedelta(days=3))  # upcoming
    make_maintenance_plan(db_session, next_date=today + timedelta(days=4))  # neither
    make_maintenance_plan(db_session, next_date=today - timedelta(days=1))  # overdue
    make_fault_report(db_session, status=FaultStatus.ONARIMDA)  # open
    make_fault_report(db_session, status=FaultStatus.COZULDU)  # closed

    after = stats(db_session)

    assert after["upcoming_maintenance"] - before["upcoming_maintenance"] == 2
    assert after["overdue_maintenance"] - before["overdue_maintenance"] == 1
    assert after["open_faults"] - before["open_faults"] == 1


def test_dashboard_uses_these_counts(yonetici_client: ApiClient, db_session: Session):
    make_maintenance_plan(db_session, next_date=today_local() + timedelta(days=1))
    make_fault_report(db_session)

    summary = yonetici_client.get("/api/v1/dashboard/summary").json()

    expected = sql_counts(db_session)
    assert summary["open_faults"] == expected["open_faults"]
    assert summary["upcoming_maintenance"] == expected["upcoming_maintenance"]
    assert summary["overdue_maintenance"] == expected["overdue_maintenance"]
