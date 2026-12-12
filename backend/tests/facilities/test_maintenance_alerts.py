"""[F4] #20 - upcoming and overdue maintenance alerts (M2-HIL-04).

AT-FR-30 (traceability matrix): next_date = today+3 → one "Bakım Yaklaşıyor"; today+4 → none;
next_date = yesterday → one "Bakım Gecikti" and the "Yaklaşıyor" resolved; running the job again
creates no duplicates. "Today" is the calendar date in Europe/Istanbul (team policy P-08).
"""

from datetime import UTC, date, datetime, timedelta

import pytest
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertStatus, AlertType
from app.core.time import frozen_time, today_local
from app.modules.facilities import jobs
from app.modules.facilities.jobs import check_maintenance_due
from app.modules.facilities.maintenance.models import MaintenanceType
from tests.clients import ApiClient
from tests.factories import make_alert, make_facility, make_maintenance_plan

TODAY = date(2026, 12, 12)
# 09:00 UTC = 12:00 in Istanbul, well inside TODAY.
NOON = datetime(2026, 12, 12, 9, 0, tzinfo=UTC)


def alerts_of(session: Session, plan_id: int) -> list[Alert]:
    return list(
        session.scalars(select(Alert).where(Alert.plan_id == plan_id).order_by(Alert.alert_id))
    )


def open_alerts(session: Session, plan_id: int) -> list[tuple[AlertType, AlertStatus]]:
    return [
        (alert.alert_type, alert.status)
        for alert in alerts_of(session, plan_id)
        if alert.status in (AlertStatus.ACIK, AlertStatus.OKUNDU)
    ]


def plan_due(session: Session, days: int, **fields):
    return make_maintenance_plan(session, next_date=TODAY + timedelta(days=days), **fields)


def run(session: Session, at: datetime = NOON) -> dict[str, int]:
    with frozen_time(at):
        result = check_maintenance_due(session)
    session.flush()
    return result


# --- AT-FR-30: the window edges ----------------------------------------------------------------


def test_at_fr_30_today_plus_3_raises_one_upcoming_alert(db_session: Session):
    field = make_facility(db_session, name="Saha 1")
    plan = plan_due(db_session, 3, facility=field, maintenance_type=MaintenanceType.BICME)

    run(db_session)

    [alert] = alerts_of(db_session, plan.plan_id)
    assert (alert.alert_type, alert.status) == (AlertType.BAKIM_YAKLASIYOR, AlertStatus.ACIK)
    assert alert.facility_id == field.facility_id
    assert alert.message == "Bakım yaklaşıyor: Saha 1 — Biçme (15.12.2026)."


def test_at_fr_30_today_plus_4_raises_nothing(db_session: Session):
    plan = plan_due(db_session, 4)

    run(db_session)

    assert alerts_of(db_session, plan.plan_id) == []


def test_at_fr_30_due_today_is_upcoming(db_session: Session):
    plan = plan_due(db_session, 0)

    run(db_session)

    assert open_alerts(db_session, plan.plan_id) == [(AlertType.BAKIM_YAKLASIYOR, AlertStatus.ACIK)]


def test_at_fr_30_yesterday_is_overdue_and_replaces_the_upcoming_alert(db_session: Session):
    field = make_facility(db_session, name="Saha 2")
    plan = plan_due(db_session, 1, facility=field, maintenance_type=MaintenanceType.SULAMA)
    run(db_session)  # 12.12: due tomorrow → Yaklaşıyor

    two_days_later = NOON + timedelta(days=2)  # 14.12: the 13.12 date has passed
    run(db_session, two_days_later)

    [upcoming, overdue] = alerts_of(db_session, plan.plan_id)
    assert (upcoming.alert_type, upcoming.status) == (
        AlertType.BAKIM_YAKLASIYOR,
        AlertStatus.COZULDU,
    )
    assert (overdue.alert_type, overdue.status) == (AlertType.BAKIM_GECIKTI, AlertStatus.ACIK)
    assert overdue.message == "Bakım gecikti: Saha 2 — Sulama (planlanan 13.12.2026)."


def test_at_fr_30_overdue_without_a_previous_alert(db_session: Session):
    plan = plan_due(db_session, -1)

    result = run(db_session)

    assert open_alerts(db_session, plan.plan_id) == [(AlertType.BAKIM_GECIKTI, AlertStatus.ACIK)]
    assert result["overdue"] >= 1


