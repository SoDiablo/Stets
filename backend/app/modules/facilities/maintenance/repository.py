"""Maintenance (plans and records) — database access.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Queries only, no business rules. Only this module's service.py imports it.
No delete function exists: plans are deactivated (is_active=false) and maintenance records are
never edited or deleted (BR-15).
"""

from datetime import date
from typing import Any

from sqlalchemy import Select, select
from sqlalchemy.orm import Session

from app.modules.facilities.facilities.models import Facility
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceType

PLAN_SORT_FIELDS: dict[str, Any] = {
    "next_date": MaintenancePlan.next_date,
    "last_date": MaintenancePlan.last_date,
    "period_days": MaintenancePlan.period_days,
    "maintenance_type": MaintenancePlan.maintenance_type,
    "facility_name": Facility.name,
}


def get_facility(session: Session, facility_id: int) -> Facility | None:
    return session.get(Facility, facility_id)


# --- Plans -------------------------------------------------------------------------------------


def plans_query(
    *,
    facility_id: int | None = None,
    is_active: bool | None = None,
    maintenance_type: MaintenanceType | None = None,
    due_on_or_before: date | None = None,
) -> Select[Any]:
    """Plans with the facility name (without order)."""
    statement = select(MaintenancePlan, Facility.name).join(
        Facility, Facility.facility_id == MaintenancePlan.facility_id
    )
    if facility_id is not None:
        statement = statement.where(MaintenancePlan.facility_id == facility_id)
    if is_active is not None:
        statement = statement.where(MaintenancePlan.is_active.is_(is_active))
    if maintenance_type is not None:
        statement = statement.where(MaintenancePlan.maintenance_type == maintenance_type)
    if due_on_or_before is not None:
        statement = statement.where(MaintenancePlan.next_date <= due_on_or_before)
    return statement


def get_plan(session: Session, plan_id: int, *, for_update: bool = False) -> MaintenancePlan | None:
    return session.get(MaintenancePlan, plan_id, with_for_update=for_update)


def add_plan(session: Session, plan: MaintenancePlan) -> MaintenancePlan:
    session.add(plan)
    session.flush()
    session.refresh(plan)
    return plan
