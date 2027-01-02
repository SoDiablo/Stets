"""K3 (#30): the demo data set - steps, counts, idempotency, dashboard numbers.

Owner: Kusai. The demo data is loaded through the members' services, so the tests check what the
application would show: the rows of every table, the audit authors and the dashboard numbers.
"""

from types import SimpleNamespace

import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.models import Alert, AlertType, AuditLog, User
from app.demo import __main__ as demo
from app.demo import data, reservations
from app.demo.readiness import DELIVERABLES
from app.modules.access import service as access
from app.modules.assignments.models import Assignment, AssignmentReturn, Person
from app.modules.facilities.facilities.models import AreaType, Facility
from app.modules.facilities.faults.models import FaultReport, FaultStatus
from app.modules.facilities.maintenance.models import MaintenancePlan, MaintenanceRecord
from app.modules.inventory.models import Equipment, StockMovement
from app.seed import CATEGORY_NAMES, DEMO_USERS
from tests.factories import make_equipment

TEAM_FIRST_NAMES = ("Kusai", "Lina", "Hussam", "Hilana")


def test_report_has_one_line_per_step_with_its_state():
    lines = demo.report()

    assert len(lines) == len(demo.STEPS)
    assert lines[0].startswith("1. [hazır] Kullanıcılar")
    for line, step in zip(lines, demo.STEPS, strict=True):
        status, detail = step.status()
        assert f"[{status}]" in line
        if status == demo.WAITING:
            # names the issue and owner of at least one deliverable the step needs
            labels = [DELIVERABLES[key].label for key in step.needs]
            assert any(label in detail for label in labels), (step.title, detail)
            assert detail in line


def test_every_step_needs_known_deliverables():
    for step in demo.STEPS:
        assert all(key in DELIVERABLES for key in step.needs), step.title


def test_every_step_is_ready_now():
    """With L1-L7, H1-H5 and F0-F6 merged, no step waits for anyone."""
    for step in demo.STEPS:
        assert step.status()[0] == demo.READY, (step.title, step.status())


# --- The run -----------------------------------------------------------------------------------


def counts(session: Session) -> dict[str, int]:
    return {
        "users": session.scalar(select(func.count()).select_from(User)) or 0,
        "equipment": session.scalar(select(func.count()).select_from(Equipment)) or 0,
        "movements": session.scalar(select(func.count()).select_from(StockMovement)) or 0,
        "persons": session.scalar(select(func.count()).select_from(Person)) or 0,
        "assignments": session.scalar(select(func.count()).select_from(Assignment)) or 0,
        "returns": session.scalar(select(func.count()).select_from(AssignmentReturn)) or 0,
        "facilities": session.scalar(select(func.count()).select_from(Facility)) or 0,
        "plans": session.scalar(select(func.count()).select_from(MaintenancePlan)) or 0,
        "records": session.scalar(select(func.count()).select_from(MaintenanceRecord)) or 0,
        "faults": session.scalar(select(func.count()).select_from(FaultReport)) or 0,
        "alerts": session.scalar(select(func.count()).select_from(Alert)) or 0,
    }


def test_the_demo_data_is_loaded_like_a_user_would(db_session: Session):
    demo.run(db_session, "Demo-Parola-2026")
    got = counts(db_session)

    assert got["users"] == 3 + len(reservations.MEMBERS)  # one per staff role
    assert got["equipment"] == len(data.PRODUCTS) + 1  # the rackets of the reservations
    assert got["persons"] == len(data.PERSONS) + len(reservations.MEMBERS)
    assert got["facilities"] == len(data.FACILITIES)
    check_areas(db_session)
    assert got["plans"] == len(data.PLANS)
    assert got["records"] == len(data.RECORDS)
    assert got["assignments"] == len(data.LOANS) + 4  # the equipment of the reservations
    assert got["returns"] == sum(1 for loan in data.LOANS if loan.return_condition) + 2
    # two warehouse faults + one fault opened by the damaged return
    assert got["faults"] == len(data.FAULTS) + 1

    # the products the data set describes, with their kind and their minimum. The stock itself
    # is checked against the movements in test_the_stock_figures_match_the_movements, because the
    # usable stock depends on the assignments, the lost and the faulty units (D-04, D-20).
    products = {e.name: e for e in db_session.scalars(select(Equipment))}
    for product in data.PRODUCTS:
        item = products[product.name]
        assert item.min_stock == product.min_stock, product.name
        assert item.track_type == ("SERINO" if product.serial else "SAYIMLI"), product.name
        assert (item.serial_no is not None) == product.serial, product.name
        assert item.stock_qty <= product.quantity, product.name
    assert sum(1 for e in products.values() if e.serial_no) == 1
    assert (
        sum(1 for e in products.values() if e.stock_qty == 0) == 2
    )  # the empty one and the serial unit


