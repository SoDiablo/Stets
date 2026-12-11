"""Faults (reports, transitions, scrap, unusable equipment) — service layer.

Owner: Hilana (hilananassar). Filled by: M2-HIL-05…07.

Business rules live here. Functions other modules call (integration-map, binding
names):
    create_fault_from_return(session, equipment_id, qty, assignment_id, reported_by,
                             description, severity) -> fault_id

Other modules import only this file — never repository.py or models.py.
"""

from sqlalchemy.orm import Session

from app.modules.facilities.faults.models import FaultSeverity


def create_fault_from_return(
    session: Session,
    equipment_id: int,
    qty: int,
    assignment_id: int,
    reported_by: int,
    description: str,
    severity: FaultSeverity | str,
) -> int:
    """Record a fault for equipment returned damaged (HASARLI) and return its fault_id.

    Called by the assignments module for a damaged return (FR-20, BR-08; integration-map §3,
    flow F2). Runs inside the caller's transaction and never commits.

    Args:
        session: the caller's database session.
        equipment_id: the returned equipment.
        qty: number of damaged units (> 0); stored as the fault's affected_qty.
        assignment_id: the assignment the units were returned from.
        reported_by: user_id of the user who received the return.
        description: what is wrong with the units.
        severity: a FaultSeverity code — DUSUK, ORTA or YUKSEK.

    Returns:
        The fault_id of the new fault report (status ACIK).

    The units go to faulty stock through inventory.mark_faulty(source="IADE"): faulty_qty +qty,
    stock_qty unchanged (D-04). Implemented in M2-HIL-05 (H7); this is the published signature
    (H5).
    """
    raise NotImplementedError("create_fault_from_return: implemented in M2-HIL-05 (H7)")
