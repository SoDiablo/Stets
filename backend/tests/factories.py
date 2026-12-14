"""Test data factories — one `make_<table>` function per table (owner: Kusai).

    from tests.factories import make_assignment, make_equipment

    def test_something(db_session):
        ball = make_equipment(db_session, name="Futbol Topu", stock_qty=10, min_stock=5)
        assignment = make_assignment(db_session, equipment=ball, quantity=2)

Rules:
- Each factory inserts **one row** with valid defaults (all CHECK constraints satisfied), flushes
  and returns the ORM object with database defaults loaded. Missing parents are created
  automatically; pass your own (`equipment=ball`) to share them.
- Any column can be overridden with a keyword argument (`status=EquipmentStatus.PASIF`).
- Factories insert rows **directly**: they do not apply business rules (`make_assignment` does not
  reduce stock, `make_fault_report` does not move quantities). Test business rules through the
  module's service functions or the API, and use factories only to prepare the data.
- Unique values (e-mail, names, serial numbers) get a running number, so factories can be called
  repeatedly in one test.
"""

import hashlib
import itertools
import secrets
from datetime import timedelta
from functools import lru_cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertType, AuditLog, Role, RoleName, User
from app.core.security import hash_password
from app.core.time import today_local, utc_now
from app.modules.assignments.models import (
    Assignment,
    AssignmentException,
    AssignmentReturn,
    Person,
    PersonType,
    ReturnCondition,
)
from app.modules.auth.models import PasswordResetToken
from app.modules.facilities.facilities.models import (
    Facility,
    FacilityStatus,
    FacilityStatusHistory,
)
from app.modules.facilities.faults.models import (
    FaultReport,
    FaultSeverity,
    ScrapRequest,
    ScrapRequestStatus,
)
from app.modules.facilities.maintenance.models import (
    MaintenancePlan,
    MaintenanceRecord,
    MaintenanceType,
)
from app.modules.inventory.models import (
    Category,
    Equipment,
    MovementDirection,
    MovementType,
    StockMovement,
    TrackType,
)

TEST_PASSWORD = "Test-Parola-2026"

_numbers = itertools.count(1)


def _next() -> int:
    return next(_numbers)


def _save[Model](session: Session, obj: Model) -> Model:
    session.add(obj)
    session.flush()
    session.refresh(obj)
    return obj


# --- Core: roles, users, alerts, audit_logs ----------------------------------------------------


@lru_cache
def cached_password_hash(password: str) -> str:
    """bcrypt cost 12 takes ~0.25 s; hash each test password only once per test run."""
    return hash_password(password)


def get_role(session: Session, role: RoleName) -> Role:
    """Roles are seeded by migration 0001 (never created by tests)."""
    found = session.scalar(select(Role).where(Role.role_name == role.value))
    if found is None:
        raise LookupError(f"role {role} is missing; roles are seeded by migration 0001")
    return found


def role_id(session: Session, role: RoleName) -> int:
    return get_role(session, role).role_id


def make_user(
    session: Session,
    role: RoleName = RoleName.YONETICI,
    *,
    password: str = TEST_PASSWORD,
    **overrides: Any,
) -> User:
    """User with password TEST_PASSWORD (or `password`); e-mail `<role>-<n>@test.local`."""
    values: dict[str, Any] = {
        "role_id": role_id(session, role),
        "full_name": "Test Kullanıcı",
        "email": f"{role.value.lower()}-{_next()}@test.local",
        "password_hash": cached_password_hash(password),
        "is_active": True,
    }
    values.update(overrides)
    return _save(session, User(**values))


def make_alert(
    session: Session, alert_type: AlertType = AlertType.DUSUK_STOK, **overrides: Any
) -> Alert:
    """Alert with the identifying target its type needs (created if not given)."""
    values: dict[str, Any] = {"alert_type": alert_type, "message": "Test uyarısı"}
    values.update(overrides)
    targets = ("equipment_id", "facility_id", "assignment_id", "plan_id")
    if not any(values.get(target) for target in targets):
        if alert_type == AlertType.DUSUK_STOK:
            values["equipment_id"] = make_equipment(session).equipment_id
        elif alert_type == AlertType.IADE_GECIKTI:
            values["assignment_id"] = make_assignment(session).assignment_id
        else:
            plan = make_maintenance_plan(session)
            values["plan_id"], values["facility_id"] = plan.plan_id, plan.facility_id
    return _save(session, Alert(**values))


def make_audit_log(session: Session, user: User | None = None, **overrides: Any) -> AuditLog:
    """Audit row inserted directly (services write audit rows through `audit.log`)."""
    user = user or make_user(session)
    values: dict[str, Any] = {
        "user_id": user.user_id,
        "action": "LOGIN_SUCCESS",
        "entity_type": "user",
        "entity_id": user.user_id,
        "created_at": utc_now(),
    }
    values.update(overrides)
    return _save(session, AuditLog(**values))


