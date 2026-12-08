"""Facilities (definition, status, status history, availability) — API router.

Owner: Hilana (hilananassar). Filled by: M2-HIL-01.

Paths: /facilities (api-contracts §6).
Registered in app/main.py — do not edit main.py; add endpoints only in this file.
Every endpoint declares require_roles(...) or current_user (system-architecture §5).
"""

from fastapi import APIRouter

router = APIRouter(prefix="/facilities", tags=["Saha Yönetimi"])
