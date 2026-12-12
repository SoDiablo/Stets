"""Facilities — scheduled jobs (Sistem / Zamanlayıcı).

Owner: Hilana (hilananassar). Filled by: [F4] #20, M2-HIL-04.

app/main.py registers register_jobs() with the scheduler. Team policy P-08: daily at 00:10
Europe/Istanbul and once at application start.

check_maintenance_due(session) — FR-30, integration-map §4, D-09:
- active plan with today ≤ next_date ≤ today+3 → BAKIM_YAKLASIYOR ("Bakım Yaklaşıyor");
- active plan with next_date < today → the plan's BAKIM_YAKLASIYOR is resolved and
  BAKIM_GECIKTI ("Bakım Gecikti") is raised.
At most one open alert of each type per plan (core.alerts duplicate rule), so running the job
again creates nothing new: the job is idempotent. Inactive plans are skipped. "Today" is the
calendar date in Europe/Istanbul. Alerts are resolved when the maintenance is recorded or the
plan is deactivated (maintenance service).
"""

from datetime import date, timedelta

from apscheduler.schedulers.base import BaseScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import alerts
from app.core.models import AlertType
from app.core.scheduler import add_daily_job
from app.core.time import format_date, today_local
from app.modules.facilities.facilities.models import Facility
from app.modules.facilities.maintenance.models import MaintenancePlan
from app.modules.facilities.maintenance.service import (
    MAINTENANCE_TYPE_LABELS,
    UPCOMING_WINDOW_DAYS,
)

JOB_ID = "facilities.check_maintenance_due"


def _due_plans(session: Session, last_day: date) -> list[tuple[MaintenancePlan, str]]:
    """Active plans due on or before `last_day`, with the facility name."""
    rows = session.execute(
        select(MaintenancePlan, Facility.name)
        .join(Facility, Facility.facility_id == MaintenancePlan.facility_id)
        .where(MaintenancePlan.is_active.is_(True), MaintenancePlan.next_date <= last_day)
        .order_by(MaintenancePlan.next_date, MaintenancePlan.plan_id)
    )
    return [(plan, name) for plan, name in rows]


def check_maintenance_due(session: Session) -> dict[str, int]:
    """FR-30: raise "Bakım Yaklaşıyor" / "Bakım Gecikti" for active plans; idempotent.

    Returns how many alerts were created (for the log and the tests). Never commits — the
    scheduler's session_job commits.
    """
    today = today_local()
    created = {"upcoming": 0, "overdue": 0}
    for plan, facility_name in _due_plans(session, today + timedelta(days=UPCOMING_WINDOW_DAYS)):
        what = f"{facility_name} — {MAINTENANCE_TYPE_LABELS[plan.maintenance_type]}"
        if plan.next_date < today:
            alerts.resolve_alerts(session, AlertType.BAKIM_YAKLASIYOR, plan_id=plan.plan_id)
            alert = alerts.raise_alert(
                session,
                AlertType.BAKIM_GECIKTI,
                f"Bakım gecikti: {what} (planlanan {format_date(plan.next_date)}).",
                plan_id=plan.plan_id,
                facility_id=plan.facility_id,
            )
            created["overdue"] += alert is not None
        else:
            alert = alerts.raise_alert(
                session,
                AlertType.BAKIM_YAKLASIYOR,
                f"Bakım yaklaşıyor: {what} ({format_date(plan.next_date)}).",
                plan_id=plan.plan_id,
                facility_id=plan.facility_id,
            )
            created["upcoming"] += alert is not None
    return created


def register_jobs(scheduler: BaseScheduler) -> None:
    """Daily at 00:10 Europe/Istanbul and once at startup (team policy P-08)."""
    add_daily_job(scheduler, check_maintenance_due, job_id=JOB_ID, hour=0, minute=10)
