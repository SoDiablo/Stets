"""Maintenance (plans and records) — service layer.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Business rules live here. Other modules import only this file — never repository.py or models.py.

Plans (FR-27, FR-28, BR-11):
- Six maintenance types; the period is 1–365 days (schema + database CHECK).
- `next_date = last_date + period_days`. Without a last date the user gives the first planned
  date; a different `next_date` next to a `last_date` breaks BR-11 and is refused.
- A new period recalculates `next_date` from `last_date`. A plan without a last date keeps its
  first planned date until the first maintenance is recorded.
- Plans are never deleted; `is_active=false` deactivates them. Deactivating a plan or moving its
  next date resolves the plan's open maintenance alerts (integration-map §4); the daily job raises
  a new one if the plan is still due (FR-30).
"""

from datetime import date, timedelta
from typing import Any

from sqlalchemy.orm import Session

from app.core import alerts, audit
from app.core.audit import AuditAction
from app.core.errors import NotFoundError, ValidationFailedError
from app.core.models import AlertType, User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.time import today_local
from app.modules.facilities.maintenance import repository
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceType
from app.modules.facilities.maintenance.schemas import (
    MaintenancePlanCreate,
    MaintenancePlanUpdate,
)

PLAN_ENTITY = "maintenance_plan"

# FR-30: "upcoming" means due within the next 3 days (today … today+3).
UPCOMING_WINDOW_DAYS = 3
MAINTENANCE_ALERTS = (AlertType.BAKIM_YAKLASIYOR, AlertType.BAKIM_GECIKTI)

FACILITY_NOT_FOUND = "Saha bulunamadı."
PLAN_NOT_FOUND = "Bakım planı bulunamadı."
FIRST_DATE_REQUIRED = "Son bakım tarihi yoksa ilk planlı bakım tarihini girin."
NEXT_DATE_MISMATCH = (
    "Sonraki bakım tarihi, son bakım tarihi ile periyottan hesaplanır "
    "(son bakım + periyot = {expected})."
)


# --- Date rules ----------------------------------------------------------------------------------


def calculate_next_date(last_date: date, period_days: int) -> date:
    """BR-11 / FR-28: next maintenance date = last maintenance date + period (in days)."""
    return last_date + timedelta(days=period_days)


def due_state(plan: MaintenancePlan, today: date | None = None) -> str | None:
    """Derived badge of an active plan (team policy P-06, FR-30 window); None if inactive."""
    if not plan.is_active:
        return None
    today = today or today_local()
    if plan.next_date < today:
        return "BAKIM_GECIKTI"
    if plan.next_date <= today + timedelta(days=UPCOMING_WINDOW_DAYS):
        return "BAKIM_YAKLASIYOR"
    return "PLANLANDI"


def plan_out(
    plan: MaintenancePlan, facility_name: str, today: date | None = None
) -> dict[str, Any]:
    return {
        "plan_id": plan.plan_id,
        "facility_id": plan.facility_id,
        "facility_name": facility_name,
        "maintenance_type": plan.maintenance_type,
        "period_days": plan.period_days,
        "last_date": plan.last_date,
        "next_date": plan.next_date,
        "is_active": plan.is_active,
        "due_state": due_state(plan, today),
    }


# --- Plans: reading ------------------------------------------------------------------------------


def list_plans(
    session: Session,
    params: PageParams,
    *,
    facility_id: int | None = None,
    is_active: bool | None = None,
    maintenance_type: MaintenanceType | None = None,
    due_within_days: int | None = None,
    sort: str | None = None,
) -> Page[Any]:
    """FR-27: plans of all facilities (or one), soonest next date first by default.

    `due_within_days=n` keeps plans whose next date is on or before today+n (overdue included).
    """
    today = today_local()
    due_on_or_before = (
        today + timedelta(days=due_within_days) if due_within_days is not None else None
    )
    statement = repository.plans_query(
        facility_id=facility_id,
        is_active=is_active,
        maintenance_type=maintenance_type,
        due_on_or_before=due_on_or_before,
    )
    statement = apply_sort(
        statement, sort, repository.PLAN_SORT_FIELDS, default="next_date"
    ).order_by(MaintenancePlan.plan_id)
    rows = paginate(session, statement, params)
    items = [plan_out(plan, facility_name, today) for plan, facility_name in rows.items]
    return Page(items=items, total=rows.total, page=rows.page, page_size=rows.page_size)