def check_areas(session: Session) -> None:
    """#120: every branch, changing rooms linked to their area, a gate code pair per QR area."""
    areas = {area.name: area for area in session.scalars(select(Facility))}
    assert {area.area_type for area in areas.values()} == {
        AreaType.HALI_SAHA,
        AreaType.BASKETBOL,
        AreaType.TENIS,
        AreaType.VOLEYBOL,
        AreaType.YUZME_HAVUZU,
        AreaType.FITNESS,
        AreaType.SOYUNMA_ODASI,
    }
    for facility in data.FACILITIES:
        parent = areas[facility.parent].facility_id if facility.parent else None
        assert areas[facility.name].parent_facility_id == parent, facility.name
    assert sum(1 for f in data.FACILITIES if f.parent) == 3
    gates = {(gate.name, bool(gate.entry and gate.exit)) for gate in access.list_areas(session)}
    assert gates == {("Tenis Kortu", True), ("Yüzme Havuzu", True), ("Fitness Salonu", True)}


def test_a_second_run_creates_nothing(db_session: Session):
    demo.run(db_session, "Demo-Parola-2026")
    first = counts(db_session)

    demo.run(db_session, "Demo-Parola-2026")

    assert counts(db_session) == first


def test_the_audit_rows_name_the_role_that_may_do_the_work(db_session: Session):
    demo.run(db_session, "Demo-Parola-2026")
    authors = {
        (row[0], row[1])
        for row in db_session.execute(
            select(AuditLog.action, User.email).join(User, User.user_id == AuditLog.user_id)
        ).all()
    }

    assert ("PERSON_CREATED", "depo@stets.local") in authors  # H1: Depo Sorumlusu
    assert ("FACILITY_CREATED", "yonetici@stets.local") in authors  # BR-17: Yönetici
    assert ("MAINTENANCE_PLAN_CREATED", "teknik@stets.local") in authors  # FR-27
    assert ("ASSIGNMENT_CREATED", "depo@stets.local") in authors  # FR-17


def test_the_dashboard_numbers_are_above_zero(db_session: Session):
    """The dashboard must show real numbers on presentation day (FR-38)."""
    from app.modules.assignments import service as assignments_service
    from app.modules.facilities import stats as facilities_stats
    from app.modules.inventory import service as inventory_service

    demo.run(db_session, "Demo-Parola-2026")

    inventory = inventory_service.stats(db_session)
    assignments = assignments_service.stats(db_session)
    facilities = facilities_stats.stats(db_session)

    assert inventory["total_products"] > 0
    assert inventory["low_stock_products"] > 0  # one product at its minimum
    assert assignments["active_assignments"] > 0
    assert assignments["overdue_assignments"] > 0  # the late one, marked by the daily job
    assert facilities["open_faults"] > 0
    assert facilities["upcoming_maintenance"] > 0
    assert facilities["overdue_maintenance"] > 0


def test_the_alerts_of_the_demo_data(db_session: Session):
    demo.run(db_session, "Demo-Parola-2026")
    by_type = {
        row[0]: row[1]
        for row in db_session.execute(
            select(Alert.alert_type, func.count()).group_by(Alert.alert_type)
        ).all()
    }

    assert by_type[AlertType.DUSUK_STOK] >= 1  # FR-12: the product at its minimum
    assert by_type[AlertType.IADE_GECIKTI] == 2  # FR-21: the late assignment and the kept rackets
    assert by_type[AlertType.BAKIM_YAKLASIYOR] >= 1  # FR-30: the plan due soon
    assert by_type[AlertType.BAKIM_GECIKTI] == 1  # FR-30: the late plan


def test_the_assignments_have_the_expected_states(db_session: Session):
    demo.run(db_session, "Demo-Parola-2026")
    by_status = {
        row[0]: row[1]
        for row in db_session.execute(
            select(Assignment.status, func.count()).group_by(Assignment.status)
        ).all()
    }

    assert by_status["ACIK"] >= 2  # the open one and the one due tomorrow
    assert by_status["GECIKMIS"] == 2  # the late one and the kept rackets
    assert by_status["KAPANDI"] == 5  # the Sağlam, the Hasarlı, the Kayıp one; rackets and balls


def test_the_faults_have_the_expected_states(db_session: Session):
    demo.run(db_session, "Demo-Parola-2026")
    by_status = {
        row[0]: row[1]
        for row in db_session.execute(
            select(FaultReport.status, func.count()).group_by(FaultReport.status)
        ).all()
    }

    assert by_status[FaultStatus.ACIK] == 1  # the fault of the damaged return
    assert by_status[FaultStatus.ONARIMDA] == 1  # still in repair
    assert by_status[FaultStatus.COZULDU] == 1  # already fixed, stock restored


