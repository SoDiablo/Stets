"""[F2] #18 - maintenance plans and next-date calculation (M2-HIL-02).

Acceptance tests AT-FR-27, AT-FR-28 and AT-BR-11 (traceability matrix): six maintenance types,
period 1–365 days, next date = last date + period across month and year boundaries, recalculation
when the period changes, deactivation instead of deletion.
"""

from datetime import date, timedelta

import pytest
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertStatus, AlertType, AuditLog
from app.core.time import today_local
from app.modules.facilities.maintenance import service
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceType
from tests.clients import ApiClient
from tests.factories import make_alert, make_facility, make_maintenance_plan

URL = "/api/v1/maintenance-plans"


def new_plan(facility_id: int, **fields) -> dict:
    body = {
        "facility_id": facility_id,
        "maintenance_type": "GUBRELEME",
        "period_days": 21,
        "last_date": "2026-10-25",
    }
    body.update(fields)
    return {key: value for key, value in body.items() if value is not None}


def field_error(response, field: str) -> str:
    assert response.status_code == 400, response.text
    return response.json()["error"]["details"]["fields"][field]


# --- BR-11 / FR-28: the date formula --------------------------------------------------------------


@pytest.mark.parametrize(
    ("last_date", "period", "expected"),
    [
        (date(2026, 10, 25), 21, date(2026, 11, 15)),  # AT-FR-28 example
        (date(2026, 1, 31), 1, date(2026, 2, 1)),  # month boundary
        (date(2026, 11, 20), 14, date(2026, 12, 4)),  # month boundary
        (date(2026, 12, 20), 15, date(2027, 1, 4)),  # year boundary
        (date(2026, 12, 31), 1, date(2027, 1, 1)),  # year boundary, 1 day
        (date(2027, 2, 20), 10, date(2027, 3, 2)),  # February, common year
        (date(2028, 2, 20), 10, date(2028, 3, 1)),  # February, leap year (29 days)
        (date(2026, 1, 1), 365, date(2027, 1, 1)),  # longest period
    ],
)
def test_at_br_11_next_date_is_last_date_plus_period(last_date, period, expected):
    assert service.calculate_next_date(last_date, period) == expected


