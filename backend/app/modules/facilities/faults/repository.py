"""Faults (reports, transitions, scrap, unusable equipment) — database access.

Owner: Hilana (hilananassar). Filled by: [F5] #21 (M2-HIL-05).

Queries only, no business rules. Only this module's service.py imports it.
No delete function exists: fault reports are kept (team policy P-04).
"""

from typing import Any

from sqlalchemy import Select, func, select
from sqlalchemy.orm import Session, aliased

from app.core.models import User
from app.modules.facilities.facilities.models import Facility
from app.modules.facilities.faults.models import (
    FaultReport,
    FaultSeverity,
    FaultStatus,
    ScrapRequest,
    ScrapRequestStatus,
)


def scrap_request(session: Session, request_id: int) -> ScrapRequest | None:
    return session.get(ScrapRequest, request_id)


def pending_scrap_request(session: Session, fault_id: int) -> ScrapRequest | None:
    """The waiting request of a fault, if there is one (UI-6 / F2)."""
    statement = (
        select(ScrapRequest)
        .where(
            ScrapRequest.fault_id == fault_id,
            ScrapRequest.status == ScrapRequestStatus.BEKLIYOR,
        )
        .order_by(ScrapRequest.requested_at.desc(), ScrapRequest.request_id.desc())
        .limit(1)
    )
    return session.scalars(statement).first()


def requested_scrap_qty(session: Session, fault_id: int) -> int:
    """The quantity the waiting and approved requests of a fault already take (UI-6 / F2).

    A rejected request does not take anything: the units can be requested again.
    """
    statement = select(func.coalesce(func.sum(ScrapRequest.quantity), 0)).where(
        ScrapRequest.fault_id == fault_id,
        ScrapRequest.status.in_([ScrapRequestStatus.BEKLIYOR, ScrapRequestStatus.ONAYLANDI]),
    )
    return int(session.scalar(statement) or 0)


def scrap_requests_with_names(
    session: Session,
    *,
    fault_id: int | None = None,
    request_id: int | None = None,
    status: str | None = None,
) -> list[tuple[ScrapRequest, str, str | None]]:
    """Scrap requests, newest first, with the names of the requester and of the user who decided
    (None while waiting). The names come from the core users table, so callers never need the
    Yönetici-only user list (UI-6 / F2, P3-L4)."""
    requester = aliased(User)
    decider = aliased(User)
    statement = (
        select(ScrapRequest, requester.full_name, decider.full_name)
        .join(requester, requester.user_id == ScrapRequest.requested_by)
        .outerjoin(decider, decider.user_id == ScrapRequest.decided_by)
        .order_by(ScrapRequest.requested_at.desc(), ScrapRequest.request_id.desc())
    )
    if fault_id is not None:
        statement = statement.where(ScrapRequest.fault_id == fault_id)
    if request_id is not None:
        statement = statement.where(ScrapRequest.request_id == request_id)
    if status:
        statement = statement.where(ScrapRequest.status == status)
    return [
        (request, requested_by_name, decided_by_name)
        for request, requested_by_name, decided_by_name in session.execute(statement).all()
    ]


CLOSED_STATUSES = (FaultStatus.COZULDU, FaultStatus.HURDA)

SORT_FIELDS: dict[str, Any] = {
    "reported_at": FaultReport.reported_at,
    "severity": FaultReport.severity,
    "status": FaultReport.status,
}


def faults_query(
    *,
    status: FaultStatus | None = None,
    open_only: bool = False,
    severity: FaultSeverity | None = None,
    target: str | None = None,
    facility_id: int | None = None,
    equipment_id: int | None = None,
) -> Select[Any]:
    """Faults with the facility name (if any) and the reporter's name (without order)."""
    statement = (
        select(FaultReport, Facility.name, User.full_name)
        .join(User, User.user_id == FaultReport.reported_by)
        .outerjoin(Facility, Facility.facility_id == FaultReport.facility_id)
    )
    if status is not None:
        statement = statement.where(FaultReport.status == status)
    if open_only:
        statement = statement.where(FaultReport.status.not_in(CLOSED_STATUSES))
    if severity is not None:
        statement = statement.where(FaultReport.severity == severity)
    if target == "EKIPMAN":
        statement = statement.where(FaultReport.equipment_id.is_not(None))
    elif target == "SAHA":
        statement = statement.where(FaultReport.facility_id.is_not(None))
    if facility_id is not None:
        statement = statement.where(FaultReport.facility_id == facility_id)
    if equipment_id is not None:
        statement = statement.where(FaultReport.equipment_id == equipment_id)
    return statement


def get_fault(session: Session, fault_id: int, *, for_update: bool = False) -> FaultReport | None:
    return session.get(FaultReport, fault_id, with_for_update=for_update)


def get_facility(session: Session, facility_id: int) -> Facility | None:
    return session.get(Facility, facility_id)


def add_fault(session: Session, fault: FaultReport) -> FaultReport:
    session.add(fault)
    session.flush()
    session.refresh(fault)
    return fault


def user_name(session: Session, user_id: int) -> str:
    return session.scalar(select(User.full_name).where(User.user_id == user_id)) or ""


def open_equipment_faults(session: Session) -> dict[int, tuple[int, list[int], Any]]:
    rows = session.execute(
        select(
            FaultReport.equipment_id,
            func.count(FaultReport.fault_id),
            func.group_concat(FaultReport.fault_id),
            func.min(FaultReport.reported_at),
        )
        .where(
            FaultReport.equipment_id.is_not(None),
            FaultReport.status.in_(
                [FaultStatus.ACIK, FaultStatus.INCELEMEDE, FaultStatus.ONARIMDA]
            ),
        )
        .group_by(FaultReport.equipment_id)
    )
    return {
        equipment_id: (
            int(count),
            [int(fault_id) for fault_id in ids.split(",")],
            reported_at,
        )
        for equipment_id, count, ids, reported_at in rows
    }
