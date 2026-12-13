"""[L7] #15 - inventory services used by assignments and faults (H6, M2-LIN-07).

One test per row of the D-04 quantity table, plus the shared contract of integration-map §2:
each function locks the product row, works in the caller's transaction, never commits, writes one
movement and one audit row, and runs the low-stock check (FR-12, FR-14, FR-15, D-25). Faulty
units are never available (BR-10); issuing more than the usable stock is refused (BR-04). ARIZA
and ONARIM movements always store fault_id (D-31), so a damaged return is traced
fault -> assignment_returns -> assignment.
"""

import contextlib
import threading
from collections.abc import Callable, Iterator
from types import SimpleNamespace

import pytest
from sqlalchemy import Engine, func, select, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.orm import Session, sessionmaker

from app.core.errors import BusinessRuleError, NotFoundError
from app.core.models import Alert, AlertStatus, AlertType, AuditLog, RoleName
from app.modules.assignments.models import AssignmentReturn, ReturnCondition
from app.modules.inventory import service
from app.modules.inventory.models import (
    Equipment,
    EquipmentStatus,
    MovementType,
    StockMovement,
)
from tests.clients import ApiClient
from tests.factories import (
    make_assignment,
    make_assignment_return,
    make_category,
    make_equipment,
    make_fault_report,
    make_person,
    make_user,
)
from tests.integration.stock_consistency import stock_mismatches


@pytest.fixture
def actor(db_session):
    return make_user(db_session, RoleName.DEPO_SORUMLUSU)


def quantities(session: Session, equipment: Equipment) -> tuple[int, int]:
    session.refresh(equipment)
    return equipment.stock_qty, equipment.faulty_qty


def movements_of(session: Session, equipment: Equipment) -> list[StockMovement]:
    statement = (
        select(StockMovement)
        .where(StockMovement.equipment_id == equipment.equipment_id)
        .order_by(StockMovement.movement_id)
    )
    return list(session.scalars(statement))


def movement_audit(session: Session, movement: StockMovement) -> list[AuditLog]:
    statement = select(AuditLog).where(
        AuditLog.entity_type == "stock_movement", AuditLog.entity_id == movement.movement_id
    )
    return list(session.scalars(statement))


def open_low_stock_alerts(session: Session, equipment: Equipment) -> list[Alert]:
    statement = select(Alert).where(
        Alert.alert_type == AlertType.DUSUK_STOK,
        Alert.equipment_id == equipment.equipment_id,
        Alert.status.in_((AlertStatus.ACIK, AlertStatus.OKUNDU)),
    )
    return list(session.scalars(statement))


def assert_one_movement(
    session: Session,
    equipment: Equipment,
    movement_type: MovementType,
    qty: int,
    user_id: int,
    *,
    assignment_id: int | None = None,
    fault_id: int | None = None,
) -> None:
    [movement] = movements_of(session, equipment)
    assert (movement.movement_type, movement.quantity, movement.user_id) == (
        movement_type,
        qty,
        user_id,
    )
    assert (movement.assignment_id, movement.fault_id) == (assignment_id, fault_id)
    assert movement.direction is None
    [log] = movement_audit(session, movement)
    assert log.action == "STOCK_MOVEMENT_CREATED"
    assert log.user_id == user_id


# --- One test per D-04 row ----------------------------------------------------------------------


def test_issue_for_assignment_takes_usable_stock(db_session, actor):
    ball = make_equipment(db_session, stock_qty=10, faulty_qty=2, min_stock=0)
    assignment = make_assignment(db_session, ball, quantity=4)

    service.issue_for_assignment(
        db_session, ball.equipment_id, 4, actor.user_id, assignment.assignment_id
    )

    assert quantities(db_session, ball) == (6, 2)
    assert_one_movement(
        db_session,
        ball,
        MovementType.ZIMMET,
        4,
        actor.user_id,
        assignment_id=assignment.assignment_id,
    )