def test_at_fr_28_example_through_the_api(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    response = teknik_client.post(URL, json=new_plan(facility.facility_id))

    assert response.status_code == 201, response.text
    body = response.json()
    assert (body["last_date"], body["next_date"]) == ("2026-10-25", "2026-11-15")
    assert body["facility_name"] == facility.name
    assert body["is_active"] is True
    stored = db_session.get(MaintenancePlan, body["plan_id"])
    assert stored is not None and stored.next_date == date(2026, 11, 15)


def test_at_br_11_year_boundary_through_the_api(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    response = teknik_client.post(
        URL, json=new_plan(facility.facility_id, last_date="2026-12-20", period_days=15)
    )

    assert response.status_code == 201, response.text
    assert response.json()["next_date"] == "2027-01-04"


# --- FR-27: create (six types, Teknik Personel only) --------------------------------------------


@pytest.mark.parametrize(
    # The six grass types on a grass field (the default area); other area types: #131 tests.
    "maintenance_type",
    [item.value for item in service.maintenance_types_for(service.AreaType.HALI_SAHA)],
)
def test_at_fr_27_plan_for_each_of_the_six_types(
    maintenance_type: str, teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)

    response = teknik_client.post(
        URL, json=new_plan(facility.facility_id, maintenance_type=maintenance_type)
    )

    assert response.status_code == 201, response.text
    assert response.json()["maintenance_type"] == maintenance_type


def test_at_fr_27_invalid_type_is_400(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    response = teknik_client.post(URL, json=new_plan(facility.facility_id, maintenance_type="BOYA"))

    assert field_error(response, "maintenance_type")


@pytest.mark.parametrize("period", [0, -1, 366])
def test_at_br_11_period_outside_1_to_365_is_400(
    period: int, teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)

    response = teknik_client.post(URL, json=new_plan(facility.facility_id, period_days=period))

    assert field_error(response, "period_days")
    assert (
        db_session.scalar(
            select(MaintenancePlan).where(MaintenancePlan.facility_id == facility.facility_id)
        )
        is None
    )


@pytest.mark.parametrize("period", [1, 365])
def test_at_br_11_period_limits_are_allowed(
    period: int, teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)

    response = teknik_client.post(URL, json=new_plan(facility.facility_id, period_days=period))

    assert response.status_code == 201, response.text


def test_without_last_date_the_first_planned_date_is_used(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)

    response = teknik_client.post(
        URL, json=new_plan(facility.facility_id, last_date=None, next_date="2026-12-20")
    )

    assert response.status_code == 201, response.text
    assert (response.json()["last_date"], response.json()["next_date"]) == (None, "2026-12-20")


def test_without_any_date_the_first_planned_date_is_required(
    teknik_client: ApiClient, db_session: Session
):
    facility = make_facility(db_session)

    response = teknik_client.post(URL, json=new_plan(facility.facility_id, last_date=None))

    assert "ilk planlı bakım" in field_error(response, "next_date")


def test_a_next_date_that_breaks_the_formula_is_400(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    mismatch = teknik_client.post(URL, json=new_plan(facility.facility_id, next_date="2026-11-20"))
    matching = teknik_client.post(URL, json=new_plan(facility.facility_id, next_date="2026-11-15"))

    assert "15.11.2026" in field_error(mismatch, "next_date")
    assert matching.status_code == 201, matching.text


def test_unknown_facility_is_404(teknik_client: ApiClient):
    response = teknik_client.post(URL, json=new_plan(999_999))

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Saha bulunamadı."


def test_creating_a_plan_is_audited(teknik_client: ApiClient, db_session: Session):
    facility = make_facility(db_session)

    plan = teknik_client.post(URL, json=new_plan(facility.facility_id)).json()

    entry = db_session.scalar(
        select(AuditLog).where(
            AuditLog.action == "MAINTENANCE_PLAN_CREATED", AuditLog.entity_id == plan["plan_id"]
        )
    )
    assert entry is not None
    assert entry.user_id == teknik_client.user.user_id
    assert entry.entity_type == "maintenance_plan"
    assert entry.details["next_date"] == "2026-11-15"


@pytest.mark.parametrize("role_fixture", ["yonetici_client", "depo_client"])
def test_at_fr_27_only_teknik_personel_creates_plans(
    role_fixture: str, request: pytest.FixtureRequest, db_session: Session
):
    api: ApiClient = request.getfixturevalue(role_fixture)
    facility = make_facility(db_session)

    response = api.post(URL, json=new_plan(facility.facility_id))

    assert response.status_code == 403


def test_anonymous_cannot_list_plans(client: ApiClient):
    assert client.get(URL).status_code == 401


# --- FR-28: update (recalculation) and deactivation --------------------------------------------


def test_at_fr_28_period_change_recalculates_next_date(
    teknik_client: ApiClient, db_session: Session
):
    plan = make_maintenance_plan(
        db_session, period_days=21, last_date=date(2026, 10, 25), next_date=date(2026, 11, 15)
    )

    response = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"period_days": 45})

    assert response.status_code == 200, response.text
    assert (response.json()["period_days"], response.json()["next_date"]) == (45, "2026-12-09")
    db_session.refresh(plan)
    assert plan.next_date == date(2026, 12, 9)


def test_period_change_without_last_date_keeps_the_first_planned_date(
    teknik_client: ApiClient, db_session: Session
):
    plan = make_maintenance_plan(db_session, last_date=None, next_date=date(2026, 12, 20))

    response = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"period_days": 30})

    assert response.status_code == 200, response.text
    assert (response.json()["period_days"], response.json()["next_date"]) == (30, "2026-12-20")


@pytest.mark.parametrize("period", [0, 366])
def test_at_br_11_update_with_period_outside_range_is_400(
    period: int, teknik_client: ApiClient, db_session: Session
):
    plan = make_maintenance_plan(db_session)

    response = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"period_days": period})

    assert field_error(response, "period_days")


