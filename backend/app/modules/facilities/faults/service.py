"""Faults (reports, transitions, scrap, unusable equipment) — service layer.

Owner: Hilana (hilananassar). Filled by: M2-HIL-05…07.

Business rules live here. Functions other modules call (integration-map, binding
names):
    create_fault_from_return(session, equipment_id, qty, assignment_id, reported_by,
                             description, severity) -> fault_id

Other modules import only this file — never repository.py or models.py.
"""
