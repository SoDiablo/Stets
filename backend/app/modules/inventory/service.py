"""Inventory (categories, equipment, stock movements) - service layer.

Owner: Lina (Linassar). Filled by: M2-LIN-01 (signatures first, H3), M2-LIN-02..05, M2-LIN-07
(services for consumers, H6).

Business rules live here. Functions other modules call (integration-map §2, binding names):
    get_equipment(session, equipment_id) -> Equipment
    get_available_qty(session, equipment_id) -> int
    assert_assignable(session, equipment_id, qty) -> None
    issue_for_assignment(session, equipment_id, qty, user_id, assignment_id) -> None
    receive_return(session, equipment_id, qty, user_id, assignment_id) -> None
    mark_faulty(session, equipment_id, qty, user_id, fault_id, source) -> None
    restore_from_repair(session, equipment_id, qty, user_id, fault_id) -> None
    scrap(session, equipment_id, qty, user_id, fault_id) -> None

Rules shared by every stock-changing function above (integration-map §2, system-architecture
§4.1-§4.2):
    - runs inside the caller's session and transaction and never commits;
    - locks the equipment row (SELECT ... FOR UPDATE) before reading quantities;
    - writes exactly one stock_movements row and one STOCK_MOVEMENT_CREATED audit entry;
    - runs the low-stock check afterwards (DUSUK_STOK only for SAYIMLI products, D-25).

Quantity model (D-04): stock_qty = usable units in the warehouse (the available stock);
faulty_qty = units held as faulty, never counted as available (BR-10); assigned units are not
stored here.

[L1] #9 publishes the signatures (H3). Bodies raise NotImplementedError until [L3] #11
(get_equipment, get_available_qty, assert_assignable) and [L7] #15 (the stock-changing
functions) implement them.

Other modules import only this file - never repository.py or models.py.
"""

from typing import Literal

from sqlalchemy.orm import Session

from app.modules.inventory.models import Equipment

FaultySource = Literal["DEPO", "IADE"]


def get_equipment(session: Session, equipment_id: int) -> Equipment:
    """Return one equipment row (read only).

    Args:
        session: the caller's database session.
        equipment_id: the equipment to read.

    Returns:
        The Equipment row, whatever its status (AKTIF, PASIF or HURDA).

    Raises:
        NotFoundError (404): no equipment with this id.

    Called by: all modules (e.g. facilities for fault and maintenance forms).
    """
    raise NotImplementedError("get_equipment: implemented in [L3] #11 (M2-LIN-03)")


def get_available_qty(session: Session, equipment_id: int) -> int:
    """Return the quantity that can be assigned now: `stock_qty` (read only).

    Faulty units (`faulty_qty`) are never included (BR-10, D-04).

    Args:
        session: the caller's database session.
        equipment_id: the equipment to read.

    Returns:
        The equipment's stock_qty (0 or more; 0 or 1 for a SERINO unit, D-12).

    Raises:
        NotFoundError (404): no equipment with this id.

    Called by: assignments (Hussam).
    """
    raise NotImplementedError("get_available_qty: implemented in [L3] #11 (M2-LIN-03)")


def assert_assignable(session: Session, equipment_id: int, qty: int) -> None:
    """Check that `qty` units of the equipment may be assigned; return None if they may.

    The checks run in this order and the first failing one is raised (D-26):

    1. status PASIF  -> BusinessRuleError rule "FR-06", "Pasif ürün zimmetlenemez."
    2. status HURDA  -> BusinessRuleError rule "BR-14", "Hurdaya ayrılmış ürün zimmetlenemez."
    3. SERINO and qty != 1 -> BusinessRuleError rule "BR-05".
    4. qty > stock_qty -> BusinessRuleError rule "BR-04"; faulty units are never counted (BR-10).

    Every BusinessRuleError becomes 409 BUSINESS_RULE with the rule id. Whether a SERINO unit
    already has an open assignment is checked by the assignments module itself
    (open_assignment_exists_for_unit), because inventory never imports assignments.

    Args:
        session: the caller's database session.
        equipment_id: the equipment to assign.
        qty: the requested quantity (> 0).

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409): rule FR-06, BR-14, BR-05 or BR-04 as listed above.

    Called by: assignments (Hussam) before creating an assignment (flow F1).
    """
    raise NotImplementedError("assert_assignable: implemented in [L3] #11 (M2-LIN-03)")


def issue_for_assignment(
    session: Session, equipment_id: int, qty: int, user_id: int, assignment_id: int
) -> None:
    """Take `qty` units out of the warehouse for a new assignment (FR-18).

    Effect (D-04): stock_qty -= qty; one ZIMMET movement that stores assignment_id; audit
    STOCK_MOVEMENT_CREATED; low-stock check (may raise DUSUK_STOK). Locks the equipment row and
    never commits.

    Args:
        session: the caller's database session (the assignment's transaction).
        equipment_id: the equipment being assigned.
        qty: units handed out (> 0).
        user_id: the user who performs the assignment (movement author).
        assignment_id: the new assignment, stored on the movement for traceability.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-04": qty > stock_qty (stock never goes negative, BR-01).

    Called by: assignments (Hussam), flow F1.
    """
    raise NotImplementedError("issue_for_assignment: implemented in [L7] #15 (M2-LIN-07)")


