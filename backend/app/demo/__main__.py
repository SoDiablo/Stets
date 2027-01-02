"""Load the presentation data (K3, #30). Owner: Kusai.

In backend/, after `alembic upgrade head`, on a database without products:

    python -m app.demo --check    # list the steps: ready / waiting / not written yet
    python -m app.demo            # run every ready step, then list what is still missing
    python -m app.demo --base-date 2027-01-08    # dates relative to that day instead of today

Running it again on the same database creates nothing new: every step skips what already exists.

Every step calls the members' SERVICE functions with their own request schemas - the code behind the
API endpoints - so the stock figures, the movements, the alerts and the audit rows are exactly as if
a user had done the work. No row is written by hand and no repository is used directly. A step that
cannot be done (for example a fault on a product without stock) is reported, never forced through.

The steps skip what already exists, so the command can be run again: a second run creates nothing
new and no duplicate stock movements. Refused when APP_ENV=production (same rule as app.seed).
"""

import argparse
import sys
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta

from sqlalchemy import func, select
from sqlalchemy.orm import Session

import app.models  # noqa: F401  (registers every table on Base.metadata)
from app.core.config import get_settings
from app.core.database import get_sessionmaker
from app.core.models import RoleName, User
from app.core.time import frozen_time, local_timezone, today_local, utc_now
from app.demo import data, reservations
from app.demo.readiness import not_ready
from app.modules.access import service as access_service
from app.modules.access.models import AccessDirection
from app.modules.assignments import jobs as assignments_jobs
from app.modules.assignments import service as assignments_service
from app.modules.assignments.models import Assignment, AssignmentReturn, Person
from app.modules.assignments.schemas import AssignmentCreate, AssignmentReturnCreate, PersonCreate
from app.modules.facilities import jobs as facilities_jobs
from app.modules.facilities.facilities import service as facilities_service
from app.modules.facilities.facilities.models import Facility
from app.modules.facilities.facilities.schemas import FacilityCreate
from app.modules.facilities.faults import service as faults_service
from app.modules.facilities.faults.models import FaultReport
from app.modules.facilities.faults.schemas import FaultCreate, FaultTransition
from app.modules.facilities.maintenance import service as maintenance_service
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceRecord
from app.modules.facilities.maintenance.schemas import (
    MaintenancePlanCreate,
    MaintenanceRecordCreate,
)
from app.modules.inventory import service as inventory_service
from app.modules.inventory.models import Category, Equipment
from app.modules.inventory.schemas import CategoryCreate, EquipmentCreate
from app.seed import DEMO_USERS, SeedError, demo_password_from, seed_demo_data

READY, WAITING, NOT_WRITTEN = "hazır", "bekliyor", "yazılmadı"

# FR-34: a fault moves one step at a time; data.FAULTS names the status to stop at.
FAULT_FLOW = ("ACIK", "INCELEMEDE", "ONARIMDA", "COZULDU")


@dataclass(frozen=True)
class Step:
    title: str
    needs: tuple[str, ...]  # deliverable keys (app/demo/readiness.py)
    run: Callable[[Session, str], None] | None  # None: step body comes when `needs` are merged

    def status(self) -> tuple[str, str]:
        missing = not_ready(*self.needs)
        if missing:
            return WAITING, " | ".join(missing)
        if self.run is None:
            return NOT_WRITTEN, "üyelerin kodu hazır; adım K3'te yazılacak"
        return READY, ""


# --- Helpers -----------------------------------------------------------------------------------


def _demo_user(session: Session, role: RoleName) -> User:
    """The demo account of a role (step 1): the author in the audit log."""
    email = next(email for _, email, user_role, _ in DEMO_USERS if user_role == role)
    return session.scalars(select(User).where(User.email == email)).one()


def _by_name(session: Session, model, column, name: str):
    """One row by name, or None."""
    return session.scalars(select(model).where(column == name)).first()


def _category(session: Session, name: str) -> Category:
    """A category with this name; created through Lina's service if it is missing."""
    found = _by_name(session, Category, Category.category_name, name)
    if found is not None:
        return found
    return inventory_service.create_category(session, CategoryCreate(category_name=name))


# --- Steps --------------------------------------------------------------------------------------


def _users_and_categories(session: Session, demo_password: str) -> None:
    seed_demo_data(session, demo_password)