def test_null_period_is_400(teknik_client: ApiClient, db_session: Session):
    plan = make_maintenance_plan(db_session)

    response = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"period_days": None})

    assert field_error(response, "period_days")


def test_plan_is_deactivated_not_deleted(teknik_client: ApiClient, db_session: Session):
    plan = make_maintenance_plan(db_session)

    deactivated = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"is_active": False})
    deleted = teknik_client.delete(f"{URL}/{plan.plan_id}")

    assert deactivated.status_code == 200, deactivated.text
    assert deactivated.json()["is_active"] is False
    assert deactivated.json()["due_state"] is None
    assert deleted.status_code == 405
    db_session.refresh(plan)
    assert plan.is_active is False


def test_a_deactivated_plan_can_be_activated_again(teknik_client: ApiClient, db_session: Session):
    plan = make_maintenance_plan(db_session, is_active=False)

    response = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"is_active": True})

    assert response.status_code == 200, response.text
    assert response.json()["is_active"] is True


def test_deactivation_resolves_the_plans_open_maintenance_alerts(
    teknik_client: ApiClient, db_session: Session
):
    plan = make_maintenance_plan(db_session, next_date=today_local() + timedelta(days=1))
    other = make_maintenance_plan(db_session, next_date=today_local() + timedelta(days=1))
    mine = make_alert(db_session, AlertType.BAKIM_YAKLASIYOR, plan_id=plan.plan_id)
    theirs = make_alert(db_session, AlertType.BAKIM_YAKLASIYOR, plan_id=other.plan_id)

    teknik_client.patch(f"{URL}/{plan.plan_id}", json={"is_active": False})

    db_session.refresh(mine)
    db_session.refresh(theirs)
    assert mine.status == AlertStatus.COZULDU
    assert theirs.status == AlertStatus.ACIK


def test_moving_the_next_date_resolves_the_plans_open_alerts(
    teknik_client: ApiClient, db_session: Session
):
    today = today_local()
    plan = make_maintenance_plan(
        db_session,
        period_days=7,
        last_date=today - timedelta(days=8),
        next_date=today - timedelta(days=1),
    )
    overdue = make_alert(db_session, AlertType.BAKIM_GECIKTI, plan_id=plan.plan_id)

    response = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"period_days": 30})

    assert response.json()["next_date"] == (today + timedelta(days=22)).isoformat()
    db_session.refresh(overdue)
    assert overdue.status == AlertStatus.COZULDU


def test_unknown_plan_is_404(teknik_client: ApiClient):
    response = teknik_client.patch(f"{URL}/999999", json={"period_days": 10})

    assert response.status_code == 404
    assert response.json()["error"]["message"] == "Bakım planı bulunamadı."


def test_unknown_fields_are_rejected(teknik_client: ApiClient, db_session: Session):
    plan = make_maintenance_plan(db_session)

    response = teknik_client.patch(f"{URL}/{plan.plan_id}", json={"next_date": "2027-01-01"})

    assert response.status_code == 400


@pytest.mark.parametrize("role_fixture", ["yonetici_client", "depo_client"])
def test_only_teknik_personel_updates_plans(
    role_fixture: str, request: pytest.FixtureRequest, db_session: Session
):
    api: ApiClient = request.getfixturevalue(role_fixture)
    plan = make_maintenance_plan(db_session)

    response = api.patch(f"{URL}/{plan.plan_id}", json={"is_active": False})

    assert response.status_code == 403


# --- FR-27: list ---------------------------------------------------------------------------------


def plan_ids(response) -> list[int]:
    assert response.status_code == 200, response.text
    return [item["plan_id"] for item in response.json()["items"]]