def make_password_reset_token(
    session: Session, user: User | None = None, *, token: str | None = None, **overrides: Any
) -> PasswordResetToken:
    """Stores the SHA-256 of `token` (random if not given); valid for 30 minutes (P-02)."""
    user = user or make_user(session)
    raw = token or secrets.token_urlsafe(32)
    values: dict[str, Any] = {
        "user_id": user.user_id,
        "token_hash": hashlib.sha256(raw.encode()).hexdigest(),
        "expires_at": utc_now() + timedelta(minutes=30),
    }
    values.update(overrides)
    return _save(session, PasswordResetToken(**values))


# --- Inventory (Lina) ---------------------------------------------------------------------------


def make_category(session: Session, **overrides: Any) -> Category:
    values: dict[str, Any] = {"category_name": f"Kategori {_next()}"}
    values.update(overrides)
    return _save(session, Category(**values))


def make_equipment(
    session: Session,
    category: Category | None = None,
    *,
    serial: bool = False,
    **overrides: Any,
) -> Equipment:
    """Counted (SAYIMLI) product with stock 10 / minimum 2; `serial=True` → one SERINO unit."""
    category = category or make_category(session)
    number = _next()
    values: dict[str, Any] = {
        "category_id": category.category_id,
        "name": f"Ekipman {number}",
        "track_type": TrackType.SAYIMLI,
        "unit": "adet",
        "stock_qty": 10,
        "min_stock": 2,
    }
    if serial:
        values.update(track_type=TrackType.SERINO, serial_no=f"SN-{number:06d}", stock_qty=1)
        values["min_stock"] = 0
    values.update(overrides)
    return _save(session, Equipment(**values))


def make_stock_movement(
    session: Session,
    equipment: Equipment | None = None,
    user: User | None = None,
    **overrides: Any,
) -> StockMovement:
    """GIRIS movement of 1 unit; for DUZELTME a direction (ARTI) is filled in automatically."""
    equipment = equipment or make_equipment(session)
    user = user or make_user(session, RoleName.DEPO_SORUMLUSU)
    values: dict[str, Any] = {
        "equipment_id": equipment.equipment_id,
        "user_id": user.user_id,
        "movement_type": MovementType.GIRIS,
        "quantity": 1,
        "movement_date": utc_now(),
    }
    values.update(overrides)
    if values["movement_type"] == MovementType.DUZELTME:
        values.setdefault("direction", MovementDirection.ARTI)
    return _save(session, StockMovement(**values))


# --- Assignments (Hussam) -----------------------------------------------------------------------


def make_person(session: Session, **overrides: Any) -> Person:
    values: dict[str, Any] = {
        "full_name": f"Sporcu {_next()}",
        "person_type": PersonType.SPORCU,
        "team_unit": "U19",
    }
    values.update(overrides)
    return _save(session, Person(**values))


def make_assignment(
    session: Session,
    equipment: Equipment | None = None,
    person: Person | None = None,
    issued_by: User | None = None,
    **overrides: Any,
) -> Assignment:
    """Open assignment of 1 unit, issued today (Istanbul), due in 7 days."""
    equipment = equipment or make_equipment(session)
    person = person or make_person(session)
    issued_by = issued_by or make_user(session, RoleName.DEPO_SORUMLUSU)
    today = today_local()
    values: dict[str, Any] = {
        "equipment_id": equipment.equipment_id,
        "person_id": person.person_id,
        "issued_by": issued_by.user_id,
        "quantity": 1,
        "issue_date": today,
        "due_date": today + timedelta(days=7),
    }
    values.update(overrides)
    return _save(session, Assignment(**values))


def make_assignment_return(
    session: Session,
    assignment: Assignment | None = None,
    received_by: User | None = None,
    **overrides: Any,
) -> AssignmentReturn:
    """SAGLAM return of 1 unit today; a HASARLI return gets a fault report automatically."""
    assignment = assignment or make_assignment(session)
    received_by = received_by or make_user(session, RoleName.DEPO_SORUMLUSU)
    values: dict[str, Any] = {
        "assignment_id": assignment.assignment_id,
        "quantity": 1,
        "return_condition": ReturnCondition.SAGLAM,
        "return_date": today_local(),
        "received_by": received_by.user_id,
    }
    values.update(overrides)
    if values["return_condition"] == ReturnCondition.HASARLI and not values.get("fault_id"):
        values["fault_id"] = make_fault_report(
            session, reported_by=received_by, equipment_id=assignment.equipment_id
        ).fault_id
    return _save(session, AssignmentReturn(**values))


def make_assignment_exception(
    session: Session,
    person: Person | None = None,
    approved_by: User | None = None,
    **overrides: Any,
) -> AssignmentException:
    """Unused Yönetici exception for a person (BR-09)."""
    person = person or make_person(session)
    approved_by = approved_by or make_user(session, RoleName.YONETICI)
    values: dict[str, Any] = {
        "person_id": person.person_id,
        "approved_by": approved_by.user_id,
        "reason": "Turnuva öncesi istisna",
    }
    values.update(overrides)
    return _save(session, AssignmentException(**values))


