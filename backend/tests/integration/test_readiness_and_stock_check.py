"""The K2 tools themselves: readiness detection and the stock consistency check. Owner: Kusai.

These run today; they do not need members' code.
"""

import pytest
from sqlalchemy.orm import Session

from app.demo import readiness
from app.demo.readiness import DELIVERABLES, Deliverable
from app.modules.assignments.models import ReturnCondition
from app.modules.inventory.models import MovementDirection, MovementType
from tests.factories import (
    make_assignment,
    make_assignment_return,
    make_equipment,
    make_fault_report,
    make_stock_movement,
)
from tests.integration.stock_consistency import stock_mismatches

# --- Readiness ---------------------------------------------------------------------------------


def placeholder_with_docstring(session, equipment_id):
    """Published signature (H3 style)."""
    raise NotImplementedError


def placeholder_with_message(session):
    raise NotImplementedError("M2-LIN-07")


def implemented(session):
    return {"total_products": 0}


def raises_something_else(session):
    raise ValueError("real rule")


@pytest.mark.parametrize(
    ("function", "placeholder"),
    [
        (placeholder_with_docstring, True),
        (placeholder_with_message, True),
        (implemented, False),
        (raises_something_else, False),
    ],
)
def test_signature_only_functions_do_not_count_as_merged(function, placeholder):
    assert readiness._is_placeholder(function) is placeholder


def test_function_ready():
    here = "tests.integration.test_readiness_and_stock_check"
    assert readiness.function_ready(f"{here}:implemented")
    assert not readiness.function_ready(f"{here}:placeholder_with_docstring")
    assert not readiness.function_ready(f"{here}:no_such_function")
    assert not readiness.function_ready("app.modules.facilities.no_such_file:stats")


def test_a_signature_pr_counts_as_merged_with_a_placeholder_body():
    here = "tests.integration.test_readiness_and_stock_check"
    assert readiness.function_ready(f"{here}:placeholder_with_docstring", signature_only=True)
    assert not readiness.function_ready(f"{here}:no_such_function", signature_only=True)


def test_endpoint_ready_ignores_path_parameter_names():
    assert readiness.endpoint_ready("GET /dashboard/summary")
    assert readiness.endpoint_ready("PATCH /users/{whatever}/status")
    assert not readiness.endpoint_ready("DELETE /users/{id}")
    assert not readiness.endpoint_ready("POST /no-such-endpoint")


def test_not_ready_names_issue_owner_and_missing_piece(monkeypatch):
    monkeypatch.setitem(
        DELIVERABLES,
        "X1",
        Deliverable(
            "X1",
            99,
            "Deneme",
            endpoints=("GET /dashboard/summary", "POST /does-not-exist/{id}"),
            functions=(
                "tests.integration.test_readiness_and_stock_check:placeholder_with_message",
            ),
        ),
    )
    monkeypatch.setitem(
        DELIVERABLES, "X2", Deliverable("X2", 98, "Deneme", endpoints=("GET /dashboard/summary",))
    )

    assert readiness.not_ready("X1", "X2") == [
        "X1 #99 (Deneme): POST /api/v1/does-not-exist/{id}, "
        "tests.integration.test_readiness_and_stock_check.placeholder_with_message()"
    ]


def test_every_deliverable_names_something_to_check():
    for deliverable in DELIVERABLES.values():
        assert deliverable.endpoints or deliverable.functions, deliverable.key
        for endpoint in deliverable.endpoints:
            method, path = endpoint.split(" ", 1)
            assert method in {"GET", "POST", "PATCH"} and path.startswith("/"), endpoint
        for reference in deliverable.functions:
            assert reference.startswith("app.modules.") and ":" in reference, reference


# --- Stock consistency (D-04) ------------------------------------------------------------------


def product_with(session: Session, stock: int, faulty: int, *movements: dict):
    equipment = make_equipment(session, stock_qty=stock, faulty_qty=faulty, min_stock=0)
    for movement in movements:
        make_stock_movement(session, equipment=equipment, **movement)
    return equipment


