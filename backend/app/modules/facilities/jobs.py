"""Facilities — scheduled jobs (Sistem / Zamanlayıcı).

Owner: Hilana (hilananassar). Filled by: M2-HIL-04.

app/main.py already registers register_jobs() with the scheduler; add the jobs inside it
(team policy P-08: daily at a fixed Europe/Istanbul time and at startup):

    from app.core.scheduler import add_daily_job

    def register_jobs(scheduler):
        add_daily_job(scheduler, check_maintenance_due, job_id="facilities.check_maintenance_due",
                      hour=0, minute=10)

check_maintenance_due(session): active plans with today ≤ next_date ≤ today+3 → BAKIM_YAKLASIYOR;
next_date < today → resolve YAKLASIYOR, raise BAKIM_GECIKTI. One open alert per plan; idempotent.
"""

from apscheduler.schedulers.base import BaseScheduler


def register_jobs(scheduler: BaseScheduler) -> None:
    """Add this module's jobs to the scheduler. No jobs yet (M2-HIL-04)."""
