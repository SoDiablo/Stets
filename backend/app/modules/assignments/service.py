"""Assignments (persons, assignments, returns, exceptions) — service layer.

Owner: Hussam (HUSSAM-ALSHARIF). Filled by: M2-HUS-01…06.

Business rules live here. Functions other modules call (integration-map, binding
names):
    has_overdue(session, person_id) -> bool
    open_assignment_exists_for_unit(session, equipment_id) -> bool
    get_assigned_qty_by_equipment(session, equipment_ids=None) -> dict[int, int]

Other modules import only this file — never repository.py or models.py.
"""