def make_scrap_request(
    session: Session,
    fault: FaultReport | None = None,
    requested_by: User | None = None,
    **overrides: Any,
) -> ScrapRequest:
    fault = fault or make_fault_report(session)
    requested_by = requested_by or make_user(session, RoleName.TEKNIK_PERSONEL)
    values: dict[str, Any] = {
        "fault_id": fault.fault_id,
        "equipment_id": fault.equipment_id,
        "quantity": fault.affected_qty or 1,
        "reason": "Onarılamayan ekipman",
        "requested_by": requested_by.user_id,
        "status": ScrapRequestStatus.BEKLIYOR,
        "requested_at": utc_now(),
    }
    values.update(overrides)
    return _save(session, ScrapRequest(**values))


# --- Facilities, maintenance, faults (Hilana) ---------------------------------------------------


def make_facility(session: Session, **overrides: Any) -> Facility:
    values: dict[str, Any] = {
        "name": f"Saha {_next()}",
        "facility_type": "Futbol Sahası",
        "surface_type": "Doğal Çim",
        "capacity": 22,
    }
    values.update(overrides)
    return _save(session, Facility(**values))


def make_facility_status_history(
    session: Session,
    facility: Facility | None = None,
    changed_by: User | None = None,
    **overrides: Any,
) -> FacilityStatusHistory:
    facility = facility or make_facility(session)
    changed_by = changed_by or make_user(session, RoleName.TEKNIK_PERSONEL)
    values: dict[str, Any] = {
        "facility_id": facility.facility_id,
        "old_status": FacilityStatus.ACIK,
        "new_status": FacilityStatus.BAKIMDA,
        "reason": "Planlı bakım",
        "changed_by": changed_by.user_id,
        "changed_at": utc_now(),
    }
    values.update(overrides)
    return _save(session, FacilityStatusHistory(**values))


def make_maintenance_plan(
    session: Session, facility: Facility | None = None, **overrides: Any
) -> MaintenancePlan:
    """Active weekly mowing plan, next due in 7 days."""
    facility = facility or make_facility(session)
    values: dict[str, Any] = {
        "facility_id": facility.facility_id,
        "maintenance_type": MaintenanceType.BICME,
        "period_days": 7,
        "next_date": today_local() + timedelta(days=7),
    }
    values.update(overrides)
    return _save(session, MaintenancePlan(**values))


def make_maintenance_record(
    session: Session,
    facility: Facility | None = None,
    performed_by: User | None = None,
    **overrides: Any,
) -> MaintenanceRecord:
    """Facility maintenance done today.

    For an equipment repair pass `equipment_id=…, facility_id=None`.
    """
    performed_by = performed_by or make_user(session, RoleName.TEKNIK_PERSONEL)
    values: dict[str, Any] = {
        "performed_by": performed_by.user_id,
        "maintenance_type": MaintenanceType.BICME.value,
        "maintenance_date": today_local(),
        "duration_min": 60,
    }
    values.update(overrides)
    if "facility_id" not in values and "equipment_id" not in values:
        values["facility_id"] = (facility or make_facility(session)).facility_id
    return _save(session, MaintenanceRecord(**values))


def make_fault_report(
    session: Session,
    equipment: Equipment | None = None,
    reported_by: User | None = None,
    **overrides: Any,
) -> FaultReport:
    """Open equipment fault (1 unit). For a facility fault pass `facility_id=…`."""
    values: dict[str, Any] = {
        "description": "Test arıza kaydı",
        "severity": FaultSeverity.ORTA,
    }
    values.update(overrides)
    if "reported_by" not in values:
        values["reported_by"] = (
            reported_by or make_user(session, RoleName.TEKNIK_PERSONEL)
        ).user_id
    if not values.get("facility_id") and not values.get("equipment_id"):
        values["equipment_id"] = (equipment or make_equipment(session)).equipment_id
    if values.get("equipment_id"):
        values.setdefault("affected_qty", 1)
    return _save(session, FaultReport(**values))


# Table name → factory; a test checks that every table in the schema has one.
FACTORIES = {
    "roles": None,  # seeded by migration 0001; use get_role()
    "users": make_user,
    "alerts": make_alert,
    "audit_logs": make_audit_log,
    "password_reset_tokens": make_password_reset_token,
    "categories": make_category,
    "equipment": make_equipment,
    "stock_movements": make_stock_movement,
    "persons": make_person,
    "assignments": make_assignment,
    "assignment_returns": make_assignment_return,
    "assignment_exceptions": make_assignment_exception,
    "facilities": make_facility,
    "facility_status_history": make_facility_status_history,
    "maintenance_plans": make_maintenance_plan,
    "maintenance_records": make_maintenance_record,
    "fault_reports": make_fault_report,
    "scrap_requests": make_scrap_request,
}