def _plan_or_404(session: Session, plan_id: int, *, for_update: bool = False) -> MaintenancePlan:
    plan = repository.get_plan(session, plan_id, for_update=for_update)
    if plan is None:
        raise NotFoundError(PLAN_NOT_FOUND)
    return plan


def _facility_name(session: Session, facility_id: int) -> str:
    facility = repository.get_facility(session, facility_id)
    if facility is None:
        raise NotFoundError(FACILITY_NOT_FOUND)
    return facility.name


# --- Plans: writing (Teknik Personel) -----------------------------------------------------------


def create_plan(session: Session, actor: User, data: MaintenancePlanCreate) -> dict[str, Any]:
    """FR-27, FR-28, BR-11: a new active plan with its next date."""
    facility_name = _facility_name(session, data.facility_id)

    if data.last_date is not None:
        next_date = calculate_next_date(data.last_date, data.period_days)
        if data.next_date is not None and data.next_date != next_date:
            raise ValidationFailedError(
                {"next_date": NEXT_DATE_MISMATCH.format(expected=next_date.strftime("%d.%m.%Y"))}
            )
    elif data.next_date is not None:
        next_date = data.next_date
    else:
        raise ValidationFailedError({"next_date": FIRST_DATE_REQUIRED})

    plan = repository.add_plan(
        session,
        MaintenancePlan(
            facility_id=data.facility_id,
            maintenance_type=data.maintenance_type,
            period_days=data.period_days,
            last_date=data.last_date,
            next_date=next_date,
            is_active=True,
        ),
    )
    audit.log(
        session,
        actor.user_id,
        AuditAction.MAINTENANCE_PLAN_CREATED,
        PLAN_ENTITY,
        plan.plan_id,
        {
            "facility_id": plan.facility_id,
            "maintenance_type": plan.maintenance_type,
            "period_days": plan.period_days,
            "last_date": plan.last_date,
            "next_date": plan.next_date,
        },
    )
    session.commit()
    return plan_out(plan, facility_name)


def update_plan(
    session: Session, actor: User, plan_id: int, data: MaintenancePlanUpdate
) -> dict[str, Any]:
    """FR-28: a new period recalculates the next date; `is_active` (de)activates the plan."""
    plan = _plan_or_404(session, plan_id, for_update=True)
    sent = data.model_dump(include=data.model_fields_set)
    if sent.get("period_days", plan.period_days) is None:
        raise ValidationFailedError({"period_days": "Periyot boş olamaz."})
    if "is_active" in sent and sent["is_active"] is None:
        raise ValidationFailedError({"is_active": "Aktiflik değeri boş olamaz."})

    old_next_date = plan.next_date
    if "period_days" in sent and sent["period_days"] != plan.period_days:
        plan.period_days = sent["period_days"]
        if plan.last_date is not None:
            plan.next_date = calculate_next_date(plan.last_date, plan.period_days)
    deactivated = sent.get("is_active") is False and plan.is_active
    if "is_active" in sent:
        plan.is_active = sent["is_active"]

    # The plan's open "due" alerts no longer describe it (integration-map §4); the daily job
    # (FR-30) raises a new one if the plan is still due.
    if deactivated or plan.next_date != old_next_date:
        alerts.resolve_alerts(session, MAINTENANCE_ALERTS, plan_id=plan.plan_id)

    session.commit()
    return plan_out(plan, _facility_name(session, plan.facility_id))