def _products(session: Session, _demo_password: str) -> None:
    """data.PRODUCTS with their starting stock (FR-06, FR-08).

    The first stock entry comes with the product (Lina's `initial_qty`), the rest through
    `create_stock_movement` - the same way the Depo Sorumlusu would do it.
    """
    depo = _demo_user(session, RoleName.DEPO_SORUMLUSU)
    created_equipment_ids: list[int] = []
    for product in data.PRODUCTS:
        if _by_name(session, Equipment, Equipment.name, product.name) is not None:
            continue
        category = _category(session, product.category)
        created = inventory_service.create_equipment(
            session,
            depo,
            EquipmentCreate(
                name=product.name,
                category_id=category.category_id,
                track_type="SERINO" if product.serial else "SAYIMLI",
                serial_no=f"STETS-{product.name[:3].upper()}-001" if product.serial else None,
                unit=product.unit,
                min_stock=product.min_stock,
                initial_qty=None if product.empty else product.quantity,
            ),
        )
        created_equipment_ids.append(created["equipment_id"])


def _persons(session: Session, _demo_password: str) -> None:
    """data.PERSONS, created by the Depo Sorumlusu."""
    depo = _demo_user(session, RoleName.DEPO_SORUMLUSU)
    existing = set(session.scalars(select(Person.full_name)))
    for person in data.PERSONS:
        if person.full_name not in existing:
            assignments_service.create_person(session, depo, PersonCreate(**vars(person)))


def _facilities(session: Session, _demo_password: str) -> None:
    """data.FACILITIES, defined by the Yönetici (BR-17), and the gate codes of the QR areas."""
    yonetici = _demo_user(session, RoleName.YONETICI)
    existing = set(session.scalars(select(Facility.name)))
    for facility in data.FACILITIES:
        if facility.name in existing:
            continue
        values = dict(vars(facility))
        if parent := values.pop("parent"):
            found = _by_name(session, Facility, Facility.name, parent)
            values["parent_facility_id"] = found and found.facility_id
        created = facilities_service.create_facility(session, yonetici, FacilityCreate(**values))
        if facility.qr_enabled:
            for direction in AccessDirection:
                access_service.create_point(session, yonetici, created.facility_id, direction)


def _plans_and_records(session: Session, _demo_password: str) -> None:
    """data.PLANS and data.RECORDS (FR-27, FR-28, FR-29).

    A plan gets its last date in the past, so its next date lies in the past (the late one) or in
    the next days (the due-soon one). The records are already done, so the history has entries.
    """
    teknik = _demo_user(session, RoleName.TEKNIK_PERSONEL)
    today = today_local()
    for plan in data.PLANS:
        facility = _by_name(session, Facility, Facility.name, plan.facility)
        if facility is None:
            continue
        existing = session.scalars(
            select(MaintenancePlan).where(
                MaintenancePlan.facility_id == facility.facility_id,
                MaintenancePlan.maintenance_type == plan.maintenance_type,
            )
        ).first()
        if existing is not None:
            continue
        last_date = today - timedelta(days=plan.last_done_days_ago)
        maintenance_service.create_plan(
            session,
            teknik,
            MaintenancePlanCreate(
                facility_id=facility.facility_id,
                maintenance_type=plan.maintenance_type,
                period_days=plan.period_days,
                last_date=last_date,
            ),
        )
    for facility_name, maintenance_type, days_ago, notes in data.RECORDS:
        facility = _by_name(session, Facility, Facility.name, facility_name)
        if facility is None:
            continue
        if (
            session.scalar(
                select(func.count())
                .select_from(MaintenanceRecord)
                .where(
                    MaintenanceRecord.facility_id == facility.facility_id,
                    MaintenanceRecord.maintenance_type == maintenance_type,
                    MaintenanceRecord.notes == notes,
                )
            )
            or 0
        ):
            continue
        maintenance_service.create_record(
            session,
            teknik,
            MaintenanceRecordCreate(
                facility_id=facility.facility_id,
                maintenance_type=maintenance_type,
                maintenance_date=today - timedelta(days=days_ago),
                notes=notes,
                duration_min=45,
            ),
        )