def test_at_fr_30_running_again_creates_no_duplicates(db_session: Session):
    upcoming = plan_due(db_session, 2)
    overdue = plan_due(db_session, -3)

    first = run(db_session)
    second = run(db_session)
    third = run(db_session)

    assert len(alerts_of(db_session, upcoming.plan_id)) == 1
    assert len(alerts_of(db_session, overdue.plan_id)) == 1
    assert first["upcoming"] >= 1 and first["overdue"] >= 1
    assert second == third == {"upcoming": 0, "overdue": 0}


def test_a_read_alert_is_not_raised_again(db_session: Session):
    """OKUNDU is still open (core duplicate rule): reading the alert does not bring a new one."""
    plan = plan_due(db_session, 1)
    make_alert(
        db_session,
        AlertType.BAKIM_YAKLASIYOR,
        plan_id=plan.plan_id,
        facility_id=plan.facility_id,
        status=AlertStatus.OKUNDU,
    )

    run(db_session)

    assert len(alerts_of(db_session, plan.plan_id)) == 1


def test_inactive_plans_get_no_alerts(db_session: Session):
    overdue = plan_due(db_session, -5, is_active=False)
    upcoming = plan_due(db_session, 1, is_active=False)

    run(db_session)

    assert alerts_of(db_session, overdue.plan_id) == []
    assert alerts_of(db_session, upcoming.plan_id) == []


@pytest.mark.parametrize(
    ("utc_moment", "expected"),
    [
        # 20:59 UTC on 11.12 is 23:59 in Istanbul — still 11.12: a plan due 15.12 is 4 days away.
        (datetime(2026, 12, 11, 20, 59, tzinfo=UTC), []),
        # 21:01 UTC on 11.12 is 00:01 on 12.12 in Istanbul — now 3 days away.
        (
            datetime(2026, 12, 11, 21, 1, tzinfo=UTC),
            [(AlertType.BAKIM_YAKLASIYOR, AlertStatus.ACIK)],
        ),
    ],
)
def test_today_is_the_istanbul_calendar_day(utc_moment, expected, db_session: Session):
    plan = plan_due(db_session, 3)

    run(db_session, utc_moment)

    assert open_alerts(db_session, plan.plan_id) == expected


# --- Together with the plan and record flows ---------------------------------------------------


def test_recording_the_maintenance_resolves_the_overdue_alert(
    teknik_client: ApiClient, db_session: Session
):
    """SRS §8.3 / FR-29: record → plan moves forward → alert Çözüldü → the job stays quiet."""
    today = today_local()
    plan = make_maintenance_plan(
        db_session,
        period_days=7,
        last_date=today - timedelta(days=9),
        next_date=today - timedelta(days=2),
    )
    check_maintenance_due(db_session)
    db_session.flush()
    assert open_alerts(db_session, plan.plan_id) == [(AlertType.BAKIM_GECIKTI, AlertStatus.ACIK)]

    response = teknik_client.post(
        "/api/v1/maintenance-records",
        json={
            "plan_id": plan.plan_id,
            "facility_id": plan.facility_id,
            "maintenance_type": "BICME",
            "maintenance_date": today.isoformat(),
        },
    )
    check_maintenance_due(db_session)
    db_session.flush()

    assert response.status_code == 201, response.text
    assert open_alerts(db_session, plan.plan_id) == []


def test_the_alerts_appear_for_teknik_personel_on_the_dashboard(
    teknik_client: ApiClient, db_session: Session
):
    field = make_facility(db_session, name="Uyarı Sahası")
    make_maintenance_plan(db_session, field, next_date=today_local() + timedelta(days=1))
    check_maintenance_due(db_session)
    db_session.flush()

    recent = teknik_client.get("/api/v1/dashboard/summary").json()["recent_alerts"]

    assert any(
        item["alert_type"] == "BAKIM_YAKLASIYOR" and "Uyarı Sahası" in item["message"]
        for item in recent
    )


# --- Registration (team policy P-08) ------------------------------------------------------------


def test_register_jobs_adds_the_daily_and_the_startup_run():
    scheduler = BackgroundScheduler(timezone="Europe/Istanbul")

    jobs.register_jobs(scheduler)

    by_id = {job.id: job for job in scheduler.get_jobs()}
    assert set(by_id) == {jobs.JOB_ID, f"{jobs.JOB_ID}.startup"}
    daily = by_id[jobs.JOB_ID].trigger
    assert isinstance(daily, CronTrigger)
    fields = {field.name: str(field) for field in daily.fields}
    assert (fields["hour"], fields["minute"]) == ("0", "10")
    assert str(daily.timezone) == "Europe/Istanbul"


def test_the_job_is_found_by_the_readiness_check():
    from app.demo.readiness import function_ready

    assert function_ready("app.modules.facilities.jobs:check_maintenance_due")
