"""Faults (reports, transitions, scrap, unusable equipment) — API router.

Owner: Hilana (hilananassar). Filled by: M2-HIL-05 (reports, transitions), M2-HIL-06 (repair,
scrap), M2-HIL-07 (unusable equipment).

Paths: /faults (api-contracts §6).
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/faults", tags=["Arıza Takibi"])