def test_at_br_04_issuing_more_than_usable_stock_is_refused(db_session, actor):
    # BR-10: the 5 faulty units are never available, so only 3 can be issued.
    ball = make_equipment(db_session, stock_qty=3, faulty_qty=5)
    assignment = make_assignment(db_session, ball, quantity=4)

    with pytest.raises(BusinessRuleError) as refused:
        service.issue_for_assignment(
            db_session, ball.equipment_id, 4, actor.user_id, assignment.assignment_id
        )

    assert refused.value.rule == "BR-04"
    assert refused.value.details == {"available": 3, "requested": 4}
    assert quantities(db_session, ball) == (3, 5)
    assert movements_of(db_session, ball) == []


def test_receive_return_puts_units_back(db_session, actor):
    ball = make_equipment(db_session, stock_qty=6, min_stock=0)
    assignment = make_assignment(db_session, ball, quantity=4)

    service.receive_return(
        db_session, ball.equipment_id, 3, actor.user_id, assignment.assignment_id
    )

    assert quantities(db_session, ball) == (9, 0)
    assert_one_movement(
        db_session,
        ball,
        MovementType.IADE,
        3,
        actor.user_id,
        assignment_id=assignment.assignment_id,
    )


def test_a_serial_unit_cannot_be_returned_into_a_full_slot(db_session, actor):
    unit = make_equipment(db_session, serial=True, stock_qty=1)
    assignment = make_assignment(db_session, unit, quantity=1)

    with pytest.raises(BusinessRuleError) as refused:
        service.receive_return(
            db_session, unit.equipment_id, 1, actor.user_id, assignment.assignment_id
        )

    assert refused.value.rule == "BR-05"
    assert quantities(db_session, unit) == (1, 0)


def test_mark_faulty_from_the_warehouse_moves_stock_to_faulty(db_session, actor):
    nets = make_equipment(db_session, stock_qty=10, min_stock=0)
    fault = make_fault_report(db_session, nets, affected_qty=2)

    service.mark_faulty(db_session, nets.equipment_id, 2, actor.user_id, fault.fault_id, "DEPO")

    assert quantities(db_session, nets) == (8, 2)
    assert_one_movement(
        db_session, nets, MovementType.ARIZA, 2, actor.user_id, fault_id=fault.fault_id
    )


def test_mark_faulty_from_the_warehouse_cannot_exceed_the_stock(db_session, actor):
    nets = make_equipment(db_session, stock_qty=1)
    fault = make_fault_report(db_session, nets, affected_qty=2)

    with pytest.raises(BusinessRuleError) as refused:
        service.mark_faulty(db_session, nets.equipment_id, 2, actor.user_id, fault.fault_id, "DEPO")

    assert refused.value.rule == "BR-01"
    assert quantities(db_session, nets) == (1, 0)
    assert movements_of(db_session, nets) == []


def test_mark_faulty_for_a_damaged_return_adds_faulty_only(db_session, actor):
    # The units already left stock_qty when they were assigned (D-04, BR-08).
    vests = make_equipment(db_session, stock_qty=5, min_stock=0)
    fault = make_fault_report(db_session, vests, affected_qty=1)

    service.mark_faulty(db_session, vests.equipment_id, 1, actor.user_id, fault.fault_id, "IADE")

    assert quantities(db_session, vests) == (5, 1)
    assert_one_movement(
        db_session, vests, MovementType.ARIZA, 1, actor.user_id, fault_id=fault.fault_id
    )


def test_restore_from_repair_returns_faulty_units_to_stock(db_session, actor):
    nets = make_equipment(db_session, stock_qty=8, faulty_qty=2, min_stock=0)
    fault = make_fault_report(db_session, nets, affected_qty=2)

    service.restore_from_repair(db_session, nets.equipment_id, 2, actor.user_id, fault.fault_id)

    assert quantities(db_session, nets) == (10, 0)
    assert_one_movement(
        db_session, nets, MovementType.ONARIM, 2, actor.user_id, fault_id=fault.fault_id
    )


@pytest.mark.parametrize("function", ["restore_from_repair", "scrap"])
def test_repair_and_scrap_cannot_exceed_the_faulty_units(db_session, actor, function):
    nets = make_equipment(db_session, stock_qty=8, faulty_qty=1)
    fault = make_fault_report(db_session, nets, affected_qty=2)

    with pytest.raises(BusinessRuleError) as refused:
        getattr(service, function)(db_session, nets.equipment_id, 2, actor.user_id, fault.fault_id)

    assert refused.value.rule == "BR-01"
    assert quantities(db_session, nets) == (8, 1)
    assert movements_of(db_session, nets) == []