def test_list_is_sorted_by_next_date_and_filtered(yonetici_client: ApiClient, db_session: Session):
    today = today_local()
    field = make_facility(db_session)
    other_field = make_facility(db_session)
    later = make_maintenance_plan(db_session, field, next_date=today + timedelta(days=20))
    sooner = make_maintenance_plan(
        db_session,
        field,
        maintenance_type=MaintenanceType.SULAMA,
        next_date=today + timedelta(days=2),
    )
    passive = make_maintenance_plan(
        db_session, field, next_date=today + timedelta(days=1), is_active=False
    )
    elsewhere = make_maintenance_plan(db_session, other_field, next_date=today)

    by_field = yonetici_client.get(URL, params={"facility_id": field.facility_id})
    active = yonetici_client.get(URL, params={"facility_id": field.facility_id, "is_active": True})
    inactive = yonetici_client.get(
        URL, params={"facility_id": field.facility_id, "is_active": False}
    )
    watering = yonetici_client.get(
        URL, params={"facility_id": field.facility_id, "maintenance_type": "SULAMA"}
    )

    assert plan_ids(by_field) == [passive.plan_id, sooner.plan_id, later.plan_id]
    assert plan_ids(active) == [sooner.plan_id, later.plan_id]
    assert plan_ids(inactive) == [passive.plan_id]
    assert plan_ids(watering) == [sooner.plan_id]
    assert elsewhere.plan_id not in plan_ids(by_field)
    assert by_field.json()["items"][1]["facility_name"] == field.name


def test_due_within_days_includes_overdue_plans(yonetici_client: ApiClient, db_session: Session):
    today = today_local()
    field = make_facility(db_session)
    overdue = make_maintenance_plan(db_session, field, next_date=today - timedelta(days=5))
    edge = make_maintenance_plan(db_session, field, next_date=today + timedelta(days=3))
    outside = make_maintenance_plan(db_session, field, next_date=today + timedelta(days=4))

    response = yonetici_client.get(
        URL, params={"facility_id": field.facility_id, "due_within_days": 3}
    )

    assert plan_ids(response) == [overdue.plan_id, edge.plan_id]
    assert outside.plan_id not in plan_ids(response)


@pytest.mark.parametrize(
    ("offset", "expected"),
    [(-1, "BAKIM_GECIKTI"), (0, "BAKIM_YAKLASIYOR"), (3, "BAKIM_YAKLASIYOR"), (4, "PLANLANDI")],
)
def test_due_state_follows_the_fr_30_window(
    offset: int, expected: str, teknik_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    make_maintenance_plan(db_session, field, next_date=today_local() + timedelta(days=offset))

    response = teknik_client.get(URL, params={"facility_id": field.facility_id})

    assert response.json()["items"][0]["due_state"] == expected


def test_depo_sorumlusu_cannot_read_plans(depo_client: ApiClient):
    assert depo_client.get(URL).status_code == 403


def test_unknown_sort_field_is_400(teknik_client: ApiClient):
    assert field_error(teknik_client.get(URL, params={"sort": "plan_name"}), "sort")


def test_facility_detail_shows_the_soonest_active_plan(
    yonetici_client: ApiClient, teknik_client: ApiClient, db_session: Session
):
    field = make_facility(db_session)
    teknik_client.post(
        URL, json=new_plan(field.facility_id, last_date=None, next_date="2027-01-10")
    )
    teknik_client.post(
        URL, json=new_plan(field.facility_id, last_date=None, next_date="2026-12-28")
    )

    detail = yonetici_client.get(f"/api/v1/facilities/{field.facility_id}").json()

    assert detail["next_maintenance_date"] == "2026-12-28"


def test_alert_status_is_untouched_when_nothing_changes(
    teknik_client: ApiClient, db_session: Session
):
    plan = make_maintenance_plan(db_session, next_date=today_local() + timedelta(days=1))
    alert = make_alert(db_session, AlertType.BAKIM_YAKLASIYOR, plan_id=plan.plan_id)

    teknik_client.patch(f"{URL}/{plan.plan_id}", json={"period_days": plan.period_days})

    db_session.refresh(alert)
    assert alert.status == AlertStatus.ACIK
    assert db_session.scalar(select(Alert).where(Alert.plan_id == plan.plan_id)) is not None