@pytest.mark.parametrize("wanted", demo.FAULT_FLOW)
def test_a_warehouse_fault_stops_at_the_status_named_in_the_data(
    wanted: str, db_session: Session, monkeypatch
):
    """data.FAULTS may name any status of the flow; ACIK used to be walked on to COZULDU."""
    description = f"Demo arızası, durum {wanted}"
    monkeypatch.setattr(data, "FAULTS", (("Futbol Topu", 1, description, "DUSUK", wanted),))

    demo.run(db_session, "Demo-Parola-2026")

    fault = db_session.scalars(
        select(FaultReport).where(FaultReport.description == description)
    ).one()
    assert fault.status == wanted


def test_an_unknown_fault_status_in_the_data_fails_instead_of_resolving(
    db_session: Session, monkeypatch
):
    monkeypatch.setattr(data, "FAULTS", (("Futbol Topu", 1, "Yazım hatası", "DUSUK", "ONARMDA"),))

    with pytest.raises(ValueError):
        demo.run(db_session, "Demo-Parola-2026")


def test_the_stock_figures_match_the_movements(db_session: Session):
    from tests.integration.stock_consistency import stock_mismatches

    demo.run(db_session, "Demo-Parola-2026")
    equipment_ids = list(db_session.scalars(select(Equipment.equipment_id)))

    assert stock_mismatches(db_session, equipment_ids) == []


# --- Guards -------------------------------------------------------------------------------------


def test_a_database_with_other_products_is_not_empty(db_session: Session):
    assert demo.database_is_empty(db_session)
    make_equipment(db_session)
    assert not demo.database_is_empty(db_session)


def test_refused_in_production(monkeypatch, capsys):
    monkeypatch.setattr(
        demo, "get_settings", lambda: SimpleNamespace(app_env="production", app_demo_password=None)
    )

    assert demo.main([]) == 1
    assert "APP_ENV=production" in capsys.readouterr().out


def test_check_only_prints(monkeypatch, capsys):
    monkeypatch.setattr(demo, "get_sessionmaker", lambda: (_ for _ in ()).throw(AssertionError))

    assert demo.main(["--check"]) == 0
    assert "Kullanıcılar" in capsys.readouterr().out


# --- The data set -------------------------------------------------------------------------------


def all_names() -> list[str]:
    return (
        [p.full_name for p in data.PERSONS]
        + [p.name for p in data.PRODUCTS]
        + [f.name for f in data.FACILITIES]
        + [name for name, _, _ in reservations.MEMBERS]
    )


def test_only_fictional_people():
    for name in all_names():
        assert not any(first in name for first in TEAM_FIRST_NAMES), name
    assert "@" not in " ".join(all_names())  # e-mail addresses only come from app.seed
    assert all(email.endswith("@stets.local") for _, email, _, _ in DEMO_USERS)


def test_references_inside_the_data_set_exist():
    products = {p.name: p for p in data.PRODUCTS}
    persons = {p.full_name for p in data.PERSONS}
    facilities = {f.name for f in data.FACILITIES}

    assert {p.category for p in data.PRODUCTS} <= set(CATEGORY_NAMES)
    assert {plan.facility for plan in data.PLANS} <= facilities
    assert {r[0] for r in data.RECORDS} <= facilities
    for loan in data.LOANS:
        assert loan.person in persons and loan.product in products
        assert 0 < loan.quantity <= products[loan.product].quantity
        assert loan.due_in_days > -loan.issued_days_ago  # due date not before the issue date


def test_the_presentation_shows_every_dashboard_state():
    """Low stock, an overdue return, upcoming and overdue maintenance are all visible."""
    assert any(p.quantity <= p.min_stock for p in data.PRODUCTS)
    assert any(p.quantity == 0 for p in data.PRODUCTS)
    assert any(p.serial for p in data.PRODUCTS)
    assert any(loan.due_in_days < 0 for loan in data.LOANS)
    due_in = [plan.period_days - plan.last_done_days_ago for plan in data.PLANS]
    assert any(0 <= days <= 3 for days in due_in)
    assert any(days < 0 for days in due_in)
    assert {loan.return_condition for loan in data.LOANS} >= {"SAGLAM", "HASARLI", "KAYIP"}
    assert {status for *_, status in data.FAULTS} >= {"ONARIMDA", "COZULDU"}
    assert {status for *_, status in data.FAULTS} <= set(demo.FAULT_FLOW)