def test_every_movement_type_is_counted(db_session: Session):
    # stock: 20 − 3 + 2 − 1 − 4 + 1 − 3 + 1 = 13; faulty: + 3 − 1 − 2 = 0
    equipment = product_with(
        db_session,
        13,
        0,
        {"movement_type": MovementType.GIRIS, "quantity": 20},
        {"movement_type": MovementType.CIKIS, "quantity": 3},
        {
            "movement_type": MovementType.DUZELTME,
            "quantity": 2,
            "direction": MovementDirection.ARTI,
        },
        {
            "movement_type": MovementType.DUZELTME,
            "quantity": 1,
            "direction": MovementDirection.EKSI,
        },
        {"movement_type": MovementType.ZIMMET, "quantity": 4},
        {"movement_type": MovementType.IADE, "quantity": 1},
        {"movement_type": MovementType.ARIZA, "quantity": 3},  # warehouse: −3 stock, +3 faulty
        {"movement_type": MovementType.ONARIM, "quantity": 1},  # +1 stock, −1 faulty
        {"movement_type": MovementType.HURDA, "quantity": 2},  # −2 faulty
    )

    assert stock_mismatches(db_session, [equipment.equipment_id]) == []


def test_a_difference_is_reported_with_both_numbers(db_session: Session):
    equipment = product_with(
        db_session, 9, 0, {"movement_type": MovementType.GIRIS, "quantity": 10}
    )

    assert stock_mismatches(db_session, [equipment.equipment_id]) == [
        f"{equipment.name} (#{equipment.equipment_id}): stored stock 9 / faulty 0, "
        "movements give 10 / 0"
    ]


def test_damaged_return_moves_only_faulty_stock(db_session: Session):
    """ARIZA for a HASARLI return: the units already left stock at ZIMMET.

    10 in, 2 assigned, 1 back SAĞLAM (+1 stock), 1 back HASARLI (+1 faulty only) → 9 / 1.
    """
    equipment = product_with(
        db_session,
        9,
        1,
        {"movement_type": MovementType.GIRIS, "quantity": 10},
        {"movement_type": MovementType.ZIMMET, "quantity": 2},
        {"movement_type": MovementType.IADE, "quantity": 1},
    )
    assignment = make_assignment(db_session, equipment=equipment, quantity=2)
    damaged = make_assignment_return(
        db_session, assignment=assignment, return_condition=ReturnCondition.HASARLI
    )
    make_stock_movement(
        db_session,
        equipment=equipment,
        movement_type=MovementType.ARIZA,
        quantity=1,
        fault_id=damaged.fault_id,
    )
    db_session.flush()

    assert stock_mismatches(db_session, [equipment.equipment_id]) == []


def test_return_ariza_recognised_by_assignment_id_too(db_session: Session):
    equipment = product_with(
        db_session,
        9,
        1,
        {"movement_type": MovementType.GIRIS, "quantity": 10},
        {"movement_type": MovementType.ZIMMET, "quantity": 1},
    )
    assignment = make_assignment(db_session, equipment=equipment)
    make_stock_movement(
        db_session,
        equipment=equipment,
        movement_type=MovementType.ARIZA,
        quantity=1,
        assignment_id=assignment.assignment_id,
    )

    assert stock_mismatches(db_session, [equipment.equipment_id]) == []


def test_warehouse_fault_moves_usable_to_faulty(db_session: Session):
    equipment = product_with(
        db_session, 7, 3, {"movement_type": MovementType.GIRIS, "quantity": 10}
    )
    fault = make_fault_report(db_session, equipment=equipment, affected_qty=3)
    make_stock_movement(
        db_session,
        equipment=equipment,
        movement_type=MovementType.ARIZA,
        quantity=3,
        fault_id=fault.fault_id,
    )

    assert stock_mismatches(db_session, [equipment.equipment_id]) == []
