"""Maintenance (plans and records) — service layer.

Owner: Hilana (hilananassar). Filled by: M2-HIL-02 (plans), M2-HIL-03 (records).

Business rules live here. Other modules import only this file — never repository.py or models.py.

Plans (FR-27, FR-28, BR-11):
- Maintenance types per area type (P3-Hi2, #131: MAINTENANCE_TYPES_BY_AREA); the period is
  1–365 days (schema + database CHECK).
- `next_date = last_date + period_days`. Without a last date the user gives the first planned
  date; a different `next_date` next to a `last_date` breaks BR-11 and is refused.
- A new period recalculates `next_date` from `last_date`. A plan without a last date keeps its
  first planned date until the first maintenance is recorded.
- Only a plan without records can be deleted (#178); `is_active=false` deactivates one.
  Deactivating a plan or moving its next date resolves the plan's open maintenance alerts
  (integration-map §4); the daily job raises a new one if the plan is still due (FR-30).

Records (FR-29, FR-31, FR-32, BR-13, BR-15) — SRS §8.3, integration-map F4:
- Exactly one target: a facility (fields and other facilities, FR-32) or an equipment unit
  (serial-numbered items only, FR-32; read through inventory.get_equipment, a counted SAYIMLI
  product is refused with 400). Date not in the future.
- In one transaction: insert the record; if it belongs to a plan, `last_date` becomes the record
  date (never moved back by an older, back-dated record) and `next_date = last_date + period`;
  the plan's open BAKIM_YAKLASIYOR / BAKIM_GECIKTI alerts are resolved; audit MAINTENANCE_RECORDED.
- Records are never edited or deleted (BR-15): there is no update or delete function.
"""

from datetime import date, timedelta
from typing import Any

import sqlalchemy as sa
from sqlalchemy.orm import Session

from app.core import alerts, audit, deletion
from app.core.audit import AuditAction
from app.core.errors import NotFoundError, ValidationFailedError
from app.core.models import AlertType, User
from app.core.pagination import Page, PageParams, apply_sort, paginate
from app.core.time import today_local
from app.modules.facilities.facilities.service import AreaType
from app.modules.facilities.maintenance import repository
from app.modules.facilities.maintenance.models import (
    MaintenancePlan,
    MaintenanceRecord,
    MaintenanceType,
)
from app.modules.facilities.maintenance.schemas import (
    MaintenancePlanCreate,
    MaintenancePlanUpdate,
    MaintenanceRecordCreate,
)

PLAN_ENTITY = "maintenance_plan"
RECORD_ENTITY = "maintenance_record"

deletion.register(
    deletion.Kind.MAINTENANCE_PLAN,
    deletion.Rule(
        MaintenancePlan,
        PLAN_ENTITY,
        name="maintenance_type",
        creation=frozenset({AuditAction.MAINTENANCE_PLAN_CREATED}),
        # Raised and resolved by the daily job from the plan's date.
        created_with={"alerts": lambda _table: sa.true()},
    ),
)

# FR-30: "upcoming" means due within the next 3 days (today … today+3).
UPCOMING_WINDOW_DAYS = 3

# Turkish labels for texts stored by the backend (alert messages); same as the frontend labels.
MAINTENANCE_TYPE_LABELS: dict[MaintenanceType, str] = {
    MaintenanceType.BICME: "Biçme",
    MaintenanceType.HAVALANDIRMA: "Havalandırma",
    MaintenanceType.GUBRELEME: "Gübreleme",
    MaintenanceType.SULAMA: "Sulama",
    MaintenanceType.CIM_EKIMI: "Çim Ekimi",
    MaintenanceType.ILACLAMA: "İlaçlama",
    MaintenanceType.ZEMIN_TEMIZLIGI: "Zemin Temizliği",
    MaintenanceType.CIZGI_ZEMIN_BOYAMA: "Çizgi / Zemin Boyama",
    MaintenanceType.FILE_KONTROLU: "File Kontrolü",
    MaintenanceType.POTA_KONTROLU: "Pota Kontrolü",
    MaintenanceType.SU_ANALIZI: "Su Analizi (Klor / pH)",
    MaintenanceType.FILTRE_TEMIZLIGI: "Filtre Temizliği",
    MaintenanceType.HIJYEN_DEZENFEKSIYON: "Hijyen / Dezenfeksiyon",
    MaintenanceType.CIHAZ_BAKIMI: "Cihaz Bakımı",
    MaintenanceType.TESISAT_KONTROLU: "Tesisat Kontrolü",
}

