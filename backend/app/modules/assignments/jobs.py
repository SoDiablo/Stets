"""Assignments (persons, assignments, returns, exceptions) — scheduled jobs (Sistem / Zamanlayıcı).

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-04.

app/main.py already registers register_jobs() with the scheduler; add the jobs
inside it (team policy P-08: daily at a fixed Europe/Istanbul time and at startup):

    from app.core.scheduler import add_daily_job

    def register_jobs(scheduler):
        add_daily_job(scheduler, mark_overdue, job_id="assignments.mark_overdue", hour=0, minute=5)

mark_overdue(session): ACIK assignments with due_date < today become GECIKMIS and get an
IADE_GECIKTI alert. Must be idempotent.
"""

from apscheduler.schedulers.base import BaseScheduler
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core import alerts
from app.core.models import AlertType
from app.core.scheduler import add_daily_job
from app.core.time import today_local
from app.modules.assignments.models import Assignment, AssignmentStatus


def mark_overdue(session: Session) -> int:
    """Mark open assignments past their Istanbul due date and raise one alert each."""
    today = today_local()
    assignments = session.scalars(
        select(Assignment)
        .where(Assignment.status == AssignmentStatus.ACIK, Assignment.due_date < today)
        .with_for_update()
    ).all()
    for assignment in assignments:
        assignment.status = AssignmentStatus.GECIKMIS
        days = (today - assignment.due_date).days
        alerts.raise_alert(
            session,
            AlertType.IADE_GECIKTI,
            f"İade gecikti: {days} gün.",
            assignment_id=assignment.assignment_id,
        )
    return len(assignments)


def register_jobs(scheduler: BaseScheduler) -> None:
    add_daily_job(
        scheduler,
        mark_overdue,
        job_id="assignments.mark_overdue",
        hour=0,
        minute=5,
    )