def receive_return(
    session: Session, equipment_id: int, qty: int, user_id: int, assignment_id: int
) -> None:
    """Put `qty` units returned in good condition (SAĞLAM) back into stock (FR-20).

    Effect (D-04): stock_qty += qty; one IADE movement that stores assignment_id; audit
    STOCK_MOVEMENT_CREATED; low-stock check (may resolve DUSUK_STOK, FR-14). Locks the equipment
    row and never commits. Damaged (HASARLI) returns do not come here - they go through
    faults.create_fault_from_return -> mark_faulty(source="IADE"); lost (KAYIP) returns change
    no stock (D-20).

    Args:
        session: the caller's database session (the return's transaction).
        equipment_id: the returned equipment.
        qty: units returned SAĞLAM (> 0).
        user_id: the user who receives the return (movement author).
        assignment_id: the assignment the units come from, stored on the movement.

    Raises:
        NotFoundError (404): no equipment with this id.

    Called by: assignments (Hussam), flow F2.
    """
    raise NotImplementedError("receive_return: implemented in [L7] #15 (M2-LIN-07)")


def mark_faulty(
    session: Session,
    equipment_id: int,
    qty: int,
    user_id: int,
    fault_id: int,
    source: FaultySource,
) -> None:
    """Move `qty` units to faulty stock for a fault report (FR-35, BR-08, BR-10).

    Effect (D-04), always one ARIZA movement that stores fault_id (D-31):
        source="DEPO" (fault on warehouse stock): stock_qty -= qty, faulty_qty += qty.
        source="IADE" (damaged return): faulty_qty += qty only - the units already left
        stock_qty when they were assigned.
    Then audit STOCK_MOVEMENT_CREATED and the low-stock check. Locks the equipment row and never
    commits.

    Args:
        session: the caller's database session (the fault's transaction).
        equipment_id: the faulty equipment.
        qty: faulty units (> 0); the fault's affected_qty.
        user_id: the user who reports the fault (movement author).
        fault_id: the fault report, stored on the movement.
        source: "DEPO" or "IADE" as described above.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-01": source="DEPO" and qty > stock_qty.

    Called by: facilities/faults (Hilana) - directly for warehouse faults (flow F3) and inside
    create_fault_from_return for damaged returns (flow F2).
    """
    raise NotImplementedError("mark_faulty: implemented in [L7] #15 (M2-LIN-07)")


def restore_from_repair(
    session: Session, equipment_id: int, qty: int, user_id: int, fault_id: int
) -> None:
    """Return `qty` repaired units from faulty stock to usable stock (FR-36).

    Effect (D-04): faulty_qty -= qty, stock_qty += qty; one ONARIM movement that stores fault_id
    (D-31); audit STOCK_MOVEMENT_CREATED; low-stock check (may resolve DUSUK_STOK). Locks the
    equipment row and never commits.

    Args:
        session: the caller's database session (the fault transition's transaction).
        equipment_id: the repaired equipment.
        qty: repaired units (> 0).
        user_id: the user who completes the repair (movement author).
        fault_id: the fault report that is resolved (ÇÖZÜLDÜ), stored on the movement.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-01": qty > faulty_qty (quantities never go negative).

    Called by: facilities/faults (Hilana), flow F3 step 3a.
    """
    raise NotImplementedError("restore_from_repair: implemented in [L7] #15 (M2-LIN-07)")


def scrap(session: Session, equipment_id: int, qty: int, user_id: int, fault_id: int) -> None:
    """Remove `qty` faulty units permanently after the scrap approval (FR-36, BR-14).

    Effect (D-04): faulty_qty -= qty; one HURDA movement that stores fault_id; a SERINO unit also
    gets status HURDA (it can never be assigned again). Audit STOCK_MOVEMENT_CREATED. Locks the
    equipment row and never commits.

    Args:
        session: the caller's database session (the scrap approval's transaction).
        equipment_id: the scrapped equipment.
        qty: scrapped units (> 0).
        user_id: the Yönetici who approved the scrap (movement author).
        fault_id: the fault report that becomes HURDA, stored on the movement.

    Raises:
        NotFoundError (404): no equipment with this id.
        BusinessRuleError (409) rule "BR-01": qty > faulty_qty (quantities never go negative).

    Called by: facilities/faults (Hilana), flow F3 step 3b. Scrap approval is postponed in the
    MVP; the signature is published so the contract is complete.
    """
    raise NotImplementedError("scrap: implemented in [L7] #15 (M2-LIN-07)")