def _loans(session: Session, _demo_password: str) -> None:
    """data.LOANS: every assignment, open or to be closed (FR-17, FR-18).

    The issue date lies in the past, so one of the open ones is already late; the daily job marks
    it GECIKMIS (FR-21). The closed ones are finished by the returns step.
    """
    depo = _demo_user(session, RoleName.DEPO_SORUMLUSU)
    today = today_local()
    for loan in data.LOANS:
        person = _by_name(session, Person, Person.full_name, loan.person)
        equipment = _by_name(session, Equipment, Equipment.name, loan.product)
        if person is None or equipment is None:
            continue
        if session.scalars(
            select(Assignment.assignment_id).where(
                Assignment.person_id == person.person_id,
                Assignment.equipment_id == equipment.equipment_id,
            )
        ).first():
            continue
        assignments_service.create_assignment(
            session,
            depo,
            AssignmentCreate(
                person_id=person.person_id,
                equipment_id=equipment.equipment_id,
                quantity=loan.quantity,
                issue_date=today - timedelta(days=loan.issued_days_ago),
                due_date=today + timedelta(days=loan.due_in_days),
            ),
        )


def _returns(session: Session, _demo_password: str) -> None:
    """The closed assignments: one Sağlam, one Hasarlı (opens a fault), one Kayıp (FR-19, FR-20).

    The return date is in the past and after the issue date (BR-08).
    """
    depo = _demo_user(session, RoleName.DEPO_SORUMLUSU)
    today = today_local()
    for loan in data.LOANS:
        if loan.returned_after_days is None or loan.return_condition is None:
            continue
        person = _by_name(session, Person, Person.full_name, loan.person)
        equipment = _by_name(session, Equipment, Equipment.name, loan.product)
        if person is None or equipment is None:
            continue
        assignment = session.scalars(
            select(Assignment).where(
                Assignment.person_id == person.person_id,
                Assignment.equipment_id == equipment.equipment_id,
            )
        ).first()
        if assignment is None:
            continue
        if session.scalars(
            select(AssignmentReturn.return_id).where(
                AssignmentReturn.assignment_id == assignment.assignment_id
            )
        ).first():
            continue
        assignments_service.create_return(
            session,
            depo,
            assignment.assignment_id,
            AssignmentReturnCreate(
                quantity=loan.quantity,
                return_condition=loan.return_condition,
                return_date=today - timedelta(days=loan.issued_days_ago - loan.returned_after_days),
                fault_description=loan.fault_description or None,
                severity=loan.severity,
                note="Demo verisi",
            ),
        )


def _faults(session: Session, _demo_password: str) -> None:
    """One warehouse fault still in repair, one already fixed (FR-33, FR-34, FR-36).

    The fault moves the units to the faulty stock; the fixed one has already been repaired, so its
    units are usable again.
    """
    teknik = _demo_user(session, RoleName.TEKNIK_PERSONEL)
    for product_name, quantity, description, severity, status in data.FAULTS:
        equipment = _by_name(session, Equipment, Equipment.name, product_name)
        if equipment is None:
            continue
        if (
            session.scalar(
                select(func.count())
                .select_from(FaultReport)
                .where(
                    FaultReport.equipment_id == equipment.equipment_id,
                    FaultReport.description == description,
                )
            )
            or 0
        ):
            continue
        created = faults_service.report_fault(
            session,
            teknik,
            FaultCreate(
                equipment_id=equipment.equipment_id,
                description=description,
                severity=severity,
                affected_qty=quantity,
            ),
        )
        fault_id = created["fault_id"]
        # The status flow is one step at a time (FR-34): ACIK → INCELEMEDE → ONARIMDA → COZULDU.
        # Walk up to and including the wanted status; ACIK needs no step. An unknown status is a
        # mistake in data.FAULTS and fails here instead of silently resolving the fault.
        for step in FAULT_FLOW[1 : FAULT_FLOW.index(status) + 1]:
            faults_service.change_status(session, teknik, fault_id, FaultTransition(to_status=step))


def _alerts(session: Session, _demo_password: str) -> None:
    """The daily jobs: the overdue assignment and the maintenance plans (FR-21, FR-30).

    They run in the real application at every start; here they are called once so the demo data
    has its warnings right away.
    """
    assignments_jobs.mark_overdue(session)
    facilities_jobs.check_maintenance_due(session)
    session.commit()