def test_scrap_removes_faulty_units_of_a_counted_product(db_session, actor):
    cones = make_equipment(db_session, stock_qty=8, faulty_qty=3, min_stock=0)
    fault = make_fault_report(db_session, cones, affected_qty=2)

    service.scrap(db_session, cones.equipment_id, 2, actor.user_id, fault.fault_id)

    assert quantities(db_session, cones) == (8, 1)
    assert cones.status == EquipmentStatus.AKTIF
    assert_one_movement(
        db_session, cones, MovementType.HURDA, 2, actor.user_id, fault_id=fault.fault_id
    )


def test_scrapping_a_serial_unit_makes_it_hurda_for_good(db_session, actor):
    unit = make_equipment(db_session, serial=True, stock_qty=0, faulty_qty=1)
    fault = make_fault_report(db_session, unit, affected_qty=1)

    service.scrap(db_session, unit.equipment_id, 1, actor.user_id, fault.fault_id)

    assert quantities(db_session, unit) == (0, 0)
    assert unit.status == EquipmentStatus.HURDA
    status_logs = db_session.scalars(
        select(AuditLog).where(
            AuditLog.entity_type == "equipment",
            AuditLog.entity_id == unit.equipment_id,
            AuditLog.action == "EQUIPMENT_STATUS_CHANGED",
        )
    ).all()
    assert len(status_logs) == 1
    with pytest.raises(BusinessRuleError) as refused:
        service.assert_assignable(db_session, unit.equipment_id, 1)
    assert refused.value.rule == "BR-14"


# --- Caller mistakes ----------------------------------------------------------------------------


CALLS: dict[str, Callable[..., None]] = {
    "issue_for_assignment": lambda s, eid, qty, uid, ref: service.issue_for_assignment(
        s, eid, qty, uid, ref
    ),
    "receive_return": lambda s, eid, qty, uid, ref: service.receive_return(s, eid, qty, uid, ref),
    "mark_faulty": lambda s, eid, qty, uid, ref: service.mark_faulty(s, eid, qty, uid, ref, "DEPO"),
    "restore_from_repair": lambda s, eid, qty, uid, ref: service.restore_from_repair(
        s, eid, qty, uid, ref
    ),
    "scrap": lambda s, eid, qty, uid, ref: service.scrap(s, eid, qty, uid, ref),
}


@pytest.mark.parametrize("name", CALLS)
def test_unknown_equipment_is_not_found(db_session, actor, name):
    with pytest.raises(NotFoundError):
        CALLS[name](db_session, 999999, 1, actor.user_id, 1)


@pytest.mark.parametrize("name", CALLS)
@pytest.mark.parametrize("qty", [0, -2])
def test_a_non_positive_quantity_is_a_caller_bug(db_session, actor, name, qty):
    ball = make_equipment(db_session, stock_qty=10, faulty_qty=10)

    with pytest.raises(ValueError, match="qty must be greater than 0"):
        CALLS[name](db_session, ball.equipment_id, qty, actor.user_id, 1)

    assert movements_of(db_session, ball) == []


def test_mark_faulty_accepts_only_depo_or_iade(db_session, actor):
    ball = make_equipment(db_session)
    fault = make_fault_report(db_session, ball)

    with pytest.raises(ValueError, match="source"):
        service.mark_faulty(
            db_session, ball.equipment_id, 1, actor.user_id, fault.fault_id, "DEPOT"
        )


# --- Never commits ------------------------------------------------------------------------------


