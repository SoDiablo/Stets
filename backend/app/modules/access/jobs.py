"""Scheduled checks (P3-H4). Owner: Hussam. Both are idempotent.

- Reservations that ended become TAMAMLANDI or GELMEDI. It lives here because only this package
  knows who entered; the status is changed by the reservations service.
- Entries still open when the day is over get a system exit ("Otomatik çıkış").
"""

from datetime import UTC, datetime, time

from apscheduler.schedulers.base import BaseScheduler
from apscheduler.triggers.cron import CronTrigger
from sqlalchemy.orm import Session

from app.core.scheduler import add_daily_job, session_job
from app.core.time import local_timezone, today_local
from app.modules.access import entry_rules, repository, service
from app.modules.facilities.facilities import service as facilities
from app.modules.reservations import service as reservations

JOB_ID = "access.finish_reservations"
EXIT_JOB_ID = "access.close_open_entries"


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


def close_open_entries(session: Session) -> int:
    """Members who entered before today (Europe/Istanbul) and never left; how many."""
    midnight = datetime.combine(today_local(), time.min, tzinfo=local_timezone())
    return service.close_entries_before(session, midnight.astimezone(UTC).replace(tzinfo=None))


def register_jobs(scheduler: BaseScheduler) -> None:
    """Reservations every 15 minutes, open entries after midnight; both also at startup."""
    add_daily_job(scheduler, close_open_entries, job_id=EXIT_JOB_ID, hour=0, minute=1)
    add_daily_job(scheduler, finish_reservations, job_id=JOB_ID, hour=0, minute=15)
    scheduler.add_job(
        session_job(finish_reservations),
        # Not on the hour: a scan in the last second of a slot is committed by then.
        CronTrigger(minute="5,20,35,50", timezone=local_timezone()),
        id=f"{JOB_ID}.quarterly",
        name=f"{JOB_ID} (15 dakikada bir)",
        replace_existing=True,
    )