# The order matters: later steps use what earlier ones created. Data: app/demo/data.py.
STEPS: tuple[Step, ...] = (
    Step("Kullanıcılar (rol başına bir demo hesabı) ve kategoriler", (), _users_and_categories),
    Step("Ürünler ve başlangıç stoku (data.PRODUCTS)", ("L2", "L3", "L4"), _products),
    Step("Kişiler (data.PERSONS)", ("H1",), _persons),
    Step("Sahalar (data.FACILITIES)", ("F1",), _facilities),
    Step(
        "Bakım planları ve bakım kayıtları (data.PLANS, data.RECORDS)",
        ("F2", "F3"),
        _plans_and_records,
    ),
    Step("Zimmetler (data.LOANS)", ("L7", "H2"), _loans),
    Step("İadeler: Sağlam, Hasarlı (arıza açar), Kayıp", ("H3", "F0", "F5"), _returns),
    Step("Depoda arıza ve onarım", ("F5", "F6"), _faults),
    Step("Gecikme ve bakım uyarıları (günlük işler)", ("H4", "F4"), _alerts),
    Step(
        "Üyeler, abonelikler ve ödemeler, randevular, ekipman talepleri, giriş/çıkış",
        (),
        reservations.load,
    ),
)


def report(steps: tuple[Step, ...] = STEPS) -> list[str]:
    lines = []
    for number, step in enumerate(steps, start=1):
        status, detail = step.status()
        lines.append(f"{number}. [{status}] {step.title}" + (f" — {detail}" if detail else ""))
    return lines


def database_is_empty(session: Session) -> bool:
    """No product yet: the presentation data is loaded once, into a fresh database."""
    return (session.scalar(select(func.count()).select_from(Equipment)) or 0) == 0


def demo_data_loaded(session: Session) -> bool:
    """True when this database already holds the demo data (the products of data.PRODUCTS).

    A second run then does nothing: every step skips what already exists. This is what makes the
    command safe to run again - no duplicate products, no duplicate stock movements.
    """
    names = set(session.scalars(select(Equipment.name)))
    return {product.name for product in data.PRODUCTS} <= names


def run(session: Session, demo_password: str, steps: tuple[Step, ...] = STEPS) -> list[str]:
    """Run the ready steps in order and commit after each; return the titles that ran."""
    done = []
    for step in steps:
        if step.status()[0] != READY:
            continue
        step.run(session, demo_password)  # type: ignore[misc]  # READY implies run is set
        session.commit()
        done.append(step.title)
    return done


def _base_date(text: str) -> date:
    try:
        return datetime.strptime(text, "%Y-%m-%d").date()
    except ValueError:
        raise argparse.ArgumentTypeError(
            f"geçersiz tarih: {text!r}. Biçim YYYY-AA-GG olmalıdır, örneğin 2027-01-08."
        ) from None


def _start_of(day: date | None) -> datetime:
    """The clock of a load: now, or the start of another base day."""
    if day is None or day == today_local():
        return utc_now()
    return datetime.combine(day, time.min, local_timezone())


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(prog="python -m app.demo")
    parser.add_argument("--check", action="store_true", help="adımları listele, veri yükleme")
    parser.add_argument(
        "--base-date",
        type=_base_date,
        metavar="YYYY-AA-GG",
        help="tüm tarihlerin göre hesaplandığı gün (varsayılan: bugün)",
    )
    args = parser.parse_args(argv)
    print("\n".join(report()))
    if args.check:
        return 0
    try:
        demo_password = demo_password_from(get_settings())
    except SeedError as error:
        print(f"Demo verisi yüklenmedi: {error}")
        return 1
    with get_sessionmaker()() as session:
        if demo_data_loaded(session):
            # Without the option a restart of the online demo (scripts/start-demo.sh) stays fine.
            if args.base_date and args.base_date != reservations.loaded_base_date(session):
                print(
                    "Demo verisi yüklenmedi: veritabanında başka bir temel tarihle yüklenmiş demo "
                    "verisi var. Önce veritabanını sıfırlayın (bkz. README)."
                )
                return 1
            print("Demo verisi zaten yüklü; yeni bir şey eklenmedi.")
            run(session, demo_password)  # every step skips what exists
            print(f"\n{len(STEPS)}/{len(STEPS)} adım hazır, veri zaten var.")
            return 0
        if not database_is_empty(session):
            print(
                "Demo verisi yüklenmedi: veritabanında başka ürünler var. "
                "Temiz bir veritabanı gerekir (bkz. README)."
            )
            return 1
        with frozen_time(_start_of(args.base_date)):
            done = run(session, demo_password)
    print(f"\n{len(done)}/{len(STEPS)} adım yüklendi.")
    return 0 if len(done) == len(STEPS) else 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
