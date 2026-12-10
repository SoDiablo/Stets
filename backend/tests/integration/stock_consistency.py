"""Stock figures must equal the recorded movements (K2 acceptance; D-04 quantity model).

For every product the usable stock (`stock_qty`) and the faulty stock (`faulty_qty`) are rebuilt
from its `stock_movements` rows, starting from 0:

| Movement  | stock_qty | faulty_qty |
|-----------|-----------|------------|
| GIRIS     | +n        |            |
| CIKIS     | −n        |            |
| DUZELTME  | ±n (direction ARTI / EKSI) |  |
| ZIMMET    | −n        |            |
| IADE      | +n        |            |
| ARIZA     | −n (warehouse fault) or — (damaged return) | +n |
| ONARIM    | +n        | −n         |
| HURDA     |           | −n         |

An ARIZA movement comes from a damaged return when it carries an `assignment_id`, or when its
`fault_id` is the fault of a HASARLI return (assignment_returns.fault_id); otherwise it is a
warehouse fault (integration-map §2, mark_faulty source "IADE" / "DEPO").

Only meaningful for products created through the API (they start at 0 and get a GIRIS for the
initial quantity). Factory rows inserted directly have stock without movements.
"""

from collections.abc import Iterable
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.modules.assignments.models import AssignmentReturn
from app.modules.inventory.models import Equipment, MovementDirection, MovementType, StockMovement


@dataclass(frozen=True)
class Quantities:
    stock_qty: int = 0
    faulty_qty: int = 0


def _effect(movement: StockMovement, return_faults: set[int]) -> tuple[int, int]:
    n = movement.quantity
    match movement.movement_type:
        case MovementType.GIRIS | MovementType.IADE:
            return n, 0
        case MovementType.CIKIS | MovementType.ZIMMET:
            return -n, 0
        case MovementType.DUZELTME:
            return (n if movement.direction == MovementDirection.ARTI else -n), 0
        case MovementType.ARIZA:
            from_return = movement.assignment_id is not None or movement.fault_id in return_faults
            return (0 if from_return else -n), n
        case MovementType.ONARIM:
            return n, -n
        case MovementType.HURDA:
            return 0, -n
    raise ValueError(f"unknown movement type {movement.movement_type!r}")


def expected_quantities(session: Session, equipment_ids: Iterable[int]) -> dict[int, Quantities]:
    ids = list(equipment_ids)
    return_faults = set(
        session.scalars(
            select(AssignmentReturn.fault_id).where(AssignmentReturn.fault_id.is_not(None))
        )
    )
    totals = {equipment_id: [0, 0] for equipment_id in ids}
    movements = session.scalars(
        select(StockMovement)
        .where(StockMovement.equipment_id.in_(ids))
        .order_by(StockMovement.movement_id)
    )
    for movement in movements:
        stock, faulty = _effect(movement, return_faults)
        totals[movement.equipment_id][0] += stock
        totals[movement.equipment_id][1] += faulty
    return {key: Quantities(*value) for key, value in totals.items()}


def stock_mismatches(session: Session, equipment_ids: Iterable[int]) -> list[str]:
    """Empty when every product's stored quantities equal its movements; else one line each."""
    ids = list(equipment_ids)
    expected = expected_quantities(session, ids)
    problems = []
    for equipment in session.scalars(select(Equipment).where(Equipment.equipment_id.in_(ids))):
        session.refresh(equipment)
        want = expected[equipment.equipment_id]
        have = Quantities(equipment.stock_qty, equipment.faulty_qty)
        if have != want:
            problems.append(
                f"{equipment.name} (#{equipment.equipment_id}): stored stock {have.stock_qty} / "
                f"faulty {have.faulty_qty}, movements give {want.stock_qty} / {want.faulty_qty}"
            )
    return problems
