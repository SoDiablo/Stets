"""Scheduled check: reservations that ended become TAMAMLANDI or GELMEDI (P3-H4). Owner: Hussam.

It lives here because only this package knows who entered; the status is changed by the
reservations service. Idempotent: only AKTIF reservations are looked at.
"""

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

from app.core.scheduler import add_daily_job, session_job
from app.core.time import local_timezone
from app.modules.access import entry_rules, repository
from app.modules.facilities.facilities import service as facilities
from app.modules.reservations import service as reservations

JOB_ID = "access.finish_reservations"


def finish_reservations(session: Session) -> int:
    """Close every reservation that has ended; how many were closed."""

    def attended(row: reservations.EndedReservation) -> bool:
        area = facilities.get_facility(session, row.facility_id)
        # Without a QR gate nobody can have an entry record, so its absence proves nothing.
        if not area.qr_enabled or entry_rules.is_open_access(area):
            return True
        return repository.attended(
            session, row.reservation_id, row.member_user_id, row.facility_id, row.starts_at
        )

    return reservations.finish_ended(session, attended)


def register_jobs(scheduler: BaseScheduler) -> None:
    """Every 15 minutes, daily at 00:15 and once at startup (Europe/Istanbul)."""
    add_daily_job(scheduler, finish_reservations, job_id=JOB_ID, hour=0, minute=15)
    scheduler.add_job(
        session_job(finish_reservations),
        # Not on the hour: a scan in the last second of a slot is committed by then.
        CronTrigger(minute="5,20,35,50", timezone=local_timezone()),
        id=f"{JOB_ID}.quarterly",
        name=f"{JOB_ID} (15 dakikada bir)",
        replace_existing=True,
    )