def test_no_function_commits_the_callers_transaction(db_session, actor, monkeypatch):
    ball = make_equipment(db_session, stock_qty=20, min_stock=0)
    assignment = make_assignment(db_session, ball, quantity=5)
    fault = make_fault_report(db_session, ball, affected_qty=1)

    def refuse_commit():
        raise AssertionError("an inventory service committed the caller's transaction")

    monkeypatch.setattr(db_session, "commit", refuse_commit)
    eid, uid = ball.equipment_id, actor.user_id
    service.issue_for_assignment(db_session, eid, 5, uid, assignment.assignment_id)
    service.receive_return(db_session, eid, 2, uid, assignment.assignment_id)
    service.mark_faulty(db_session, eid, 2, uid, fault.fault_id, "DEPO")
    service.mark_faulty(db_session, eid, 1, uid, fault.fault_id, "IADE")
    service.restore_from_repair(db_session, eid, 1, uid, fault.fault_id)
    service.scrap(db_session, eid, 1, uid, fault.fault_id)

    assert quantities(db_session, ball) == (16, 1)  # 20 - 5 + 2 - 2 + 1 ; faulty 2 + 1 - 1 - 1
    assert [m.movement_type for m in movements_of(db_session, ball)] == [
        MovementType.ZIMMET,
        MovementType.IADE,
        MovementType.ARIZA,
        MovementType.ARIZA,
        MovementType.ONARIM,
        MovementType.HURDA,
    ]


# --- Low-stock check after these calls (FR-12, FR-14, FR-15, D-25) ------------------------------


def test_issuing_down_to_the_minimum_raises_one_low_stock_alert(db_session, actor):
    cones = make_equipment(db_session, name="Huni", stock_qty=5, min_stock=3)
    assignment = make_assignment(db_session, cones, quantity=3)

    service.issue_for_assignment(
        db_session, cones.equipment_id, 2, actor.user_id, assignment.assignment_id
    )
    service.issue_for_assignment(
        db_session, cones.equipment_id, 1, actor.user_id, assignment.assignment_id
    )

    [alert] = open_low_stock_alerts(db_session, cones)  # FR-15: still exactly one
    assert alert.message == "Huni stok seviyesi kritik (3/3)."


def test_a_return_above_the_minimum_resolves_the_alert(db_session, actor):
    cones = make_equipment(db_session, stock_qty=4, min_stock=3)
    assignment = make_assignment(db_session, cones, quantity=2)
    service.issue_for_assignment(
        db_session, cones.equipment_id, 2, actor.user_id, assignment.assignment_id
    )
    assert len(open_low_stock_alerts(db_session, cones)) == 1

    service.receive_return(
        db_session, cones.equipment_id, 2, actor.user_id, assignment.assignment_id
    )

    assert open_low_stock_alerts(db_session, cones) == []
    statuses = db_session.scalars(
        select(Alert.status).where(Alert.equipment_id == cones.equipment_id)
    ).all()
    assert statuses == [AlertStatus.COZULDU]


def test_warehouse_fault_to_zero_raises_it_even_with_minimum_zero(db_session, actor):
    # D-25: FR-12 exactly as written, so 0 <= 0 is low stock.
    vests = make_equipment(db_session, stock_qty=2, min_stock=0)
    fault = make_fault_report(db_session, vests, affected_qty=2)

    service.mark_faulty(db_session, vests.equipment_id, 2, actor.user_id, fault.fault_id, "DEPO")

    assert len(open_low_stock_alerts(db_session, vests)) == 1


def test_repair_above_the_minimum_resolves_it(db_session, actor):
    # [L5] #13: the alert is raised when the product *becomes* low (stock 3 -> 2 = minimum).
    vests = make_equipment(db_session, stock_qty=3, faulty_qty=2, min_stock=2)
    fault = make_fault_report(db_session, vests, affected_qty=3)
    service.mark_faulty(db_session, vests.equipment_id, 1, actor.user_id, fault.fault_id, "DEPO")
    assert len(open_low_stock_alerts(db_session, vests)) == 1  # stock 2 <= minimum 2

    service.restore_from_repair(db_session, vests.equipment_id, 3, actor.user_id, fault.fault_id)

    assert open_low_stock_alerts(db_session, vests) == []


def test_a_serial_unit_never_raises_low_stock(db_session, actor):
    unit = make_equipment(db_session, serial=True, stock_qty=1, min_stock=0)
    assignment = make_assignment(db_session, unit, quantity=1)

    service.issue_for_assignment(
        db_session, unit.equipment_id, 1, actor.user_id, assignment.assignment_id
    )

    assert quantities(db_session, unit) == (0, 0)
    assert open_low_stock_alerts(db_session, unit) == []


