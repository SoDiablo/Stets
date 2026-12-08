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


def register_jobs(scheduler: BaseScheduler) -> None:
    """Add this module's jobs to the scheduler. No jobs yet (M2-HUS-04)."""