# P3-Hi2 (#131): the maintenance types of each area type (mapping approved by Kusai).
_M = MaintenanceType
_SUPPORT_AREA_TYPES = (_M.HIJYEN_DEZENFEKSIYON, _M.TESISAT_KONTROLU)
MAINTENANCE_TYPES_BY_AREA: dict[AreaType, tuple[MaintenanceType, ...]] = {
    AreaType.HALI_SAHA: (
        _M.BICME,
        _M.HAVALANDIRMA,
        _M.GUBRELEME,
        _M.SULAMA,
        _M.CIM_EKIMI,
        _M.ILACLAMA,
    ),
    AreaType.TENIS: (_M.ZEMIN_TEMIZLIGI, _M.CIZGI_ZEMIN_BOYAMA, _M.FILE_KONTROLU),
    AreaType.BASKETBOL: (_M.ZEMIN_TEMIZLIGI, _M.CIZGI_ZEMIN_BOYAMA, _M.POTA_KONTROLU),
    AreaType.VOLEYBOL: (_M.ZEMIN_TEMIZLIGI, _M.CIZGI_ZEMIN_BOYAMA, _M.FILE_KONTROLU),
    AreaType.YUZME_HAVUZU: (_M.SU_ANALIZI, _M.FILTRE_TEMIZLIGI, _M.HIJYEN_DEZENFEKSIYON),
    AreaType.FITNESS: (_M.CIHAZ_BAKIMI, _M.HIJYEN_DEZENFEKSIYON),
    AreaType.SOYUNMA_ODASI: _SUPPORT_AREA_TYPES,
    AreaType.DUS: _SUPPORT_AREA_TYPES,
    AreaType.ORTAK_ALAN: _SUPPORT_AREA_TYPES,
}
del _M
MAINTENANCE_ALERTS = (AlertType.BAKIM_YAKLASIYOR, AlertType.BAKIM_GECIKTI)

FACILITY_NOT_FOUND = "Saha bulunamadı."
PLAN_NOT_FOUND = "Bakım planı bulunamadı."
FIRST_DATE_REQUIRED = "Son bakım tarihi yoksa ilk planlı bakım tarihini girin."
NEXT_DATE_MISMATCH = (
    "Sonraki bakım tarihi, son bakım tarihi ile periyottan hesaplanır "
    "(son bakım + periyot = {expected})."
)
ONE_TARGET = "Bakım kaydı bir sahaya veya bir ekipmana bağlanmalıdır; ikisine birden bağlanamaz."
FUTURE_DATE = "Bakım tarihi gelecekte olamaz."
PLAN_OF_OTHER_FACILITY = "Seçilen bakım planı bu sahaya ait değil."
NOT_SERIAL = "Bakım kaydı yalnızca seri numaralı ekipmana girilebilir."
DATE_RANGE = "Başlangıç tarihi bitiş tarihinden sonra olamaz."
TYPE_NOT_FOR_AREA = "Bu bakım türü bu alanın türüne uygun değil. Uygun türler: {types}."


def maintenance_types_for(area_type: AreaType) -> tuple[MaintenanceType, ...]:
    """P3-Hi2 (#131): the maintenance types allowed for an area type."""
    return MAINTENANCE_TYPES_BY_AREA.get(area_type, ())