# --- D-31: a damaged return is traced fault -> assignment ---------------------------------------


def test_a_damaged_return_is_traced_from_the_movement_to_the_assignment(
    depo_client: ApiClient, db_session
):
    category = make_category(db_session)
    created = depo_client.post(
        "/api/v1/equipment",
        json={
            "name": "Antrenman Yeleği",
            "category_id": category.category_id,
            "track_type": "SAYIMLI",
            "unit": "adet",
            "min_stock": 0,
            "initial_qty": 10,
        },
    ).json()
    vests = db_session.get(Equipment, created["equipment_id"])
    user = depo_client.user
    assignment = make_assignment(db_session, vests, make_person(db_session), user, quantity=3)
    service.issue_for_assignment(
        db_session, vests.equipment_id, 3, user.user_id, assignment.assignment_id
    )

    # Flow F2: 1 unit comes back damaged -> fault first, then faulty stock, then the return row.
    fault = make_fault_report(db_session, vests, user, affected_qty=1)
    service.mark_faulty(db_session, vests.equipment_id, 1, user.user_id, fault.fault_id, "IADE")
    make_assignment_return(
        db_session,
        assignment,
        user,
        quantity=1,
        return_condition=ReturnCondition.HASARLI,
        fault_id=fault.fault_id,
    )
    service.receive_return(
        db_session, vests.equipment_id, 2, user.user_id, assignment.assignment_id
    )

    fault_movement = db_session.scalar(
        select(StockMovement).where(
            StockMovement.equipment_id == vests.equipment_id,
            StockMovement.movement_type == MovementType.ARIZA,
        )
    )
    traced = db_session.scalar(
        select(AssignmentReturn.assignment_id).where(
            AssignmentReturn.fault_id == fault_movement.fault_id
        )
    )
    assert traced == assignment.assignment_id
    assert quantities(db_session, vests) == (9, 1)  # 10 - 3 + 2 ; 1 faulty
    assert stock_mismatches(db_session, [vests.equipment_id]) == []


# --- Row lock and the caller's rollback, on real transactions -----------------------------------
#
# These need committed rows seen by two connections, so they use their own data and remove it
# afterwards (the other tests run inside one rolled-back transaction).


@pytest.fixture
def committed(migrated_engine: Engine) -> Iterator[SimpleNamespace]:
    make_session = sessionmaker(bind=migrated_engine, expire_on_commit=False)
    with make_session() as session:
        user = make_user(session, RoleName.DEPO_SORUMLUSU)
        category = make_category(session)
        equipment = make_equipment(session, category, stock_qty=10, faulty_qty=2, min_stock=9)
        person = make_person(session)
        assignment = make_assignment(session, equipment, person, user, quantity=2)
        fault = make_fault_report(session, equipment, user, affected_qty=2)
        session.commit()
        rows = SimpleNamespace(
            make_session=make_session,
            user_id=user.user_id,
            category_id=category.category_id,
            equipment_id=equipment.equipment_id,
            person_id=person.person_id,
            assignment_id=assignment.assignment_id,
            fault_id=fault.fault_id,
        )
    yield rows
    with migrated_engine.begin() as connection:
        ids = vars(rows).copy()
        ids.pop("make_session")
        for statement in (
            "DELETE FROM audit_logs WHERE user_id = :user_id",
            "DELETE FROM alerts WHERE equipment_id = :equipment_id",
            "DELETE FROM stock_movements WHERE equipment_id = :equipment_id",
            "DELETE FROM fault_reports WHERE fault_id = :fault_id",
            "DELETE FROM assignments WHERE assignment_id = :assignment_id",
            "DELETE FROM persons WHERE person_id = :person_id",
            "DELETE FROM equipment WHERE equipment_id = :equipment_id",
            "DELETE FROM categories WHERE category_id = :category_id",
            "DELETE FROM users WHERE user_id = :user_id",
        ):
            connection.execute(text(statement), ids)


