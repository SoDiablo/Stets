"""Scheduler infrastructure — the "Sistem (Zamanlayıcı)" actor (FR-21, FR-30).

Modules never start a scheduler. Each module with scheduled checks provides
`jobs.register_jobs(scheduler)`; `main.py` registers it here:

    # app/main.py
    scheduler.register(assignments_jobs.register_jobs)

    # app/modules/assignments/jobs.py
    def mark_overdue(session: Session) -> None: ...

    def register_jobs(scheduler: BaseScheduler) -> None:
        add_daily_job(scheduler, mark_overdue, job_id="assignments.mark_overdue", hour=0, minute=5)

Jobs receive a session; `session_job` commits on success and rolls back on failure.
Team policy (proposal P-08, approved): jobs run daily at a fixed time in Europe/Istanbul **and**
once at application start. Jobs must be idempotent.

The scheduler runs inside the API process: run a single API process (no multiple workers).
"""

import logging
from collections.abc import Callable
from typing import Any

from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from apscheduler.triggers.date import DateTrigger
from sqlalchemy.orm import Session, sessionmaker

from app.core.database import get_sessionmaker
from app.core.time import local_now, local_timezone

logger = logging.getLogger(__name__)

JobRegistrar = Callable[[BaseScheduler], None]
SessionJob = Callable[[Session], Any]

_registrars: list[JobRegistrar] = []


def register(module_jobs: JobRegistrar) -> None:
    """Register a module's `register_jobs` function (called from main.py before start)."""
    if module_jobs not in _registrars:
        _registrars.append(module_jobs)


def registered() -> tuple[JobRegistrar, ...]:
    return tuple(_registrars)


def clear_registrations() -> None:
    """Test helper."""
    _registrars.clear()


def create_scheduler() -> BackgroundScheduler:
    return BackgroundScheduler(
        timezone=local_timezone(),
        job_defaults={"coalesce": True, "max_instances": 1, "misfire_grace_time": 3600},
    )


def start_scheduler() -> BackgroundScheduler:
    """Create the scheduler, let every registered module add its jobs, and start it."""
    scheduler = create_scheduler()
    for module_jobs in _registrars:
        module_jobs(scheduler)
    scheduler.start()
    logger.info("Scheduler started with %d job(s)", len(scheduler.get_jobs()))
    return scheduler


def session_job(
    job: SessionJob, session_factory: sessionmaker[Session] | None = None
) -> Callable[[], None]:
    """Wrap `job(session)`: own session, commit on success, rollback and re-raise on failure."""

    def run() -> None:
        factory = session_factory or get_sessionmaker()
        with factory() as session:
            try:
                job(session)
                session.commit()
            except Exception:
                session.rollback()
                logger.exception("Scheduled job %s failed", getattr(job, "__name__", job))
                raise

    run.__name__ = getattr(job, "__name__", "session_job")
    return run


def add_daily_job(
    scheduler: BaseScheduler,
    job: SessionJob,
    *,
    job_id: str,
    hour: int,
    minute: int,
    run_at_startup: bool = True,
    session_factory: sessionmaker[Session] | None = None,
) -> None:
    """Schedule `job(session)` daily at hour:minute (application time zone) and, by default,
    once immediately at startup. Re-registering the same `job_id` replaces the job."""
    runner = session_job(job, session_factory)
    scheduler.add_job(
        runner,
        CronTrigger(hour=hour, minute=minute, timezone=local_timezone()),
        id=job_id,
        name=f"{job_id} (günlük {hour:02d}:{minute:02d})",
        replace_existing=True,
    )
    if run_at_startup:
        scheduler.add_job(
            runner,
            DateTrigger(run_date=local_now(), timezone=local_timezone()),
            id=f"{job_id}.startup",
            name=f"{job_id} (başlangıç)",
            replace_existing=True,
        )
