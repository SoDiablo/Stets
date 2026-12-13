"""Facilities, maintenance and faults — dashboard counts (FR-38, integration-map §3, flow F6).

Owner: Hilana (hilananassar). Filled by: [F3] #19 (counts part of M2-HIL-08).

Read-only; called in-process by Kusai's dashboard service (and only by the read layer):

    stats(session) -> {"open_faults": int, "upcoming_maintenance": int, "overdue_maintenance": int}

- open_faults: fault reports that are not closed yet (status not COZULDU and not HURDA).
- upcoming_maintenance: active plans with today ≤ next_date ≤ today+3 (the FR-30 window).
- overdue_maintenance: active plans with next_date < today (the card subtitle).

"Today" is the calendar date in Europe/Istanbul (core.time.today_local).
"""

from datetime import timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.time import today_local
from app.modules.facilities.faults.models import FaultReport, FaultStatus
from app.modules.facilities.maintenance.models import MaintenancePlan
from app.modules.facilities.maintenance.service import UPCOMING_WINDOW_DAYS

CLOSED_FAULT_STATUSES = (FaultStatus.COZULDU, FaultStatus.HURDA)


def stats(session: Session) -> dict[str, int]:
    today = today_local()
    open_faults = session.scalar(
        select(func.count())
        .select_from(FaultReport)
        .where(FaultReport.status.not_in(CLOSED_FAULT_STATUSES))
    )
    active = (MaintenancePlan.is_active.is_(True),)
    upcoming = session.scalar(
        select(func.count())
        .select_from(MaintenancePlan)
        .where(
            *active,
            MaintenancePlan.next_date >= today,
            MaintenancePlan.next_date <= today + timedelta(days=UPCOMING_WINDOW_DAYS),
        )
    )
    overdue = session.scalar(
        select(func.count())
        .select_from(MaintenancePlan)
        .where(*active, MaintenancePlan.next_date < today)
    )
    return {
        "open_faults": int(open_faults or 0),
        "upcoming_maintenance": int(upcoming or 0),
        "overdue_maintenance": int(overdue or 0),
    }