def call_on(rows: SimpleNamespace, session: Session, name: str) -> None:
    eid, uid = rows.equipment_id, rows.user_id
    match name:
        case "issue_for_assignment":
            service.issue_for_assignment(session, eid, 2, uid, rows.assignment_id)
        case "receive_return":
            service.receive_return(session, eid, 2, uid, rows.assignment_id)
        case "mark_faulty":
            service.mark_faulty(session, eid, 2, uid, rows.fault_id, "DEPO")
        case "restore_from_repair":
            service.restore_from_repair(session, eid, 2, uid, rows.fault_id)
        case "scrap":
            service.scrap(session, eid, 2, uid, rows.fault_id)


@pytest.mark.parametrize("name", CALLS)
def test_the_row_stays_locked_until_the_caller_ends_and_its_rollback_undoes_everything(
    committed: SimpleNamespace, migrated_engine: Engine, name: str
):
    rows = committed
    with rows.make_session() as caller:
        call_on(rows, caller, name)  # not committed: the caller still holds the transaction

        # Another connection cannot lock the same product row while the caller's transaction
        # is open (MySQL 3572: NOWAIT and the row is locked).
        with migrated_engine.connect() as other, pytest.raises(OperationalError) as blocked:
            other.execute(
                text("SELECT stock_qty FROM equipment WHERE equipment_id = :e FOR UPDATE NOWAIT"),
                {"e": rows.equipment_id},
            )
        assert blocked.value.orig.args[0] == 3572

        caller.rollback()

    with rows.make_session() as check:
        stock, faulty, status = check.execute(
            select(Equipment.stock_qty, Equipment.faulty_qty, Equipment.status).where(
                Equipment.equipment_id == rows.equipment_id
            )
        ).one()
        movements = check.scalar(
            select(func.count()).where(StockMovement.equipment_id == rows.equipment_id)
        )
        audit_rows = check.scalar(select(func.count()).where(AuditLog.user_id == rows.user_id))
        alert_rows = check.scalar(
            select(func.count()).where(Alert.equipment_id == rows.equipment_id)
        )
    assert (stock, faulty, status) == (10, 2, EquipmentStatus.AKTIF)
    assert (movements, audit_rows, alert_rows) == (0, 0, 0)


def test_at_br_04_two_parallel_assignments_cannot_take_more_than_the_stock(
    committed: SimpleNamespace, monkeypatch
):
    """The lock is taken *before* stock_qty is read (SELECT ... FOR UPDATE), so the second
    caller waits and then sees the first one's result. Stock 10, two issues of 6.

    To make the overlap certain, each caller pauses after its stock check and before writing
    (`between`). With the lock, the second caller is still blocked on its read and never gets
    there, so the pause times out and the first caller goes on alone. Without the lock both
    would pass the check with stock 10 - the test then fails."""
    rows = committed
    start = threading.Barrier(2)
    between = threading.Barrier(2, timeout=3)
    record_movement = service._record_movement

    def record_after_both_checked(*args, **kwargs):
        # A broken barrier means the other caller is waiting for the row lock: expected.
        with contextlib.suppress(threading.BrokenBarrierError):
            between.wait()
        return record_movement(*args, **kwargs)

    monkeypatch.setattr(service, "_record_movement", record_after_both_checked)
    results: list[str] = []
    failures: list[BaseException] = []

    def assign() -> None:
        try:
            with rows.make_session() as session:
                start.wait(timeout=10)
                try:
                    service.issue_for_assignment(
                        session, rows.equipment_id, 6, rows.user_id, rows.assignment_id
                    )
                    session.commit()  # the caller (assignments) commits
                    results.append("ok")
                except BusinessRuleError as refused:
                    session.rollback()
                    results.append(refused.rule or "")
        except BaseException as error:  # noqa: BLE001 - reported to the test thread below
            failures.append(error)

    threads = [threading.Thread(target=assign) for _ in range(2)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=60)

    assert failures == []
    assert sorted(results) == ["BR-04", "ok"]
    with rows.make_session() as check:
        stock = check.scalar(
            select(Equipment.stock_qty).where(Equipment.equipment_id == rows.equipment_id)
        )
        movements = check.scalar(
            select(func.count()).where(StockMovement.equipment_id == rows.equipment_id)
        )
    assert (stock, movements) == (4, 1)
