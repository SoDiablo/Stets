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
from datetime import datetime, timedelta
from functools import lru_cache
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertType, AuditLog, Role, RoleName, User
from app.core.security import hash_password
from app.core.time import today_local, utc_now
from app.modules.access.models import (
    AccessDirection,
    AccessLog,
    AccessMethod,
    AccessPass,
    AccessPoint,
    AccessResult,
)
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
    AreaType,
    Facility,
    FacilityClosure,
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
from app.modules.notifications.models import Notification
from app.modules.privacy.models import ErasureRequest
from app.modules.reservations.models import (
    AreaEquipmentLimit,
    Reservation,
    ReservationEquipmentRequest,
)
from app.modules.subscriptions.models import (
    CreditMovement,
    CreditMovementType,
    CreditPool,
    DurationKind,
    PaymentMethod,
    Subscription,
    SubscriptionNote,
    SubscriptionPayment,
    SubscriptionPlan,
    SubscriptionType,
)
from app.modules.users.models import MemberPhoto

TEST_PASSWORD = "Test-Parola-2026"
# Proje 2 staff roles; Proje 3 adds RoleName.UYE (member).
STAFF_ROLES = [RoleName.YONETICI, RoleName.DEPO_SORUMLUSU, RoleName.TEKNIK_PERSONEL]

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
        "phone": "0532 000 00 00",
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


# --- Proje 3 (P3-F0): closures, reservations, subscriptions, access, notifications ----------


def make_member(session: Session, person: Person | None = None, **overrides: Any) -> User:
    """Member account linked to its own person record (person type UYE)."""
    person = person or make_person(session, person_type=PersonType.UYE, team_unit=None)
    return make_user(session, RoleName.UYE, person_id=person.person_id, **overrides)


def _member(session: Session, member: User | None) -> User:
    return member or make_member(session)


def _next_hour_slot() -> datetime:
    """A distinct whole-hour UTC slot per call, so repeated reservations never share a slot."""
    return utc_now().replace(minute=0, second=0, microsecond=0) + timedelta(days=1, hours=_next())


def make_facility_closure(
    session: Session, facility: Facility | None = None, **overrides: Any
) -> FacilityClosure:
    starts_at = _next_hour_slot()
    values: dict[str, Any] = {
        "facility_id": (facility or make_facility(session)).facility_id,
        "starts_at": starts_at,
        "ends_at": starts_at + timedelta(hours=2),
        "reason": "Zemin onarımı",
        "created_by": make_user(session, RoleName.TEKNIK_PERSONEL).user_id,
    }
    values.update(overrides)
    return _save(session, FacilityClosure(**values))


def make_reservation(
    session: Session,
    facility: Facility | None = None,
    member: User | None = None,
    **overrides: Any,
) -> Reservation:
    """AKTIF one-hour reservation by a member for themself."""
    member = _member(session, member)
    starts_at = _next_hour_slot()
    values: dict[str, Any] = {
        "facility_id": (facility or make_facility(session)).facility_id,
        "member_user_id": member.user_id,
        "created_by": member.user_id,
        "starts_at": starts_at,
        "ends_at": starts_at + timedelta(hours=1),
    }
    values.update(overrides)
    return _save(session, Reservation(**values))


def make_reservation_equipment_request(
    session: Session, reservation: Reservation | None = None, **overrides: Any
) -> ReservationEquipmentRequest:
    values: dict[str, Any] = {
        "reservation_id": (reservation or make_reservation(session)).reservation_id,
        "equipment_id": make_equipment(session).equipment_id,
        "requested_qty": 2,
    }
    values.update(overrides)
    return _save(session, ReservationEquipmentRequest(**values))


def make_area_equipment_limit(session: Session, **overrides: Any) -> AreaEquipmentLimit:
    values: dict[str, Any] = {
        "area_type": AreaType.HALI_SAHA,
        "equipment_id": make_equipment(session).equipment_id,
        "max_qty": 2,
    }
    values.update(overrides)
    return _save(session, AreaEquipmentLimit(**values))


def make_subscription(
    session: Session, member: User | None = None, **overrides: Any
) -> Subscription:
    """Unlimited (SINIRSIZ) one-month subscription starting today, payment pending."""
    today = today_local()
    values: dict[str, Any] = {
        "member_user_id": _member(session, member).user_id,
        "subscription_type": SubscriptionType.SINIRSIZ,
        "starts_on": today,
        "ends_on": today + timedelta(days=30),
        "created_by": make_user(session, RoleName.TEKNIK_PERSONEL).user_id,
    }
    values.update(overrides)
    return _save(session, Subscription(**values))