def _check_type_for_area(field: str, maintenance_type: str, area_type: AreaType) -> None:
    """400 when a maintenance type code does not belong to the area type (Turkish message)."""
    allowed = maintenance_types_for(area_type)
    if maintenance_type not in allowed:
        raise ValidationFailedError(
            {
                field: TYPE_NOT_FOR_AREA.format(
                    types=", ".join(MAINTENANCE_TYPE_LABELS[item] for item in allowed),
                )
            }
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


def _facility(session: Session, facility_id: int):
    facility = repository.get_facility(session, facility_id)
    if facility is None:
        raise NotFoundError(FACILITY_NOT_FOUND)
    return facility


def _facility_name(session: Session, facility_id: int) -> str:
    return _facility(session, facility_id).name


# --- Plans: writing (Teknik Personel) -----------------------------------------------------------


def create_plan(session: Session, actor: User, data: MaintenancePlanCreate) -> dict[str, Any]:
    """FR-27, FR-28, BR-11: a new active plan with its next date.

    P3-Hi2 (#131): the type must belong to the area type. Older plans keep their type; they are
    not checked again when edited (only the period and the active flag can change).
    """
    facility = _facility(session, data.facility_id)
    facility_name = facility.name
    _check_type_for_area("maintenance_type", data.maintenance_type, facility.area_type)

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


# --- Records -------------------------------------------------------------------------------------


def _inventory() -> Any:
    """Lina's inventory service (integration-map §2), imported when first needed."""
    from app.modules.inventory import service as inventory_service

    return inventory_service


def _equipment_label(session: Session, equipment_id: int) -> tuple[str | None, str | None]:
    equipment = _inventory().get_equipment(session, equipment_id)
    return equipment.name, equipment.serial_no


def record_out(
    session: Session,
    record: MaintenanceRecord,
    facility_name: str | None,
    performer_name: str,
    equipment_labels: dict[int, tuple[str | None, str | None]] | None = None,
) -> dict[str, Any]:
    equipment_name = serial_no = None
    if record.equipment_id is not None:
        labels = equipment_labels if equipment_labels is not None else {}
        if record.equipment_id not in labels:
            labels[record.equipment_id] = _equipment_label(session, record.equipment_id)
        equipment_name, serial_no = labels[record.equipment_id]
    return {
        "record_id": record.record_id,
        "plan_id": record.plan_id,
        "facility_id": record.facility_id,
        "facility_name": facility_name,
        "equipment_id": record.equipment_id,
        "equipment_name": equipment_name,
        "serial_no": serial_no,
        "maintenance_type": record.maintenance_type,
        "maintenance_date": record.maintenance_date,
        "materials_used": record.materials_used,
        "duration_min": record.duration_min,
        "notes": record.notes,
        "performed_by": record.performed_by,
        "performed_by_name": performer_name,
    }


def list_records(
    session: Session,
    params: PageParams,
    *,
    facility_id: int | None = None,
    equipment_id: int | None = None,
    maintenance_type: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    sort: str | None = None,
) -> Page[Any]:
    """FR-31: maintenance history, newest first, filtered by target, type and date range."""
    if date_from is not None and date_to is not None and date_from > date_to:
        raise ValidationFailedError({"date_from": DATE_RANGE})
    statement = repository.records_query(
        facility_id=facility_id,
        equipment_id=equipment_id,
        maintenance_type=maintenance_type,
        date_from=date_from,
        date_to=date_to,
    )
    statement = apply_sort(
        statement, sort, repository.RECORD_SORT_FIELDS, default="-maintenance_date"
    ).order_by(MaintenanceRecord.record_id.desc())
    rows = paginate(session, statement, params)
    labels: dict[int, tuple[str | None, str | None]] = {}
    items = [
        record_out(session, record, facility_name, performer, labels)
        for record, facility_name, performer in rows.items
    ]
    return Page(items=items, total=rows.total, page=rows.page, page_size=rows.page_size)


def create_record(session: Session, actor: User, data: MaintenanceRecordCreate) -> dict[str, Any]:
    """FR-29 / SRS §8.3: save a performed maintenance and move the plan forward."""
    # BR-13: exactly one target and no future date (the database also checks the target).
    if (data.facility_id is None) == (data.equipment_id is None):
        raise ValidationFailedError({"facility_id": ONE_TARGET, "equipment_id": ONE_TARGET})
    if data.maintenance_date > today_local():
        raise ValidationFailedError({"maintenance_date": FUTURE_DATE})

    facility = facility_name = None
    if data.facility_id is not None:
        facility = _facility(session, data.facility_id)
        facility_name = facility.name
    else:
        # FR-32: a serial-numbered unit from Lina's inventory (404 if it does not exist,
        # 400 for a counted SAYIMLI product).
        inventory = _inventory()
        equipment = inventory.get_equipment(session, data.equipment_id)
        if equipment.track_type != inventory.TrackType.SERINO:
            raise ValidationFailedError({"equipment_id": NOT_SERIAL})

    plan = None
    if data.plan_id is not None:
        plan = _plan_or_404(session, data.plan_id, for_update=True)
        if plan.facility_id != data.facility_id:
            raise ValidationFailedError({"plan_id": PLAN_OF_OTHER_FACILITY})

    # P3-Hi2 (#131): a maintenance type code must fit the area. A free text (a repair, FR-32)
    # is not a type; an older plan's own type is still accepted for that plan.
    if (
        facility is not None
        and data.maintenance_type in MaintenanceType.__members__
        and not (plan is not None and data.maintenance_type == plan.maintenance_type)
    ):
        _check_type_for_area("maintenance_type", data.maintenance_type, facility.area_type)

    record = repository.add_record(
        session,
        MaintenanceRecord(
            plan_id=data.plan_id,
            facility_id=data.facility_id,
            equipment_id=data.equipment_id,
            performed_by=actor.user_id,
            maintenance_type=data.maintenance_type,
            maintenance_date=data.maintenance_date,
            materials_used=data.materials_used,
            duration_min=data.duration_min,
            notes=data.notes,
        ),
    )

    if plan is not None:
        # FR-28, BR-11: the last maintenance is the latest recorded one.
        if plan.last_date is None or data.maintenance_date >= plan.last_date:
            plan.last_date = data.maintenance_date
            plan.next_date = calculate_next_date(plan.last_date, plan.period_days)
        # SRS §8.3 step 14 / FR-30: the maintenance is done, its due alerts are closed.
        alerts.resolve_alerts(session, MAINTENANCE_ALERTS, plan_id=plan.plan_id)

    audit.log(
        session,
        actor.user_id,
        AuditAction.MAINTENANCE_RECORDED,
        RECORD_ENTITY,
        record.record_id,
        {
            "plan_id": record.plan_id,
            "facility_id": record.facility_id,
            "equipment_id": record.equipment_id,
            "maintenance_type": record.maintenance_type,
            "maintenance_date": record.maintenance_date,
            "next_date": plan.next_date if plan is not None else None,
        },
    )
    session.commit()

    return {
        "record": record_out(
            session, record, facility_name, repository.user_name(session, actor.user_id)
        ),
        "plan": plan_out(plan, facility_name or "") if plan is not None else None,
    }
