"""Inventory (categories, equipment, stock movements) — service layer.

Owner: Lina (Linassar). Filled by: M2-LIN-01 (signatures first, H3), M2-LIN-02…05, M2-LIN-07
(services for consumers, H6).

Business rules live here. Functions other modules call (integration-map, binding
names):
    get_equipment(session, equipment_id) -> Equipment
    get_available_qty(session, equipment_id) -> int
    assert_assignable(session, equipment_id, qty)
    issue_for_assignment(session, equipment_id, qty, user_id, assignment_id)
    receive_return(session, equipment_id, qty, user_id, assignment_id)
    mark_faulty(session, equipment_id, qty, user_id, fault_id, source)
    restore_from_repair(session, equipment_id, qty, user_id, fault_id)
    scrap(session, equipment_id, qty, user_id, fault_id)

Other modules import only this file — never repository.py or models.py.
"""