def make_plan(session: Session, **overrides: Any) -> SubscriptionPlan:
    """Active monthly plan without an offer period."""
    values: dict[str, Any] = {
        "name": f"Plan {next(_numbers)}",
        "subscription_type": SubscriptionType.SINIRSIZ,
        "duration_kind": DurationKind.AYLIK,
        "price": 1000,
        "sort_order": 100,
        "created_by": make_user(session, RoleName.YONETICI).user_id,
    }
    values.update(overrides)
    return _save(session, SubscriptionPlan(**values))


def make_payment(session: Session, **overrides: Any) -> SubscriptionPayment:
    values: dict[str, Any] = {
        "subscription_id": None,
        "amount": 100,
        "method": PaymentMethod.NAKIT,
        "paid_at": utc_now(),
        "recorded_by": make_user(session, RoleName.TEKNIK_PERSONEL).user_id,
    }
    values.update(overrides)
    values["subscription_id"] = (
        values["subscription_id"] or make_subscription(session, price=1000).subscription_id
    )
    return _save(session, SubscriptionPayment(**values))


def make_note(session: Session, **overrides: Any) -> SubscriptionNote:
    values: dict[str, Any] = {
        "note": "Arandı.",
        "created_by": make_user(session, RoleName.TEKNIK_PERSONEL).user_id,
    }
    values.update(overrides)
    if "subscription_id" not in values:
        values["subscription_id"] = make_subscription(session).subscription_id
    return _save(session, SubscriptionNote(**values))


def make_erasure_request(session: Session, **overrides: Any) -> ErasureRequest:
    if "member_user_id" not in overrides:
        overrides["member_user_id"] = make_member(session).user_id
    return _save(session, ErasureRequest(**overrides))


def make_member_photo(session: Session, member: User | None = None) -> MemberPhoto:
    user_id = _member(session, member).user_id
    return _save(
        session,
        MemberPhoto(
            user_id=user_id,
            image=b"jpeg",
            content_type="image/jpeg",
            updated_by=user_id,
            updated_at=utc_now(),
            consent_by=user_id,
            consent_at=utc_now(),
        ),
    )


def make_credit_movement(
    session: Session, member: User | None = None, **overrides: Any
) -> CreditMovement:
    """System-granted +1 hour make-up credit (TELAFI pool)."""
    values: dict[str, Any] = {
        "member_user_id": _member(session, member).user_id,
        "pool": CreditPool.TELAFI,
        "movement_type": CreditMovementType.TELAFI,
        "hours": 1,
    }
    values.update(overrides)
    return _save(session, CreditMovement(**values))


def make_access_point(
    session: Session, facility: Facility | None = None, **overrides: Any
) -> AccessPoint:
    values: dict[str, Any] = {
        "facility_id": (facility or make_facility(session)).facility_id,
        "direction": AccessDirection.GIRIS,
        "code": f"KAPI-{_next():06d}",
        "created_by": make_user(session, RoleName.TEKNIK_PERSONEL).user_id,
    }
    values.update(overrides)
    return _save(session, AccessPoint(**values))


def make_access_pass(session: Session, member: User | None = None, **overrides: Any) -> AccessPass:
    now = utc_now()
    values: dict[str, Any] = {
        "member_user_id": _member(session, member).user_id,
        "code": f"PASS-{_next():06d}",
        "valid_from": now,
        "valid_until": now + timedelta(hours=3),
        "max_uses": 2,
        "created_by": make_user(session, RoleName.TEKNIK_PERSONEL).user_id,
    }
    values.update(overrides)
    return _save(session, AccessPass(**values))


def make_access_log(session: Session, member: User | None = None, **overrides: Any) -> AccessLog:
    """Accepted QR_OKUT entry."""
    values: dict[str, Any] = {
        "member_user_id": _member(session, member).user_id,
        "facility_id": make_facility(session).facility_id,
        "direction": AccessDirection.GIRIS,
        "method": AccessMethod.QR_OKUT,
        "result": AccessResult.KABUL,
    }
    values.update(overrides)
    return _save(session, AccessLog(**values))


def make_notification(session: Session, user: User | None = None, **overrides: Any) -> Notification:
    values: dict[str, Any] = {
        "user_id": _member(session, user).user_id,
        "title": "Test bildirimi",
        "message": "Randevunuz onaylandı.",
    }
    values.update(overrides)
    return _save(session, Notification(**values))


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
    "facility_closures": make_facility_closure,
    "reservations": make_reservation,
    "reservation_equipment_requests": make_reservation_equipment_request,
    "area_equipment_limits": make_area_equipment_limit,
    "subscriptions": make_subscription,
    "subscription_plans": make_plan,
    "subscription_payments": make_payment,
    "subscription_notes": make_note,
    "member_photos": make_member_photo,
    "privacy_erasure_requests": make_erasure_request,
    "privacy_settings": None,  # one fixed row
    "credit_movements": make_credit_movement,
    "access_points": make_access_point,
    "access_passes": make_access_pass,
    "access_logs": make_access_log,
    "notifications": make_notification,
}
